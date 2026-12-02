"""Datos ambientales para una posición y una fecha:
  - temperatura superficial del mar (MUR SST, 0,01°, diaria)
  - clorofila-a, el indicador estándar del «color del agua» (MODIS Aqua, 4 km, 8 días)
  - estación del año en la costa angoleña
Se consultan en los servidores ERDDAP de la NOAA, que son públicos y no requieren cuenta.
Los identificadores de los productos se pueden cambiar con variables de entorno."""
import csv
import io
import math
import os
from datetime import datetime
from functools import lru_cache

import requests

ERDDAP = os.environ.get("FAROL_ERDDAP", "https://coastwatch.pfeg.noaa.gov/erddap")
SST = (os.environ.get("FAROL_SST_DATASET", "jplMURSST41"), os.environ.get("FAROL_SST_VARIABLE", "analysed_sst"))
CHL = (os.environ.get("FAROL_CHL_DATASET", "erdMH1chla8day"), os.environ.get("FAROL_CHL_VARIABLE", "chlorophyll"))
RADIO = 0.15   # grados alrededor del punto para encontrar el píxel de mar válido más cercano


def estacion(fecha: str) -> str | None:
    if not fecha:
        return None
    mes = datetime.fromisoformat(fecha[:10]).month
    return "cacimbo (estación seca, mayo–septiembre)" if 5 <= mes <= 9 else "lluvias (octubre–abril)"


@lru_cache(maxsize=256)
def _consulta(dataset, variable, fecha, lat, lon):
    t = f"{fecha[:10]}T12:00:00Z"
    lon0, lon1 = round(lon - RADIO, 3), round(lon + RADIO, 3)
    ultimo_error = None
    # según el producto, la latitud está en orden ascendente o descendente
    for la0, la1 in ((lat - RADIO, lat + RADIO), (lat + RADIO, lat - RADIO)):
        q = f"{variable}[({t})][({la0:.3f}):({la1:.3f})][({lon0}):({lon1})]"
        url = f"{ERDDAP}/griddap/{dataset}.csv?{q}"
        try:
            r = requests.get(url, timeout=60)
            if r.status_code != 200:
                ultimo_error = r.text[:200]
                continue
            filas = list(csv.reader(io.StringIO(r.text)))[2:]     # cabecera + unidades
            mejor = None
            for f in filas:
                try:
                    v = float(f[3])
                except (ValueError, IndexError):
                    continue
                if math.isnan(v):
                    continue
                d = math.hypot(float(f[1]) - lat, float(f[2]) - lon)
                if mejor is None or d < mejor[0]:
                    mejor = (d, v, f[0][:10])
            if mejor:
                return {"valor": mejor[1], "fecha_dato": mejor[2], "distancia_km": round(mejor[0] * 111, 1)}
            return {"error": "sin datos válidos cerca (nubes o tierra)"}
        except requests.RequestException:
            ultimo_error = f"no se pudo conectar con {ERDDAP}"
    return {"error": ultimo_error or "sin respuesta"}


def temperatura_mar(fecha, lat, lon):
    r = _consulta(*SST, fecha[:10], round(lat, 2), round(lon, 2))
    if "valor" in r and r["valor"] > 100:          # algunos servidores devuelven kelvin
        r["valor"] -= 273.15
    if "valor" in r:
        r["valor"] = round(r["valor"], 2)
    return {**r, "unidad": "°C", "producto": f"{SST[0]} (NOAA ERDDAP)"}


def clorofila(fecha, lat, lon):
    r = _consulta(*CHL, fecha[:10], round(lat, 2), round(lon, 2))
    if "valor" in r:
        v = r["valor"]
        r["valor"] = round(v, 3)
        r["interpretacion"] = ("aguas claras, poca productividad" if v < 0.3 else
                               "productividad moderada" if v < 1 else
                               "aguas verdes muy productivas (afloramiento)" if v < 5 else
                               "aguas muy cargadas: afloramiento intenso, floración o sedimentos")
    return {**r, "unidad": "mg/m³", "producto": f"{CHL[0]} (NOAA ERDDAP)"}


def color_categoria(rgb):
    """Nombre aproximado del color del agua a partir de su RGB medio en la imagen."""
    r, g, b = [c / 255 for c in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 0.3:
        return "azul oscuro (aguas profundas o claras)" if b > g else "verde oscuro (aguas productivas o profundas)"
    if mx - mn < 0.06 and mx > 0.45:
        return "gris claro (bruma, reflejo o espuma)"
    if r >= g and r > b:
        return "marrón (sedimentos o aguas muy someras)"
    if g > b + 0.03:
        return "verde (aguas productivas o turbias)"
    if abs(g - b) <= 0.03:
        return "verde azulado"
    return "azul"
