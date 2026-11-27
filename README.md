# Diagnóstico del consumo eléctrico con lógica difusa

Aplicación que pronostica con **Chronos-Bolt Tiny** el consumo agregado de los electrodomésticos
(`Appliances`, Wh por intervalo de 10 min) para los siguientes 10 minutos, lo compara con el
consumo habitual, calcula una **prioridad de verificación** con un sistema difuso **Sugeno de orden
cero** y sugiere acciones de ahorro respaldadas por publicaciones de la **CFE**.

Repositorio: https://github.com/JadeSof/diagnostico-consumo-electrico-difuso

El reporte completo está en [REPORTE.md](REPORTE.md).

```powershell
git clone https://github.com/JadeSof/diagnostico-consumo-electrico-difuso.git
```

## Datos y modelo

| Recurso | Enlace |
| --- | --- |
| Modelo Chronos-Bolt Tiny | https://huggingface.co/amazon/chronos-bolt-tiny |
| Datos (partición `train`, columnas `date` y `Appliances`) | https://huggingface.co/datasets/hoangbang/smart-home-energy-prediction |
| Ficha original UCI | https://archive.ics.uci.edu/dataset/374/appliances-energy-prediction |
| CFE · Somos más que ahorro | https://app.cfe.mx/Libros/LIBRO_Somos_mas_que_ahorro.pdf |
| CFE · ¡Y se hizo la luz! | https://app.cfe.mx/Libros/LIBRO_se_hizo_la_luz.pdf |

El archivo `datos/train.parquet` se descarga automáticamente la primera vez; el modelo se descarga
de Hugging Face y se ejecuta localmente en CPU.

## Instalación (Python 3.12)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Uso

Pronóstico desde un corte del histórico (muestra P10/P50/P90, referencia, prioridad, reglas y, al
final, la lectura real y el error):

```powershell
.venv\Scripts\python app.py historico --corte "2016-04-15 18:40" --traza
```

Agregar datos de los aparatos desde un JSON o pidiéndolos uno por uno:

```powershell
.venv\Scripts\python app.py historico --corte "2016-04-15 18:40" --hechos ejemplos\hechos_c2.json
```

```powershell
.venv\Scripts\python app.py historico --corte "2016-04-15 18:40" --preguntar
```

Evaluar el sistema difuso con valores directos (pruebas controladas):

```powershell
.venv\Scripts\python app.py manual --p10 96 --p50 120 --p90 144 --referencia 80 --hechos ejemplos\hechos_c2.json --traza
```

Ejecutar todas las pruebas (H1–H3, C1–C6) y regenerar la evidencia en `resultados/`:

```powershell
.venv\Scripts\python pruebas.py
```

## Estructura

```
app.py                 interfaz de línea de comandos
pruebas.py             pruebas de la sección 6 + gráficas + CSV de evidencia
src/datos.py           carga del histórico, contexto de 144 lecturas, referencia de 14 días
src/pronostico.py      Chronos-Bolt Tiny (P10, P50, P90)
src/difuso.py          funciones de pertenencia, 9 reglas Sugeno, inferencia
src/recomendaciones.py reglas de ahorro derivadas de la CFE, manejo de datos desconocidos
src/diagnostico.py     integración y mensajes para el usuario
ejemplos/              hechos de aparatos usados en C2 y C4
resultados/            evidencia de ejecución (txt, csv, png)
```

### Formato de los hechos de aparatos

```json
{
  "aire_acondicionado": {"estado": "encendido", "ocupada": false, "temperatura_ajuste": 22,
                          "dias_desde_limpieza_filtro": 20},
  "refrigerador": {"distancia_pared_cm": 6},
  "iluminacion": {"luces_encendidas": true, "ocupada": false},
  "computadora": {"encendida": true, "en_uso": false},
  "electronicos": {"conectados_sin_uso": true}
}
```

Un valor `null` o `"desconocido"` se trata como dato faltante.
