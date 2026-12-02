"""Consulta y exportación de los puntos individuales guardados por la recopilación del
histórico (ver farol/historico/bd.py:guardar_puntos), filtrados por zona, tipo de dato,
rango de fechas y barco."""
import csv as csv_mod
import io
import json

from . import bd

TIPOS = {
    "gfw_pesca": "Actividad de pesca por barco y celda (AIS)",
    "gfw_radar": "Detección de radar (Sentinel-1)",
    "gfw_escala_puerto": "Escala en puerto",
    "gfw_encuentro": "Encuentro entre barcos",
    "gfw_merodeo": "Merodeo de buques de transporte",
    "gfw_apagado_ais": "Apagado de AIS",
    "s2_imagen": "Día con imagen Sentinel-2",
}

COLUMNAS = ["id", "zona", "tipo", "mes", "fecha", "lon", "lat", "vessel_id", "valor", "unidad", "extra", "fuente"]


def _filtro(zona=None, tipo=None, desde=None, hasta=None, vessel_id=None):
    condiciones, parametros = [], []
    if zona and zona != "todos":
        condiciones.append("zona = ?")
        parametros.append(zona)
    if tipo:
        condiciones.append("tipo = ?")
        parametros.append(tipo)
    if desde:
        condiciones.append("COALESCE(SUBSTR(fecha, 1, 10), mes || '-01') >= ?")
        parametros.append(desde)
    if hasta:
        condiciones.append("COALESCE(SUBSTR(fecha, 1, 10), mes || '-01') <= ?")
        parametros.append(hasta)
    if vessel_id:
        condiciones.append("vessel_id LIKE ?")
        parametros.append(f"%{vessel_id}%")
    where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    return where, parametros


def _formatear(fila):
    d = dict(fila)
    d["extra"] = json.loads(d["extra"]) if d["extra"] else None
    return d


def consultar(zona=None, tipo=None, desde=None, hasta=None, vessel_id=None, pagina=1, tam_pagina=200):
    """Puntos que cumplen los filtros, paginados. Devuelve {total, pagina, tam_pagina, puntos}."""
    where, parametros = _filtro(zona, tipo, desde, hasta, vessel_id)
    pagina = max(pagina, 1)
    tam_pagina = min(max(tam_pagina, 1), 1000)
    with bd.conexion() as con:
        total = con.execute(f"SELECT COUNT(*) c FROM puntos {where}", parametros).fetchone()["c"]
        filas = con.execute(
            f"SELECT * FROM puntos {where} ORDER BY COALESCE(fecha, mes) DESC, id DESC LIMIT ? OFFSET ?",
            [*parametros, tam_pagina, (pagina - 1) * tam_pagina]).fetchall()
    return {"total": total, "pagina": pagina, "tam_pagina": tam_pagina, "puntos": [_formatear(f) for f in filas]}


def csv(zona=None, tipo=None, desde=None, hasta=None, vessel_id=None):
    """CSV (en memoria) de todos los puntos que cumplen los filtros, sin paginar."""
    where, parametros = _filtro(zona, tipo, desde, hasta, vessel_id)
    with bd.conexion() as con:
        filas = con.execute(f"SELECT * FROM puntos {where} ORDER BY COALESCE(fecha, mes) DESC, id DESC", parametros).fetchall()
    buf = io.StringIO()
    w = csv_mod.writer(buf)
    w.writerow(COLUMNAS)
    for f in filas:
        d = _formatear(f)
        w.writerow([d.get(c) if c != "extra" else (json.dumps(d["extra"], ensure_ascii=False) if d["extra"] else "")
                    for c in COLUMNAS])
    return buf.getvalue()
