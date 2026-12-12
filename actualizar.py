"""Descarga los indicadores desde mindicador.cl y los guarda en SQLite.

Uso:
    python actualizar.py                      # últimos días de cada indicador
    python actualizar.py --anios 2024 2025    # carga histórica de esos años
    python actualizar.py --indicadores dolar uf
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date

from indicadores import api, db


def actualizar(con, indicadores, anios=None, sesion=None, pausa: float = 0.5) -> tuple[int, int]:
    """Carga cada indicador. Devuelve (cargados_ok, con_error).

    Si un indicador falla, se anota el error y se sigue con los demás.
    """
    ok = errores = 0
    consultas = [(codigo, anio) for codigo in indicadores for anio in (anios or [None])]
    for i, (codigo, anio) in enumerate(consultas):
        if i and pausa:
            time.sleep(pausa)  # cortesía con un servicio gratuito
        etiqueta = codigo if anio is None else f"{codigo} {anio}"
        try:
            meta, filas = api.parsear_respuesta(api.pedir_serie(codigo, anio, sesion=sesion))
            nuevas = db.guardar(con, meta, filas)
            db.registrar_ejecucion(con, etiqueta, len(filas), nuevas, "ok")
            print(f"[ok]    {etiqueta}: {len(filas)} leídas, {nuevas} nuevas")
            ok += 1
        except api.ErrorAPI as error:
            db.registrar_ejecucion(con, etiqueta, 0, 0, "error", str(error))
            print(f"[error] {etiqueta}: {error}", file=sys.stderr)
            errores += 1
    return ok, errores


def main(argv=None, sesion=None, pausa: float = 0.5) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default="data/indicadores.db", help="ruta de la base SQLite")
    parser.add_argument("--csv", default="data/valores.csv", help="ruta del CSV exportado ('' para omitirlo)")
    parser.add_argument("--indicadores", nargs="+", default=api.INDICADORES)
    parser.add_argument("--anios", nargs="+", type=int, help="años completos a cargar (histórico)")
    args = parser.parse_args(argv)

    for anio in args.anios or []:
        if not 1990 <= anio <= date.today().year:
            parser.error(f"año fuera de rango: {anio}")

    con = db.conectar(args.db)
    try:
        ok, errores = actualizar(con, args.indicadores, args.anios, sesion=sesion, pausa=pausa)
        if args.csv:
            filas = db.exportar_csv(con, args.csv)
            print(f"CSV exportado: {filas} filas en {args.csv}")
    finally:
        con.close()
    print(f"Resumen: {ok} cargas correctas, {errores} con error")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
