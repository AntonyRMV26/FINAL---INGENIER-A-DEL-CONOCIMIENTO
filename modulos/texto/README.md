# Texto · Polmar · Checkpoint 2

Detectar qué se solicita y con qué urgencia. Procesar tanto el mensaje escrito como la transcripción entregada por Bill. El motor conservará la referencia al reporte original para evitar contar dos veces el mismo audio.

## Datos candidatos

- [HumSet](https://huggingface.co/datasets/nlp-thedeep/humset) contiene fragmentos de documentos humanitarios en español y etiquetas de sectores. Revisar las frecuencias por sector y las diferencias con mensajes ciudadanos breves.
- [CrisisNLP Requests and Offers](https://crisisnlp.qcri.org/requests_offers/) aporta ejemplos y una taxonomía de solicitudes y ofertas. Comprobar idioma, origen y licencia de cada subconjunto.
- Reservar mensajes peruanos anotados para evaluar el vocabulario local. Verificar si existen etiquetas de urgencia e intención. Si faltan, acordar una guía de anotación y revisar los desacuerdos antes de entrenar.

## Productos para la web

Entrada propuesta de texto en español. Salida con necesidades multietiqueta, urgencia, intención y puntuaciones disponibles. Categorías candidatas: agua y saneamiento, alimentos, alojamiento, abrigo, salud, rescate y otras. Distinguir «necesitamos agua», «ofrecemos agua» y «ya recibimos agua». Mantener cada necesidad vinculada a su intención cuando el mensaje incluya varias.

Comparar TF-IDF y regresión logística con BERT ajustado. Separar eventos y mensajes repetidos entre particiones. Reportar F1 macro, resultados por categoría y pérdida de rendimiento al usar las transcripciones de Bill.

Incluir tokenizer, configuración, mapeo ordenado de etiquetas, preprocesamiento y umbrales seleccionados en validación. Seguir el [contrato de entrega compartido](../../docs/SIRA_Arquitectura_Maestra_v1.0.pdf#page=15).
