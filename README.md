# SIRA · Huancayo

Prototipo académico de revisión de incidentes. La aplicación recibe reportes escritos y fotografías, estima necesidades y daño visible y muestra el contexto histórico de lluvia. El operador registra sus decisiones con un motivo. No se atienden emergencias reales.

## Iniciar en Windows

1. Instala Python 3.12 y abre Docker Desktop con contenedores Linux.
2. Descarga la rama `main` desde **Code → Download ZIP** y extrae la carpeta, o clona el repositorio. Si ya tienes una copia, actualízala con `git pull --ff-only` desde `main`.
3. Abre **Iniciar SIRA.cmd** desde la raíz o ejecuta `python infra/sira.py`. La primera ejecución descarga los tres modelos de las Releases, verifica su integridad y construye los servicios. No necesitas entrenar en Colab.
4. Pulsa **Cargar simulación** para analizar ocho reportes ficticios. En **Análisis** puedes comprobar las versiones de los modelos. La integración de voz está pendiente.

Cada instalación tiene su propia base de datos. Los enlaces siguientes funcionan en el equipo donde se inició SIRA. El lanzador abre el panel con un código de un solo uso. Para ingresar manualmente usa la clave `SIRA_CLAVE` del archivo privado `.env` generado en la raíz. Consérvalo mientras exista la base de datos. Tras actualizar el código usa `python infra/sira.py --compilar`.

| Acceso local | Uso |
| --- | --- |
| [Panel del operador](http://127.0.0.1:8000/) | Filtrar casos, abrir fichas, revisar evidencias y descargar informes |
| [Reporte ciudadano](http://127.0.0.1:8000/reportar) | Enviar texto o foto y consultar el acuse en la pestaña |
| [OpenAPI](http://127.0.0.1:8000/docs) | Probar los contratos HTTP |
| [Salud](http://127.0.0.1:8000/api/v1/salud) | Comprobar la API y el proceso de análisis |

La aplicación se sirve en la dirección local de la laptop. La cartografía de [OpenStreetMap](https://www.openstreetmap.org/copyright) necesita Internet. La lista y los modelos trabajan con datos locales.

## Ensayo de defensa

1. Comprueba los modelos en **Análisis**. Selecciona **Revisión inmediata** y abre un marcador rojo. Explica la regla R01 y los factores pendientes.
2. Abre **Nuevo reporte**. Prueba «Ya recibimos agua. Falta alojamiento». Marca un punto de Huancayo y adjunta una foto autorizada. Para ensayar la carga de imágenes sirve el patrón sintético de `modulos/imagen/ejemplos/patron.png`.
3. Vuelve al panel. Comprueba que recibir agua y pedir alojamiento son intenciones diferentes. Inicia la revisión, registra un motivo y contrasta el PDF original con el de la nueva revisión.
4. Para registrar atención, confirma el incidente, verifica una necesidad y anota grupo, cantidad y unidad. Una entrega requiere una referencia única y debe respetar el saldo. No se permite cerrar el caso con tareas o necesidades activas.

**Enlace temporal opcional.** Trabaja solo con datos ficticios. Abre `Enlace de defensa.cmd` y escribe `PUBLICAR` cuando quieras exponer el formulario. Cloudflare mostrará una dirección de `trycloudflare.com`. Comparte la URL con el sufijo `/reportar`. El panel requiere clave. Prueba el enlace desde otra red. La laptop debe seguir encendida. Cierra el túnel con Ctrl+C.

## Componentes y límites

- React, Vite, TypeScript, Tailwind, Leaflet y Recharts. FastAPI sirve la web y la API bajo el mismo origen. PostgreSQL y PostGIS guardan puntos, trabajos y revisiones. El proceso de CPU usa una cola persistente. La base y las fotos viven en volúmenes de Docker.
- [Texto](modulos/texto/) e [imagen](modulos/imagen/) se ejecutan en CPU. La API acepta JPEG o PNG de hasta 8 MiB y 20 megapíxeles. Guarda una copia normalizada en JPEG sin metadatos. El corpus local de texto es simulado.
- [Serie temporal](modulos/serie_temporal/) reproduce el corte de ERA5 del 9 de noviembre de 2025 a las 12:00 de Lima. Solo los puntos de la celda del piloto reciben la estimación de seis horas. La lluvia no influye en la prioridad. La espera de los ejemplos queda fijada al corte y la de los envíos nuevos empieza en cero.
- [Audio](modulos/audio/) incluye un clasificador experimental de urgencia ejecutable por separado; su integración en SIRA y su evaluación externa siguen pendientes.
- Cada reporte inicia su propia ficha. R04 muestra coincidencias cercanas por ubicación, tiempo y vocabulario. El operador decide si las une. Al separar se recuperan las necesidades, tareas y movimientos de la fuente original. Las sugerencias tienen un radio de 500 metros y vocabulario de demostración.

## Trabajo por turnos

El acceso del lanzador corresponde a Antony, supervisor local. En **Equipo** puede crear y desactivar cuentas individuales y reasignar tareas. Cada clave nueva se muestra una vez. El operador puede tomar una tarea libre, iniciar las propias y resolverlas. Los plazos de las tareas usan la hora real de Lima. R10 marca vencimientos mientras se consulta la bandeja. En **Seguimiento** se ven los saldos por grupo, sin mezclar artículos ni unidades.

Para corregir una cantidad utiliza **Revertir entrega** y escoge la referencia original. Una reversión no puede superar la entrega neta. El motivo, el usuario y la revisión de cada acción quedan registrados. En la ficha se pueden corregir ubicación, daño, urgencia y necesidades. Los valores automáticos siguen visibles. El reportante puede añadir una aclaración con el comprobante de la pestaña.

Los endpoints de tareas, necesidades y atenciones usan el UUID de la ficha en la ruta y la clave del elemento en el campo `codigo`. En reintentos conserva el mismo UUID de `operacion` y el mismo contenido. El listado de incidentes excluye las fuentes ya vinculadas.

## Evaluación

Consulta el [ensayo técnico y el protocolo de revisión](evaluacion/README.md). Las pruebas con datos simulados no constituyen una evaluación humana.

## Operación

Usa `docker compose ps` y `docker compose logs --tail 30 api worker`. Para detener la aplicación conservando datos ejecuta `python infra/sira.py --detener`. Evita borrar los volúmenes del proyecto `sira`.

Las pruebas de `tests/test_sira.py` usan Python 3.12, las dependencias de la API y de los tres módulos, pytest, httpx, los pesos restaurados y una base PostgreSQL con PostGIS de ensayo. El destino nativo por defecto es `127.0.0.1:55432`, base y usuario `sira`. Cada prueba de integración usa un esquema temporal. Ejecuta `python -m pytest -q tests`.
