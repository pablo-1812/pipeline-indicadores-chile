"""Cliente mínimo para la API pública de mindicador.cl.

La API entrega, para cada indicador, un JSON con esta forma:

    {"codigo": "dolar", "nombre": "Dólar observado", "unidad_medida": "Pesos",
     "serie": [{"fecha": "2026-12-09T03:00:00.000Z", "valor": 931.2}, ...]}

Sin año, la serie trae los últimos días. Con año (`/api/dolar/2024`) trae ese año.
"""

from __future__ import annotations

import requests

BASE_URL = "https://mindicador.cl/api"
INDICADORES = ["dolar", "uf", "utm", "ipc", "euro"]


class ErrorAPI(Exception):
    """La API no respondió o devolvió algo que no entendemos."""


def pedir_serie(codigo: str, anio: int | None = None, sesion=None, timeout: int = 30) -> dict:
    """Descarga el JSON de un indicador (opcionalmente de un año completo)."""
    url = f"{BASE_URL}/{codigo}" + (f"/{anio}" if anio else "")
    cliente = sesion if sesion is not None else requests
    try:
        respuesta = cliente.get(url, timeout=timeout)
        respuesta.raise_for_status()
        return respuesta.json()
    except (requests.RequestException, ValueError) as error:
        raise ErrorAPI(f"No se pudo leer {url}: {error}") from error


def parsear_respuesta(datos: dict) -> tuple[dict, list[tuple[str, str, float]]]:
    """Convierte el JSON en (metadatos, filas) listas para guardar.

    Cada fila es (codigo, fecha 'AAAA-MM-DD', valor). Los puntos sin fecha o sin
    un valor numérico se descartan en vez de romper toda la carga.
    """
    try:
        meta = {
            "codigo": datos["codigo"],
            "nombre": datos["nombre"],
            "unidad": datos["unidad_medida"],
        }
        serie = datos["serie"]
    except (KeyError, TypeError) as error:
        raise ErrorAPI(f"Respuesta con formato inesperado: falta {error}") from error

    filas = []
    for punto in serie:
        fecha, valor = punto.get("fecha"), punto.get("valor")
        if not fecha or valor is None:
            continue
        try:
            filas.append((meta["codigo"], str(fecha)[:10], float(valor)))
        except (TypeError, ValueError):
            continue
    return meta, filas
