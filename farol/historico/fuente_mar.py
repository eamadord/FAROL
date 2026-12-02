"""Medias mensuales de temperatura superficial del mar y clorofila en la franja marina de
cada zona, a partir de productos de satélite de la NOAA (servidores ERDDAP, sin cuenta).

Para cada variable hay una lista de productos candidatos: se usa el primero que cubre el año
pedido. La estructura de cada producto (dimensiones, orden de latitud) se lee de su ficha."""
import csv
import io
import math
import os
from collections import defaultdict
from datetime import date, datetime
from functools import lru_cache

import requests

from .. import costa

ERDDAP = os.environ.get("FAROL_ERDDAP", "https://coastwatch.pfeg.noaa.gov/erddap")


def _lista(var_entorno, defecto):
    v = os.environ.get(var_entorno)
    return [tuple(x.split(":")) for x in v.split(",")] if v else defecto


# (producto, variable) en orden de preferencia; se pueden cambiar con variables de entorno «producto:variable,...»
PRODUCTOS = {
    "mar_temperatura_c": (_lista("FAROL_SST_PRODUCTOS", [("jplMURSST41mday", "sst"), ("jplMURSST41", "analysed_sst")]), "°C", 5),
    "mar_clorofila_mg_m3": (_lista("FAROL_CHL_PRODUCTOS", [("nesdisVHNSQchlaMonthly", "chlor_a"),
                                                          ("nesdisVHNSQchlaDaily", "chlor_a"),
                                                          ("erdMH1chlamday", "chlorophyll")]), "mg/m³", 1),
}
FRANJA_KM = 25     # solo píxeles de mar a menos de esta distancia de la costa


@lru_cache(maxsize=32)
def ficha(producto):
    """Dimensiones (en orden) y cobertura temporal del producto, o None si no existe."""
    r = requests.get(f"{ERDDAP}/info/{producto}/index.json", timeout=60)
    if r.status_code != 200:
        return None
    filas = r.json()["table"]["rows"]
    dims = [f[1] for f in filas if f[0] == "dimension"]
    glob = {f[2]: f[4] for f in filas if f[0] == "attribute" and f[1] == "NC_GLOBAL"}
    return {"dims": dims, "inicio": glob.get("time_coverage_start", "")[:10], "fin": glob.get("time_coverage_end", "")[:10]}


def _elegir(candidatos, anio):
    for producto, variable in candidatos:
        f = ficha(producto)
        if f and f["inicio"][:4] <= str(anio) and (not f["fin"] or f["fin"][:4] >= str(anio)):
            return producto, variable, f
    return None


def _descargar(producto, variable, f, bbox, anio, paso):
    o, s, e, n = bbox
    t0 = max(f"{anio}-01-01", f["inicio"] or f"{anio}-01-01")
    t1 = min(f"{min(date(anio, 12, 31), date.today())}", f["fin"] or "9999")
    diario = "Daily" in producto or producto == "jplMURSST41"
    ultimo = None
    for la0, la1 in ((s, n), (n, s)):          # latitud ascendente o descendente según el producto
        partes = []
        for d in f["dims"]:
            if d == "time":
                partes.append(f"[({t0}T00:00:00Z):{7 if diario else 1}:({t1}T00:00:00Z)]")
            elif d == "latitude":
                partes.append(f"[({la0}):{paso}:({la1})]")
            elif d == "longitude":
                partes.append(f"[({o}):{paso}:({e})]")
            else:
                partes.append("[0]")            # altitud u otras dimensiones de un solo valor
        r = requests.get(f"{ERDDAP}/griddap/{producto}.csv?{variable}{''.join(partes)}", timeout=300)
        if r.status_code == 200:
            filas = list(csv.reader(io.StringIO(r.text)))
            cab = filas[0]
            it, ila, ilo, iv = cab.index("time"), cab.index("latitude"), cab.index("longitude"), cab.index(variable)
            return [(x[it], x[ila], x[ilo], x[iv]) for x in filas[2:]]
        ultimo = r.text[:300]
    raise RuntimeError(f"ERDDAP {producto}: {ultimo}")


def recopilar(con, zona, anio):
    from .fuente_gfw import Parcial
    linea = costa.cargar()
    es_mar = {}
    salida, errores = [], []
    for var_farol, (candidatos, unidad, paso) in PRODUCTOS.items():
        try:
            elegido = _elegir(candidatos, anio)
            if not elegido:
                raise RuntimeError(f"ningún producto disponible para {anio} ({', '.join(p for p, _ in candidatos)})")
            producto, variable, f = elegido
            sumas = defaultdict(lambda: [0.0, 0])
            for t, lat, lon, v in _descargar(producto, variable, f, zona["bbox"], anio, paso):
                try:
                    v, lat, lon = float(v), float(lat), float(lon)
                except ValueError:
                    continue
                if math.isnan(v):
                    continue
                clave = (round(lat, 3), round(lon, 3))
                if clave not in es_mar:
                    d, tierra = linea.distancia(lon, lat) if linea else (0, False)
                    es_mar[clave] = (not tierra) and (d is None or d < FRANJA_KM * 1000)
                if not es_mar[clave]:
                    continue
                if var_farol == "mar_temperatura_c" and v > 100:
                    v -= 273.15
                sumas[t[:7]][0] += v
                sumas[t[:7]][1] += 1
            salida += [(m, var_farol, round(sm / n, 3), unidad) for m, (sm, n) in sorted(sumas.items()) if n]
        except Exception as e:
            errores.append(f"{var_farol}: {e}")
    if errores:
        raise Parcial(salida, "; ".join(errores))
    return salida
