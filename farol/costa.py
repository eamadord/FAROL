"""Línea de costa: distancia de un punto a la orilla y si está en tierra o en el mar.

Usa un GeoJSON de líneas con la tierra a la izquierda del sentido de la línea (convenio
de OpenStreetMap y Natural Earth). Por orden de preferencia:
  1. datos/costa_angola_osm.geojson  (OpenStreetMap, precisión de metros; se descarga
     con scripts/descargar_costa.py)
  2. datos/costa_angola_ne.geojson   (Natural Earth 1:10m, incluido; precisión ~1 km)
"""
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from shapely.geometry import box, shape
from shapely.strtree import STRtree

DATOS = Path(__file__).resolve().parents[1] / "datos"
R_TIERRA = 6_371_008.8


class Costa:
    def __init__(self, ruta: Path):
        g = json.loads(ruta.read_text(encoding="utf-8"))
        self.fuente = g.get("properties", {}).get("fuente", ruta.name)
        self.precision_m = g.get("properties", {}).get("precision_aprox_m")
        self.lineas = [shape(f["geometry"]) for f in g["features"]]
        self.coords = [np.asarray(l.coords) for l in self.lineas]
        self.arbol = STRtree(self.lineas)

    def distancia(self, lon: float, lat: float):
        """Devuelve (distancia_m, en_tierra) o (None, None) si no hay costa cerca."""
        for radio in (0.25, 1.0, 3.0):
            idx = self.arbol.query(box(lon - radio, lat - radio, lon + radio, lat + radio))
            if len(idx):
                break
        else:
            return None, None
        coslat = math.cos(math.radians(lat))
        mejor = (float("inf"), None)
        for i in idx:
            c = self.coords[i]
            # proyección local equirectangular en metros, centrada en el punto
            x = np.radians(c[:, 0] - lon) * coslat * R_TIERRA
            y = np.radians(c[:, 1] - lat) * R_TIERRA
            ax, ay, bx, by = x[:-1], y[:-1], x[1:], y[1:]
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            t = np.clip(np.where(l2 > 0, -(ax * dx + ay * dy) / np.where(l2 > 0, l2, 1), 0), 0, 1)
            px, py = ax + t * dx, ay + t * dy
            d = np.hypot(px, py)
            k = int(d.argmin())
            if d[k] < mejor[0]:
                # producto vectorial: punto a la izquierda del segmento = tierra
                cruz = dx[k] * (0 - ay[k]) - dy[k] * (0 - ax[k])
                mejor = (float(d[k]), bool(cruz > 0))
        return mejor

    def contornos(self):
        """Las líneas de costa como listas planas [[[lon, lat], ...], ...], para enviarlas tal cual."""
        return [c.tolist() for c in self.coords]


@lru_cache(maxsize=1)
def cargar() -> Costa | None:
    for nombre in ("costa_angola_osm.geojson", "costa_angola_ne.geojson"):
        ruta = DATOS / nombre
        if ruta.exists():
            return Costa(ruta)
    return None
