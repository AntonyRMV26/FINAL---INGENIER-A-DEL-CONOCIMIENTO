import secrets
import hmac
import hashlib
from fastapi import APIRouter, Request, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from .core import SECRET, db

ADMIN = "Antony"
rutas = APIRouter(prefix="/api/v1")


def firma(clave):
    return hmac.new(
        SECRET.encode(), ("personal:" + clave).encode(), hashlib.sha256
    ).hexdigest()


def identificar(request):
    nombre = request.session.get("nombre")
    if nombre == ADMIN:
        return nombre
    if nombre:
        with db() as c:
            fila = c.execute(
                "SELECT nombre FROM personal WHERE nombre=%s AND activo AND firma=%s",
                (nombre, request.session.get("firma")),
            ).fetchone()
            if fila:
                return nombre
    return None


def operador(request: Request):
    nombre = identificar(request)
    if not nombre:
        raise HTTPException(403, "Se necesita una cuenta activa de operador")
    return nombre


def supervisor(autor=Depends(operador)):
    if autor != ADMIN:
        raise HTTPException(403, "Se necesita autorización del supervisor")
    return autor


class Alta(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nombre: str = Field(
        min_length=2, max_length=36, pattern=r"^[\p{L}0-9][\p{L}0-9 ._-]*$"
    )


@rutas.get("/equipo")
def equipo(autor=Depends(operador)):
    with db() as c:
        personal = c.execute(
            "SELECT nombre,activo FROM personal ORDER BY nombre"
        ).fetchall()
    return {
        "usuario": autor,
        "supervisor": autor == ADMIN,
        "personas": [{"nombre": ADMIN, "activo": True}] + personal,
    }


@rutas.post("/equipo", status_code=201)
def alta(persona: Alta, autor=Depends(supervisor)):
    clave = secrets.token_urlsafe(15)
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(591214)")
        if persona.nombre.casefold() in {
            ADMIN.casefold(),
            "sira",
            "operador",
            "sistema",
        } or any(
            p["nombre"].casefold() == persona.nombre.casefold()
            for p in c.execute("SELECT nombre FROM personal")
        ):
            raise HTTPException(409, "El nombre ya está en uso")
        c.execute(
            "INSERT INTO personal(nombre,firma) VALUES (%s,%s)",
            (persona.nombre, firma(clave)),
        )
    return {"nombre": persona.nombre, "clave": clave}


@rutas.patch("/equipo/{nombre}")
def alternar(nombre: str, activo: bool, autor=Depends(supervisor)):
    with db() as c:
        if not c.execute(
            "UPDATE personal SET activo=%s WHERE nombre=%s RETURNING nombre",
            (activo, nombre),
        ).fetchone():
            raise HTTPException(404, "Cuenta no editable")
    return {"nombre": nombre, "activo": activo}
