"""Parámetros de negocio. Se pueden cambiar con variables de entorno sin tocar el código."""
import os

UMBRAL_ESLORA_M = float(os.environ.get("FAROL_UMBRAL_ESLORA_M", 14))          # grande / pequeño
MARGEN_ESLORA_M = float(os.environ.get("FAROL_MARGEN_ESLORA_M", 1.5))          # zona dudosa alrededor del umbral
DISTANCIA_CONFLICTO_MN = float(os.environ.get("FAROL_DISTANCIA_CONFLICTO_MN", 4))
RADIO_CRUCE_GFW_KM = float(os.environ.get("FAROL_RADIO_CRUCE_GFW_KM", 2))
MILLA_NAUTICA_M = 1852.0
