import json
from pathlib import Path

RUTA = Path(__file__).resolve().parents[2] / "datos" / "zonas.json"


def cargar():
    return json.loads(RUTA.read_text(encoding="utf-8"))["zonas"]


def poligono(z):
    o, s, e, n = z["bbox"]
    return {"type": "Polygon", "coordinates": [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}
