# Módulo de audio · Bill

Este módulo contiene un prototipo local para transcribir audio en español y
estimar urgencia, además de utilidades para evaluar el reconocimiento de voz
según el hito B9. La predicción de urgencia es experimental: **no usar para
tomar decisiones reales de emergencia**.

## Alcance y estado de los datos

El repositorio contiene código, pruebas y el artefacto pequeño del clasificador;
no contiene el corpus de audio ni los manifiestos con transcripciones. No
subas grabaciones, datos personales, transcripciones sin autorización ni pesos
grandes de modelos.

| Conjunto | Situación registrada | Límite de evaluación |
|---|---|---|
| OpenSLR 73 | Índices TSV, licencia CC BY-SA 4.0 y separación por hablante. | La voz leída no representa reportes espontáneos. Faltan CER y evaluación sistemática de cantidades, ubicaciones y negaciones. |
| 50 grabaciones controladas | Transcripciones de referencia basadas en guiones. | Consentimiento y revisión auditiva siguen pendientes; no tratarlas como verdad de referencia verificada. |
| 28 fuentes externas | 14 tienen transcripción pendiente de revisión; 14 aún no están transcritas. ND006, ND009 y ND010 tienen segmentos candidatos. | Los tres segmentos ya se usaron en el prototipo: no son una evaluación externa independiente. Verifica atribución y permisos antes de procesar o publicar. |
| BETO de Polmar | SIRA analiza transcripciones aptas o revisadas y las distingue del texto escrito. | Falta medir F1 con texto manual frente a ASR. |

Las herramientas preservan estos estados pendientes y bloquean operaciones
que requieren permisos, atribución, revisión humana o particiones sin fuga.
Los campos de procedencia están descritos en
`manifests/metadatos_corpus_schema.json`.

## Entorno e inferencia

Requiere Windows y Python 3.11. Desde la raíz del repositorio:

```powershell
py -3.11 -m venv .venv-audio
.\.venv-audio\Scripts\python.exe -m pip install -r modulos\audio\requirements-cpu.txt
```

El primer uso de Whisper descarga el checkpoint fijado en
`src/predictor_urgencia.py`; la inferencia posterior se ejecuta localmente.
FFmpeg debe estar en `PATH` para decodificar formatos como MP3 o M4A. WAV es el
formato recomendado.

Para transcribir y obtener la predicción:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\predictor_urgencia.py --audio "C:\ruta\al\audio.wav"
```

El predictor devuelve la transcripción, la clase (`Baja`, `Media` o `Alta`),
probabilidades y una advertencia de revisión humana. El artefacto
`artefactos/urgencia_tfidf_53_provisional.joblib` usa 50 etiquetas existentes
y tres etiquetas externas provisionales. Su validación cruzada es exploratoria
y no demuestra precisión en llamadas reales. Los detalles, la revisión de
Whisper y el SHA-256 están en `artefactos/model_info.json`.

## Preparación y evaluación B9

Ejecuta los comandos siguientes desde la raíz del repositorio. Los datos
necesarios deben estar disponibles localmente en `modulos\audio\data`; no se
incluyen en Git.

### Cuadernos reproducibles

- `notebooks/01_preparacion_audio.ipynb`: inventario, normalización a WAV mono
  de 16 kHz y preparación del conjunto controlado.
- `notebooks/02_transcripcion_whisper_slr73.ipynb`: preflight, partición por
  hablante y comparación Whisper Tiny/Base/Small sobre OpenSLR 73.
- `notebooks/05_transcripcion_whisper_turnos_roles.ipynb`: transcripción,
  turnos, diarización WavLM, WER y revisión humana de los 50 audios controlados.
- `notebooks/07_evaluacion_rubricas_bill.ipynb`: recorrido único de auditoría
  B9 para datos reales, métricas WER/CER, conceptos críticos, ruido, contrato
  de respuesta y evaluación comparativa pendiente con Polmar.

Si ya tienes localmente los manifiestos base y los WAV de las 50 grabaciones y
las 28 fuentes nuevas, puedes crear los manifiestos combinados:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\preparar_corpus_urgencia_78.py
```

Para transcribir fuentes con Whisper-small en CPU y reanudar desde el progreso
guardado:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\transcribir_corpus_urgencia.py --device cpu
```

La salida ASR es tentativa: escucha y corrige cada transcripción antes de
usarla para entrenar o evaluar.

### OpenSLR 73: verificar antes de descargar audio

El preflight descarga y valida primero los índices TSV (estructura, IDs,
rutas y transcripciones), sin descargar los WAV:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\preparar_openslr73.py
```

Se esperan 2.529 filas femeninas y 2.918 masculinas. Solo después de que pase
la validación, solicita explícitamente la descarga y extracción del audio:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\preparar_openslr73.py --download-audio
```

El flujo conserva la separación por hablante. Las pruebas no descargan el
corpus.

### Procedencia y particiones

Para crear copias de los manifiestos con campos de procedencia sin sobrescribir
los originales:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\preparar_manifiestos_rubrica.py
```

Las filas nuevas empiezan como `PENDIENTE`. Completa cada campo solo con
evidencia: hablante seudónimo, familia de guion, consentimiento para la
finalidad, dispositivo, condiciones acústicas, transcripción literal revisada
y partición. Los manifiestos de salida son datos locales y no deben publicarse
sin revisar permisos y licencias.

### WER, CER y conceptos críticos

`src/texto.py` normaliza minúsculas, Unicode, puntuación y números a palabras,
conservando tildes. Las referencias vacías se rechazan para evaluar silencio
por separado. `src/evaluacion_rubricas.py` calcula WER/CER y la conservación
de cantidades, ubicaciones y polaridad de proposiciones a partir de
anotaciones humanas. No infiere automáticamente conceptos de referencia.

Prepara un CSV revisado con estas columnas:

```text
id_muestra,particion,transcripcion_referencia,transcripcion_asr,conceptos_referencia_json,conceptos_asr_json
```

Los campos de conceptos son JSON; por ejemplo:

```json
{
  "cantidades": ["15 kits"],
  "ubicaciones": ["Azapampa, Chilca"],
  "proposiciones": [{"id": "necesita_agua", "polaridad": "NEGADA"}]
}
```

Evalúa con:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\evaluacion_rubricas.py --manifest modulos\audio\data\manifests\evaluacion_asr_revisada.csv
```

No publiques métricas nuevas hasta completar la transcripción y anotación
humana de las muestras evaluadas. Mantén separados los resultados de voz leída,
reportes espontáneos y variantes acústicas.

### Variantes de ruido

`src/crear_variantes_ruido.py` genera ruido gaussiano sintético reproducible
con semilla, SNR medido, hash y referencia al audio limpio. Mantiene el split
del original y bloquea la operación si faltan permisos, atribución, revisión o
separación por hablante/familia de guion. No equivale a ruido real grabado.
Consulta las opciones disponibles con:

```powershell
.\.venv-audio\Scripts\python.exe modulos\audio\src\crear_variantes_ruido.py --help
```

### Contrato de audio y Polmar

`src/contrato_audio.py` valida WAV PCM de 16 bits, mono y 16 kHz. Representa
silencio como `SIN_DATOS`/`SIN_VOZ`, audio dudoso como `REVISAR`/
`AUDIO_DUDOSO` y audio inválido como `ERROR`/`AUDIO_INVALIDO`. Los audios de
más de 30 segundos requieren revisión de los bordes de fragmento. Solo una
transcripción aceptada se adapta como texto ligado al audio y al reporte;
las correcciones humanas crean una revisión nueva.

La aplicación usa `api/voz.py` para normalizar la nota del navegador. El
trabajador carga `inferencia.py` y llama a Whisper Small con un haz en CPU.
BETO de Polmar recibe la transcripción apta o corregida como una entrada
independiente del mensaje escrito. Los resultados del cuaderno con cinco
haces no miden esta configuración. Sigue pendiente medir el cambio de F1
entre texto manual y ASR. Las salidas del cuaderno 05 con audio y fragmentos
de conversaciones se han retirado de la versión compartida.

## Pruebas

Desde la raíz del repositorio:

```powershell
.\.venv-audio\Scripts\python.exe -m unittest discover -s modulos\audio\tests
```

Las pruebas usan datos sintéticos/temporales y no descargan audios ni pesos.

## Reproducibilidad y límites pendientes

- Los requisitos de Python están fijados; el checkpoint de Whisper tiene una
  revisión fija, pero su descarga inicial requiere acceso a Hugging Face.
- El artefacto de inferencia está publicado con su SHA-256. No se publica el
  corpus ni hay todavía permisos y transcripciones revisadas suficientes para
  reconstruir un entrenamiento validado desde cero.
- No se ha completado una evaluación independiente en CPU de todos los casos
  del contrato, ni una evaluación amplia de conceptos críticos, ruido real o
  impacto sobre Polmar.
- La predicción es una ayuda experimental con revisión humana obligatoria; no
  debe usarse para priorizar o atender emergencias reales.
