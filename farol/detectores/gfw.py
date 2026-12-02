"""Detecciones de barcos por radar (Sentinel-1) de Global Fishing Watch.
No mira los píxeles de la imagen: consulta qué barcos detectó el radar en esa zona y
esas fechas. Sirve para imágenes de cualquier resolución con coordenadas y fecha."""
import os
from datetime import datetime, timedelta

import requests

from ..modelos import Deteccion
from .base import Detector

URL = "https://gateway.api.globalfishingwatch.org/v3/4wings/report"
DATASET = "public-global-sar-presence:latest"
MARGEN_GRADOS = 0.09       # ~10 km alrededor de la imagen: los barcos grandes faenan mar adentro
CELDA_M = 1100


class DetectorGFW(Detector):
    id = "gfw"
    nombre = "Radar de Global Fishing Watch"
    descripcion = "Barcos de más de ~10–15 m detectados por radar, con y sin AIS."

    def disponible(self):
        return (True, "") if os.environ.get("GFW_TOKEN") else (False, "Falta GFW_TOKEN en la configuración")

    def aplicable(self, escena, opciones):
        if not opciones.get("usar_gfw"):
            return False, "Desactivado en las opciones.", "no"
        if not escena.georreferenciada:
            return False, "La imagen no tiene coordenadas: no se sabe qué zona consultar.", "no"
        if not escena.fecha:
            return False, "Falta la fecha de la imagen.", "no"
        return True, f"Se consultan detecciones de radar ±{int(opciones.get('ventana_dias', 3))} días alrededor de la fecha.", "ok"

    def detectar(self, escena, opciones):
        dias = int(opciones.get("ventana_dias", 3))
        f = datetime.fromisoformat(escena.fecha[:10])
        desde, hasta = (f - timedelta(days=dias)).date(), (f + timedelta(days=dias)).date()
        x0, y0, x1, y1 = escena.bbox
        x0, y0, x1, y1 = x0 - MARGEN_GRADOS, y0 - MARGEN_GRADOS, x1 + MARGEN_GRADOS, y1 + MARGEN_GRADOS
        cuerpo = {"geojson": {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}}
        resultado = []
        for con_ais in (True, False):
            params = {"spatial-resolution": "HIGH", "temporal-resolution": "DAILY", "datasets[0]": DATASET,
                      "date-range": f"{desde},{hasta}", "format": "JSON",
                      "filters[0]": f"matched='{'true' if con_ais else 'false'}'"}
            if con_ais:
                params["group-by"] = "VESSEL_ID"
            r = requests.post(URL, params=params, json=cuerpo, timeout=120,
                              headers={"Authorization": f"Bearer {os.environ['GFW_TOKEN']}"})
            if r.status_code != 200:
                raise RuntimeError(f"Global Fishing Watch respondió {r.status_code}: {r.text[:200]}")
            for entrada in r.json().get("entries", []):
                for lista in entrada.values():
                    for e in lista or []:
                        lon, lat = float(e["lon"]), float(e["lat"])
                        x, y = escena.lonlat_a_px(lon, lat)
                        ident = {k: v for k, v in {"nombre": e.get("shipName"), "bandera": e.get("flag"),
                                                    "arte": e.get("geartype"), "tipo": e.get("vesselType"),
                                                    "mmsi": e.get("mmsi")}.items() if v}
                        resultado.append(Deteccion(
                            detector=self.id, clase="barco_radar", x=x, y=y, lon=lon, lat=lat,
                            precision_m=CELDA_M, fecha=str(e.get("date", ""))[:10], con_ais=con_ais,
                            identidad={**ident, "detecciones": int(e.get("detections", 1))}))
        return resultado
