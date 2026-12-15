# Imagen · Jhordan · Checkpoint 1

[![Abrir en Google Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AntonyRMV26/FINAL---INGENIER-A-DEL-CONOCIMIENTO/blob/main/modulos/imagen/Entrenamiento_Im%C3%A1genes.ipynb)

Estimar la severidad del daño visible en fotografías terrestres posteriores a un desastre. Esta evidencia orienta la revisión de un incidente. La habitabilidad de una vivienda requiere verificación humana.

## Ejecutar en Colab

1. Abre el notebook con el botón de arriba y selecciona una GPU en **Entorno de ejecución → Cambiar tipo de entorno de ejecución**.
2. Para una primera prueba, cambia `MODO = "COMPLETO"` a `MODO = "CORTO"` en la sección **02 · Entorno** y elige **Ejecutar todo**. El modo corto reduce el número de imágenes procesadas y las épocas. La descarga inicial de MEDIC sigue siendo de unos 11 GB.

## Datos candidatos

- [MEDIC](https://crisisnlp.qcri.org/medic/) incluye etiquetas de severidad. Seleccionar las muestras con etiquetas válidas para esta tarea y verificar el balance entre clases.
- [CrisisMMD](https://huggingface.co/datasets/QCRI/CrisisMMD) relaciona imágenes con publicaciones. MEDIC incorpora material de CrisisMMD. Deduplicar antes de combinar fuentes y agrupar por evento al dividir los datos.
- Reservar fotos locales autorizadas para evaluar transferencia. Priorizar imágenes similares a las que recibiría la web. Los datos satelitales de xBD exigirían definir otra entrada visual.

## Productos para la web

Entrada propuesta de una fotografía JPEG o PNG. Salida con severidad, puntuaciones por clase y aviso de revisión para evidencia insuficiente. Conservar la semántica de las tres etiquetas originales de MEDIC, daño escaso o nulo, leve y severo, si se usa ese conjunto.

Comparar una CNN de referencia, extracción de características con base congelada y ajuste fino. Medir F1 macro, recall por clase, errores y latencia en CPU. Incluir pesos, arquitectura, orden de clases, manejo de orientación, RGB, tamaño, recorte y normalización exactos. Seguir el [contrato de entrega compartido](../../docs/SIRA_Arquitectura_Maestra_v1.0.pdf#page=15).
