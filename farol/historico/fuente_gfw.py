"""Series mensuales de Global Fishing Watch para una zona y un año.

  - Pesca aparente por AIS (desde 2012), por barco, con su eslora: horas totales, de barcos
    de más y de menos de 14 m, y dentro de las 4 millas (indicador de conflicto).
  - Detecciones de radar Sentinel-1 (desde 2017), con y sin AIS, totales y dentro de 4 millas.
  - Eventos (desde 2012): escalas en puerto, encuentros entre barcos, merodeo y apagados de AIS.

Requiere GFW_TOKEN. Los nombres de los productos se pueden cambiar con variables de entorno.
"""
import os
import time
from collections import defaultdict
from datetime import date

import requests

from .. import config, costa
from . import bd
from .zonas import poligono

API = "https://gateway.api.globalfishingwatch.org/v3"
DS_PESCA = os.environ.get("FAROL_GFW_PESCA", "public-global-fishing-effort:latest")
DS_RADAR = os.environ.get("FAROL_GFW_RADAR", "public-global-sar-presence:latest")
DS_IDENTIDAD = os.environ.get("FAROL_GFW_IDENTIDAD", "public-global-vessel-identity:latest")
EVENTOS = {
    "gfw_escalas_puerto": "public-global-port-visits-events:latest",
    "gfw_encuentros": "public-global-encounters-events:latest",
    "gfw_merodeo": "public-global-loitering-events:latest",
    "gfw_apagados_ais": "public-global-gaps-events:latest",
}
# Nombre del tipo de punto guardado para cada variable de EVENTOS (singular, para distinguirlo
# del nombre de la variable agregada, que ya está en plural).
TIPO_PUNTO_EVENTO = {
    "gfw_escalas_puerto": "gfw_escala_puerto",
    "gfw_encuentros": "gfw_encuentro",
    "gfw_merodeo": "gfw_merodeo",
    "gfw_apagados_ais": "gfw_apagado_ais",
}
DS_EVENTOS_PESCA = os.environ.get("FAROL_GFW_EVENTOS_PESCA", "public-global-fishing-events:latest")
INICIO_RADAR = 2017


class NoDisponible(RuntimeError):
    """GFW tiene pausada temporalmente la función consultada."""


class Parcial(Exception):
    """Se obtuvieron datos, pero incompletos o por una vía alternativa: se guardan y se reintenta más adelante."""
    def __init__(self, filas, mensaje):
        super().__init__(mensaje)
        self.filas = filas


def _cabeceras():
    return {"Authorization": f"Bearer {os.environ['GFW_TOKEN']}", "Content-Type": "application/json"}


def _peticion(metodo, url, **kw):
    """Petición con reintentos ante límites de uso (429) o errores temporales."""
    for intento in range(5):
        r = requests.request(metodo, url, headers=_cabeceras(), timeout=180, **kw)
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(5 * (intento + 1))
            continue
        if not 200 <= r.status_code < 300:
            if r.status_code == 404 and "temporarily unavailable" in r.text:
                raise NoDisponible(r.text[:300])
            raise RuntimeError(f"GFW {r.status_code}: {r.text[:300]}")
        return r.json()
    raise RuntimeError(f"GFW no responde tras varios intentos ({url})")


def _filas_4wings(dataset, zona, anio, filtro=None, agrupar=None):
    params = {"spatial-resolution": "HIGH", "temporal-resolution": "MONTHLY", "datasets[0]": dataset,
              "date-range": f"{anio}-01-01,{min(date(anio, 12, 31), date.today()).isoformat()}", "format": "JSON"}
    if filtro:
        params["filters[0]"] = filtro
    if agrupar:
        params["group-by"] = agrupar
    res = _peticion("POST", f"{API}/4wings/report", params=params, json={"geojson": poligono(zona)})
    filas = []
    for entrada in res.get("entries", []):
        for lista in entrada.values():
            filas.extend(lista or [])
    return filas


def _mes(f):
    return str(f.get("date", ""))[:7]


def _en_4mn(lon, lat, linea, cache):
    clave = (round(lon, 3), round(lat, 3))
    if clave not in cache:
        d, tierra = linea.distancia(lon, lat) if linea else (None, None)
        cache[clave] = None if d is None else (d / config.MILLA_NAUTICA_M < config.DISTANCIA_CONFLICTO_MN)
    return cache[clave]


def _buscar_eslora(obj):
    """Busca un campo de eslora en la respuesta del registro de barcos (su estructura varía)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in ("lengthm", "length_m", "length") and isinstance(v, (int, float)) and v > 0:
                return float(v)
        for v in obj.values():
            r = _buscar_eslora(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _buscar_eslora(v)
            if r:
                return r
    return None


def esloras(con, ids):
    """Devuelve {vessel_id: eslora_m} consultando el registro de GFW y guardando en caché."""
    conocidas = {r["vessel_id"]: r["eslora_m"] for r in con.execute(
        f"SELECT vessel_id, eslora_m FROM embarcaciones WHERE eslora_consultada = 1 AND vessel_id IN ({','.join('?' * len(ids))})",
        list(ids))} if ids else {}
    faltan = [i for i in ids if i not in conocidas]
    for k in range(0, len(faltan), 20):
        lote = faltan[k:k + 20]
        params = [("datasets[0]", DS_IDENTIDAD)] + [(f"ids[{j}]", v) for j, v in enumerate(lote)]
        try:
            res = _peticion("GET", f"{API}/vessels", params=params)
        except Exception:
            res = {"entries": []}
        encontrados = {}
        for e in res.get("entries", []):
            vid = None
            for info in e.get("selfReportedInfo", []) or []:
                if info.get("id") in lote:
                    vid = info["id"]
            vid = vid or e.get("id")
            if vid:
                encontrados[vid] = _buscar_eslora(e.get("registryInfo")) or _buscar_eslora(e)
        for vid in lote:
            conocidas[vid] = encontrados.get(vid)
            con.execute("INSERT OR IGNORE INTO embarcaciones (vessel_id) VALUES (?)", (vid,))
            con.execute("UPDATE embarcaciones SET eslora_m = ?, eslora_consultada = 1 WHERE vessel_id = ?", (conocidas[vid], vid))
    return conocidas


def _pesca_por_4wings(zona, anio):
    for f in _filas_4wings(DS_PESCA, zona, anio, agrupar="VESSEL_ID"):
        vid = f.get("vesselId") or f.get("vessel_id") or f.get("id")
        if vid:
            yield {"mes": _mes(f), "vid": vid, "horas": float(f.get("hours") or f.get("value") or 0),
                   "lon": float(f["lon"]), "lat": float(f["lat"]), "nombre": f.get("shipName"),
                   "bandera": f.get("flag"), "arte": f.get("geartype"), "mmsi": f.get("mmsi")}


def _pesca_por_eventos(zona, anio):
    """Alternativa: eventos de pesca aparente (cada uno con barco, posición, inicio y fin)."""
    from datetime import datetime
    for ev in _eventos(DS_EVENTOS_PESCA, zona, anio):
        v, pos = ev.get("vessel") or {}, ev.get("position") or {}
        if not v.get("id") or pos.get("lat") is None:
            continue
        try:
            ini = datetime.fromisoformat(str(ev["start"]).replace("Z", "+00:00"))
            fin = datetime.fromisoformat(str(ev["end"]).replace("Z", "+00:00"))
            horas = max((fin - ini).total_seconds() / 3600, 0)
        except (KeyError, ValueError):
            horas = 0
        yield {"mes": str(ev.get("start", ""))[:7], "vid": v["id"], "horas": horas,
               "lon": float(pos["lon"]), "lat": float(pos["lat"]), "nombre": v.get("name"),
               "bandera": v.get("flag"), "arte": v.get("gear") or v.get("geartype"), "mmsi": v.get("ssvid")}


def recopilar_pesca(con, zona, anio):
    aviso = None
    try:
        registros = list(_pesca_por_4wings(zona, anio))
    except NoDisponible:
        registros = list(_pesca_por_eventos(zona, anio))
        aviso = ("GFW tiene pausado temporalmente el esfuerzo pesquero por celdas; se han usado sus eventos de pesca "
                 "aparente. Se reintentará la vía principal en la próxima recopilación.")
    salida = _agregar_pesca(con, zona, anio, registros)
    if aviso:
        raise Parcial(salida, aviso)
    return salida


def _agregar_pesca(con, zona, anio, registros):
    linea, cache = costa.cargar(), {}
    por_barco = defaultdict(lambda: [0.0, 0.0])            # (mes, vessel) -> [horas, horas dentro de 4 mn]
    puntos = []                                            # un punto por barco y celda (antes de agregar por mes)
    for f in registros:
        vid, h = f["vid"], f["horas"]
        dentro = _en_4mn(f["lon"], f["lat"], linea, cache)
        por_barco[(f["mes"], vid)][0] += h
        por_barco[(f["mes"], vid)][1] += h if dentro else 0.0
        puntos.append({"mes": f["mes"], "lon": f["lon"], "lat": f["lat"], "vessel_id": vid,
                       "valor": round(h, 2), "unidad": "h", "extra": {"dentro_4mn": dentro}})
        con.execute("INSERT OR IGNORE INTO embarcaciones (vessel_id) VALUES (?)", (vid,))
        con.execute("UPDATE embarcaciones SET nombre = COALESCE(?, nombre), bandera = COALESCE(?, bandera), "
                    "arte = COALESCE(?, arte), mmsi = COALESCE(?, mmsi), actualizado = ? WHERE vessel_id = ?",
                    (f["nombre"], f["bandera"], f["arte"], f["mmsi"], anio, vid))
    if puntos:
        bd.guardar_puntos(con, zona["id"], "gfw_pesca", puntos, "Global Fishing Watch · pesca por AIS")
    largo = esloras(con, list({v for _, v in por_barco}))
    con.executemany("INSERT OR REPLACE INTO actividad_barcos VALUES (?,?,?,?,?)",
                    [(zona["id"], m, v, round(h, 2), round(h4, 2)) for (m, v), (h, h4) in por_barco.items()])

    agg = defaultdict(lambda: defaultdict(float))
    for (m, v), (h, h4) in por_barco.items():
        e = largo.get(v)
        tam = "desconocida" if e is None else ("mayor14" if e > config.UMBRAL_ESLORA_M else "menor14")
        a = agg[m]
        a["horas"] += h
        a[f"horas_{tam}"] += h
        a["barcos"] += 1
        a[f"barcos_{tam}"] += 1
        if tam == "mayor14" and h4 > 0:
            a["horas_4mn_mayor14"] += h4
            a["barcos_4mn_mayor14"] += 1
    salida = []
    for m in _meses(anio):
        a = agg.get(m, {})
        salida += [
            (m, "gfw_pesca_horas", a.get("horas", 0), "h"),
            (m, "gfw_pesca_horas_mayor14", a.get("horas_mayor14", 0), "h"),
            (m, "gfw_pesca_horas_menor14", a.get("horas_menor14", 0), "h"),
            (m, "gfw_pesca_horas_eslora_desconocida", a.get("horas_desconocida", 0), "h"),
            (m, "gfw_barcos_pesca", a.get("barcos", 0), "barcos"),
            (m, "gfw_barcos_mayor14", a.get("barcos_mayor14", 0), "barcos"),
            (m, "gfw_barcos_menor14", a.get("barcos_menor14", 0), "barcos"),
            (m, "conflicto_horas_mayor14_4mn", a.get("horas_4mn_mayor14", 0), "h"),
            (m, "conflicto_barcos_mayor14_4mn", a.get("barcos_4mn_mayor14", 0), "barcos"),
        ]
    return salida


def recopilar_radar(con, zona, anio):
    if anio < INICIO_RADAR:
        return []
    linea, cache = costa.cargar(), {}
    agg = defaultdict(lambda: defaultdict(float))
    puntos = []                                            # un punto por celda detectada (antes de agregar por mes)
    for con_ais in (True, False):
        etiqueta = "con_ais" if con_ais else "sin_ais"
        for f in _filas_4wings(DS_RADAR, zona, anio, filtro=f"matched='{'true' if con_ais else 'false'}'"):
            n = float(f.get("detections") or f.get("value") or 1)
            lon, lat = float(f["lon"]), float(f["lat"])
            dentro = _en_4mn(lon, lat, linea, cache)
            agg[_mes(f)][etiqueta] += n
            if dentro:
                agg[_mes(f)][f"{etiqueta}_4mn"] += n
            puntos.append({"mes": _mes(f), "lon": lon, "lat": lat, "valor": n, "unidad": "detecciones",
                           "extra": {"con_ais": con_ais, "dentro_4mn": dentro}})
    if puntos:
        bd.guardar_puntos(con, zona["id"], "gfw_radar", puntos, "Global Fishing Watch · radar")
    salida = []
    for m in _meses(anio):
        a = agg.get(m, {})
        salida += [(m, f"gfw_radar_{k}", a.get(k, 0), "detecciones")
                   for k in ("con_ais", "sin_ais", "con_ais_4mn", "sin_ais_4mn")]
    return salida


def _eventos(dataset, zona, anio):
    fin = min(date(anio + 1, 1, 1), date.today()).isoformat()
    offset = 0
    while True:
        res = _peticion("POST", f"{API}/events", params={"limit": 500, "offset": offset},
                        json={"datasets": [dataset], "startDate": f"{anio}-01-01", "endDate": fin,
                              "geometry": poligono(zona)})
        entradas = res.get("entries", [])
        yield from entradas
        nxt = res.get("nextOffset")
        if not nxt or not entradas or nxt <= offset:
            break
        offset = nxt


def recopilar_eventos(con, zona, anio):
    salida, errores = [], []
    for variable, dataset in EVENTOS.items():
        try:
            cuenta = defaultdict(int)
            puntos = []
            for ev in _eventos(dataset, zona, anio):
                fecha = str(ev.get("start", ""))
                cuenta[fecha[:7]] += 1
                v, pos = ev.get("vessel") or {}, ev.get("position") or {}
                lon = float(pos["lon"]) if pos.get("lon") is not None else None
                lat = float(pos["lat"]) if pos.get("lat") is not None else None
                puntos.append({"mes": fecha[:7], "fecha": fecha, "lon": lon, "lat": lat,
                               "vessel_id": v.get("id"), "extra": {"fin": ev.get("end")}})
            if puntos:
                bd.guardar_puntos(con, zona["id"], TIPO_PUNTO_EVENTO[variable], puntos, "Global Fishing Watch · eventos")
            salida += [(m, variable, cuenta.get(m, 0), "eventos") for m in _meses(anio)]
        except Exception as e:
            errores.append(f"{variable}: {e}")
    if errores:
        raise Parcial(salida, "; ".join(errores))
    return salida


def _meses(anio):
    hoy = date.today()
    return [f"{anio}-{m:02d}" for m in range(1, 13) if (anio, m) <= (hoy.year, hoy.month)]
