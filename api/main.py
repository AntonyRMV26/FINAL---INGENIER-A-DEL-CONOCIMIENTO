import hashlib
import hmac
import json
import secrets
from contextlib import asynccontextmanager
from io import BytesIO
from time import monotonic
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.sessions import SessionMiddleware

from .core import CLAVE, CORTE, MEDIA, ROOT, SECRET, Jsonb, db, guardar, preparar
from .coincidencias import sugerir
from .demo import sembrar
from .informe import generar
from .revisiones import Revision, aplicar, exige, presentar, tarea
from .equipo import ADMIN, firma, identificar, operador, rutas, supervisor
from .vinculos import asociar
from .reglas import calcular, nuevas_alertas
from .voz import normalizar_audio, revisar_voz


@asynccontextmanager
async def inicio(app):
    preparar()
    yield


app = FastAPI(title="SIRA · Huancayo", version="1.0.0", lifespan=inicio)
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET,
    same_site="strict",
    max_age=28800,
    session_cookie="sira",
)
api = APIRouter(prefix="/api/v1")


@app.middleware("http")
async def limites(request: Request, siguiente):
    if int(request.headers.get("content-length", 0)) > 21 * 1024**2:
        return error(request, HTTPException(413, "El envío supera 21 MiB"))
    if (
        request.method != "GET"
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return error(request, HTTPException(403, "Origen no permitido"))
    res = await siguiente(request)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith("/api/"):
        res.headers["Cache-Control"] = "no-store"
    return res


@app.exception_handler(HTTPException)
def error(request, exc):
    return JSONResponse(
        {
            "codigo": exc.status_code,
            "mensaje": exc.detail,
            "campo": None,
            "reintentable": exc.status_code >= 500,
        },
        status_code=exc.status_code,
    )


@app.exception_handler(RequestValidationError)
def invalido(request, exc):
    return error(
        request, HTTPException(422, "Verifica los campos obligatorios y su formato")
    )


class Acceso(BaseModel):
    clave: str


entradas = {}


@api.post("/acceso", include_in_schema=False)
async def enlace_local(datos: Acceso):
    """El lanzador local intercambia la clave por un código efímero de un solo uso."""
    if not hmac.compare_digest(datos.clave.encode(), CLAVE.encode()):
        raise HTTPException(403, "Clave incorrecta")
    for token, hasta in list(entradas.items()):
        if hasta < monotonic():
            entradas.pop(token, None)
    token = secrets.token_urlsafe(32)
    entradas[token] = monotonic() + 40
    return {"codigo": token}


@api.post("/sesion")
def login(datos: Acceso, request: Request):
    if entradas.pop(datos.clave, 0) < monotonic() and not hmac.compare_digest(
        datos.clave.encode(), CLAVE.encode()
    ):
        with db() as c:
            cuenta = c.execute(
                "SELECT nombre,firma FROM personal WHERE activo AND firma=%s",
                (firma(datos.clave),),
            ).fetchone()
        if not cuenta:
            raise HTTPException(403, "Clave incorrecta")
        request.session.update(cuenta)
    else:
        request.session.update(nombre=ADMIN, firma=None)
    request.session["rol"] = "operador"
    return {"rol": "operador"}


@api.delete("/sesion")
def salir(request: Request):
    request.session.clear()
    return {"rol": "reportante"}


@api.get("/salud")
def salud(request: Request):
    with db() as c:
        s = c.execute(
            "SELECT latido>now()-interval '45 seconds' AS activo,detalle FROM servicio WHERE nombre='worker'"
        ).fetchone()
        return {
            "api": True,
            "worker": bool(s and s["activo"]),
            "modelos": bool(
                s
                and s["activo"]
                and all(
                    s["detalle"].get("versiones", {}).get(k)
                    not in (None, "PENDIENTE", "ERROR")
                    for k in ("audio", "imagen", "texto", "serie_temporal")
                )
            ),
            "operador": bool(identificar(request)),
        }


@api.get("/versiones")
def versiones(autor=Depends(operador)):
    with db() as c:
        s = c.execute("SELECT detalle FROM servicio WHERE nombre='worker'").fetchone()
        return s["detalle"] if s else {"versiones": {}}


@api.post("/escenario")
def demo(autor=Depends(supervisor)):
    with db() as c:
        sembrar(c)
    return {"corte": CORTE}


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    referencia: str = Field("", max_length=160)
    texto: str = Field("", max_length=4000)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    hora: AwareDatetime | None = None


def validar_foto(foto):
    if not foto:
        return None
    contenido = foto.file.read(8 * 1024**2 + 1)
    if len(contenido) > 8 * 1024**2:
        raise HTTPException(413, "La foto supera 8 MiB")
    try:
        with Image.open(BytesIO(contenido), formats=["JPEG", "PNG"]) as im:
            if im.width * im.height > 20_000_000:
                raise HTTPException(413, "La foto supera 20 megapíxeles")
            im.verify()
        with Image.open(BytesIO(contenido)) as im:
            copia = ImageOps.exif_transpose(im).convert("RGB")
            copia.thumbnail((2400, 2400))
            buf = BytesIO()
            copia.save(buf, format="JPEG", quality=90)
            return buf.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ):
        raise HTTPException(422, "Se requiere una foto JPEG o PNG válida")


def comprobante(uid):
    return hmac.new(SECRET.encode(), str(uid).encode(), "sha256").hexdigest()


@api.post("/reportes", status_code=202)
def registrar(
    meta: str = Form(...),
    foto: UploadFile | None = None,
    audio: UploadFile | None = None,
    idempotency_key: UUID = Header(...),
):
    """Enviar meta JSON, foto o audio opcionales y un UUID nuevo en Idempotency-Key. Conservar el acuse."""
    try:
        datos = Meta.model_validate_json(meta)
    except ValidationError:
        raise HTTPException(422, "Revisa el texto, la ubicación o la zona horaria")
    if (datos.lat is None) != (datos.lon is None) or not (
        datos.texto.strip() or foto or audio
    ):
        raise HTTPException(
            422, "Envía texto, foto o voz y, si marcas un punto, ambas coordenadas"
        )
    imagen = validar_foto(foto)
    voz = normalizar_audio(audio)
    m = datos.model_dump(mode="json")
    huella = hashlib.sha256(
        json.dumps(m, sort_keys=True).encode()
        + (imagen or b"")
        + (hashlib.sha256(voz).digest() if voz else b"")
    ).hexdigest()
    uid = uuid4()
    nombre = str(uid) + ".jpg" if imagen else None
    grabacion = str(uid) + ".wav" if voz else None
    with db() as c:
        inserted = c.execute(
            """INSERT INTO reportes (id,clave,huella,meta,foto,audio,punto)
            VALUES (%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography)
            ON CONFLICT(clave) DO NOTHING RETURNING id,numero""",
            (
                uid,
                str(idempotency_key),
                huella,
                Jsonb(m),
                nombre,
                grabacion,
                datos.lon,
                datos.lat,
            ),
        ).fetchone()
        if not inserted:
            previo = c.execute(
                "SELECT id,huella,numero FROM reportes WHERE clave=%s",
                (str(idempotency_key),),
            ).fetchone()
            if previo["huella"] != huella:
                raise HTTPException(
                    409, "La clave de envío ya se usó para otro contenido"
                )
            uid = previo["id"]
            numero = previo["numero"]
        else:
            numero = inserted["numero"]
            if imagen:
                (MEDIA / nombre).write_bytes(imagen)
            if voz:
                (MEDIA / grabacion).write_bytes(voz)
    return {
        "id": uid,
        "numero": numero,
        "estado": "RECIBIDO",
        "consulta": f"/api/v1/reportes/{uid}",
        "acuse": comprobante(uid),
    }


def resumen_inicial(ficha):
    """Solo datos automáticos del envío original. No incluir otras fuentes ni revisiones."""
    if not ficha:
        return None
    modelos = ficha["modelos"]
    voz = modelos["audio"]
    texto = modelos["texto"].get("resultado") or {}
    hablado = (voz.get("analisis") or {}).get("resultado") or {}
    imagen = modelos["imagen"].get("resultado") or {}
    lluvia = modelos["serie_temporal"].get("resultado") or {}
    return {
        "prioridad": ficha["prioridad"]["nivel"],
        "peligro": ficha["prioridad"]["peligro"],
        "solicitudes": [n["nombre"] for n in ficha["necesidades"]],
        "texto": texto.get("urgencia"),
        "voz": hablado.get("urgencia"),
        "transcripcion": (voz.get("resultado") or {}).get("transcripcion"),
        "dano": imagen.get("severidad"),
        "lluvia": lluvia.get("acumulado_mm"),
    }


@api.get("/reportes/{uid}")
def consultar(uid: UUID, request: Request, x_acuse: str = Header("")):
    if not identificar(request) and not hmac.compare_digest(
        comprobante(uid).encode(), x_acuse.encode()
    ):
        raise HTTPException(403, "Se necesita el acuse de este reporte")
    with db() as c:
        r = c.execute(
            """SELECT r.estado,r.revision,h.ficha FROM reportes r
            LEFT JOIN historial h ON h.id=r.id AND h.revision=1 WHERE r.id=%s""",
            (uid,),
        ).fetchone()
        if not r:
            raise HTTPException(404, "Reporte desconocido")
        f = r.pop("ficha") or {}
        return {
            **r,
            "id": uid,
            "modalidades": {k: v["estado"] for k, v in f.get("modelos", {}).items()},
            "resumen": resumen_inicial(f),
        }


@api.get("/incidentes")
def listar(limite: int = 100, desde: int = 0, autor=Depends(operador)):
    with db() as c:
        filas = c.execute(
            """SELECT ficha FROM reportes WHERE ficha IS NOT NULL AND vinculo IS NULL
             ORDER BY (ficha->>'situacion' IN ('DESCARTADO','CERRADO')),
             (ficha->'prioridad'->>'visible'='P1') DESC,
             (ficha->'prioridad'->>'max')::float DESC, (ficha->>'espera_h')::float DESC,id
             LIMIT %s OFFSET %s""",
            (min(250, max(1, limite)), max(0, desde)),
        ).fetchall()
        datos = c.execute("""SELECT count(*) AS total, count(*) FILTER (WHERE estado IN
                ('RECIBIDO','PROCESANDO')) AS cola FROM reportes WHERE vinculo IS NULL""").fetchone()
        return {
            **datos,
            "corte": CORTE,
            "items": [presentar(f["ficha"]) for f in filas],
        }


@api.get("/incidentes/{uid}")
def detalle(uid: UUID, autor=Depends(operador)):
    with db() as c:
        h = c.execute(
            """SELECT revision,motivo,autor,instante FROM historial WHERE id=%s
                            ORDER BY revision DESC""",
            (uid,),
        ).fetchall()
        if not h:
            raise HTTPException(404, "Incidente aún sin analizar")
        f = c.execute("SELECT ficha FROM reportes WHERE id=%s", (uid,)).fetchone()[
            "ficha"
        ]
        comentarios = c.execute(
            "SELECT texto,creada FROM aclaraciones WHERE reporte=%s ORDER BY creada",
            (uid,),
        ).fetchall()
        return {
            **presentar(f),
            "alertas_nuevas": [nombre for nombre, _ in nuevas_alertas(f)],
            "historial": h,
            "coincidencias": [
                par
                for par in sugerir(c, uid)
                if str(par["id"]) not in f.get("ignorados", [])
            ],
            "aclaraciones": comentarios,
        }


@api.get("/incidentes/{uid}/foto")
def foto(uid: UUID, autor=Depends(operador)):
    with db() as c:
        fila = c.execute("SELECT foto FROM reportes WHERE id=%s", (uid,)).fetchone()
        if not fila or not fila["foto"]:
            raise HTTPException(404, "Sin fotografía")
        return FileResponse(MEDIA / fila["foto"], media_type="image/jpeg")


@api.get("/incidentes/{uid}/audio")
def audio(uid: UUID, autor=Depends(operador)):
    with db() as c:
        fila = c.execute("SELECT audio FROM reportes WHERE id=%s", (uid,)).fetchone()
        if not fila or not fila["audio"]:
            raise HTTPException(404, "Sin nota de voz")
        return FileResponse(MEDIA / fila["audio"], media_type="audio/wav")


class Aclaracion(BaseModel):
    texto: str = Field(min_length=3, max_length=600)
    id: UUID


@api.post("/reportes/{uid}/aclaraciones")
def aclarar(uid: UUID, datos: Aclaracion, x_acuse: str = Header("")):
    exige(
        hmac.compare_digest(comprobante(uid).encode(), x_acuse.encode()),
        "Se necesita el acuse de este reporte",
        403,
    )
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(408314)")
        fila = c.execute(
            "SELECT * FROM reportes WHERE id=%s FOR UPDATE", (uid,)
        ).fetchone()
        exige(fila and fila["ficha"], "Espera a que termine el análisis")
        inserta = c.execute(
            "INSERT INTO aclaraciones(id,reporte,texto) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
            (datos.id, uid, datos.texto),
        ).fetchone()
        if not inserta:
            previa = c.execute(
                "SELECT reporte,texto FROM aclaraciones WHERE id=%s", (datos.id,)
            ).fetchone()
            exige(
                previa["reporte"] == uid and previa["texto"] == datos.texto,
                "La clave de aclaración ya se usó con otro contenido",
            )
        if inserta:
            destino = fila["vinculo"] or uid
            if destino != uid:
                fila = c.execute(
                    "SELECT * FROM reportes WHERE id=%s FOR UPDATE", (destino,)
                ).fetchone()
            f = fila["ficha"]
            f.setdefault("notas", []).append(
                {"reporte": str(uid), "texto": datos.texto}
            )
            tarea(
                f,
                "R07"
                if f["situacion"] in ("CERRADO", "DESCARTADO") or f["atenciones"]
                else "ACLARACIÓN",
                "Revisar información adicional del reportante",
                str(uid),
            )
            calcular(f)
            guardar(c, fila, f, "Reportante", "Aclaración de la fuente original")
        return {"recibida": True}


@api.post("/incidentes/{uid}/revisiones")
def revisar(uid: UUID, r: Revision, autor=Depends(operador)):
    with db() as c:
        if r.accion in ("vincular", "separar"):
            c.execute("SELECT pg_advisory_xact_lock(408314)")
            return asociar(c, uid, r, autor)
        fila = c.execute(
            "SELECT * FROM reportes WHERE id=%s FOR UPDATE", (uid,)
        ).fetchone()
        if not fila or not fila["ficha"]:
            raise HTTPException(404, "Sin ficha")
        exige(not fila["vinculo"], "Opera desde la ficha principal")
        if r.operacion:
            c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(r.operacion),))
            previa = c.execute(
                "SELECT * FROM operaciones WHERE id=%s", (r.operacion,)
            ).fetchone()
            if previa:
                exige(
                    previa["autor"] == autor
                    and previa["incidente"] == uid
                    and {"transcripcion": "", **previa["solicitud"]}
                    == r.model_dump(mode="json"),
                    "La clave de operación ya se usó con otros datos",
                )
                return c.execute(
                    "SELECT ficha FROM historial WHERE id=%s AND revision=%s",
                    (uid, previa["revision"]),
                ).fetchone()["ficha"]
        exige(
            r.revision == fila["revision"], "Hay otra revisión. Vuelve a abrir la ficha"
        )
        f = fila["ficha"]
        if r.accion == "asignar" and r.responsable != ADMIN:
            exige(
                c.execute(
                    "SELECT nombre FROM personal WHERE nombre=%s AND activo",
                    (r.responsable,),
                ).fetchone(),
                "Cuenta inactiva",
            )
        if r.accion in ("ubicar", "independiente", "ignorar"):
            exige(f["situacion"] not in ("DESCARTADO", "CERRADO"))
            if r.accion == "ubicar":
                exige(
                    r.lat != None and r.lon != None and r.referencia,
                    "Faltan coordenadas o referencia",
                )
                f["meta"].update(referencia=r.referencia, lat=r.lat, lon=r.lon)
                c.execute(
                    "UPDATE reportes SET punto=ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography WHERE id=%s",
                    (r.lon, r.lat, uid),
                )
                cubre = abs(r.lat + 12) <= 0.125 and abs(r.lon + 75.25) <= 0.125
                servicio = c.execute(
                    "SELECT detalle FROM servicio WHERE nombre='worker'"
                ).fetchone()
                f["modelos"]["serie_temporal"] = (
                    servicio["detalle"]["clima"]
                    if cubre and servicio
                    else {
                        "estado": "SIN_DATOS",
                        "avisos": ["FUERA_COBERTURA" if not cubre else "SIN_VENTANA"],
                    }
                )
                for t in f["tareas"]:
                    if t["regla"] == "R06" and t.get("origen", f["id"]) == f["id"]:
                        t.update(resuelta=True, estado="RESUELTA", por=autor)
            elif r.accion == "independiente":
                fuente = next(
                    (x for x in f.get("fuentes", []) if x["id"] == r.codigo), None
                )
                exige(
                    fuente
                    and not fuente["repetida"]
                    and not fuente.get("independiente"),
                    "No se puede corroborar con una repetición",
                )
                fuente["independiente"] = True
                tarea(
                    f,
                    "R03",
                    "Corroboración independiente. Verificar el grupo beneficiario",
                    r.codigo,
                )
            else:
                f.setdefault("ignorados", []).append(r.codigo)
            calcular(f)
        elif r.accion == "transcribir":
            revisar_voz(f, r, autor)
        else:
            aplicar(f, r, autor)
        if r.operacion:
            c.execute(
                "INSERT INTO operaciones VALUES (%s,%s,%s,%s,%s)",
                (
                    r.operacion,
                    uid,
                    autor,
                    Jsonb(r.model_dump(mode="json")),
                    r.revision + 1,
                ),
            )
        return guardar(c, fila, f, autor, f"{r.accion} {r.codigo} · {r.motivo}")


@api.patch("/tareas/{uid}")
def cambiar_tarea(uid: UUID, r: Revision, autor=Depends(operador)):
    exige(
        r.accion in ("asignar", "empezar", "resolver", "cancelar"),
        "Acción ajena a tareas",
        422,
    )
    return revisar(uid, r, autor)


@api.patch("/necesidades/{uid}")
def cambiar_necesidad(uid: UUID, r: Revision, autor=Depends(operador)):
    exige(
        r.accion in ("agregar", "verificar", "cuantificar", "rechazar", "reevaluar"),
        "Acción ajena a necesidades",
        422,
    )
    return revisar(uid, r, autor)


@api.post("/necesidades/{uid}/atenciones")
def registrar_atencion(uid: UUID, r: Revision, autor=Depends(operador)):
    exige(
        r.accion in ("atender", "revertir") and r.operacion,
        "Indica operación, acción y necesidad",
        422,
    )
    return revisar(uid, r, autor)


@api.get("/incidentes/{uid}/informe")
def informe(uid: UUID, revision: int, autor=Depends(operador)):
    with db() as c:
        r = c.execute(
            "SELECT ficha,autor,motivo FROM historial WHERE id=%s AND revision=%s",
            (uid, revision),
        ).fetchone()
        if not r:
            raise HTTPException(404, "Revisión inexistente")
        pdf = generar(r["ficha"], r["autor"], r["motivo"])
        c.execute(
            "INSERT INTO informes(id,revision,autor) VALUES (%s,%s,%s)",
            (uid, revision, autor),
        )
        return Response(
            pdf,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="sira-{str(uid)[:8]}-v{revision}.pdf"'
            },
        )


app.include_router(api)
app.include_router(rutas)
web = ROOT / "web/dist"
if (web / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/reportar", include_in_schema=False)
    def portada():
        return FileResponse(web / "index.html")
