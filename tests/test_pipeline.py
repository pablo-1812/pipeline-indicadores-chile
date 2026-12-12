"""Pruebas del pipeline con una API simulada (no usan internet)."""

import sqlite3

import pandas as pd
import pytest
import requests

from actualizar import main
from indicadores import analisis, api, db


def payload(codigo="dolar", puntos=None):
    puntos = puntos if puntos is not None else [
        ("2026-12-03T03:00:00.000Z", 930.0),
        ("2026-12-04T03:00:00.000Z", 933.0),
        ("2026-12-07T03:00:00.000Z", 927.0),
    ]
    return {
        "codigo": codigo,
        "nombre": "Dólar observado" if codigo == "dolar" else codigo.upper(),
        "unidad_medida": "Pesos",
        "serie": [{"fecha": f, "valor": v} for f, v in puntos],
    }


class RespuestaFalsa:
    def __init__(self, datos=None, error=None):
        self.datos, self.error = datos, error

    def raise_for_status(self):
        if self.error:
            raise requests.HTTPError(self.error)

    def json(self):
        return self.datos


class SesionFalsa:
    """Responde según el código que aparece en la URL; registra las URL pedidas."""

    def __init__(self, respuestas):
        self.respuestas, self.urls = respuestas, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        for codigo, resp in self.respuestas.items():
            if f"/{codigo}" in url:
                return resp
        return RespuestaFalsa(error="404")


# --- api ------------------------------------------------------------------------
def test_parsear_respuesta_normaliza_fecha_y_valor():
    meta, filas = api.parsear_respuesta(payload())
    assert meta == {"codigo": "dolar", "nombre": "Dólar observado", "unidad": "Pesos"}
    assert filas[0] == ("dolar", "2026-12-03", 930.0)
    assert len(filas) == 3


def test_parsear_respuesta_descarta_puntos_invalidos():
    datos = payload(puntos=[("2026-12-03T03:00:00.000Z", None), (None, 5), ("2026-12-04T03:00:00.000Z", "abc"),
                            ("2026-12-05T03:00:00.000Z", "931.5")])
    _, filas = api.parsear_respuesta(datos)
    assert filas == [("dolar", "2026-12-05", 931.5)]


def test_parsear_respuesta_con_formato_inesperado():
    with pytest.raises(api.ErrorAPI):
        api.parsear_respuesta({"algo": "distinto"})


def test_pedir_serie_arma_la_url_con_anio():
    sesion = SesionFalsa({"dolar": RespuestaFalsa(payload())})
    api.pedir_serie("dolar", 2024, sesion=sesion)
    assert sesion.urls == ["https://mindicador.cl/api/dolar/2024"]


def test_pedir_serie_convierte_errores_http():
    sesion = SesionFalsa({"dolar": RespuestaFalsa(error="500")})
    with pytest.raises(api.ErrorAPI):
        api.pedir_serie("dolar", sesion=sesion)


# --- db -------------------------------------------------------------------------
def test_guardar_es_idempotente_y_actualiza_valores(tmp_path):
    con = db.conectar(tmp_path / "t.db")
    meta, filas = api.parsear_respuesta(payload())
    assert db.guardar(con, meta, filas) == 3
    assert db.guardar(con, meta, filas) == 0  # repetir no duplica

    corregidas = [("dolar", "2026-12-03", 999.0)]
    assert db.guardar(con, meta, corregidas) == 0
    valor = con.execute("SELECT valor FROM valores WHERE fecha = '2026-12-03'").fetchone()[0]
    assert valor == 999.0
    assert con.execute("SELECT COUNT(*) FROM valores").fetchone()[0] == 3


def test_clave_foranea_impide_valores_de_indicador_inexistente(tmp_path):
    con = db.conectar(tmp_path / "t.db")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO valores (codigo, fecha, valor) VALUES ('fantasma', '2026-01-01', 1)")


# --- actualizar (flujo completo) ---------------------------------------------------
def test_main_carga_todo_y_exporta_csv(tmp_path):
    sesion = SesionFalsa({"dolar": RespuestaFalsa(payload("dolar")), "uf": RespuestaFalsa(payload("uf"))})
    ruta_db, ruta_csv = tmp_path / "i.db", tmp_path / "v.csv"
    codigo = main(["--db", str(ruta_db), "--csv", str(ruta_csv), "--indicadores", "dolar", "uf"], sesion=sesion, pausa=0)
    assert codigo == 0
    assert len(pd.read_csv(ruta_csv)) == 6
    con = sqlite3.connect(ruta_db)
    assert con.execute("SELECT COUNT(*) FROM ejecuciones WHERE estado = 'ok'").fetchone()[0] == 2


def test_main_sigue_con_los_demas_si_uno_falla_y_avisa_con_codigo_1(tmp_path):
    sesion = SesionFalsa({"dolar": RespuestaFalsa(payload("dolar")), "uf": RespuestaFalsa(error="500")})
    ruta_db = tmp_path / "i.db"
    codigo = main(["--db", str(ruta_db), "--csv", "", "--indicadores", "dolar", "uf"], sesion=sesion, pausa=0)
    assert codigo == 1
    con = sqlite3.connect(ruta_db)
    assert con.execute("SELECT COUNT(*) FROM valores WHERE codigo = 'dolar'").fetchone()[0] == 3
    assert con.execute("SELECT estado FROM ejecuciones WHERE codigo = 'uf'").fetchone()[0] == "error"


def test_main_con_anios_pide_cada_anio(tmp_path):
    sesion = SesionFalsa({"dolar": RespuestaFalsa(payload("dolar"))})
    main(["--db", str(tmp_path / "i.db"), "--csv", "", "--indicadores", "dolar", "--anios", "2024", "2025"],
         sesion=sesion, pausa=0)
    assert sesion.urls == ["https://mindicador.cl/api/dolar/2024", "https://mindicador.cl/api/dolar/2025"]


def test_main_rechaza_anios_absurdos(tmp_path):
    with pytest.raises(SystemExit):
        main(["--db", str(tmp_path / "i.db"), "--anios", "1850"], sesion=SesionFalsa({}), pausa=0)


# --- análisis -------------------------------------------------------------------
def serie(valores, inicio="2026-01-01", frecuencia="D", nombre="x"):
    indice = pd.date_range(inicio, periods=len(valores), freq=frecuencia)
    return pd.Series(valores, index=indice, name=nombre)


def test_variacion_periodo():
    s = serie([100.0] * 30 + [110.0])  # 31 días, el último sube 10%
    assert analisis.variacion_periodo(s, 30) == pytest.approx(10.0)
    assert analisis.variacion_periodo(s, 400) is None  # no hay datos tan antiguos
    assert analisis.variacion_periodo(serie([]), 30) is None


def test_volatilidad_de_serie_constante_es_cero_y_con_pocos_datos_es_none():
    assert analisis.volatilidad(serie([5.0, 5.0, 5.0, 5.0])) == 0.0
    assert analisis.volatilidad(serie([5.0, 6.0])) is None


def test_base_100_parte_en_100_en_la_primera_fecha_comun():
    a = serie([50.0, 55.0, 60.0], inicio="2026-01-01", nombre="a")
    b = serie([200.0, 220.0], inicio="2026-01-02", nombre="b")  # empieza un día después
    df = analisis.base_100([a, b])
    assert list(df.index) == list(b.index)
    assert df.iloc[0].tolist() == [100.0, 100.0]
    assert df["a"].iloc[1] == pytest.approx(60.0 / 55.0 * 100)


def test_correlacion_de_variaciones():
    a = serie([100.0, 110.0, 99.0, 108.9])
    assert analisis.correlacion_variaciones(a, a * 2) == pytest.approx(1.0)
    assert analisis.correlacion_variaciones(a, serie([1.0, 2.0])) is None  # muy pocas fechas comunes


def test_recortar_deja_los_ultimos_dias():
    s = serie(list(range(100)))
    assert len(analisis.recortar(s, 9)) == 10
    assert analisis.recortar(s, None) is s


def test_listar_y_leer_series_desde_la_base(tmp_path):
    con = db.conectar(tmp_path / "t.db")
    db.guardar(con, *api.parsear_respuesta(payload("dolar")))
    catalogo = analisis.listar_indicadores(con)
    assert catalogo.loc[0, "n_datos"] == 3 and catalogo.loc[0, "hasta"] == "2026-12-07"
    s = analisis.leer_serie(con, "dolar")
    assert isinstance(s.index, pd.DatetimeIndex) and s.iloc[-1] == 927.0
