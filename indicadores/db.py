"""Almacenamiento en SQLite: esquema, carga idempotente y registro de ejecuciones."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ESQUEMA = """
CREATE TABLE IF NOT EXISTS indicadores (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    unidad TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS valores (
    codigo TEXT NOT NULL REFERENCES indicadores(codigo),
    fecha  TEXT NOT NULL,          -- AAAA-MM-DD
    valor  REAL NOT NULL,
    PRIMARY KEY (codigo, fecha)
);

CREATE TABLE IF NOT EXISTS ejecuciones (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    inicio        TEXT NOT NULL,   -- UTC, ISO 8601
    codigo        TEXT NOT NULL,
    filas_leidas  INTEGER NOT NULL,
    filas_nuevas  INTEGER NOT NULL,
    estado        TEXT NOT NULL,   -- 'ok' o 'error'
    detalle       TEXT
);
"""


def conectar(ruta: str | Path) -> sqlite3.Connection:
    """Abre (y crea si falta) la base de datos con su esquema."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(ESQUEMA)
    return con


def guardar(con: sqlite3.Connection, meta: dict, filas: list[tuple[str, str, float]]) -> int:
    """Inserta o actualiza los valores. Es idempotente: repetir la carga no duplica.

    Devuelve cuántas filas eran realmente nuevas.
    """
    con.execute(
        """INSERT INTO indicadores (codigo, nombre, unidad) VALUES (?, ?, ?)
           ON CONFLICT(codigo) DO UPDATE SET nombre = excluded.nombre, unidad = excluded.unidad""",
        (meta["codigo"], meta["nombre"], meta["unidad"]),
    )
    antes = con.execute("SELECT COUNT(*) FROM valores WHERE codigo = ?", (meta["codigo"],)).fetchone()[0]
    con.executemany(
        """INSERT INTO valores (codigo, fecha, valor) VALUES (?, ?, ?)
           ON CONFLICT(codigo, fecha) DO UPDATE SET valor = excluded.valor""",
        filas,
    )
    despues = con.execute("SELECT COUNT(*) FROM valores WHERE codigo = ?", (meta["codigo"],)).fetchone()[0]
    con.commit()
    return despues - antes


def registrar_ejecucion(
    con: sqlite3.Connection, codigo: str, leidas: int, nuevas: int, estado: str, detalle: str | None = None
) -> None:
    """Deja constancia de cada intento de carga (sirve para vigilar el pipeline)."""
    inicio = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con.execute(
        "INSERT INTO ejecuciones (inicio, codigo, filas_leidas, filas_nuevas, estado, detalle) VALUES (?, ?, ?, ?, ?, ?)",
        (inicio, codigo, leidas, nuevas, estado, detalle),
    )
    con.commit()


def exportar_csv(con: sqlite3.Connection, ruta: str | Path) -> int:
    """Escribe todos los valores en un CSV legible (útil para ver cambios en GitHub)."""
    df = pd.read_sql_query("SELECT codigo, fecha, valor FROM valores ORDER BY codigo, fecha", con)
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(ruta, index=False)
    return len(df)
