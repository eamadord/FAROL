"""Contraseñas y sesiones: sin librerías externas, solo la biblioteca estándar."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from . import galeria

ITERACIONES = 200_000
DURACION_SESION = timedelta(days=30)


def cifrar(contrasena: str):
    """Devuelve (hash_hex, sal_hex) para guardar en la tabla usuarios."""
    sal = os.urandom(16)
    hash_ = hashlib.pbkdf2_hmac("sha256", contrasena.encode(), sal, ITERACIONES)
    return hash_.hex(), sal.hex()


def verificar(contrasena: str, hash_hex: str, sal_hex: str) -> bool:
    calculado = hashlib.pbkdf2_hmac("sha256", contrasena.encode(), bytes.fromhex(sal_hex), ITERACIONES)
    return hmac.compare_digest(calculado, bytes.fromhex(hash_hex))


def crear_sesion(con, username: str) -> str:
    token = secrets.token_urlsafe(32)
    ahora = galeria.ahora()
    expira = (datetime.now(timezone.utc) + DURACION_SESION).isoformat(timespec="seconds")
    con.execute("INSERT INTO sesiones VALUES (?,?,?,?)", (token, username, ahora, expira))
    return token


def usuario_de_sesion(con, token: str):
    """Devuelve la fila de usuarios para un token de sesión válido y no caducado, o None."""
    if not token:
        return None
    fila = con.execute("SELECT * FROM sesiones WHERE token = ?", (token,)).fetchone()
    if not fila:
        return None
    if fila["expira"] < galeria.ahora():
        return None
    return con.execute("SELECT * FROM usuarios WHERE username = ?", (fila["username"],)).fetchone()


def borrar_sesion(con, token: str):
    con.execute("DELETE FROM sesiones WHERE token = ?", (token,))


def contar_sesiones_activas(con) -> int:
    """Cuántas cuentas distintas tienen ahora mismo una sesión válida (no caducada)."""
    fila = con.execute(
        "SELECT COUNT(DISTINCT username) AS n FROM sesiones WHERE expira >= ?", (galeria.ahora(),)
    ).fetchone()
    return fila["n"]


def cambiar_contrasena(con, username: str, actual: str, nueva: str) -> bool:
    """Cambia la contraseña de una cuenta si `actual` es correcta. Devuelve si se cambió."""
    fila = con.execute("SELECT * FROM usuarios WHERE username = ?", (username,)).fetchone()
    if not fila or not verificar(actual, fila["hash"], fila["sal"]):
        return False
    hash_, sal = cifrar(nueva)
    con.execute("UPDATE usuarios SET hash = ?, sal = ? WHERE username = ?", (hash_, sal, username))
    return True
