"""Descarga la línea de costa de Angola de OpenStreetMap (precisión de metros) y la guarda
en datos/costa_angola_osm.geojson. Si falla, FAROL usa la de Natural Earth incluida (~1 km)."""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

DESTINO = Path(__file__).resolve().parents[1] / "datos" / "costa_angola_osm.geojson"
CONSULTA = '[out:json][timeout:300];way["natural"="coastline"](-18.6,11.0,-4.2,14.2);out geom;'
SERVIDORES = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]

if DESTINO.exists() and "--forzar" not in sys.argv:
    print(f"Ya existe {DESTINO}")
    sys.exit(0)

for url in SERVIDORES:
    try:
        print(f"Consultando {url} ...")
        datos = urllib.parse.urlencode({"data": CONSULTA}).encode()
        with urllib.request.urlopen(urllib.request.Request(url, data=datos), timeout=400) as r:
            res = json.load(r)
        feats = [{"type": "Feature", "properties": {"osm_id": e["id"]},
                  "geometry": {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in e["geometry"]]}}
                 for e in res.get("elements", []) if e.get("type") == "way" and len(e.get("geometry", [])) > 1]
        if not feats:
            raise RuntimeError("respuesta vacía")
        DESTINO.parent.mkdir(exist_ok=True)
        DESTINO.write_text(json.dumps({"type": "FeatureCollection", "features": feats, "properties": {
            "fuente": "OpenStreetMap (© colaboradores de OpenStreetMap, ODbL)",
            "orientacion": "tierra_a_la_izquierda", "precision_aprox_m": 20}}), encoding="utf-8")
        print(f"Guardadas {len(feats)} líneas de costa en {DESTINO}")
        sys.exit(0)
    except Exception as e:
        print(f"  no se pudo: {e}")
print("No se pudo descargar la costa de OpenStreetMap; se usará la de Natural Earth (menos precisa).")
