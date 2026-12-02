"""Base de datos SQLite propia de FAROL: cuentas de usuario, sesiones y el histórico de
análisis de imágenes. Separada de historico.sqlite porque es otro tipo de dato (propio
de la app, no recopilado de fuentes externas)."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

RUTA = Path(os.environ.get("FAROL_GALERIA_BD", Path(__file__).resolve().parents[1] / "bd" / "galeria.sqlite"))

# Campos del resultado de servicio.analizar() que nunca se guardan: contienen los píxeles
# de la imagen (imagen_original, imagen_anotada) o son recomputables a partir del resto
# (grafo, geojson), así que no merece la pena duplicarlos en la galería.
CAMPOS_EXCLUIDOS = ("imagen_original", "imagen_anotada", "grafo", "geojson")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
  username TEXT PRIMARY KEY, hash TEXT, sal TEXT, rol TEXT, creado TEXT);
CREATE TABLE IF NOT EXISTS sesiones (
  token TEXT PRIMARY KEY, username TEXT, creado TEXT, expira TEXT);
CREATE TABLE IF NOT EXISTS analisis (
  id TEXT PRIMARY KEY, creado TEXT, nombre_archivo TEXT, fecha_imagen TEXT, lugar TEXT,
  fuente TEXT, fuente_url TEXT, fuente_atribucion TEXT, resultado_json TEXT);
"""


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conexion():
    RUTA.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(RUTA, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    _sembrar_admin(con)
    _sembrar_ejemplos(con)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _sembrar_admin(con):
    if con.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone():
        return
    from . import auth
    hash_, sal = auth.cifrar("admin")
    con.execute("INSERT INTO usuarios VALUES (?,?,?,?,?)", ("admin", hash_, sal, "admin", ahora()))
    con.commit()


# Zonas de ejemplo (coordenadas aproximadas, ver datos/zonas.json) usadas solo para que los
# análisis de ejemplo tengan un "Lugar" que coincide con una zona real del histórico.
_ZONAS_EJEMPLO = {"Tombwa": (-15.800, 11.845), "N'zeto": (-7.230, 12.860), "Luanda": (-8.785, 13.215)}


def _sembrar_ejemplos(con):
    """La primera vez que la galería está vacía, guarda unos pocos análisis de ejemplo
    (claramente marcados como tales) para que el catálogo de Histórico no se vea vacío."""
    if con.execute("SELECT 1 FROM analisis LIMIT 1").fetchone():
        return
    ejemplos = [
        ("Tombwa", "2024-03-10", [(9.5, "menor_14m", 0.82, False), (16.2, "mayor_14m", 0.74, False)]),
        ("Tombwa", "2023-11-02", [(7.8, "menor_14m", 0.9, False)]),
        ("N'zeto", "2024-01-15", [(18.0, "mayor_14m", 0.68, True), (15.3, "mayor_14m", 0.77, False),
                                   (6.4, "menor_14m", 0.95, False)]),
        ("Luanda", "2022-06-20", [(8.1, "menor_14m", 0.88, False)]),
    ]
    for lugar, fecha, barcos in ejemplos:
        lat, lon = _ZONAS_EJEMPLO[lugar]
        slug = lugar.lower().replace("'", "").replace(" ", "")
        id_ = f"ejemplo-{slug}-{fecha}"
        detecciones = [{
            "detector": "ejemplo", "clase": "barco",
            "x": 100.0 + i * 40, "y": 120.0 + i * 25,
            "lon": round(lon + i * 0.001, 6), "lat": round(lat + i * 0.001, 6),
            "confianza": confianza, "longitud_m": longitud_m, "categoria": categoria,
            "cerca_umbral": False, "en_tierra": False, "en_puerto": False, "conflicto": conflicto,
            "gfw": {},
        } for i, (longitud_m, categoria, confianza, conflicto) in enumerate(barcos)]
        recuento = {
            "barcos": len(detecciones),
            "mayor_14m": sum(d["categoria"] == "mayor_14m" for d in detecciones),
            "menor_14m": sum(d["categoria"] == "menor_14m" for d in detecciones),
            "sin_clasificar": 0, "cerca_del_umbral": 0,
            "conflictos": sum(d["conflicto"] for d in detecciones),
            "varados_en_tierra": 0, "en_puerto": 0, "puertos": 0, "coinciden_con_gfw": 0,
        }
        resultado = {
            "escena": {
                "id": id_, "archivo": f"{id_}.jpg", "ancho_px": 1024, "alto_px": 768,
                "resolucion_m_px": 0.3, "origen_resolucion": "usuario", "fecha": fecha, "lugar": lugar,
                "fuente": "Google Earth", "fuente_url": f"https://earth.google.com/web/@{lat},{lon},1000a,1000d",
                "fuente_atribucion": "Ejemplo ilustrativo generado por FAROL, no es un análisis real",
                "georreferenciada": False, "crs": None, "bbox_wgs84": None, "metadatos": {},
            },
            "calidad": {"ok": True}, "plan": [],
            "criterios": {"umbral_eslora_m": 14, "margen_eslora_m": 1.5, "distancia_conflicto_mn": 4,
                          "linea_costa": None, "precision_costa_m": None},
            "recuento": recuento, "longitud_barcos_m": None, "ambiente": None,
            "detecciones": detecciones, "avisos": [],
        }
        # Inserta directamente sobre `con` (no llama a guardar(), que abriría su propia
        # conexion() anidada y, al ver la tabla aún vacía dentro de esta misma transacción,
        # volvería a sembrar sin fin).
        con.execute(
            "INSERT OR REPLACE INTO analisis VALUES (?,?,?,?,?,?,?,?,?)",
            (id_, ahora(), resultado["escena"]["archivo"], fecha, lugar, resultado["escena"]["fuente"],
             resultado["escena"]["fuente_url"], resultado["escena"]["fuente_atribucion"],
             json.dumps(resultado, ensure_ascii=False)))
    con.commit()


def guardar(resultado: dict):
    """Guarda un resultado de servicio.analizar(), sin los píxeles de la imagen (ver
    CAMPOS_EXCLUIDOS). Devuelve el id guardado (el de la escena analizada)."""
    e = resultado["escena"]
    recortado = {k: v for k, v in resultado.items() if k not in CAMPOS_EXCLUIDOS}
    with conexion() as con:
        con.execute(
            "INSERT OR REPLACE INTO analisis VALUES (?,?,?,?,?,?,?,?,?)",
            (e["id"], ahora(), e["archivo"], e["fecha"], e["lugar"], e["fuente"], e["fuente_url"],
             e["fuente_atribucion"], json.dumps(recortado, ensure_ascii=False)))
    return e["id"]


def listar():
    """Resumen de los análisis guardados, más recientes primero (sin el resultado completo)."""
    with conexion() as con:
        filas = con.execute(
            "SELECT id, creado, nombre_archivo, fecha_imagen, lugar, fuente, fuente_url, fuente_atribucion "
            "FROM analisis ORDER BY creado DESC").fetchall()
    return [dict(f) for f in filas]


def obtener(id: str):
    """El resultado completo (recortado) de un análisis guardado, o None si no existe."""
    with conexion() as con:
        fila = con.execute("SELECT * FROM analisis WHERE id = ?", (id,)).fetchone()
    if not fila:
        return None
    datos = dict(fila)
    datos["resultado"] = json.loads(datos.pop("resultado_json"))
    return datos
