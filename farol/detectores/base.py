"""Interfaz común de los detectores. Para añadir uno nuevo (por ejemplo, el modelo
entrenado con barquitas angoleñas) basta con heredar de Detector y registrarlo."""
from ..modelos import Deteccion, Escena


class Detector:
    id = "base"
    nombre = "Detector"
    descripcion = ""

    def disponible(self) -> tuple[bool, str]:
        """¿Está instalado y configurado?"""
        return True, ""

    def aplicable(self, escena: Escena, opciones: dict) -> tuple[bool, str, str]:
        """¿Tiene sentido para esta imagen? Devuelve (aplica, motivo, nivel) con nivel
        'ok', 'aviso' o 'no'."""
        return True, "", "ok"

    def detectar(self, escena: Escena, opciones: dict) -> list[Deteccion]:
        raise NotImplementedError
