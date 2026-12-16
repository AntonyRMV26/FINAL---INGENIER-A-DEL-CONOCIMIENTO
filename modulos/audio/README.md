# Audio · Bill · Checkpoint 2

Transcribir mensajes de voz en español para que Polmar procese las solicitudes. Conservar el identificador del reporte y permitir que el operador compare audio y texto.

## Prototipo de predicción de urgencia

Este prototipo independiente transcribe un audio en español con Whisper-small y
estima `Baja`, `Media` o `Alta` con el clasificador TF-IDF incluido. **No está
integrado en SIRA** y no debe usarse para decisiones reales de emergencia.

### Ejecutar en Windows

Requiere Python 3.11; el entorno verificado usa Python `3.11.0` en Windows
con PyTorch CUDA `12.8`. Desde la raíz del repositorio:

```powershell
py -3.11 -m venv .venv-audio
.\.venv-audio\Scripts\python.exe -m pip install -r modulos\audio\requirements.txt
.\.venv-audio\Scripts\python.exe modulos\audio\src\predictor_urgencia.py --audio "C:\ruta\al\audio.wav"
```

El clasificador se carga por defecto desde
`modulos/audio/artefactos/urgencia_tfidf_53_provisional.joblib`. Se puede
especificar otro archivo con `--model-path`. Se admiten WAV y formatos que
SoundFile pueda leer; MP3/M4A requieren FFmpeg en `PATH`. El audio se convierte
a mono y se remuestrea a 16 kHz en memoria. La primera ejecución descarga
`openai/whisper-small` desde la revisión fija
`973afd24965f72e36ca33b3055d56a652f456b4d` de Hugging Face.

Para validar que el artefacto carga y que la ruta de inferencia funciona con un
transcriptor simulado, ejecuta desde la raíz:

```powershell
.\.venv-audio\Scripts\python.exe -m unittest discover -s modulos\audio\tests
```

La decodificación usa español, tarea de transcripción, `num_beams=5` y
`do_sample=false`; Whisper genera marcas de tiempo por palabra. El JSON de
salida contiene transcripción, clase, probabilidades y advertencia de revisión
humana. CPU funciona; CUDA se usa automáticamente si PyTorch la detecta.

### Reproducibilidad y alcance

`requirements.txt` fija las versiones del entorno verificado, y quedan fijadas
Python, la revisión exacta de Whisper y el SHA-256 del clasificador. El
artefacto fue ajustado con 50
etiquetas existentes y tres propuestas provisionales (ND006-001, ND009-001 y
ND010-001). La validación cruzada agrupada obtuvo macro-F1 medio `0.570` para
el baseline de 50 y `0.680` para el ampliado; la desviación estándar del
ampliado fue `0.213`. Es un resultado exploratorio sobre ejemplos ya
estudiados, no un test independiente ni una estimación de precisión en llamadas
reales. La ficha y el hash están en `artefactos/model_info.json`.

No se incluyen audios ni transcripciones fuente. Por ello, este paquete permite
reproducir la **inferencia** con el artefacto publicado, pero no reconstruir el
entrenamiento desde cero. El modelo no sustituye revisión humana y no debe
usarse para atención de emergencias. La decodificación no usa muestreo; aun
así, diferencias de CPU/GPU y del sistema de audio pueden cambiar la
transcripción. Para comparar resultados, conserva el entorno fijado y usa WAV
PCM mono de 16 kHz.

### Atribución y licencia del artefacto

Los tres segmentos externos usados como etiquetas provisionales proceden de:

- [Entrevista a Gilberto Romero en Radio Exitosa](https://radioteca.net/audio/entrevista-a-gilberto-romero-en-radio-exitosa/),
  productora Perú sin riesgo de desastres (ND006-001).
- [FM ciudad 88.5 Salto bajo el agua](https://radioteca.net/audio/fm-ciudad-885-salto-bajo-el-agua/),
  Tardes informales FM CIUDAD 88.5 (ND009-001).
- [Inundaciones en Córdoba | Daniel Vottero](https://radioteca.net/audio/inundaciones-en-cordoba-daniel-bottero/),
  ECOS Córdoba (ND010-001).

Las tres fichas indican [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.es).
El artefacto se publica bajo esa licencia, con atribución y para uso no
comercial; los tres segmentos y sus etiquetas continúan siendo provisionales.
Los audios y sus transcripciones no se redistribuyen aquí.

## Datos candidatos

- [OpenSLR 73](https://www.openslr.org/73) aporta grabaciones de español peruano y transcripciones con licencia CC BY-SA 4.0. Usar las frases leídas para evaluar reconocimiento de voz y acento.
- Preparar reportes simulados con consentimiento, transcripción manual y versiones con ruido. Incluir topónimos, cantidades, negaciones y necesidades. Separar hablantes, guiones repetidos y variantes de una grabación entre entrenamiento y prueba.

## Productos para la web

Entrada propuesta de audio normalizado a WAV mono de 16 kHz. Documentar quién convierte los formatos del navegador. Salida con transcripción, idioma, duración y avisos de calidad. Contemplar silencio y audio ilegible.

Comparar Whisper Tiny y Base multilingües ejecutados localmente. Evaluar adaptación si el corpus lo permite. Medir WER, CER, preservación de lugares, cantidades y negaciones, latencia y cambio de F1 del NLP respecto a una transcripción manual.

Incluir modelo o revisión exacta, procesador, tokenizador, idioma, parámetros de decodificación, adaptadores si existen y dependencias de audio. Seguir el [contrato de entrega compartido](../../docs/SIRA_Arquitectura_Maestra_v1.0.pdf#page=15).
