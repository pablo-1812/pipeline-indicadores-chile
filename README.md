# Proyecto 2: Pipeline de indicadores económicos de Chile

> Parte de un portafolio de 3 proyectos de datos: **1** análisis de titulados de informática · **2** este pipeline · **3** [modelo de predicción del dólar](https://github.com/pablo-1812/prediccion-dolar-chile), que usa estos datos.

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/pablo-1812/pipeline-indicadores-chile/blob/main/notebooks/pipeline_indicadores.ipynb) ← recorrido paso a paso en un notebook

Un programa que cada día descarga el dólar, la UF, la UTM, el IPC y el euro desde una API pública, los guarda en una base de datos SQLite y los muestra en un dashboard. Corre solo con GitHub Actions: nadie lo ejecuta a mano.

**Pregunta que responde el dashboard:** ¿cómo se han movido estos indicadores, qué tan volátiles son y cómo se comparan entre sí?

## Cómo funciona

```
mindicador.cl (API)
      │  una vez al día, GitHub Actions
      ▼
actualizar.py ──► data/indicadores.db  (SQLite: historia completa)
      │            data/valores.csv     (misma información, legible en GitHub)
      ▼
app.py (Streamlit) ──► gráficos, variación, volatilidad y comparación base 100
```

| Pieza | Qué hace |
|---|---|
| `indicadores/api.py` | Pide los datos a la API y los valida. Los puntos sin fecha o sin valor numérico se descartan. |
| `indicadores/db.py` | Esquema SQLite y carga **idempotente**: ejecutar dos veces el mismo día no duplica nada. |
| `indicadores/analisis.py` | Variación, volatilidad, comparación base 100 y correlación de variaciones. |
| `actualizar.py` | Script que une todo. Si un indicador falla, sigue con los demás y termina con error para que la Action avise. |
| `app.py` | Dashboard en Streamlit. |
| `.github/workflows/actualizar.yml` | Ejecuta `actualizar.py` cada día y guarda los datos nuevos en el repositorio. |
| `notebooks/` | `pipeline_indicadores.ipynb`: recorrido paso a paso, para abrir en Colab. |
| `tests/` | 17 pruebas con una API simulada (no usan internet). |

## Datos

- **Fuente:** [mindicador.cl](https://mindicador.cl), servicio abierto que publica indicadores económicos de Chile con datos del Banco Central. Antes de usar estos datos para decisiones financieras, verifica el valor en la fuente original.
- **Indicadores:** dólar observado, UF, UTM, IPC y euro.
- **Base de datos:** tres tablas: `indicadores` (catálogo), `valores` (indicador, fecha, valor; clave primaria compuesta) y `ejecuciones` (registro de cada carga, con su estado).

## Cómo ejecutarlo

```bash
pip install -r requirements.txt

# 1. Carga histórica (una sola vez) y datos recientes
python actualizar.py --anios 2023 2024 2025 2026
python actualizar.py

# 2. Dashboard
streamlit run app.py

# 3. Pruebas
pip install -r requirements-dev.txt
pytest
```

Para que se actualice solo: sube el repositorio a GitHub con la carpeta `data/` ya cargada y activa los workflows en la pestaña **Actions**. También puedes lanzarlo a mano con **Run workflow**.

## Decisiones de diseño

- **SQLite y no un archivo suelto:** permite consultas en SQL, claves primarias que impiden duplicados y una tabla de ejecuciones para vigilar el pipeline.
- **Carga idempotente (`INSERT … ON CONFLICT DO UPDATE`):** si la fuente corrige un valor, se actualiza; si se repite la carga, no pasa nada.
- **CSV exportado además de la base:** un `.db` binario no se puede revisar en GitHub; el CSV sí muestra qué cambió en cada commit.
- **Un indicador que falla no frena a los demás,** pero el script termina con código 1, así la Action queda en rojo y se nota.
- **Correlación sobre variaciones, no sobre niveles:** dos series que suben con el tiempo siempre parecen correlacionadas en niveles aunque no tengan relación.

## Limitaciones

- Depende de un servicio gratuito de terceros: si deja de funcionar, el pipeline falla (queda registrado en `ejecuciones`).
- El dólar y otros indicadores no tienen datos en fines de semana ni feriados; una "variación diaria" de un lunes compara contra el viernes anterior.
- GitHub puede pausar los workflows programados si el repositorio pasa 60 días sin actividad; se reactivan desde la pestaña Actions.
- La base crece con cada commit diario. Para cinco indicadores es pequeña, pero no escalaría a cientos de series.
- El dashboard no hace predicciones; eso se explora en el proyecto de modelo predictivo.

## Próximos pasos

- Agregar alertas cuando el dólar se mueva más de un umbral en un día.
- Sumar otras fuentes (por ejemplo, el precio del cobre) y compararlas.
