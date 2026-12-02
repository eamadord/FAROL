"""Control de calidad de la imagen: ¿merece la pena analizarla?"""
import numpy as np

from .modelos import Escena


def evaluar(escena: Escena) -> dict:
    rgb = escena.rgb
    paso = max(1, int(np.sqrt(rgb.shape[0] * rgb.shape[1] / 1_000_000)))   # muestreo para ir rápido
    m = rgb[::paso, ::paso].astype("float32")
    gris = m.mean(axis=2)
    saturacion = m.max(axis=2) - m.min(axis=2)
    vacio = (m.sum(axis=2) == 0)
    validos = ~vacio
    blanco = validos & (gris > 225) & (saturacion < 25)               # nubes, bruma densa, saturación
    pct_vacio = 100 * vacio.mean()
    pct_blanco = 100 * blanco.sum() / max(validos.sum(), 1)
    contraste = float(gris[validos].std()) if validos.any() else 0.0

    problemas = []
    if pct_vacio > 50:
        problemas.append(f"más de la mitad de la imagen está vacía ({pct_vacio:.0f} %)")
    if pct_blanco > 40:
        problemas.append(f"mucha superficie blanca: nubes, bruma o saturación ({pct_blanco:.0f} %)")
    if contraste < 8:
        problemas.append("contraste muy bajo: imagen plana o con bruma")
    nubes_s2 = escena.metadatos.get("pct_nubes_zona")
    return {
        "apta": bool(not problemas),
        "problemas": problemas,
        "pct_sin_datos": round(float(pct_vacio), 1),
        "pct_blanco": round(float(pct_blanco), 1),
        "contraste": round(contraste, 1),
        **({"pct_nubes_sentinel2": nubes_s2} if nubes_s2 is not None else {}),
    }
