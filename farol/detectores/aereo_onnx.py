"""Detector de barcos en imágenes aéreas o de satélite de alta resolución.

Usa un modelo YOLO de cajas orientadas (OBB) en formato ONNX. Por defecto,
yolo11n-obb de Ultralytics, entrenado con el dataset aéreo DOTA (clases 'ship' y
'harbor', entre otras). Cuando tengáis un modelo propio entrenado con barquitas
angoleñas, exportadlo a ONNX y apuntad FAROL_MODELO a él: no hay que cambiar código.
"""
import ast
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image

from ..modelos import Deteccion, Escena
from .base import Detector

RUTA_MODELO = os.environ.get("FAROL_MODELO", str(Path(__file__).resolve().parents[2] / "modelos" / "yolo11n-obb.onnx"))
# clase del modelo -> clase en FAROL
CLASES = {"ship": "barco", "harbor": "puerto"}
GSD_OBJETIVO = 0.3          # m/píxel al que se reescala la imagen (similar al entrenamiento)
SOLAPE = 200                # píxeles de solape entre teselas


class DetectorAereo(Detector):
    id = "aereo"
    nombre = "Detector aéreo (YOLO OBB)"
    descripcion = "Encuentra barcos y puertos en fotos aéreas y de satélite de alta resolución."

    def __init__(self, ruta=RUTA_MODELO):
        self.ruta = ruta
        self._sesion = None

    # -- carga perezosa del modelo -------------------------------------------------
    def _cargar(self):
        if self._sesion is None:
            import onnxruntime as ort
            self._sesion = ort.InferenceSession(self.ruta, providers=["CPUExecutionProvider"])
            meta = self._sesion.get_modelmeta().custom_metadata_map
            self.nombres = ast.literal_eval(meta.get("names", "{}"))
            self.tam = self._sesion.get_inputs()[0].shape[-1]
            self.entrada = self._sesion.get_inputs()[0].name
            self.licencia = meta.get("license", "")
            self.descripcion_modelo = meta.get("description", "")
        return self._sesion

    def disponible(self):
        if not Path(self.ruta).exists():
            return False, f"No se encuentra el modelo en {self.ruta}. Ejecuta scripts/descargar_modelo.py"
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False, "Falta instalar onnxruntime"
        return True, ""

    def aplicable(self, escena, opciones):
        g = escena.gsd_m
        es = lambda v, d: f"{v:.{d}f}".replace(".", ",")
        if g is None:
            return True, "Resolución desconocida: se asume que es una imagen de alta resolución.", "aviso"
        if g <= 2:
            return True, f"{es(g, 2)} m/píxel: un barco de 8 m ocupa unos {8 / g:.0f} píxeles, se puede detectar.", "ok"
        if g <= 5:
            return True, f"{es(g, 1)} m/píxel: solo se verán barcos grandes y con poca fiabilidad.", "aviso"
        return False, (f"{es(g, 0)} m/píxel: un barco de 8 m ocupa menos de un píxel. "
                       "No se puede detectar en la imagen; usa las detecciones de radar (GFW)."), "no"

    # -- inferencia ------------------------------------------------------------------
    def detectar(self, escena: Escena, opciones: dict):
        sesion = self._cargar()
        umbral = float(opciones.get("confianza", 0.3))
        factor = 1.0 if escena.gsd_m is None else float(np.clip(escena.gsd_m / GSD_OBJETIVO, 0.25, 4.0))
        img = escena.rgb
        if abs(factor - 1) > 0.05:
            img = np.array(Image.fromarray(img).resize((max(1, round(img.shape[1] * factor)),
                                                        max(1, round(img.shape[0] * factor))), Image.BILINEAR))
        H, W = img.shape[:2]
        T = self.tam
        paso = T - SOLAPE
        ys = list(range(0, max(H - T, 0) + 1, paso)) or [0]
        xs = list(range(0, max(W - T, 0) + 1, paso)) or [0]
        if ys[-1] + T < H: ys.append(H - T)
        if xs[-1] + T < W: xs.append(W - T)

        idx = {i: CLASES[n] for i, n in self.nombres.items() if n in CLASES}
        crudas = []
        for y0 in ys:
            for x0 in xs:
                tesela = np.full((T, T, 3), 114, np.uint8)
                trozo = img[y0:y0 + T, x0:x0 + T]
                tesela[:trozo.shape[0], :trozo.shape[1]] = trozo
                o = sesion.run(None, {self.entrada: (tesela.transpose(2, 0, 1)[None] / 255.0).astype("float32")})[0][0]
                n_cls = len(self.nombres)
                puntuaciones = o[4:4 + n_cls]
                clase = puntuaciones.argmax(0)
                conf = puntuaciones.max(0)
                angulo = o[4 + n_cls]
                for ci in idx:
                    k = (clase == ci) & (conf >= umbral)
                    if k.any():
                        crudas.append(np.stack([o[0, k] + x0, o[1, k] + y0, o[2, k], o[3, k], angulo[k], conf[k],
                                                np.full(k.sum(), ci)], axis=1))
        if not crudas:
            return []
        dets = np.concatenate(crudas)
        dets = dets[_nms(dets, 0.4)]

        resultado = []
        for cx, cy, w, h, ang, conf, ci in dets:
            c, s = math.cos(ang), math.sin(ang)
            pol = [((cx + dx * c - dy * s) / factor, (cy + dx * s + dy * c) / factor)
                   for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
            x, y = cx / factor, cy / factor
            lon, lat = escena.px_a_lonlat(x, y)
            largo, ancho = max(w, h) / factor, min(w, h) / factor
            resultado.append(Deteccion(
                detector=self.id, clase=idx[int(ci)], x=x, y=y, lon=lon, lat=lat, confianza=float(conf),
                longitud_m=largo * escena.gsd_m if escena.gsd_m else None,
                anchura_m=ancho * escena.gsd_m if escena.gsd_m else None,
                poligono_px=pol, precision_m=(escena.gsd_m * 2 if escena.gsd_m else None), fecha=escena.fecha))
        return resultado


def _nms(d, umbral):
    """NMS por clase sobre las cajas alineadas que envuelven a las orientadas."""
    cx, cy, w, h, ang = d[:, 0], d[:, 1], d[:, 2], d[:, 3], d[:, 4]
    c, s = np.abs(np.cos(ang)), np.abs(np.sin(ang))
    hw, hh = (w * c + h * s) / 2, (w * s + h * c) / 2
    x0, y0, x1, y1 = cx - hw, cy - hh, cx + hw, cy + hh
    area = (x1 - x0) * (y1 - y0)
    quedan = []
    for ci in np.unique(d[:, 6]):
        orden = np.where(d[:, 6] == ci)[0]
        orden = orden[np.argsort(-d[orden, 5])]
        while orden.size:
            i, resto = orden[0], orden[1:]
            quedan.append(i)
            ix0, iy0 = np.maximum(x0[i], x0[resto]), np.maximum(y0[i], y0[resto])
            ix1, iy1 = np.minimum(x1[i], x1[resto]), np.minimum(y1[i], y1[resto])
            inter = np.clip(ix1 - ix0, 0, None) * np.clip(iy1 - iy0, 0, None)
            iou = inter / (area[i] + area[resto] - inter + 1e-9)
            orden = resto[iou < umbral]
    return np.array(quedan, dtype=int)
