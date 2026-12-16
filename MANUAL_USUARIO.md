# Manual Detallado de Usuario · SIRA (Huancayo)

> **Aviso importante:** SIRA (*Sistema Inteligente de Revisión y Atención ante Desastres*) es un **prototipo académico de simulación** desarrollado para el curso de *Ingeniería del Conocimiento (UNCP, 2026-II)*. **No atiende ni moviliza emergencias reales.** Utilice únicamente textos, ubicaciones, fotografías y grabaciones ficticias o autorizadas.

---

## Tabla de contenidos

1. [¿Qué es SIRA y cómo funciona?](#1-qué-es-sira-y-cómo-funciona)
2. [Perfiles de acceso y direcciones de la aplicación](#2-perfiles-de-acceso-y-direcciones-de-la-aplicación)
3. [Cómo iniciar SIRA en Windows (y compartirlo en demostración)](#3-cómo-iniciar-sira-en-windows-y-compartirlo-en-demostración)
4. [Guía del Formulario Ciudadano (`/reportar`)](#4-guía-del-formulario-ciudadano-reportar)
5. [Guía del Panel de Operadores (`/`)](#5-guía-del-panel-de-operadores-)
6. [Cómo leer y operar la Ficha Detallada de un Incidente](#6-cómo-leer-y-operar-la-ficha-detallada-de-un-incidente)
7. [Entendiendo la inteligencia artificial y las reglas de SIRA](#7-entendiendo-la-inteligencia-artificial-y-las-reglas-de-sira)
8. [Seguimiento por turnos, cobertura y gestión del equipo](#8-seguimiento-por-turnos-cobertura-y-gestión-del-equipo)
9. [Análisis del escenario, informes PDF y OpenAPI](#9-análisis-del-escenario-informes-pdf-y-openapi)
10. [Solución rápida de problemas frecuentes](#10-solución-rápida-de-problemas-frecuentes)

---

## 1. ¿Qué es SIRA y cómo funciona?

SIRA ayuda a un equipo municipal simulado en **Huancayo (Valle del Mantaro)** a recibir reportes ciudadanos incompletos o mixtos —por **texto escrito**, **nota de voz**, **fotografía** y **ubicación en mapa**—, analizarlos automáticamente con **cuatro modelos de inteligencia artificial** y convertirlos en una ficha auditable con necesidades, tareas, prioridad explicable e historial de entregas.

### Principios clave para entender la página

- **La IA sugiere, el operador decide:** los resultados de los modelos nunca sustituyen la verificación humana. Las salidas automáticas se muestran por separado de las correcciones del operador.
- **Falta de evidencia ≠ ausencia de daño:** si un reporte no incluye foto, voz o ubicación, SIRA no asume «daño cero»; en su lugar calcula un **intervalo de prioridad** y marca la ficha como **PV (*Por verificar*)** cuando los datos faltantes impiden fijar una sola banda.
- **Un mismo reporte puede mezclar intenciones:** si alguien dice *«Ya recibimos agua. Falta alojamiento»*, SIRA separa ambas cláusulas para no abrir una solicitud de agua innecesaria y sí crear la solicitud de alojamiento.
- **Todo cambio exige motivo y conserva versión:** cada acción (confirmar, corregir daño, editar transcripción, entregar ayuda o revertirla) crea una nueva revisión (`v1`, `v2`, `v3`...) descargable en PDF.

### Flujo general de un reporte

```text
Reportante (/reportar)
  │  Envía texto, voz, fotografía y/o punto en el mapa
  ▼
API FastAPI (POST /api/v1/reportes)
  │  Valida tamaños, normaliza foto (JPEG sin EXIF) y audio (WAV 16 kHz mono)
  │  Devuelve folio (ej. I-010) y acuse privado (X-Acuse)
  ▼
Cola persistente (PostgreSQL / PostGIS)
  ▼
Trabajador CPU (Worker) ejecuta los 4 modelos:
  ├─ 1. Texto (BETO + reglas r1.2) ────► Necesidades, intención, urgencia y peligro
  ├─ 2. Audio (Whisper Small) ─────────► Transcripción en español ─► BETO (fuente separada)
  ├─ 3. Imagen (EfficientNetB0) ───────► Daño visible (POCO_O_NULO / LEVE / SEVERO / REVISAR)
  └─ 4. Serie temporal (GRU-48 ERA5) ──► Lluvia histórica 6 h (solo contexto; M = desconocido)
  ▼
Motor de Reglas (r1 / r1.2)
  │  Calcula intervalo [P_min, P_max], banda (P1–P4 / PV), tareas (R01–R10, VOZ) y sugerencias R04
  ▼
Panel de Operadores (/)
     Revisión, verificación, cuantificación, entregas/reversiones, unión de fichas y PDF
```

---

## 2. Perfiles de acceso y direcciones de la aplicación

| Perfil | Qué puede hacer | Dirección local |
| :--- | :--- | :--- |
| **Reportante (público)** | Enviar reportes (texto, voz, foto, mapa), consultar el estado y el resumen inicial de **su propio envío** mediante el acuse de la pestaña, y añadir una aclaración posterior. No ve fichas ajenas ni el panel operativo. | `http://127.0.0.1:8000/reportar` |
| **Operador** | Revisar incidentes, escuchar y corregir transcripciones, corregir daño/urgencia/ubicación, verificar y cuantificar necesidades, registrar y revertir entregas, unir o separar fichas, tomar/resolver sus tareas y descargar PDFs. | `http://127.0.0.1:8000/` |
| **Supervisor** | Todo lo del operador + cargar el escenario de simulación, crear/desactivar cuentas de operadores en **Equipo**, reasignar tareas a otros operadores y cancelar tareas. | `http://127.0.0.1:8000/` (acceso automático del lanzador) |
| **Desarrollador / Auditoría** | Inspeccionar contratos HTTP en OpenAPI y comprobar la salud de API, worker y los cuatro modelos. | `http://127.0.0.1:8000/docs` y `/api/v1/salud` |

---

## 3. Cómo iniciar SIRA en Windows (y compartirlo en demostración)

### Requisitos previos
1. **Python 3.12** instalado en Windows.
2. **Docker Desktop** abierto y configurado en modo **contenedores Linux**.
3. Conexión a Internet en el **primer arranque** (descarga y valida por SHA-256 los tres paquetes ONNX desde GitHub Releases y los pesos de Whisper Small desde Hugging Face; además, los mapas de OpenStreetMap requieren conexión para cargar las teselas visuales).

### Arranque normal (panel local)
1. En la carpeta raíz del proyecto, haz doble clic en **`Iniciar SIRA.cmd`** (o ejecuta `python infra/sira.py` desde la terminal).
2. Espera a que terminen de levantarse los contenedores `db`, `api` y `worker`. El lanzador abrirá automáticamente el navegador en `http://127.0.0.1:8000/` con un **código efímero de un solo uso** (no necesitas copiar contraseñas).
3. Si ingresas manualmente desde otra pestaña, utiliza la clave `SIRA_CLAVE` guardada en el archivo local `.env` (mantén ese archivo privado; nunca lo proyectes ni lo subas a Git).
4. Si la bandeja está vacía en una instalación nueva, pulsa **`Cargar simulación`** para crear y analizar automáticamente **8 incidentes ficticios** de Huancayo (corte histórico: *9 nov 2025 · 12:00 PET*).

### Detener o actualizar sin perder datos
- **Detener conservando base de datos y evidencias:** `python infra/sira.py --detener`
- **Recompilar tras actualizar el código:** `python infra/sira.py --compilar`
- **Comprobar estado de servicios:** `docker compose ps`

### Publicar enlace temporal de demostración (opcional)
Si deseas que el docente o el público envíen reportes ficticios desde su teléfono en el aula:
1. Abre **`Enlace de defensa.cmd`** y escribe **`PUBLICAR`** cuando el script solicite confirmación.
2. El sistema levanta un túnel temporal HTTPS mediante Cloudflare y un proxy inverso (`infra/publico.conf`) que **únicamente permite** `/reportar`, `/api/v1/salud`, el envío de reportes y la consulta/aclaración con acuse. El panel de operadores y el inicio de sesión quedan **bloqueados desde Internet**.
3. Comparte la URL pública terminada en `/reportar` (o proyecta el código QR generado localmente).
4. Mantén la laptop encendida, conectada a Internet y con Docker activo.
5. Al finalizar la demostración, ejecuta **`Cerrar enlace.cmd`** para apagar el túnel sin detener SIRA local.

---

## 4. Guía del Formulario Ciudadano (`/reportar`)

Al abrir `/reportar` (o pulsar **`+ Nuevo reporte`** desde el panel), verás el formulario de envío ciudadano. Puedes enviar **al menos una** de estas tres evidencias: mensaje escrito, nota de voz o fotografía (y opcionalmente ubicación).

### Paso a paso para crear un reporte

1. **¿Qué ocurrió? (Texto escrito — opcional si adjuntas voz o foto):**
   - Escribe hasta 4\,000 caracteres describiendo la situación y la ayuda necesaria.
   - *Ejemplo útil:* `Ya recibimos agua. Falta alojamiento para tres familias.`
2. **Nota de voz (opcional — hasta 60 segundos y 12 MiB):**
   - Pulsa **`Grabar`** para dictar directamente desde el micrófono (el navegador pedirá permiso; requiere acceso local `127.0.0.1` o enlace `HTTPS`). Pulsa **`Detener`** al terminar (se detiene automáticamente al llegar a 59 s).
   - O pulsa **`Adjuntar audio`** para subir un archivo en formato **WAV, MP3, WebM, M4A u OGG**.
   - Escucha la vista previa en el reproductor y marca la casilla obligatoria: **`Tengo permiso para usar esta voz en la simulación`**.
   - *Consejo:* habla en español claro y en **menos de 30 segundos** para que Whisper devuelva estado `OK` y alimente a BETO automáticamente. Grabaciones de 31–60 s o con mucho ruido quedarán en `REVISAR` para validación del operador.
3. **Adjuntar una fotografía (opcional — JPEG o PNG, hasta 8 MiB y 20 MP):**
   - Haz clic en **`Adjuntar una fotografía`** y selecciona una imagen autorizada (o el patrón sintético de prueba `modulos/imagen/ejemplos/patron.png`).
   - El sistema elimina metadatos EXIF automáticamente y almacena una copia normalizada.
   - Si te equivocaste, pulsa **`Quitar fotografía`**.
4. **Referencia de ubicación y mapa (opcionales):**
   - Escribe una referencia breve (hasta 160 caracteres), por ejemplo: `San Carlos · Av. San Carlos`.
   - Haz clic en el mapa interactivo de Huancayo para fijar las coordenadas (latitud/longitud). Si no marcas punto, el reporte igual se acepta y generará la tarea `R06` para confirmar la ubicación.
5. **Enviar:**
   - Pulsa **`Enviar reporte`**. SIRA usa una `Idempotency-Key` automática para evitar duplicados por doble clic o reintento de red.

### Pantalla de comprobante, «Ver panel de mi reporte» y aclaraciones

Tras el envío aparece la pantalla **Reporte recibido · I-XXX** junto con su identificador UUID:

- **Estado del análisis:** cambia automáticamente de `RECIBIDO` → `PROCESANDO` → `LISTO` (o `PARCIAL` si alguna modalidad quedó incompleta). Con nota de voz en CPU suele tardar entre **15 y 35 segundos**.
- **`Ver panel de mi reporte`:** al finalizar el análisis, pulsa este botón para ver un resumen **solo de tu envío original** (revisión 1): prioridad inicial (`P1`–`P4`/`PV`), aviso si se detectó peligro, solicitudes detectadas, urgencia del texto, transcripción y urgencia de la voz, daño estimado en la foto y lluvia histórica de 6 h. Este acceso está protegido por tu cabecera privada `X-Acuse` guardada en la pestaña actual.
- **Aclaración opcional:** cuando el análisis termina, puedes escribir hasta 600 caracteres en *«¿Cambió algo desde el envío?»* y pulsar **`Añadir aclaración`**. Esto llega a la ficha del operador y genera una tarea de revisión (`ACLARACIÓN` o `R07` si ya había entregas o cierre).
- **`Crear otro reporte`:** limpia el comprobante de la pestaña para registrar un nuevo caso (reemplaza el acuse actual).
- **`Volver al panel` / `Volver al panel de operador`:** regresa al panel principal en la laptop anfitriona (desde celulares externos no abre el panel por seguridad).

---

## 5. Guía del Panel de Operadores (`/`)

La barra superior tiene cuatro pestañas principales, un indicador **`Simulación`**, el botón **`+ Nuevo reporte`**, tu nombre de usuario y el botón de **Cerrar sesión**.

### Vista 1: `Panel` (Panel de incidentes)

1. **Tarjetas de resumen rápido (clicables como filtro):**
   - **Activos:** total de incidentes abiertos (excluye cerrados y descartados).
   - **Revisión inmediata (`P1`):** casos con peligro detectado o máxima prioridad.
   - **Por verificar (`PV`):** casos con factores faltantes cuyo intervalo cruza bandas.
   - **Sin ubicación:** reportes que llegaron sin punto en el mapa.
   - *Tip:* hacer clic en cualquier tarjeta filtra tanto la bandeja como el mapa; volver a hacer clic restaura *Todos los activos*.
2. **Barra de búsqueda, filtros y clima histórico:**
   - **Buscador:** filtra en tiempo real por zona/referencia, folio (`I-010`), UUID, texto escrito, transcripción de voz o nombre de necesidad (`Alojamiento`, `Agua`, etc.).
   - **Selector de filtro:** *Todos los activos*, *Más recientes*, *Con nota de voz*, niveles *P1* a *PV*, *Sin ubicación* y *Archivados* (cerrados/descartados).
   - **Indicador de lluvia histórica · 6 h:** muestra el valor estimado por la GRU para el corte del 9 nov 2025 12:00 PET (**3,94 mm**). Pasar el cursor recuerda que es un corte histórico sin efecto en la prioridad.
3. **Bandeja de revisión (izquierda) y Mapa de incidentes (derecha):**
   - La bandeja ordena automáticamente los casos por urgencia (`P1` arriba, luego mayor $P_{\max}$ y mayor tiempo de espera), o por recepción si eliges *Más recientes*.
   - Cada tarjeta muestra su etiqueta de prioridad, folio (`I-001`), referencia, extracto del texto/voz, iconos de evidencia (foto, micrófono, sin ubicación), situación actual, número de fuentes vinculadas, alerta `R10 vencida` si aplica y hora.
   - En el **Mapa de incidentes** (OpenStreetMap + Leaflet), los marcadores comparten los mismos filtros que la lista: **rojo** = `P1` (Inmediata), **ámbar** = `PV` (Por verificar), **verde petróleo** = otras bandas. Al pasar el ratón sobre una fila se resalta su marcador; hacer clic abre la ficha detallada.
   - En pantallas móviles aparecen botones **`Bandeja`** / **`Mapa`** para alternar cómodamente.

---

## 6. Cómo leer y operar la Ficha Detallada de un Incidente

Al pulsar cualquier incidente se abre el modal de ficha detallada. En su cabecera figuran el folio, la situación, el botón **`PDF`** (descarga el informe oficial de la revisión vigente) y **`X`** (cerrar).

> **Regla de oro en toda acción:** al pulsar cualquier botón de acción se abre un formulario breve que **siempre exige escribir un «Motivo de la decisión»** (mínimo 3 caracteres) antes de pulsar **`Guardar revisión`**. Esto garantiza auditoría completa.

### Secciones de la ficha y acciones disponibles

#### A. Evidencia original y ciclo de vida del incidente
Muestra el mensaje escrito original, coordenadas, reproductor de audio (si tiene nota de voz) y fotografía (si la adjuntó). Desde aquí puedes ejecutar:

- **Reevaluar urgencia** *(solo aparece en fichas antiguas si las reglas `r1.2` detectan un nuevo peligro)*: eleva la alerta a `P1` y crea tarea `R01`, conservando intacta la revisión `v1` en el historial.
- **Revisar transcripción** *(en fichas con audio detectable)*: permite escuchar el audio, editar la transcripción y hacer que BETO vuelva a analizar esa versión revisada (`t2`, `t3`...), preservando el texto original de Whisper en un bloque desplegable.
- **Corregir evaluación:** permite sobrescribir manualmente **Urgencia** (`AUTO`, `ALTA`, `MEDIA`, `BAJA`, `DESCONOCIDA`) y **Daño** (`AUTO`, `POCO_O_NULO`, `LEVE`, `SEVERO`, o **`Desconocido · imagen no evaluable`**). Seleccionar *Desconocido* excluye del cálculo de prioridad una foto ficticia, borrosa o ajena al incidente. Elegir `AUTO` restaura la estimación del modelo.
- **Editar ubicación:** corrige o completa la referencia, latitud y longitud. Al ingresar coordenadas dentro de la celda de Huancayo se enlaza el contexto de lluvia y se resuelve automáticamente la tarea `R06`.
- **Unir fichas:** vincula otra ficha activa como fuente secundaria de este incidente (mantiene su evidencia e historial, pero evita contar el caso dos veces).
- **Transiciones de situación del incidente:**
  - `Por revisar` (`PROPUESTO`) → **`Iniciar revisión`** → `En revisión` (`EN_REVISION`)
  - `En revisión` → **`Confirmar`** → `Confirmado` (`CONFIRMADO`), o **`Descartar`** (solo si no tiene entregas registradas) → `Descartado`
  - `Confirmado` → **`Dar seguimiento`** → `En seguimiento` (`SEGUIMIENTO`)
  - `Confirmado` / `En seguimiento` → **`Cerrar incidente`** → `Cerrado` (**bloqueado** mientras existan tareas sin resolver o necesidades activas sin atender/descartar)
  - `Cerrado` / `Descartado` → **`Reabrir`** → vuelve a `En revisión`
- **Ajustar prioridad:** permite fijar manualmente una banda (`P1`–`P4`/`PV`) o volver a `AUTO` (*Usar cálculo de SIRA*).

#### B. Prioridad calculada y Evidencia de los modelos
- Muestra la banda calculada, la versión de reglas de texto (`r1.2`), alerta `R01` si hubo peligro, el intervalo exacto `[P_min, P_max]` sobre 100 y los cinco factores (`Urgencia`, `Daño`, `Necesidad`, `Lluvia`, `Espera`, con `—` si un factor está pendiente).
- Debajo desglosa por separado la salida de **Texto (BETO)** con cada `(CATEGORÍA · INTENCIÓN · "fragmento")`, **Imagen (EfficientNetB0)** (incluyendo porcentajes si quedó en `REVISAR`), **GRU (lluvia histórica)** y **Audio (Whisper Small + BETO sobre voz + referencia experimental TF-IDF sin efecto en prioridad)**.

#### C. Necesidades, entregas y reversiones (Contabilidad trazable)
Cada solicitud detectada (o añadida con **`Agregar necesidad`**) recorre un flujo estricto:
1. **`DETECTADA`** → pulsa **`Verificar`** → pasa a `EN_VERIFICACION`.
2. **`EN_VERIFICACION`** → pulsa **`Confirmar cantidad`** para definir **Grupo beneficiario**, **Artículo**, **Periodo de referencia**, **Unidad** y **Cantidad** (pasa a `CONFIRMADA`), o pulsa **`Descartar solicitud`** si no aplica.
3. **`CONFIRMADA`** *(cuando el incidente está `Confirmado` o `En seguimiento`)*:
   - **`Registrar entrega`:** ingresa una **Referencia única de entrega** (ej. `ACTA-HYO-001`) y la **Cantidad** entregada (no puede superar el saldo pendiente). Al completar la cantidad total pasa automáticamente a `ATENDIDA`.
   - **`Revertir entrega`:** si hubo un error de registro, selecciona la referencia original e indica la cantidad a descontar (nunca puede superar lo entregado neto). Recalcula el saldo automáticamente.
   - **`Reevaluar`:** devuelve una necesidad a `EN_VERIFICACION` y crea la tarea `R07` para revisar la cobertura.
- SIRA prohíbe duplicar el mismo `(categoría, grupo, artículo, periodo)` dentro de una ficha y prohíbe reutilizar la misma referencia de entrega.

#### D. Tareas, Fuentes vinculadas, Coincidencias (`R04`) e Historial
- **Tareas:** cada tarea muestra su regla, descripción, estado (`PENDIENTE`, `ASIGNADA`, `EN_CURSO`, `RESUELTA`, `CANCELADA`), responsable y vencimiento en hora real de Lima (`America/Lima`). El operador puede **`Asignar`** (tomar tareas libres con fecha/hora de vencimiento), **`Iniciar tarea`** y **`Resolver`**. El supervisor además puede **`Reasignar`** y **`Cancelar tarea`**. Si vence el plazo aparece la alerta **`R10 · Plazo vencido`**.
- **Fuentes vinculadas:** muestra las fichas unidas con sus evidencias. Puedes pulsar **`Confirmar independencia`** (crea tarea `R03` de corroboración) o **`Separar ficha`** (devuelve la ficha como incidente independiente restaurando sus necesidades, tareas y movimientos originales).
- **R04 · Coincidencias para revisar:** lista reportes cercanos (≤ 500 m) con similitud $L \ge 0{,}60$ (distancia, minutos y puntaje). Puedes pulsar **`Revisar unión`** o **`Mantener separados`**.
- **Historial:** lista todas las revisiones (`v1`, `v2`, ...) con autor y motivo; **cada enlace `vN` abre el PDF exacto de esa versión histórica** para comparar antes y después de cualquier corrección.

---

## 7. Entendiendo la inteligencia artificial y las reglas de SIRA

### Fórmula de prioridad por intervalo (`r1`)

SIRA asigna pesos a cinco factores en escala de `0` a `1`:

| Factor | Símbolo | Peso | Cómo se obtiene |
| :--- | :---: | :---: | :--- |
| **Urgencia** | `U` | **30 %** | `ALTA` = 1,0 · `MEDIA` = 0,5 · `BAJA` = 0,0 (desde reglas `r1.2` sobre texto y voz, o corrección humana). Si hay peligro (`R01`), `U = 1,0`. |
| **Daño visible** | `D` | **25 %** | `SEVERO` = 1,0 · `LEVE` = 0,5 · `POCO_O_NULO` = 0,0 (desde EfficientNetB0 en estado `OK`, o corrección humana; `null` si falta foto, es dudosa o se marca `DESCONOCIDO`). |
| **Necesidad** | `N` | **20 %** | `1,0` si hay necesidad confirmada sin atención, `0,5` si ya tiene entrega parcial, `0,0` si no quedan solicitudes en un caso confirmado/cerrado; `null` mientras no esté confirmada. |
| **Lluvia histórica** | `M` | **15 %** | Actualmente siempre **`null`** (`influencia_prioridad = false`) porque la GRU detectó solo 27 de 298 ventanas de lluvia alta en 2025. Se muestra solo como contexto informativo. |
| **Espera** | `T` | **10 %** | $\min(1,\; \text{horas de espera} / 6)$. En los 8 casos simulados queda fijada al corte del 9 nov 2025; en envíos nuevos empieza en `0`. |

Con la suma ponderada conocida $K$, el peso faltante $F$ y el peso total $W=100$:
$$P_{\min} = \frac{100K}{W}, \qquad P_{\max} = \frac{100(K+F)}{W}$$

- **Bandas:** `P1` ($\ge 80$, Inmediata), `P2` ($60\text{–}79{,}9$, Alta), `P3` ($35\text{–}59{,}9$, Media), `P4` ($< 35$, Ordinaria).
- Si $P_{\min}$ y $P_{\max}$ caen en bandas diferentes, el resultado es **`PV` (*Por verificar*)**.
- Si existe peligro mencionado (**`R01`**), la prioridad pasa automáticamente a **`P1`**.

### Catálogo rápido de reglas operativas

| Código | Cuándo se activa | Qué genera en SIRA |
| :--- | :--- | :--- |
| **`R01`** | Mención de peligro vital, atrapamiento bajo escombros, agresión o pedido de socorro (`r1.2`, verificando que no esté negado). | Prioridad **`P1`** y tarea de revisión inmediata. |
| **`R02`** | Foto clasificada como `SEVERO` combinada con solicitud de `SHELTER` (Alojamiento). | Tarea para verificar daño estructural y alojamiento. |
| **`R03`** | El operador confirma que una ficha unida proviene de una fuente independiente. | Tarea para verificar el grupo beneficiario corroborado. |
| **`R04`** | Otro reporte a ≤ 500 m alcanza similitud compuesta $L \ge 0{,}60$ (≥ 0,85 sugiere vínculo). | Bloque de sugerencia para revisar unión (nunca une solo). |
| **`R05`** | Conflicto de intenciones para la misma necesidad (ej. escrito dice `SOLICITA` y voz dice `RECIBIDA`/`NIEGA`). | Tarea para contrastar el mensaje escrito con la voz/fuente. |
| **`R06`** | El reporte llegó sin coordenadas en el mapa. | Tarea para confirmar la ubicación (se resuelve al editarla). |
| **`R07`** | Aclaración tardía, nueva solicitud tras entrega o reevaluación de necesidad. | Tarea de verificación antes de reabrir o entregar más ayuda. |
| **`R08`** | *(Desactivada intencionalmente)* Alerta automática por lluvia extrema. | Deshabilitada por baja sensibilidad (9,06 %) de la GRU en extremos. |
| **`R09`** | Algún modelo devolvió `REVISAR`/`ERROR` o el punto está fuera de la celda ERA5 de Huancayo. | Tarea para revisar evidencia incompleta o fuera de cobertura. |
| **`R10`** | Se superó la fecha/hora de vencimiento (hora real de Lima) de una tarea abierta. | Etiqueta roja **`R10 · Plazo vencido`** en bandeja, seguimiento y ficha. |
| **`VOZ`** | Grabación mayor a 30 s, muy baja, saturada o con marcas temporales dudosas (`REVISAR`). | Tarea para escuchar la grabación y corregir la transcripción. |

### Límites conocidos de los modelos (para interpretar resultados con criterio)
- **Imagen:** no verifica si una foto es real, reciclada o de otro lugar; si no corresponde, usa **Corregir evaluación → Desconocido**.
- **Texto:** el corpus local fue simulado y HumSet no tuvo soporte en test para `CLOTHING`, `RESCUE` ni `OTHER`; las reglas `r1.2` son heurísticas y pueden omitir giros coloquiales o producir falsas alarmas.
- **Voz:** Whisper Small se ejecuta en CPU con `num_beams=1`; las grabaciones > 30 s requieren escucha humana obligatoria. El campo `TF-IDF experimental` es solo una referencia de laboratorio (53 muestras) y **no modifica la prioridad**.
- **Serie temporal:** representa un reanálisis histórico ERA5 de ~25 km del 9 nov 2025, no un radar meteorológico en tiempo real.

---

## 8. Seguimiento por turnos, cobertura y gestión del equipo

### Vista 2: `Seguimiento` (Tareas y cobertura)
Divide la pantalla en dos paneles operativos:
- **Izquierda — Tareas:** lista todas las tareas abiertas ordenadas por vencimiento (`R10` arriba). Incluye selector para filtrar por **Pendientes**, **Mis tareas**, **Vencidas** y **Sin asignar**. Hacer clic abre directamente la ficha correspondiente.
- **Derecha — Cobertura por grupo:** consolida todas las necesidades activas (no descartadas) mostrando grupo beneficiario, artículo, entregado vs. demandado, saldo pendiente y una barra de progreso visual, sin mezclar artículos ni unidades distintas.

### Vista 4: `Equipo` (Equipo de operaciones)
- Muestra tu cuenta actual y tu rol (**Supervisor** o **Operador**) junto con la lista de personas con acceso.
- **Solo Supervisor:** puede escribir un nombre en *Nombre del operador* y pulsar **`Crear cuenta`**. **Copia inmediatamente la clave generada**, porque solo se muestra una vez. También puede **`Desactivar`** o **`Reactivar`** cuentas individuales.

---

## 9. Análisis del escenario, informes PDF y OpenAPI

### Vista 3: `Análisis` (Análisis del escenario)
- **Gráfico de barras (izquierda):** distribución de incidentes activos por banda de prioridad (`P1`, `P2`, `P3`, `P4`, `PV`).
- **Modelos de inferencia (derecha):** muestra el estado y versión exacta cargada en el worker para los cuatro módulos (`Texto · BETO`, `Imagen · EfficientNetB0`, `Lluvia · GRU` y `Voz · Whisper Small` — todos en `1.0.0`).
- Incluye el enlace directo **`Documentación de la API`** hacia `/docs`.

### Informes PDF trazables
Cada ficha permite descargar un PDF desde su cabecera o desde cualquier entrada `v1`, `v2`, ... de la sección **Historial**. El PDF refleja el estado exacto, las evidencias, las necesidades, los saldos, el autor y el motivo de esa revisión específica.

### Documentación interactiva OpenAPI (`/docs`)
Disponible en `http://127.0.0.1:8000/docs`, permite inspeccionar y probar todos los endpoints REST (`/api/v1/salud`, `/reportes`, `/incidentes`, `/revisiones`, `/tareas`, `/necesidades`, `/atenciones`, `/informe`).

---

## 10. Solución rápida de problemas frecuentes

| Problema | Causa probable | Cómo resolverlo |
| :--- | :--- | :--- |
| Aparece alerta *«El servicio de análisis está desconectado»* | El contenedor `worker` aún está cargando los modelos en CPU (al iniciar tarda unos segundos) o se detuvo. | Espera 15–30 s y pulsa **Actualizar**. Si persiste, revisa `docker compose ps` y `docker compose logs --tail 30 worker`. |
| El botón **Grabar** no aparece o falla el micrófono | El navegador solo habilita el micrófono en `http://127.0.0.1` / `localhost` o en un enlace **`HTTPS`**, o falta permiso del navegador. | Verifica los permisos de micrófono del navegador, usa `Enlace de defensa.cmd` (`HTTPS`) desde celulares, o usa **Adjuntar audio** con un archivo WAV/MP3. |
| La nota de voz aparece en `REVISAR` y BETO no extrajo necesidades | El audio duró más de 30 s, tuvo volumen muy bajo, saturación o ruido. | Abre la ficha, escucha el reproductor, pulsa **Revisar transcripción**, corrige el texto, escribe un motivo y guarda. BETO analizará inmediatamente la transcripción corregida. |
| No me deja pulsar **Cerrar incidente** | SIRA impide el cierre si existen tareas sin resolver o necesidades en estado `DETECTADA`, `EN_VERIFICACION` o `CONFIRMADA`. | Resuelve/cancela todas las tareas abiertas y lleva todas las necesidades a `ATENDIDA` o `DESCARTADA`. |
| Error `409 · Hay otra revisión. Vuelve a abrir la ficha` | Otro operador (o una aclaración del reportante) modificó la ficha mientras la tenías abierta. | Cierra y vuelve a abrir la ficha para cargar la última revisión antes de guardar tu cambio. |
| El mapa se ve en blanco pero la lista funciona | No hay conexión a Internet para descargar las teselas de OpenStreetMap. | Los modelos y la base de datos funcionan 100 % en local; puedes operar toda la bandeja y fichas sin Internet, o reconectar para ver el mapa base. |
| Quiero usar `Enlace de defensa.cmd` desde el celular y dice acceso denegado al entrar a `/` | El proxy de defensa bloquea intencionalmente el panel de operadores para proteger las sesiones. | Agrega `/reportar` al final de la URL temporal del túnel; el panel solo se usa desde la laptop anfitriona. |
