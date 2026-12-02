"""Decide qué detectores usar con cada imagen, según su resolución y sus datos."""
from .detectores.aereo_onnx import DetectorAereo
from .detectores.gfw import DetectorGFW

# Registro de detectores. Para añadir uno nuevo, se crea su clase y se añade aquí.
DETECTORES = [DetectorAereo(), DetectorGFW()]


def decidir(escena, opciones):
    plan = []
    for d in DETECTORES:
        ok, motivo_disp = d.disponible()
        if not ok:
            plan.append({"detector": d, "aplica": False, "nivel": "no", "motivo": motivo_disp})
            continue
        aplica, motivo, nivel = d.aplicable(escena, opciones)
        plan.append({"detector": d, "aplica": aplica, "nivel": nivel, "motivo": motivo})
    return plan


def estado():
    return [{"id": d.id, "nombre": d.nombre, "descripcion": d.descripcion,
             "disponible": d.disponible()[0], "motivo": d.disponible()[1]} for d in DETECTORES]
