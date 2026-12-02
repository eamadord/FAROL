"""Salidas estándar: GeoJSON (para SIG) y un grafo de nodos y aristas listo para
adaptar al esquema de ORCA.

Ni el GeoJSON ni el grafo deben llevar nunca los píxeles de la imagen (en base64
ni de ninguna otra forma): la imagen original suele tener derechos de autor de
terceros, así que solo se exporta una referencia a su origen, nunca la imagen."""

CAMPOS_DETECCION = ("clase", "detector", "confianza", "longitud_m", "anchura_m", "categoria", "cerca_umbral",
                    "distancia_costa_mn", "en_tierra", "en_puerto", "conflicto", "con_ais", "fecha")


def _ambiente_plano(amb):
    a = amb or {}
    sst, chl, col = a.get("temperatura_mar") or {}, a.get("clorofila") or {}, a.get("color_agua_imagen") or {}
    return {"estacion": a.get("estacion"), "temperatura_mar_c": sst.get("valor"),
            "clorofila_mg_m3": chl.get("valor"), "color_agua_hex": col.get("hex"),
            "color_agua": col.get("categoria")}


def a_geojson(escena, detecciones, ambiente=None):
    feats = []
    for d in detecciones:
        if d["lon"] is None:
            continue
        props = {k: v for k, v in d.items() if k not in ("lon", "lat", "poligono_px")}
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [d["lon"], d["lat"]]},
                      "properties": props})
    return {"type": "FeatureCollection", "features": feats,
            "properties": {"escena": escena.id, "archivo": escena.nombre_archivo, "fecha": escena.fecha,
                           "lugar": escena.lugar, **_ambiente_plano(ambiente)}}


def a_grafo(escena, detecciones, calidad, ambiente=None):
    lugar_id = f"lugar:{escena.lugar or 'sin_nombre'}"
    obs_id = f"observacion:{escena.id}"
    obs = {"id": obs_id, "tipo": "Observacion", "archivo": escena.nombre_archivo, "fecha": escena.fecha,
           "fuente": escena.fuente, "resolucion_m_px": escena.gsd_m, "apta": calidad["apta"],
           **_ambiente_plano(ambiente)}
    if escena.fuente_url or escena.fuente_atribucion:
        obs["referencia_origen"] = {"url": escena.fuente_url or None, "atribucion": escena.fuente_atribucion or None,
                                    "fuente": escena.fuente or None}
    nodos = [
        {"id": lugar_id, "tipo": "Lugar", "nombre": escena.lugar or "sin nombre", "bbox": escena.bbox},
        obs,
    ]
    aristas = [{"origen": obs_id, "destino": lugar_id, "tipo": "OBSERVA"}]
    ids = set()

    def embarcacion(ident):
        clave = ident.get("mmsi") or ident.get("nombre")
        if not clave:
            return None
        bid = f"embarcacion:{clave}"
        if bid not in ids:
            ids.add(bid)
            nodos.append({"id": bid, "tipo": "Embarcacion",
                          **{k: v for k, v in ident.items() if k in ("nombre", "bandera", "arte", "tipo", "mmsi")}})
        return bid

    for i, d in enumerate(detecciones):
        nid = f"deteccion:{escena.id}:{i}"
        nodos.append({"id": nid, "tipo": "Deteccion", "lon": d["lon"], "lat": d["lat"],
                      **{k: d[k] for k in CAMPOS_DETECCION}})
        aristas.append({"origen": obs_id, "destino": nid, "tipo": "CONTIENE"})
        bid = embarcacion(d["identidad"])
        if bid:
            aristas.append({"origen": nid, "destino": bid, "tipo": "IDENTIFICA_A"})
        if d.get("gfw"):
            bid = embarcacion(d["gfw"])
            if bid:
                aristas.append({"origen": nid, "destino": bid, "tipo": "POSIBLE_COINCIDENCIA",
                                "distancia_km": d["gfw"].get("distancia_km")})
    return {"nodos": nodos, "aristas": aristas}
