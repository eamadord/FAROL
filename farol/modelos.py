"""Formatos comunes. Toda imagen subida se convierte en una Escena y todo lo que se
detecta es una Deteccion, venga de la fuente o del detector que venga. Así se pueden
enchufar fuentes y detectores nuevos sin tocar el resto del sistema."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from rasterio.warp import transform as reproyectar


@dataclass
class Escena:
    id: str
    nombre_archivo: str
    ancho: int
    alto: int
    rgb: np.ndarray = field(repr=False)          # imagen RGB uint8 (alto x ancho x 3)
    gsd_m: float | None = None                   # metros por píxel
    gsd_origen: str = "desconocida"              # "georreferencia" | "usuario" | "desconocida"
    fecha: str = ""                              # ISO 8601
    lugar: str = ""
    fuente: str = ""
    fuente_url: str = ""                          # referencia (URL/ID) al origen, no la imagen en sí
    fuente_atribucion: str = ""                   # licencia o atribución del origen
    crs: str | None = None
    afin: tuple | None = None                    # transformación píxel -> coordenadas del CRS
    bbox: tuple | None = None                    # (oeste, sur, este, norte) en EPSG:4326
    metadatos: dict = field(default_factory=dict)

    @property
    def georreferenciada(self) -> bool:
        return self.afin is not None and self.crs is not None

    def px_a_lonlat(self, x: float, y: float):
        if not self.georreferenciada:
            return None, None
        a, b, c, d, e, f = self.afin
        X, Y = a * x + b * y + c, d * x + e * y + f
        if self.crs in ("EPSG:4326", "OGC:CRS84"):
            return X, Y
        lon, lat = reproyectar(self.crs, "EPSG:4326", [X], [Y])
        return lon[0], lat[0]

    def lonlat_a_px(self, lon: float, lat: float):
        X, Y = (lon, lat) if self.crs in ("EPSG:4326", "OGC:CRS84") else \
            [v[0] for v in reproyectar("EPSG:4326", self.crs, [lon], [lat])]
        a, b, c, d, e, f = self.afin
        det = a * e - b * d
        return ((X - c) * e - (Y - f) * b) / det, ((Y - f) * a - (X - c) * d) / det

    def resumen(self) -> dict:
        return {
            "id": self.id, "archivo": self.nombre_archivo, "ancho_px": self.ancho, "alto_px": self.alto,
            "resolucion_m_px": round(self.gsd_m, 3) if self.gsd_m else None,
            "origen_resolucion": self.gsd_origen, "fecha": self.fecha, "lugar": self.lugar,
            "fuente": self.fuente, "fuente_url": self.fuente_url, "fuente_atribucion": self.fuente_atribucion,
            "georreferenciada": self.georreferenciada, "crs": self.crs,
            "bbox_wgs84": [round(v, 6) for v in self.bbox] if self.bbox else None,
            "metadatos": self.metadatos,
        }


@dataclass
class Deteccion:
    detector: str
    clase: str                                   # "barco", "puerto", "barco_grande_sar", ...
    x: float | None = None                       # centro en píxeles de la escena
    y: float | None = None
    lon: float | None = None
    lat: float | None = None
    confianza: float | None = None
    longitud_m: float | None = None
    anchura_m: float | None = None
    poligono_px: list | None = None              # 4 vértices de la caja orientada
    precision_m: float | None = None             # incertidumbre de la posición
    fecha: str = ""
    con_ais: bool | None = None
    identidad: dict = field(default_factory=dict)
    # Enriquecimiento (se rellena en servicio.py)
    categoria: str | None = None                 # "mayor_14m" | "menor_14m"
    cerca_umbral: bool | None = None             # eslora cerca del umbral: clasificación dudosa
    distancia_costa_mn: float | None = None
    en_tierra: bool | None = None                # varado en la playa
    en_puerto: bool | None = None
    conflicto: bool | None = None                # grande a menos de N millas fuera de puerto
    gfw: dict = field(default_factory=dict)      # posible coincidencia con el radar de GFW

    def a_dict(self) -> dict:
        d = asdict(self)
        for k in ("cerca_umbral", "en_tierra", "en_puerto", "conflicto", "con_ais"):
            if d[k] is not None:
                d[k] = bool(d[k])
        for k in ("x", "y", "confianza", "longitud_m", "anchura_m"):
            if d[k] is not None:
                d[k] = round(float(d[k]), 2 if k != "confianza" else 3)
        if d["distancia_costa_mn"] is not None:
            d["distancia_costa_mn"] = round(float(d["distancia_costa_mn"]), 2)
        for k in ("lon", "lat"):
            if d[k] is not None:
                d[k] = round(float(d[k]), 6)
        if d["poligono_px"]:
            d["poligono_px"] = [[round(float(a), 1), round(float(b), 1)] for a, b in d["poligono_px"]]
        return d
