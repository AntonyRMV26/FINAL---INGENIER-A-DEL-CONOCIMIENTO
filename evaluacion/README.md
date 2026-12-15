# Piloto y límites de la evaluación

Se prepararon 24 casos ficticios para ensayar la integración. Ninguno corresponde a una emergencia real. Las frases fueron redactadas para probar rutas concretas. El patrón visual es el archivo sintético del módulo de imagen. Las posiciones y etiquetas de grupo se usan solo en una simulación. No se requieren voces ni fotografías personales para reproducir la parte ejecutada.

## Repetir el ensayo en otra base

Con los artefactos restaurados y Docker activo, ejecuta desde la raíz en PowerShell. El puerto 8001 y el proyecto `sira-ensayo` separan esta prueba del panel habitual. Cada repetición agrega reportes a su base de ensayo y actualiza las mediciones de este directorio. Guarda el resultado anterior si deseas compararlo.

```powershell
$env:SIRA_PUERTO = '8001'
docker compose -p sira-ensayo up -d --build
Invoke-RestMethod http://127.0.0.1:8001/api/v1/salud
# Cuando worker sea true, usa un Python con httpx y python-dotenv.
python evaluacion/piloto.py
docker compose -p sira-ensayo stop
Remove-Item Env:SIRA_PUERTO
```

El script usa cuatro clientes concurrentes, registra la recepción HTTP y sondea la ficha cada 150 ms. La duración final incluye la consulta. El percentil 95 corresponde al orden 19 de 20 duraciones crecientes. Este único lote no sirve para predecir la capacidad del alojamiento externo.

| Grupo | Evidencia ensayada | Alcance |
|---|---|---|
| G1 | Texto, patrón de imagen y contexto de lluvia | Cuatro casos parciales a la espera de voz |
| G2 | Cuatro reenvíos con claves conservadas | Prueba la idempotencia del registro. La asociación de dos fichas distintas se prueba en pytest |
| G3 | Texto sin fotografía, dos casos sin coordenadas | Controla que no se invente daño ni lluvia |
| G4 | Cuatro entregas parciales y petición de cierre | Exige revisión humana y rechazo del cierre |
| G5 | Cuatro guiones con negación o cantidad | Reservados para audio de Bill |
| G6 | Dos puntos de la celda y dos externos | Comprueba la cobertura y la desactivación de la influencia de lluvia |

## Evaluación independiente

1. Entrega a dos revisores por separado `escenarios.json` y una copia de `plantilla_revision.csv`. No muestres salidas del sistema. Usa códigos anónimos. Los revisores distinguen solicitudes, ofertas y recepciones, identifican grupos e indican una prioridad y acción justificables.
2. Conserva ambas anotaciones. Resuelve desacuerdos con una tercera lectura documentada. No uses estos casos para reajustar el modelo. No registres acuerdo sin dos anotaciones independientes.
3. Para el ensayo de uso, un grupo resuelve el lote A manualmente y el B con SIRA. El segundo grupo invierte el orden. Cada persona ve cada incidente una sola vez. Mide tiempo por lote, omisiones, duplicados, cierres indebidos y revisiones pendientes. La referencia humana queda fuera de la API.
4. Evalúa las detecciones comparables con F1 macro solo sobre clases con soporte. Calcula precisión y sensibilidad de pares vinculados y recuperación de prioridades P1 y P2. Para NDCG@5 se necesitan cinco incidentes o más y relevancia graduada independiente. Evita derivar la referencia de las reglas del sistema.
5. Añade la voz cuando llegue Bill y compara transcripción manual con Whisper en los mismos audios usando `modulos/texto/evaluar_audio.py`. La evaluación local real y la doble anotación de Polmar requieren datos autorizados independientes.

El archivo `resultados.json` contiene únicamente observaciones técnicas. La simulación de frases, la evaluación humana y la calidad medida sobre los conjuntos de prueba publicados son evidencias distintas.
