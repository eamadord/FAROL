"""Orquesta el análisis completo de una imagen."""
import base64
import io
import math
import time
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon

from . import calidad, config, costa, enrutador, exportar, llm, oceano
from .entrada import cargar

C_GRANDE, C_PEQUENO, C_SIN, C_CONFLICTO = (240, 168, 48), (60, 200, 220), (240, 168, 48), (229, 72, 77)
C_PUERTO, C_AIS, C_OSCURO = (46, 160, 120), (60, 150, 255), (240, 90, 60)
MAX_VISTA = 2400


def _km(lon1, lat1, lon2, lat2):
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371.0 * math.hypot(x, math.radians(lat2 - lat1))


# ---------------------------------------------------------------------------
# Enriquecimiento de cada barco
# ---------------------------------------------------------------------------
def _enriquecer(escena, dets, avisos):
    linea_costa = costa.cargar()
    puertos = [Polygon(d.poligono_px) for d in dets if d.clase == "puerto" and d.poligono_px]
    radar = [d for d in dets if d.clase == "barco_radar" and d.lat is not None]
    sin_costa = False
    for d in dets:
        if d.clase != "barco":
            continue
        if d.longitud_m:
            d.categoria = "mayor_14m" if d.longitud_m > config.UMBRAL_ESLORA_M else "menor_14m"
            d.cerca_umbral = bool(abs(float(d.longitud_m) - config.UMBRAL_ESLORA_M) <= config.MARGEN_ESLORA_M)
        d.en_puerto = bool(any(p.contains(Point(float(d.x), float(d.y))) for p in puertos))
        if d.lat is not None:
            if linea_costa:
                dist_m, tierra = linea_costa.distancia(d.lon, d.lat)
                if dist_m is not None:
                    d.distancia_costa_mn = dist_m / config.MILLA_NAUTICA_M
                    d.en_tierra = bool(tierra)
            else:
                sin_costa = True
            if radar:
                cerca = min(radar, key=lambda r: _km(d.lon, d.lat, r.lon, r.lat))
                km = _km(d.lon, d.lat, cerca.lon, cerca.lat)
                if km <= config.RADIO_CRUCE_GFW_KM:
                    d.gfw = {"distancia_km": round(km, 2), "fecha_radar": cerca.fecha, "con_ais": cerca.con_ais,
                             **{k: v for k, v in cerca.identidad.items() if k != "detecciones"}}
        if d.categoria == "mayor_14m" and d.distancia_costa_mn is not None:
            d.conflicto = bool(d.distancia_costa_mn < config.DISTANCIA_CONFLICTO_MN
                               and not d.en_puerto and not d.en_tierra)
    if sin_costa:
        avisos.append("No hay línea de costa cargada: no se pueden calcular distancias.")
    return linea_costa


# ---------------------------------------------------------------------------
# Datos ambientales de la escena
# ---------------------------------------------------------------------------
def _color_agua(escena, dets, linea_costa):
    """Color medio del agua en la imagen, usando la línea de costa para saber qué es mar."""
    if not (escena.georreferenciada and linea_costa):
        return None
    cajas = [Polygon(d.poligono_px).buffer(3) for d in dets if d.poligono_px]
    margen = max(30, linea_costa.precision_m or 30)
    muestras = []
    for j in np.linspace(0.03, 0.97, 32):
        for i in np.linspace(0.03, 0.97, 32):
            x, y = i * escena.ancho, j * escena.alto
            if any(c.contains(Point(x, y)) for c in cajas):
                continue
            lon, lat = escena.px_a_lonlat(x, y)
            dist, tierra = linea_costa.distancia(lon, lat)
            if dist is None or tierra or dist <= margen:
                continue
            # el agua es lisa: se descartan muelles, barcos, espuma o tierra mal situada
            yy, xx = int(y), int(x)
            ventana = escena.rgb[max(0, yy - 4):yy + 5, max(0, xx - 4):xx + 5].astype("float32")
            if ventana.std(axis=(0, 1)).mean() < 10:
                muestras.append(escena.rgb[yy, xx])
    if len(muestras) < 20:
        return {"error": f"no hay suficiente mar a más de {margen:.0f} m de la costa"
                         + (" (la línea de costa aproximada no permite medirlo en imágenes muy cercanas;"
                            " descarga la de OpenStreetMap)" if margen > 100 else "")}
    rgb = np.median(np.array(muestras), axis=0).astype(int).tolist()
    return {"rgb": rgb, "hex": "#%02x%02x%02x" % tuple(rgb), "categoria": oceano.color_categoria(rgb),
            "muestras": len(muestras),
            "nota": "Color de la imagen; Google Earth ajusta el color de sus mosaicos, úsalo como referencia visual."}


def _ambiente(escena, dets, linea_costa, opciones, avisos):
    amb = {"estacion": oceano.estacion(escena.fecha), "fecha_imagen": escena.fecha or None}
    amb["color_agua_imagen"] = _color_agua(escena, dets, linea_costa)
    if not escena.georreferenciada:
        amb["nota"] = "Sin coordenadas no se pueden consultar los datos del mar."
        return amb
    lat, lon = (escena.bbox[1] + escena.bbox[3]) / 2, (escena.bbox[0] + escena.bbox[2]) / 2
    amb["punto_consulta"] = {"lat": round(lat, 5), "lon": round(lon, 5)}
    if not escena.fecha:
        avisos.append("Sin fecha de la imagen no se puede consultar la temperatura del mar ni la clorofila.")
    elif opciones.get("usar_ambiente", True):
        amb["temperatura_mar"] = oceano.temperatura_mar(escena.fecha, lat, lon)
        amb["clorofila"] = oceano.clorofila(escena.fecha, lat, lon)
    return amb


# ---------------------------------------------------------------------------
def _anotar(escena, dets):
    img = Image.fromarray(escena.rgb).convert("RGBA")
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    g = max(2, round(max(img.size) / 900))
    for det in dets:
        if det.poligono_px:
            if det.clase == "puerto":
                color, ancho = C_PUERTO, g
            elif det.conflicto:
                color, ancho = C_CONFLICTO, g * 2
            elif det.categoria == "mayor_14m":
                color, ancho = C_GRANDE, g
            elif det.categoria == "menor_14m":
                color, ancho = C_PEQUENO, g
            else:
                color, ancho = C_SIN, g
            d.polygon([tuple(p) for p in det.poligono_px], outline=color + (255,), width=ancho)
        elif det.x is not None and escena.gsd_m:
            r = det.precision_m / escena.gsd_m / 2
            if -r < det.x < escena.ancho + r and -r < det.y < escena.alto + r:
                color = C_AIS if det.con_ais else C_OSCURO
                d.rectangle([det.x - r, det.y - r, det.x + r, det.y + r], fill=color + (60,), outline=color + (255,), width=g)
    return Image.alpha_composite(img, capa).convert("RGB")


def _b64(img, calidad_jpeg=82):
    img = img.copy()
    img.thumbnail((MAX_VISTA, MAX_VISTA))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=calidad_jpeg)
    return base64.b64encode(buf.getvalue()).decode()


def analizar(datos: bytes, nombre: str, opciones: dict) -> dict:
    t0 = time.time()
    escena = cargar(datos, nombre, gsd_usuario=opciones.get("gsd_m"), fecha=opciones.get("fecha", ""),
                    lugar=opciones.get("lugar", ""), fuente=opciones.get("fuente", ""),
                    fuente_url=opciones.get("fuente_url", ""), fuente_atribucion=opciones.get("fuente_atribucion", ""),
                    limites=opciones.get("limites"))
    cal = calidad.evaluar(escena)
    plan = enrutador.decidir(escena, opciones)

    detecciones, avisos = [], []
    for paso in plan:
        paso["n"] = 0
        if not paso["aplica"]:
            continue
        try:
            nuevas = paso["detector"].detectar(escena, opciones)
            paso["n"] = len(nuevas)
            detecciones += nuevas
        except Exception as e:
            paso["nivel"], paso["motivo"] = "no", f"Error al ejecutar: {e}"
            avisos.append(f"{paso['detector'].nombre}: {e}")
    if not cal["apta"]:
        avisos.append("La imagen no supera el control de calidad: interpreta el recuento con cautela.")
    if escena.gsd_m is None:
        avisos.append("Sin resolución conocida no se puede medir la eslora ni clasificar los barcos por tamaño.")
    if not escena.georreferenciada:
        avisos.append("Sin coordenadas no se pueden calcular distancias a la costa ni cruzar con GFW. "
                      "Indica los límites de la imagen (norte, sur, este, oeste).")

    linea_costa = _enriquecer(escena, detecciones, avisos)
    ambiente = _ambiente(escena, detecciones, linea_costa, opciones, avisos)

    anotada = _anotar(escena, detecciones)
    dets = [d.a_dict() for d in detecciones]
    barcos = [d for d in dets if d["clase"] == "barco"]
    radar = [d for d in dets if d["clase"] == "barco_radar"]
    recuento = {
        "barcos": len(barcos),
        "mayor_14m": sum(d["categoria"] == "mayor_14m" for d in barcos),
        "menor_14m": sum(d["categoria"] == "menor_14m" for d in barcos),
        "sin_clasificar": sum(d["categoria"] is None for d in barcos),
        "cerca_del_umbral": sum(bool(d["cerca_umbral"]) for d in barcos),
        "conflictos": sum(bool(d["conflicto"]) for d in barcos),
        "varados_en_tierra": sum(bool(d["en_tierra"]) for d in barcos),
        "en_puerto": sum(bool(d["en_puerto"]) for d in barcos),
        "puertos": sum(d["clase"] == "puerto" for d in dets),
        "coinciden_con_gfw": sum(bool(d["gfw"]) for d in barcos),
    }
    if radar:
        recuento["radar_con_ais"] = sum(d["identidad"].get("detecciones", 1) for d in radar if d["con_ais"])
        recuento["radar_sin_ais"] = sum(d["identidad"].get("detecciones", 1) for d in radar if not d["con_ais"])
    longitudes = sorted(d["longitud_m"] for d in barcos if d["longitud_m"])

    resultado = {
        "escena": escena.resumen(),
        "calidad": cal,
        "plan": [{"detector": p["detector"].id, "nombre": p["detector"].nombre, "aplica": p["aplica"],
                  "nivel": p["nivel"], "motivo": p["motivo"], "detecciones": p["n"]} for p in plan],
        "criterios": {"umbral_eslora_m": config.UMBRAL_ESLORA_M, "margen_eslora_m": config.MARGEN_ESLORA_M,
                      "distancia_conflicto_mn": config.DISTANCIA_CONFLICTO_MN,
                      "linea_costa": linea_costa.fuente if linea_costa else None,
                      "precision_costa_m": linea_costa.precision_m if linea_costa else None},
        "recuento": recuento,
        "longitud_barcos_m": ({"mediana": round(longitudes[len(longitudes) // 2], 1),
                               "min": round(longitudes[0], 1), "max": round(longitudes[-1], 1)}
                              if longitudes else None),
        "ambiente": ambiente,
        "detecciones": dets,
        "avisos": avisos,
    }
    resultado["geojson"] = exportar.a_geojson(escena, dets, ambiente)
    resultado["grafo"] = exportar.a_grafo(escena, dets, cal, ambiente)

    resultado["interpretacion"] = None
    if opciones.get("usar_llm"):
        if llm.disponible():
            try:
                resumen = {k: resultado[k] for k in ("escena", "calidad", "recuento", "longitud_barcos_m", "ambiente", "criterios")}
                resultado["interpretacion"] = llm.interpretar(anotada, resumen)
            except Exception as e:
                avisos.append(f"Interpretación con IA no disponible: {e}")
        else:
            avisos.append("Interpretación con IA desactivada: falta ANTHROPIC_API_KEY en la configuración.")

    resultado["imagen_anotada"] = _b64(anotada)
    resultado["imagen_original"] = _b64(Image.fromarray(escena.rgb))
    resultado["tiempo_s"] = round(time.time() - t0, 1)
    return resultado
