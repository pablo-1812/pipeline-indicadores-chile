"""Funciones de análisis sobre las series guardadas (sin dependencias del dashboard)."""

from __future__ import annotations

import sqlite3

import pandas as pd


def listar_indicadores(con: sqlite3.Connection) -> pd.DataFrame:
    """Indicadores disponibles con su nombre, unidad y cantidad de datos."""
    return pd.read_sql_query(
        """SELECT i.codigo, i.nombre, i.unidad, COUNT(v.fecha) AS n_datos,
                  MIN(v.fecha) AS desde, MAX(v.fecha) AS hasta
           FROM indicadores i LEFT JOIN valores v USING (codigo)
           GROUP BY i.codigo ORDER BY i.codigo""",
        con,
    )


def leer_serie(con: sqlite3.Connection, codigo: str) -> pd.Series:
    """Serie de un indicador, indexada por fecha y ordenada."""
    df = pd.read_sql_query(
        "SELECT fecha, valor FROM valores WHERE codigo = ? ORDER BY fecha", con, params=(codigo,)
    )
    serie = pd.Series(df["valor"].to_numpy(), index=pd.to_datetime(df["fecha"]), name=codigo)
    return serie


def recortar(serie: pd.Series, dias: int | None) -> pd.Series:
    """Deja solo los últimos `dias` días respecto de la última fecha (None = todo)."""
    if dias is None or serie.empty:
        return serie
    return serie[serie.index >= serie.index[-1] - pd.Timedelta(days=dias)]


def variacion_periodo(serie: pd.Series, dias: int) -> float | None:
    """Variación porcentual entre el último valor y el último dato disponible hace `dias` días."""
    if serie.empty:
        return None
    corte = serie.index[-1] - pd.Timedelta(days=dias)
    previos = serie[serie.index <= corte]
    if previos.empty or previos.iloc[-1] == 0:
        return None
    return float((serie.iloc[-1] / previos.iloc[-1] - 1) * 100)


def variaciones(serie: pd.Series) -> pd.Series:
    """Variación porcentual entre observaciones consecutivas.

    Ojo: el dólar no tiene datos en fines de semana ni feriados, así que un lunes
    compara contra el viernes anterior.
    """
    return serie.pct_change().dropna() * 100


def volatilidad(serie: pd.Series) -> float | None:
    """Desviación estándar de las variaciones porcentuales (None si hay pocos datos)."""
    v = variaciones(serie)
    if len(v) < 2:
        return None
    return float(v.std())


def base_100(series: list[pd.Series]) -> pd.DataFrame:
    """Series reescaladas a 100 en la primera fecha en que todas tienen dato."""
    df = pd.concat(series, axis=1, join="inner").dropna()
    if df.empty:
        return df
    return df / df.iloc[0] * 100


def correlacion_variaciones(a: pd.Series, b: pd.Series) -> float | None:
    """Correlación entre las variaciones de dos series, sobre las fechas comunes.

    Se usan variaciones y no niveles: dos series que suben con el tiempo siempre
    parecen correlacionadas en niveles aunque no tengan relación.
    """
    df = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(df) < 3:
        return None
    corr = df.pct_change().dropna().corr().iloc[0, 1]
    return None if pd.isna(corr) else float(corr)


def ultimas_ejecuciones(con: sqlite3.Connection, limite: int = 10) -> pd.DataFrame:
    """Últimos intentos de carga del pipeline."""
    return pd.read_sql_query(
        """SELECT inicio, codigo, filas_leidas, filas_nuevas, estado, detalle
           FROM ejecuciones ORDER BY id DESC LIMIT ?""",
        con,
        params=(limite,),
    )
