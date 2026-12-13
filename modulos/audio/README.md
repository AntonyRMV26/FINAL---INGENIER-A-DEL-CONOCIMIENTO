# Audio · Bill · Checkpoint 2

Transcribir mensajes de voz en español para que Polmar procese las solicitudes. Conservar el identificador del reporte y permitir que el operador compare audio y texto.

## Datos candidatos

- [OpenSLR 73](https://www.openslr.org/73) aporta grabaciones de español peruano y transcripciones con licencia CC BY-SA 4.0. Usar las frases leídas para evaluar reconocimiento de voz y acento.
- Preparar reportes simulados con consentimiento, transcripción manual y versiones con ruido. Incluir topónimos, cantidades, negaciones y necesidades. Separar hablantes, guiones repetidos y variantes de una grabación entre entrenamiento y prueba.

## Productos para la web

Entrada propuesta de audio normalizado a WAV mono de 16 kHz. Documentar quién convierte los formatos del navegador. Salida con transcripción, idioma, duración y avisos de calidad. Contemplar silencio y audio ilegible.

Comparar Whisper Tiny y Base multilingües ejecutados localmente. Evaluar adaptación si el corpus lo permite. Medir WER, CER, preservación de lugares, cantidades y negaciones, latencia y cambio de F1 del NLP respecto a una transcripción manual.

Incluir modelo o revisión exacta, procesador, tokenizador, idioma, parámetros de decodificación, adaptadores si existen y dependencias de audio. Seguir el [contrato de entrega compartido](../../docs/SIRA_Arquitectura_Maestra_v1.0.pdf#page=15).
