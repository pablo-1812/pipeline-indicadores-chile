"""Dashboard de indicadores económicos de Chile (Streamlit).

Ejecutar:  streamlit run app.py
Lee la base SQLite que mantiene `actualizar.py` (por defecto data/indicadores.db).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import streamlit as st

from indicadores import analisis

RUTA_DB = Path(os.environ.get("INDICADORES_DB", "data/indicadores.db"))
PERIODOS = {"30 días": 30, "90 días": 90, "1 año": 365, "Todo": None}

st.set_page_config(page_title="Indicadores económicos de Chile", layout="wide")
st.title("Indicadores económicos de Chile")
st.caption(
    "Datos de mindicador.cl, que publica indicadores del Banco Central de Chile. "
    "Se actualizan solos cada día con GitHub Actions. Verifica la fuente original "
    "antes de usarlos para decisiones financieras."
)

if not RUTA_DB.exists():
    st.info("Todavía no hay datos. Ejecuta `python actualizar.py` para crear la base.")
    st.stop()


@st.cache_data(ttl=3600)
def cargar(ruta: str):
    """Lee todo de la base en modo solo lectura (la base es pequeña)."""
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    try:
        catalogo = analisis.listar_indicadores(con)
        series = {c: analisis.leer_serie(con, c) for c in catalogo["codigo"]}
        ejecuciones = analisis.ultimas_ejecuciones(con)
    finally:
        con.close()
    return catalogo, series, ejecuciones


catalogo, series, ejecuciones = cargar(str(RUTA_DB))
catalogo = catalogo[catalogo["n_datos"] > 0]
if catalogo.empty:
    st.warning("La base existe pero no tiene valores todavía.")
    st.stop()

nombres = dict(zip(catalogo["codigo"], catalogo["nombre"]))
unidades = dict(zip(catalogo["codigo"], catalogo["unidad"]))

# --- Un indicador ---------------------------------------------------------------
st.sidebar.header("Filtros")
codigo = st.sidebar.selectbox("Indicador", list(nombres), format_func=lambda c: nombres[c])
periodo = st.sidebar.radio("Período", list(PERIODOS), index=1)

serie = analisis.recortar(series[codigo], PERIODOS[periodo])
completa = series[codigo]

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Último valor ({unidades[codigo]})", f"{completa.iloc[-1]:,.2f}", help=f"Fecha: {completa.index[-1].date()}")
var30 = analisis.variacion_periodo(completa, 30)
c2.metric("Variación 30 días", "s/d" if var30 is None else f"{var30:+.2f}%")
c3.metric(f"Mínimo ({periodo})", f"{serie.min():,.2f}")
c4.metric(f"Máximo ({periodo})", f"{serie.max():,.2f}")

vol = analisis.volatilidad(serie)
st.subheader(nombres[codigo])
st.line_chart(serie)
st.caption(
    "Volatilidad del período (desviación estándar de las variaciones entre datos consecutivos): "
    + ("s/d" if vol is None else f"{vol:.3f}%")
    + ". El dólar no tiene datos en fines de semana ni feriados."
)

# --- Comparación ----------------------------------------------------------------
st.subheader("Comparar indicadores (base 100)")
elegidos = st.multiselect(
    "Elige dos o más", list(nombres), default=list(nombres)[:2], format_func=lambda c: nombres[c]
)
if len(elegidos) >= 2:
    recortadas = [analisis.recortar(series[c], PERIODOS[periodo]) for c in elegidos]
    comparado = analisis.base_100(recortadas)
    if comparado.empty:
        st.info("Esas series no comparten fechas en este período.")
    else:
        st.line_chart(comparado.rename(columns=nombres))
        st.caption(f"Todas valen 100 el {comparado.index[0].date()}, primera fecha en que todas tienen dato.")
        if len(elegidos) == 2:
            corr = analisis.correlacion_variaciones(recortadas[0], recortadas[1])
            if corr is not None:
                st.write(f"Correlación entre sus variaciones: **{corr:+.2f}**")
else:
    st.caption("Elige al menos dos indicadores para compararlos.")

# --- Estado del pipeline --------------------------------------------------------
with st.expander("Estado del pipeline"):
    st.dataframe(catalogo.rename(columns={"n_datos": "datos"}))
    st.caption("Últimas ejecuciones registradas:")
    st.dataframe(ejecuciones)
