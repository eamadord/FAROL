"""Carga cualquier imagen subida: GeoTIFF georreferenciado (satélite, ortofoto de dron)
o una foto normal (JPG/PNG) sin coordenadas."""
import io
import math
import uuid
import warnings
from datetime import datetime

import numpy as np
import rasterio
from PIL import ExifTags, Image
from rasterio.errors import RasterioIOError
from rasterio.io import MemoryFile
from rasterio.warp import transform_bounds

from .modelos import Escena

warnings.filterwarnings("ignore", category=rasterio.errors.NotGeoreferencedWarning)
Image.MAX_IMAGE_PIXELS = 400_000_000
MAX_LADO = 16_000      # por encima se reduce la imagen para no agotar la memoria


def _a_uint8(b: np.ndarray) -> np.ndarray:
    """(3, H, W) de cualquier tipo -> (H, W, 3) uint8 con realce de contraste."""
    b = b.astype("float32")
    if b.max() <= 255 and b.min() >= 0 and b.max() > 1.5:
        out = b
    else:
        validos = b.sum(axis=0) > 0
        vals = b[:, validos] if validos.sum() > 100 else b.reshape(3, -1)
        lo, hi = np.percentile(vals, [1, 99])
        out = np.clip((b - lo) / max(hi - lo, 1e-6), 0, 1) ** 0.8 * 255
    return np.moveaxis(out, 0, -1).astype("uint8")


def _bandas_rgb(src, bandas):
    if bandas:
        return bandas
    if src.count == 6 and src.dtypes[0] == "float32":
        return (3, 2, 1)          # bands.tif del corpus FAROL: B02, B03, B04, B08, B11, SCL
    if src.count >= 3:
        return (1, 2, 3)
    return (1, 1, 1)


def _desde_geotiff(datos, nombre, bandas):
    with MemoryFile(datos) as mf, mf.open() as src:
        ids = _bandas_rgb(src, bandas)
        factor = max(1, math.ceil(max(src.width, src.height) / MAX_LADO))
        forma = (len(ids), src.height // factor, src.width // factor)
        b = src.read(list(ids), out_shape=forma)
        tags = src.tags()
        meta = {"bandas": src.count, "tipo_dato": src.dtypes[0], "bandas_rgb_usadas": list(ids)}
        afin = crs = bbox = gsd = None
        if src.crs:
            t = src.transform * src.transform.scale(factor, factor)
            afin, crs = tuple(t)[:6], str(src.crs)
            bbox = tuple(transform_bounds(src.crs, "EPSG:4326", *src.bounds))
            if src.crs.is_geographic:
                gsd = abs(t.a) * 111_320 * math.cos(math.radians((bbox[1] + bbox[3]) / 2))
            else:
                gsd = abs(t.a) * (src.crs.linear_units_factor[1] if src.crs.linear_units_factor else 1)
        fecha = tags.get("TIFFTAG_DATETIME", "")
    rgb = _a_uint8(b if b.shape[0] == 3 else np.repeat(b[:1], 3, axis=0))
    return rgb, afin, crs, bbox, gsd, fecha, meta, factor


def _desde_foto(datos):
    im = Image.open(io.BytesIO(datos))
    fecha = ""
    try:
        exif = {ExifTags.TAGS.get(k, k): v for k, v in im.getexif().items()}
        if exif.get("DateTime"):
            fecha = datetime.strptime(str(exif["DateTime"]), "%Y:%m:%d %H:%M:%S").isoformat()
    except Exception:
        pass
    factor = max(1, math.ceil(max(im.size) / MAX_LADO))
    im = im.convert("RGB")
    if factor > 1:
        im = im.resize((im.width // factor, im.height // factor))
    return np.array(im), fecha, {"formato": im.format or "imagen"}, factor


def cargar(datos: bytes, nombre: str, gsd_usuario=None, fecha="", lugar="", fuente="", fuente_url="",
          fuente_atribucion="", bandas=None, limites=None) -> Escena:
    """limites = (norte, sur, este, oeste) en grados: georreferencia una imagen sin coordenadas
    (por ejemplo, una captura de Google Earth orientada al norte y sin inclinación)."""
    afin = crs = bbox = gsd = None
    try:
        rgb, afin, crs, bbox, gsd, fecha_arch, meta, factor = _desde_geotiff(datos, nombre, bandas)
    except (RasterioIOError, Exception):
        rgb, fecha_arch, meta, factor = _desde_foto(datos)
    if factor > 1:
        meta["reducida_x"] = factor
        if gsd_usuario:
            gsd_usuario *= factor
    if not afin and limites and all(v is not None for v in limites):
        norte, sur, este, oeste = map(float, limites)
        if not (norte > sur and este > oeste):
            raise ValueError("Los límites no son válidos: norte debe ser mayor que sur y este mayor que oeste.")
        h, w = rgb.shape[:2]
        dx, dy = (este - oeste) / w, (norte - sur) / h
        afin, crs, bbox = (dx, 0.0, oeste, 0.0, -dy, norte), "EPSG:4326", (oeste, sur, este, norte)
        gsd = dx * 111_320 * math.cos(math.radians((norte + sur) / 2))
        meta["georreferencia"] = "límites indicados a mano"
        if gsd_usuario:
            meta["resolucion_indicada_ignorada"] = gsd_usuario
    if gsd and meta.get("georreferencia") == "límites indicados a mano":
        origen = "limites"
    elif gsd:
        origen = "georreferencia"
    elif gsd_usuario:
        gsd, origen = float(gsd_usuario), "usuario"
    else:
        origen = "desconocida"
    return Escena(id=uuid.uuid4().hex[:8], nombre_archivo=nombre, ancho=rgb.shape[1], alto=rgb.shape[0],
                  rgb=rgb, gsd_m=gsd, gsd_origen=origen, fecha=fecha or fecha_arch, lugar=lugar,
                  fuente=fuente, fuente_url=fuente_url, fuente_atribucion=fuente_atribucion,
                  crs=crs, afin=afin, bbox=bbox, metadatos=meta)
