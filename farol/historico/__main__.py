"""Uso:
  python -m farol.historico recopilar [--desde 2016] [--hasta 2026] [--zonas tombwa,luanda]
                                      [--fuentes gfw_pesca,gfw_radar,gfw_eventos,mar,sentinel2] [--forzar]
  python -m farol.historico exportar --formato csv|grafo [--salida archivo]
  python -m farol.historico estado
"""
import argparse
import sys

from . import bd, exportar
from .recopilar import FUENTES, recopilar


def main():
    ap = argparse.ArgumentParser(prog="python -m farol.historico")
    sub = ap.add_subparsers(dest="orden", required=True)
    r = sub.add_parser("recopilar")
    r.add_argument("--desde", type=int, default=2016)
    r.add_argument("--hasta", type=int)
    r.add_argument("--zonas")
    r.add_argument("--fuentes", help=",".join(FUENTES))
    r.add_argument("--forzar", action="store_true")
    e = sub.add_parser("exportar")
    e.add_argument("--formato", choices=["csv", "grafo"], default="csv")
    e.add_argument("--salida")
    sub.add_parser("estado")
    a = ap.parse_args()
    if a.orden == "recopilar":
        recopilar(a.desde, a.hasta, a.zonas.split(",") if a.zonas else None,
                  a.fuentes.split(",") if a.fuentes else None, a.forzar)
    elif a.orden == "exportar":
        contenido = exportar.csv_ancho() if a.formato == "csv" else exportar.grafo_json()
        if a.salida:
            open(a.salida, "w", encoding="utf-8").write(contenido)
        else:
            sys.stdout.write(contenido)
    else:
        with bd.conexion() as con:
            for f in con.execute("SELECT zona, fuente, COUNT(*) n, MIN(anio) a0, MAX(anio) a1 FROM completado GROUP BY zona, fuente"):
                print(f"{f['zona']:<10} {f['fuente']:<12} {f['n']} años ({f['a0']}–{f['a1']})")
            # solo el último resultado de cada zona, fuente y año
            for f in con.execute("""SELECT r.* FROM registro r JOIN (SELECT zona, fuente, anio, MAX(momento) m FROM registro
                                    GROUP BY zona, fuente, anio) u ON r.zona=u.zona AND r.fuente=u.fuente AND r.anio=u.anio
                                    AND r.momento=u.m WHERE r.nivel != 'ok' ORDER BY r.momento DESC LIMIT 15"""):
                print(f"{f['nivel'].upper()} {f['zona']} {f['fuente']} {f['anio']}: {f['mensaje']}")


if __name__ == "__main__":
    main()
