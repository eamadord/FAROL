"""Orquesta la recopilación: para cada zona, fuente y año descarga los datos y los guarda.
Es incremental: no repite años ya completos (salvo el año en curso o con --forzar)."""
import os
import traceback
from datetime import date

from . import bd, fuente_gfw, fuente_mar, fuente_s2
from .fuente_gfw import Parcial
from .zonas import cargar as cargar_zonas
from .. import oceano

FUENTES = {
    "gfw_pesca": ("Global Fishing Watch · pesca por AIS", fuente_gfw.recopilar_pesca, 2012, True),
    "gfw_radar": ("Global Fishing Watch · radar", fuente_gfw.recopilar_radar, 2017, True),
    "gfw_eventos": ("Global Fishing Watch · eventos", fuente_gfw.recopilar_eventos, 2012, True),
    "mar": ("NOAA · temperatura y clorofila", fuente_mar.recopilar, 2003, False),
    "sentinel2": ("Copernicus · imágenes Sentinel-2", fuente_s2.recopilar, 2015, False),
}


def estaciones(zona, desde, hasta):
    filas = []
    for anio in range(desde, hasta + 1):
        for m in range(1, 13):
            if (anio, m) > (date.today().year, date.today().month):
                break
            filas.append((f"{anio}-{m:02d}", "estacion", oceano.estacion(f"{anio}-{m:02d}-01").split(" (")[0], None))
    return filas


def recopilar(desde=2016, hasta=None, zonas=None, fuentes=None, forzar=False, progreso=print):
    hasta = hasta or date.today().year
    lista_zonas = [z for z in cargar_zonas() if not zonas or z["id"] in zonas]
    lista_fuentes = [f for f in FUENTES if not fuentes or f in fuentes]
    hay_gfw = bool(os.environ.get("GFW_TOKEN"))
    tareas = [(z, f, a) for z in lista_zonas for f in lista_fuentes for a in range(max(desde, FUENTES[f][2]), hasta + 1)]
    hechas, errores = 0, 0
    with bd.conexion() as con:
        for z in lista_zonas:
            bd.guardar(con, z["id"], estaciones(z, desde, hasta), "calendario")
        for i, (z, f, anio) in enumerate(tareas, 1):
            nombre, funcion, _, necesita_gfw = FUENTES[f]
            if necesita_gfw and not hay_gfw:
                continue
            ya = con.execute("SELECT 1 FROM completado WHERE zona=? AND fuente=? AND anio=?", (z["id"], f, anio)).fetchone()
            if ya and not forzar and anio < date.today().year:
                continue
            progreso(f"[{i}/{len(tareas)}] {z['nombre']} · {nombre} · {anio}")
            try:
                filas = funcion(con, z, anio)
                bd.guardar(con, z["id"], filas, nombre)
                con.execute("INSERT OR REPLACE INTO completado VALUES (?,?,?,?)", (z["id"], f, anio, bd.ahora()))
                bd.anotar(con, z["id"], f, anio, "ok", f"{len(filas)} valores")
                hechas += 1
            except Parcial as p:
                bd.guardar(con, z["id"], p.filas, nombre)
                bd.anotar(con, z["id"], f, anio, "aviso", f"{p}")
                progreso(f"    aviso: {p}")
                hechas += 1
            except Exception as e:
                errores += 1
                bd.anotar(con, z["id"], f, anio, "error", f"{e}")
                progreso(f"    error: {e}")
                if os.environ.get("FAROL_DEPURAR"):
                    traceback.print_exc()
            con.commit()
    if not hay_gfw and any(FUENTES[f][3] for f in lista_fuentes):
        progreso("Aviso: sin GFW_TOKEN no se han recopilado los datos de Global Fishing Watch.")
    progreso(f"Terminado: {hechas} tareas completadas, {errores} con error.")
    return hechas, errores
