"""Interpretación opcional con un LLM (Claude). No detecta barcos: revisa la imagen
anotada y los datos, valora si el resultado es coherente y propone preguntas para SONAR."""
import base64
import io
import json
import os

import requests
from PIL import Image

URL = "https://api.anthropic.com/v1/messages"
MODELO = os.environ.get("FAROL_LLM_MODELO", "claude-sonnet-5-5")

INSTRUCCIONES = """Eres el asistente de FAROL, una herramienta que observa la actividad pesquera en la costa de Angola.
Recibes una imagen ya analizada (cajas naranjas = barcos de más de 14 m, cian = barcos de menos de 14 m, rojas = barcos grandes en conflicto por estar a menos de 4 millas de la costa, verdes = puertos, cuadrados azules/naranjas = detecciones de radar con/sin AIS)
y un resumen en JSON del análisis. Responde en español, en texto plano y breve (máximo 180 palabras), con estos apartados:
Calidad: si la imagen es adecuada para contar embarcaciones y por qué.
Coherencia: si el recuento parece razonable a la vista de la imagen (posibles barcos no detectados o falsos positivos).
Observaciones: lo relevante para la cadena de valor de la pesca (concentraciones, puertos, playas de varada, conflictos entre flota grande y artesanal, condiciones del mar).
Preguntas para SONAR: dos preguntas concretas para encuestar a la comunidad pesquera de la zona.
No inventes datos que no estén en la imagen o el resumen."""


def disponible():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def interpretar(imagen_anotada: Image.Image, resumen: dict) -> str:
    im = imagen_anotada.copy()
    im.thumbnail((1400, 1400))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=85)
    cuerpo = {
        "model": MODELO, "max_tokens": 1000,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(buf.getvalue()).decode()}},
            {"type": "text", "text": INSTRUCCIONES + "\n\nResumen del análisis:\n" + json.dumps(resumen, ensure_ascii=False)},
        ]}],
    }
    r = requests.post(URL, json=cuerpo, timeout=120, headers={
        "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
        "content-type": "application/json"})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip()
