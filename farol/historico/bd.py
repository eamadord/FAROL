"""Base de datos SQLite del histórico. Formato largo: una fila por zona, mes y variable."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

RUTA = Path(os.environ.get("FAROL_BD", Path(__file__).resolve().parents[2] / "bd" / "historico.sqlite"))

ESQUEMA = """
CREATE TABLE IF NOT EXISTS mensual (
  zona TEXT, mes TEXT, variable TEXT, valor REAL, texto TEXT, unidad TEXT, fuente TEXT, actualizado TEXT,
  PRIMARY KEY (zona, mes, variable));
CREATE TABLE IF NOT EXISTS actividad_barcos (
  zona TEXT, mes TEXT, vessel_id TEXT, horas REAL, horas_4mn REAL,
  PRIMARY KEY (zona, mes, vessel_id));
CREATE TABLE IF NOT EXISTS embarcaciones (
  vessel_id TEXT PRIMARY KEY, nombre TEXT, bandera TEXT, arte TEXT, mmsi TEXT, eslora_m REAL, actualizado TEXT,
  eslora_consultada INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS completado (
  zona TEXT, fuente TEXT, anio INTEGER, actualizado TEXT, PRIMARY KEY (zona, fuente, anio));
CREATE TABLE IF NOT EXISTS registro (
  momento TEXT, zona TEXT, fuente TEXT, anio INTEGER, nivel TEXT, mensaje TEXT);
CREATE TABLE IF NOT EXISTS puntos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  zona TEXT, tipo TEXT, mes TEXT, fecha TEXT, lon REAL, lat REAL,
  vessel_id TEXT, valor REAL, unidad TEXT, extra TEXT, fuente TEXT, creado TEXT);
CREATE INDEX IF NOT EXISTS idx_puntos_filtro ON puntos(zona, tipo, mes);
CREATE INDEX IF NOT EXISTS idx_puntos_fecha ON puntos(fecha);
CREATE INDEX IF NOT EXISTS idx_puntos_barco ON puntos(vessel_id);
"""


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conexion():
    RUTA.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(RUTA, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def guardar(con, zona, filas, fuente):
    """filas: lista de (mes 'AAAA-MM', variable, valor, unidad) o con texto en lugar de valor."""
    t = ahora()
    con.executemany(
        "INSERT OR REPLACE INTO mensual VALUES (?,?,?,?,?,?,?,?)",
        [(zona, mes, var, val if not isinstance(val, str) else None, val if isinstance(val, str) else None,
          unidad, fuente, t) for mes, var, val, unidad in filas])


def guardar_puntos(con, zona, tipo, filas, fuente):
    """filas: lista de dicts con alguna de las claves mes, fecha, lon, lat, vessel_id,
    valor, unidad, extra (dict con los campos propios de ese tipo de punto)."""
    t = ahora()
    con.executemany(
        "INSERT INTO puntos (zona, tipo, mes, fecha, lon, lat, vessel_id, valor, unidad, extra, fuente, creado) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [(zona, tipo, f.get("mes"), f.get("fecha"), f.get("lon"), f.get("lat"), f.get("vessel_id"),
          f.get("valor"), f.get("unidad"), json.dumps(f["extra"], ensure_ascii=False) if f.get("extra") else None,
          fuente, t) for f in filas])


def anotar(con, zona, fuente, anio, nivel, mensaje):
    con.execute("INSERT INTO registro VALUES (?,?,?,?,?,?)", (ahora(), zona, fuente, anio, nivel, mensaje[:500]))
