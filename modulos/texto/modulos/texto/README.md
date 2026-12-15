# Módulo texto · SIRA (Polmar)

**Objetivo.** Dado un texto en español (mensaje escrito o transcripción), devuelve necesidades por fragmento (`WATER`, `FOOD`, `SHELTER`, `CLOTHING`, `HEALTH`, `RESCUE`, `OTHER`), intención (`SOLICITA`, `OFRECE`, `RECIBIDA`, `NIEGA`, `INCIERTA`), urgencia y mención de peligro, bajo el contrato 1.0.

**Arquitectura.** Necesidad = BETO (`dccuchile/bert-base-spanish-wwm-cased`) ajustado, exportado a ONNX. Intención, urgencia y peligro = reglas versionadas (`r1`) en `inferencia.py`.

**Datos y licencias.** HumSet (filtrado `es`; Apache 2.0 según su ficha), QCRI Requests and Offers (CC BY-NC-SA 4.0, solo exploración), corpus local simulado (ver `datos/corpus_local.csv`, columna `origen`). <completar fechas, hashes, conteos y filtros>

**Ejecutar.** Python 3.12. `pip install -r requirements.txt`; descargar el paquete indicado en `manifest.json` y extraerlo en `artefactos/`; luego `python prueba.py`.

**Variables.** Ninguna. Inferencia 100 % local en CPU; no usa APIs externas de IA.

**Limitaciones.** Ver `metricas.json` → `limitaciones`. Resultados medidos únicamente donde `metricas.json` los reporta; todo lo demás es hipótesis.

**Versión entregada.** 1.0.0 · reglas r1 · contrato 1.0
