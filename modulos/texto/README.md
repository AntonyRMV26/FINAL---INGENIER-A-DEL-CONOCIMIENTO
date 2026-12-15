# SIRA · Texto · Polmar

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/blob/main/modulos/texto/entrenamiento.ipynb)

El módulo procesa mensajes en español o transcripciones de audio. BETO ajustado identifica las necesidades por fragmento. Las reglas r1 asignan intención, urgencia y peligro. Por ejemplo, en «Ya recibimos agua. Falta alojamiento» se distinguen una entrega de agua y una solicitud de alojamiento. La aplicación debe conservar el identificador del reporte para evitar contar dos veces un mismo audio.

## Ejecutar en CPU

Con Python 3.12, desde `modulos/texto/`, instala las dependencias de inferencia. Estos comandos de PowerShell descargan el [paquete ONNX](https://github.com/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/releases/tag/texto-v1.0.0) y verifican su integridad antes de extraerlo.

```powershell
python -m pip install -r requirements.txt
$paquete = (Get-Content -Raw manifest.json | ConvertFrom-Json).paquete
$zip = Join-Path $env:TEMP $paquete.nombre
Invoke-WebRequest -Uri $paquete.url -OutFile $zip
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $paquete.sha256) { throw "SHA-256 incorrecto" }
Expand-Archive -LiteralPath $zip -DestinationPath artefactos -Force
python prueba.py
```

La inferencia funciona localmente. Consulta las entradas y salidas del contrato 1.0 en [ejemplos](ejemplos/). El [cuaderno](entrenamiento.ipynb) y `requirements-train.txt` documentan el entrenamiento en Colab.

## Resultados de la versión 1.0.0

| Evaluación | Casos | F1 macro de necesidades |
|---|---:|---:|
| Validación, BETO ajustado | 1 804 | 0,7747 |
| Prueba de HumSet en español | 1 381 | 0,8624 |
| Prueba local simulada | 61 | 0,8380 |

[HumSet](https://huggingface.co/datasets/nlp-thedeep/humset) contiene documentos humanitarios. En su prueba hubo ejemplos de agua, alimentos, alojamiento y salud. Abrigo, rescate y otras necesidades quedaron fuera del cálculo por falta de ejemplos positivos. [Requests and Offers](https://crisisnlp.qcri.org/requests_offers/) se consideró para exploración.

De los 333 mensajes locales, 320 proceden de plantillas y 13 de simulaciones del equipo. El aviso «REAL/anotado» de la salida original indicaba que se encontró un CSV. La columna `origen` confirma que todos eran simulados. Quedan pendientes la validación con mensajes reales consentidos, la doble anotación y la comparación con las transcripciones de Bill. Las cifras locales solo describen el ensayo.

El campo `git_entrenamiento` de [manifest.json](manifest.json) identifica [la primera publicación del cuaderno ejecutado](https://github.com/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/commit/148b4acc970d1ba0545dd2e5e8c2237f35b01d30) junto con las métricas y el SHA-256 del modelo. La sesión de Colab no registró una revisión Git previa al entrenamiento. Los identificadores de datos y de MLflow se conservan en [metricas.json](metricas.json).

## Prueba conjunta con Bill sin reentrenar

Guarda una fila por audio en `datos/prueba_audio.csv` (UTF-8). Usa un identificador anónimo, la transcripción manual de lo que se oye, la salida de Whisper y las categorías anotadas por personas. Separa las necesidades con `;`. Deja el campo vacío si no hay necesidades. Esta fila es ilustrativa.

```csv
clip_id,particion,referencia,texto_asr,necesidades
A001,prueba,"Ya recibimos agua. Falta alojamiento.","ya recibimos agua falta alojamiento",WATER:RECIBIDA;SHELTER:SOLICITA
```

Ejecuta `python evaluar_audio.py datos/prueba_audio.csv` por separado para cada versión de Whisper. Solo se usan filas de prueba. El script compara el F1 macro de categorías con soporte humano sobre los mismos audios y calcula la diferencia (Whisper menos manual). Identifica cambios de categoría o intención por clip. Una transcripción vacía cuenta como una predicción sin necesidades. Mantén los CSV y las grabaciones fuera de Git.
