# Informe de Investigación · SIRA (LaTeX IEEE Conference)

Esta carpeta contiene la fuente completa del informe final del proyecto **SIRA** en formato oficial **IEEE Conference** (`IEEEtran`, doble columna) con referencias en **APA 7.ª edición**, siguiendo la estructura de 9 secciones de la consigna del curso *Ingeniería del Conocimiento (IS056B, 2026-II)*.

## Contenido

- `main.tex` — Documento LaTeX completo actualizado con las **cuatro modalidades** (Imagen, Texto, Audio/Whisper y Serie Temporal), motor de reglas `r1`/`r1.2`, resultados experimentales, despliegue Docker/OpenAPI/Cloudflare y trazabilidad MLOps.
- `figuras/arquitectura_sira.png` — Diagrama de arquitectura multimodal v1.0.
- `figuras/resultados_modulos.png` — Gráfica comparativa de los cuatro módulos.
- `figuras/panel.png`, `figuras/turno.png`, `figuras/api.png` — Capturas de la aplicación web y la API OpenAPI.

## Cómo compilar en Overleaf

1. Crea un proyecto nuevo en [Overleaf](https://www.overleaf.com/) (o abre el proyecto compartido del grupo).
2. Sube `main.tex` en la raíz del proyecto y la carpeta `figuras/` con las cinco imágenes PNG.
3. Selecciona el compilador **pdfLaTeX** (opción predeterminada en Overleaf) y pulsa **Recompile**.
4. Descarga el PDF resultante y verifica que el enlace de lectura para el docente apunte al proyecto actualizado.
