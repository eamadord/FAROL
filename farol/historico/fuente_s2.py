"""Disponibilidad de imágenes Sentinel-2 por mes: número de días con imagen, cuántas son útiles
(nubosidad baja) y nubosidad media. Usa el catálogo público de Copernicus (no requiere cuenta)."""
from collections import defaultdict
from datetime import date

import requests

from . import bd

ODATA = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
NUBES_UTIL = 20


def recopilar(con, zona, anio):
    o, s, e, n = zona["bbox"]
    wkt = f"POLYGON(({o} {s},{e} {s},{e} {n},{o} {n},{o} {s}))"
    fin = min(date(anio, 12, 31), date.today()).isoformat()
    filtro = (f"Collection/Name eq 'SENTINEL-2' and OData.CSC.Intersects(area=geography'SRID=4326;{wkt}') "
              f"and ContentDate/Start ge {anio}-01-01T00:00:00.000Z and ContentDate/Start le {fin}T23:59:59.000Z "
              "and Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' "
              "and att/OData.CSC.StringAttribute/Value eq 'S2MSI1C')")
    por_dia = {}
    salto = 0
    while True:
        r = requests.get(ODATA, params={"$filter": filtro, "$expand": "Attributes", "$top": 1000, "$skip": salto},
                         timeout=120)
        r.raise_for_status()
        valores = r.json().get("value", [])
        for p in valores:
            dia = p["ContentDate"]["Start"][:10]
            nubes = next((a["Value"] for a in p.get("Attributes", []) if a["Name"] == "cloudCover"), None)
            if nubes is not None and (dia not in por_dia or nubes < por_dia[dia]):
                por_dia[dia] = nubes
        if len(valores) < 1000:
            break
        salto += 1000
    meses = defaultdict(list)
    for dia, nubes in por_dia.items():
        meses[dia[:7]].append(nubes)
    if por_dia:
        bd.guardar_puntos(con, zona["id"], "s2_imagen",
                           [{"mes": dia[:7], "fecha": dia, "valor": nubes, "unidad": "%"}
                            for dia, nubes in por_dia.items()],
                           "Copernicus · imágenes Sentinel-2")
    salida = []
    hoy = date.today()
    for m in range(1, 13):
        if (anio, m) > (hoy.year, hoy.month):
            break
        clave = f"{anio}-{m:02d}"
        v = meses.get(clave, [])
        salida += [(clave, "s2_dias_con_imagen", len(v), "días"),
                   (clave, "s2_dias_utiles", sum(x < NUBES_UTIL for x in v), "días"),
                   (clave, "s2_nubosidad_media", round(sum(v) / len(v), 1) if v else None, "%")]
    return salida
