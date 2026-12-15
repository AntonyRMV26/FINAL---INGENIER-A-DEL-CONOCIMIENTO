# SIRA · Serie temporal · Antony

[![Abrir en Google Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/blob/main/modulos/serie_temporal/entrenamiento.ipynb)

[Cuaderno ejecutado](entrenamiento.ipynb) · [Reporte de resultados](Resultados_SIRA_serie_temporal.pdf) · [Métricas completas](metricas.json)

La GRU de 48 horas estima la precipitación de las seis horas siguientes en la celda de Huancayo. La versión 1.0.0 funciona en CPU con el contrato 1.0 y reproduce cortes históricos. El cuaderno incluye las salidas, las tablas y las gráficas. Para leerlas basta con abrir el archivo.

## Resultados de 2025

| Método | MAE (mm) | RMSE (mm) | Aciertos sobre 298 ventanas altas | Falsas señales |
|---|---:|---:|---:|---:|
| Cero | 1,235 | 2,049 | 0 | 0 |
| Persistencia | 1,204 | 1,827 | 40 | 258 |
| Mediana por mes y hora | 0,746 | 1,280 | 0 | 0 |
| GRU de 48 h | 0,549 | 0,974 | 27 | 21 |

El umbral experimental de 5,4 mm procede del percentil 95 de acumulados positivos de entrenamiento. La red omitió 271 de las 298 ventanas altas. Por eso el campo `influencia_prioridad` es falso en la configuración. El integrador debe respetarlo al calcular M y R08. Cuando la lluvia es pertinente, mantener el factor como desconocido. En incidentes sin exposición relevante puede excluirse según las reglas del piloto. Los cortes solapados pueden pertenecer a un mismo episodio.

## Probar la entrega en CPU

Desde `modulos/serie_temporal/`, con Python 3.12, ejecutar en PowerShell en una copia limpia. El [paquete de inferencia](https://github.com/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/releases/tag/serie_temporal-v1.0.0) contiene modelo, escalador y configuración. Si el ZIP ya está junto al manifiesto se puede trabajar sin descargarlo otra vez.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$m = Get-Content -Raw -Encoding UTF8 manifest.json | ConvertFrom-Json
$zip = $m.paquete.nombre
if (!(Test-Path -LiteralPath $zip)) { Invoke-WebRequest -Uri $m.paquete.url -OutFile $zip }
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $m.paquete.sha256) { throw "SHA-256 incorrecto" }
Expand-Archive -LiteralPath $zip -DestinationPath artefactos
.\.venv\Scripts\python.exe prueba.py
```

Comprobado en Windows con Python 3.12.10, NumPy 2.5.5 y ONNX Runtime 1.32.0 en una carpeta temporal limpia. La prueba del 9 de noviembre de 2025 a las 12 h de Lima da 3,9401 mm. ERA5 registra 4,8 mm en las seis horas posteriores. La predicción se compara con tolerancia absoluta 0,0001 mm y relativa 0,00001. El ejemplo incluye casos de ventana incompleta, columnas permutadas, hora inválida y zona externa.

## Reproducir el experimento

- Pulsar el botón de Colab al principio de esta página o del cuaderno. Una CPU es suficiente.
- Elegir `CORTO` para comprobar el flujo o `COMPLETO` para entrenar las seis redes. Ejecutar todas las celdas. El modo corto guarda el ensayo en `checkpoints/ensayo/`. Para obtener un entrenamiento nuevo usar una copia limpia sin checkpoints. Los resultados pueden variar según hardware y versiones.
- En local, instalar `requirements-train.txt` en un entorno separado. El entrenamiento original usó Python 3.14.3 y PyTorch para CPU. Los seis entrenamientos sumaron aproximadamente 3,6 minutos en un Intel Core i7-13620H. La evaluación final recuperó los pesos de estos entrenamientos. El cuaderno instala en Colab los complementos que faltan sobre el entorno científico base.
- Usar `mlflow ui --backend-store-uri sqlite:///mlflow.db` en el equipo del entrenamiento. [Experimentos](experimentos.json) conserva los nueve identificadores y los historiales sin necesidad de abrir MLflow. [Manifiesto](manifest.json) vincula el paquete con el código de entrenamiento, las observaciones y la ejecución elegida. El identificador de datos excluye la duración de la respuesta HTTP.

## Procedencia y particiones

- [Open-Meteo Archive, ERA5 para Huancayo](https://archive-api.open-meteo.com/v1/archive?latitude=-12.0654&longitude=-75.2049&start_date=2018-01-01&end_date=2025-12-31&hourly=temperature_2m%2Crelative_humidity_2m%2Cpressure_msl%2Cprecipitation&timezone=America%2FLima&models=era5). ERA5 de ECMWF/Copernicus vía [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api), [CC BY 4.0](https://open-meteo.com/en/licence). Consulta del 14 de diciembre de 2026. Se solicitaron −12,0654 y −75,2049. La celda devuelta tiene centro en −12,00 y −75,25, con resolución aproximada de 25 km. El archivo se conserva en `datos/era5.json` al ejecutar. Su desfase de publicación limita el uso al escenario histórico.
- [Estación LAMAR de Huayao, IGP](https://www.datosabiertos.gob.pe/dataset/estaci%C3%B3n-meteorol%C3%B3gica-autom%C3%A1tica-para-variables-atmosf%C3%A9ricas-de-lamar-jun%C3%ADn-per%C3%BA-instituto). EMA 2018–2025, versión 2.0 del 26 de mayo de 2026, Open Data Commons Attribution License. Para reproducir la auditoría opcional, colocar `IGP_EstacionEMA_data_2018_2025.csv` junto al cuaderno. Se contaron 700 horas incompletas en 70 128 registros, con presión local y huso horario pendiente de confirmar. Se excluyó esta fuente del entrenamiento.
- ERA5 contiene 70 128 horas continuas y completas. Usamos 52 507 cortes de 2018–2023 para entrenamiento, 8 779 de 2024 para validación y 8 755 de 2025 para prueba. Se excluyeron diez objetivos que cruzaban límites entre particiones. Las medias y desviaciones se aprendieron en 2018–2023.
- La selección comparó GRU y LSTM con 24, 48 y 72 horas por MAE en validación. La GRU de 48 h logró 0,5709 mm frente a 0,5714 mm de la GRU de 72 h. La diferencia procede de una sola semilla. El conjunto de prueba se usó exclusivamente para evaluar la red elegida y las referencias.

## Integración en SIRA

Cargar una vez con `cargar_modelo(ruta_artefactos)` y llamar a `predecir(modelo, entrada)`. Tomar [el ejemplo válido](ejemplos/entrada.json) como referencia. Antes de retirar las marcas de tiempo, el cargador debe verificar 48 horas contiguas hasta el corte en America/Lima. Mantener el orden temperatura a 2 m (°C), humedad relativa (%), presión reducida al nivel del mar (hPa) y precipitación de la hora precedente (mm). El adaptador normaliza una sola vez y rechaza esquemas inválidos.

Resolver la zona en la aplicación y reutilizar el resultado por zona, corte y versión. La única zona admitida es `JUNIN_HYO_ERA5`. El resultado describe la celda, con validez limitada al corte histórico. Para una ubicación fuera de cobertura o una ventana incompleta se devuelve `SIN_DATOS` con el motivo.
