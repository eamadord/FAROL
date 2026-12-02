"""Descarga el modelo de detección aérea (YOLO11n-OBB entrenado con DOTA, de Ultralytics)."""
import sys
import urllib.request
from pathlib import Path

URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-obb.onnx"
destino = Path(__file__).resolve().parents[1] / "modelos" / "yolo11n-obb.onnx"

if destino.exists() and "--forzar" not in sys.argv:
    print(f"El modelo ya está en {destino}")
else:
    destino.parent.mkdir(exist_ok=True)
    print(f"Descargando {URL} ...")
    urllib.request.urlretrieve(URL, destino)
    print(f"Guardado en {destino} ({destino.stat().st_size / 1e6:.1f} MB)")
