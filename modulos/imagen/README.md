# SIRA · Módulo de imagen (v1.0.0)
Clasifica el daño visible en fotos terrestres: `LEVE`, `POCO_O_NULO`, `SEVERO` (orden de salida de la red).

**Estado:** el código se probó con datos sintéticos en CPU. El entrenamiento con MEDIC está **pendiente**; no hay métricas reales todavía.

## 1. Entrenar (Colab)
1. Subir `entrenamiento.ipynb`, elegir GPU T4 y «Ejecutar todo». El notebook crea su propio `inferencia.py`.
2. Para un ensayo previo, ejecutar antes `import os; os.environ["SIRA_MODO"]="corto"` (o `"sintetico"`, sin descargas).
3. El modo completo descarga unos 11 GB. Si Colab se desconecta, vuelve a ejecutar (la caché sobrevive solo en el mismo runtime).
4. Descarga: `imagen-v1.0.0.zip`, `manifest.json`, `metricas.json`, `entrega_imagen.zip`, `respaldo_imagen.zip` (ejemplos) y `mlflow.db`.

## 2. Colocar los pesos en `artefactos/`
```bash
mkdir -p artefactos && unzip imagen-v1.0.0.zip -d artefactos
unzip respaldo_imagen.zip        # crea ejemplos/
```
En PowerShell: `Expand-Archive imagen-v1.0.0.zip -DestinationPath artefactos`.
Reemplaza `manifest.json` y `metricas.json` de esta carpeta por los generados.

## 3. Probar e inferir (sin red)
```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\
python prueba.py
python inferencia.py ruta/a/foto.jpg
```

## 4. Publicar
Release `imagen-v1.0.0` con el ZIP; copiar su URL estable a `manifest.json` (SIRA p. 18 y 61). No subir `artefactos/` a Git.
Antes de subir `ejemplos/foto_01.jpg`, revisar que no muestre rostros ni direcciones.

## Contrato
| Situación | estado | aviso |
|---|---|---|
| score máximo ≥ 0.5 | OK | — |
| score máximo < 0.5 | REVISAR (severidad `null`, `DUDOSA`) | EVIDENCIA_INSUFICIENTE |
| archivo dañado, formato distinto de JPEG/PNG, > 8 MiB o > 20 MP | ERROR | IMAGEN_INVALIDA |
| sin ruta | SIN_DATOS | RUTA_NO_PROPORCIONADA |
| fallo del modelo | ERROR | FALLO_INFERENCIA |

## Datos y licencia
QCRI/MEDIC, revisión `bc2e6f3c99f511ce89055cad5a661c69e43ec6de`, CC BY-NC-SA 4.0 (no comercial). Alam et al. (2023), *Neural Computing and Applications*, 35(3), 2609–2632.

## Limitaciones
Sin validación con fotos peruanas; no detecta fotos fuera de dominio; duplicados solo por huella idéntica; no evalúa daño estructural.
La semilla fija da repetibilidad en el mismo hardware y versiones; entre GPUs distintas puede haber diferencias.
