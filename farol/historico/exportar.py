"""Exportación del histórico: tabla ancha (una fila por zona y mes) y grafo para ORCA."""
import csv
import io
import json
from collections import defaultdict

from .. import config
from . import bd
from .zonas import cargar as cargar_zonas

ETIQUETAS = {
    "estacion": "Estación",
    "gfw_pesca_horas": "Horas de pesca (AIS)",
    "gfw_pesca_horas_mayor14": "Horas de pesca de barcos de más de 14 m",
    "gfw_pesca_horas_menor14": "Horas de pesca de barcos de menos de 14 m",
    "gfw_pesca_horas_eslora_desconocida": "Horas de pesca de barcos de eslora desconocida",
    "gfw_barcos_pesca": "Barcos pescando (AIS)",
    "gfw_barcos_mayor14": "Barcos de más de 14 m",
    "gfw_barcos_menor14": "Barcos de menos de 14 m",
    "conflicto_horas_mayor14_4mn": "Horas de pesca de barcos de más de 14 m a menos de 4 millas",
    "conflicto_barcos_mayor14_4mn": "Barcos de más de 14 m pescando a menos de 4 millas",
    "gfw_radar_con_ais": "Detecciones de radar con AIS",
    "gfw_radar_sin_ais": "Detecciones de radar sin AIS",
    "gfw_radar_con_ais_4mn": "Detecciones de radar con AIS a menos de 4 millas",
    "gfw_radar_sin_ais_4mn": "Detecciones de radar sin AIS a menos de 4 millas",
    "gfw_escalas_puerto": "Escalas en puerto",
    "gfw_encuentros": "Encuentros entre barcos (posibles transbordos)",
    "gfw_merodeo": "Merodeo de buques de transporte",
    "gfw_apagados_ais": "Apagados de AIS",
    "mar_temperatura_c": "Temperatura superficial del mar (°C)",
    "mar_clorofila_mg_m3": "Clorofila (mg/m³)",
    "s2_dias_con_imagen": "Días con imagen Sentinel-2",
    "s2_dias_utiles": "Días con imagen Sentinel-2 útil (<20 % nubes)",
    "s2_nubosidad_media": "Nubosidad media Sentinel-2 (%)",
}

ZONA_TODOS = "todos"

# Cómo combinar cada variable entre zonas para la vista "Todos": suma (recuentos, horas,
# eventos), media (tasas y medidas físicas) o texto (pasa el primer valor tal cual, para
# "estacion", que ya es el mismo en todas las zonas de un mes dado).
AGREGACION = {
    "estacion": "texto",
    "gfw_pesca_horas": "suma",
    "gfw_pesca_horas_mayor14": "suma",
    "gfw_pesca_horas_menor14": "suma",
    "gfw_pesca_horas_eslora_desconocida": "suma",
    "gfw_barcos_pesca": "suma",
    "gfw_barcos_mayor14": "suma",
    "gfw_barcos_menor14": "suma",
    "conflicto_horas_mayor14_4mn": "suma",
    "conflicto_barcos_mayor14_4mn": "suma",
    "gfw_radar_con_ais": "suma",
    "gfw_radar_sin_ais": "suma",
    "gfw_radar_con_ais_4mn": "suma",
    "gfw_radar_sin_ais_4mn": "suma",
    "gfw_escalas_puerto": "suma",
    "gfw_encuentros": "suma",
    "gfw_merodeo": "suma",
    "gfw_apagados_ais": "suma",
    "mar_temperatura_c": "media",
    "mar_clorofila_mg_m3": "media",
    "s2_dias_con_imagen": "suma",
    "s2_dias_utiles": "suma",
    "s2_nubosidad_media": "media",
}


def tabla(zona=None):
    """({(zona, mes): {variable: valor}}, {(zona, mes): {variable: fuente}}).
    zona="todos" agrega todas las zonas por mes y variable (ver AGREGACION); una zona sin
    valor para un mes y variable no cuenta en ese mes, no se trata como cero."""
    if zona == ZONA_TODOS:
        return _tabla_todos()
    datos, fuentes = defaultdict(dict), defaultdict(dict)
    with bd.conexion() as con:
        q = "SELECT zona, mes, variable, valor, texto, fuente FROM mensual" + (" WHERE zona = ?" if zona else "")
        for f in con.execute(q, (zona,) if zona else ()):
            clave = (f["zona"], f["mes"])
            datos[clave][f["variable"]] = f["texto"] if f["texto"] is not None else f["valor"]
            fuentes[clave][f["variable"]] = f["fuente"]
    return datos, fuentes


def _tabla_todos():
    datos, fuentes = tabla(None)
    por_mes_var = defaultdict(list)
    for (zona, mes), vals in datos.items():
        for var, val in vals.items():
            if val is None:
                continue
            por_mes_var[(mes, var)].append((val, fuentes[(zona, mes)].get(var)))

    agregados, fuentes_agregadas = defaultdict(dict), defaultdict(dict)
    for (mes, var), pares in por_mes_var.items():
        valores = [v for v, _ in pares]
        modo = AGREGACION.get(var, "suma")
        if modo == "texto":
            valor = valores[0]
        elif modo == "media":
            valor = sum(valores) / len(valores)
        else:
            valor = sum(valores)
        agregados[(ZONA_TODOS, mes)][var] = valor
        fuentes_agregadas[(ZONA_TODOS, mes)][var] = sorted({f for _, f in pares if f})
    return agregados, fuentes_agregadas


def series(zona):
    t, f = tabla(zona)
    meses = sorted(m for (_, m) in t)
    variables = sorted({v for d in t.values() for v in d})
    return {"meses": meses, "series": {v: [t[(zona, m)].get(v) for m in meses] for v in variables},
            "fuentes": {v: [f[(zona, m)].get(v) for m in meses] for v in variables},
            "etiquetas": {v: ETIQUETAS.get(v, v) for v in variables}}


def csv_ancho():
    t, _ = tabla()
    nombres = {z["id"]: z for z in cargar_zonas()}
    variables = [v for v in ETIQUETAS if any(v in d for d in t.values())]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["zona", "nombre", "provincia", "mes"] + variables)
    for (z, m) in sorted(t):
        info = nombres.get(z, {})
        w.writerow([z, info.get("nombre", z), info.get("provincia", ""), m] + [t[(z, m)].get(v, "") for v in variables])
    return buf.getvalue()


def grafo_json():
    t, _ = tabla()
    nodos, aristas = [], []
    for z in cargar_zonas():
        nodos.append({"id": f"lugar:{z['id']}", "tipo": "Lugar", "nombre": z["nombre"], "provincia": z["provincia"],
                      "lat": z["lat"], "lon": z["lon"], "bbox": z["bbox"]})
    for (z, m), vals in sorted(t.items()):
        oid = f"observacion_mensual:{z}:{m}"
        nodos.append({"id": oid, "tipo": "ObservacionMensual", "zona": z, "mes": m, **vals})
        aristas.append({"origen": oid, "destino": f"lugar:{z}", "tipo": "OBSERVA"})
    with bd.conexion() as con:
        for b in con.execute("SELECT * FROM embarcaciones"):
            nodos.append({"id": f"embarcacion:{b['vessel_id']}", "tipo": "Embarcacion", "nombre": b["nombre"],
                          "bandera": b["bandera"], "arte": b["arte"], "mmsi": b["mmsi"], "eslora_m": b["eslora_m"],
                          "mayor_14m": None if b["eslora_m"] is None else b["eslora_m"] > config.UMBRAL_ESLORA_M})
        for a in con.execute("SELECT a.*, e.eslora_m FROM actividad_barcos a LEFT JOIN embarcaciones e USING (vessel_id)"):
            aristas.append({"origen": f"embarcacion:{a['vessel_id']}", "destino": f"lugar:{a['zona']}", "tipo": "FAENA_EN",
                            "mes": a["mes"], "horas": a["horas"], "horas_menos_4mn": a["horas_4mn"],
                            "conflicto": bool(a["horas_4mn"] and a["eslora_m"] and a["eslora_m"] > config.UMBRAL_ESLORA_M)})
    return json.dumps({"nodos": nodos, "aristas": aristas}, ensure_ascii=False, indent=1)
