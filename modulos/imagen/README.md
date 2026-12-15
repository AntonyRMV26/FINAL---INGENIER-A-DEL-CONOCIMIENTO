# SIRA · Módulo de imagen (v1.0.0)

[![Abrir en Google Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/blob/main/modulos/imagen/entrenamiento.ipynb)

[Cuaderno con resultados](entrenamiento.ipynb) · [Descargar modelo ONNX](https://github.com/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/releases/download/imagen-v1.0.0/imagen-v1.0.0.zip)

Clasifica el daño visible en fotos terrestres: `LEVE`, `POCO_O_NULO`, `SEVERO` (orden de salida de la red).

**Entrenamiento completado en Colab.** En 46 456 fotos de entrenamiento y 6 121 de validación se compararon una CNN propia, EfficientNetB0 congelada y dos ajustes finos. Ganó `I2-lr5e-05` con F1 macro de validación de 0,6565. En las 15 651 fotos de prueba obtuvo F1 macro de 0,6493, exactitud de 77,49 % y sensibilidad de 68,81 % en SEVERO. De 3 895 fotos severas, 273 se clasificaron como POCO_O_NULO. Ver [métricas](metricas.json).

La ejecución original guardó el modelo y evaluó Keras antes de detenerse en la comprobación ONNX. Se retiraron dos entradas de normalización que carecían de consumidores en el grafo. La comparación local con `ganador.keras` sobre 66 imágenes del visor de MEDIC identificadas por ruta en prueba dio cero cambios de clase y una diferencia máxima de 0,00000746 en las puntuaciones. El visor entrega imágenes recodificadas. La comparación usa los mismos tensores para ambos motores y es independiente de las métricas de Colab.

## 1. Entrenar (Colab)
Para reproducir esta versión, abrir el cuaderno en Colab con GPU T4 y `MODO = "COMPLETO"`. El modo `CORTO` reduce el entrenamiento. Ambos descargan unos 11 GB. Se conservan las gráficas y métricas originales de las secciones 01–08. La sección 09 incorpora la corrección del grafo ONNX. Las galerías de fotografías se generan solo al ejecutar sus celdas. Usar una carpeta limpia para que una ejecución nueva tenga sus propios artefactos y ejemplos.

## 2. Colocar los pesos en `artefactos/`
Desde `modulos/imagen/`, en una copia limpia, ejecutar en PowerShell con Python 3.12. Los ejemplos incluyen un patrón sintético para comprobar el contrato y un archivo dañado.

```powershell
$m = Get-Content -Raw -Encoding UTF8 manifest.json | ConvertFrom-Json
$zip = Join-Path $env:TEMP $m.paquete.nombre
Invoke-WebRequest -Uri $m.paquete.url -OutFile $zip
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $m.paquete.sha256) { throw "SHA-256 incorrecto" }
Expand-Archive -LiteralPath $zip -DestinationPath artefactos
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe prueba.py
```

## 3. Probar e inferir (sin red)
```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\
python prueba.py
python inferencia.py ruta/a/foto.jpg
```

## 4. Distribución
La [Release de imagen](https://github.com/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/releases/tag/imagen-v1.0.0) contiene el modelo, la configuración visual y las etiquetas. El manifiesto identifica el código original de entrenamiento y el SHA-256 del ZIP corregido. Los respaldos de Colab y las galerías de terceros se conservan localmente.

## Contrato
| Situación | estado | aviso |
|---|---|---|
| score máximo ≥ 0.5 y lado menor ≥ 32 px | OK | — |
| score máximo < 0.5 o lado menor < 32 px | REVISAR (severidad `null`, `DUDOSA`) | EVIDENCIA_INSUFICIENTE |
| archivo dañado, formato distinto de JPEG/PNG, > 8 MiB o > 20 MP | ERROR | IMAGEN_INVALIDA |
| sin ruta | SIN_DATOS | RUTA_NO_PROPORCIONADA |
| fallo del modelo | ERROR | FALLO_INFERENCIA |

## Datos y licencia
QCRI/MEDIC, revisión `bc2e6f3c99f511ce89055cad5a661c69e43ec6de`, CC BY-NC-SA 4.0 (no comercial). Alam et al. (2023), *Neural Computing and Applications*, 35(3), 2609–2632.

## Limitaciones
Sin validación con fotos peruanas; no detecta fotos fuera de dominio; duplicados solo por huella idéntica; no evalúa daño estructural.
La semilla fija da repetibilidad en el mismo hardware y versiones; entre GPUs distintas puede haber diferencias.
