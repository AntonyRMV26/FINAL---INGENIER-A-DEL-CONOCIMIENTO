from typing import Literal
from datetime import datetime
from uuid import UUID, uuid4
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime
from .core import NOMBRES, ahora
from .equipo import ADMIN
from .reglas import VERSION_REGLAS, calcular, nuevas_alertas


class Revision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    revision: int = Field(ge=1)
    motivo: str = Field(min_length=3, max_length=400)
    accion: Literal[
        "revisar",
        "confirmar",
        "descartar",
        "cerrar",
        "reabrir",
        "prioridad",
        "resolver",
        "verificar",
        "cuantificar",
        "rechazar",
        "atender",
        "revertir",
        "asignar",
        "empezar",
        "cancelar",
        "vincular",
        "separar",
        "independiente",
        "corregir",
        "transcribir",
        "actualizar_urgencia",
        "ubicar",
        "agregar",
        "seguimiento",
        "reevaluar",
        "ignorar",
    ]
    codigo: str = Field(default="", max_length=100)
    transcripcion: str = Field(default="", max_length=4000)
    cantidad: int | None = Field(default=None, ge=1, le=10000000)
    unidad: str = Field(default="", max_length=30)
    grupo: str = Field(default="", max_length=90)
    item: str = Field(default="", max_length=80)
    periodo: str = Field(default="", max_length=70)
    referencia: str = Field(default="", max_length=120)
    responsable: str = Field(default="", max_length=36)
    plazo: AwareDatetime | None = None
    operacion: UUID | None = None
    otra_revision: int | None = Field(default=None, ge=1)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    urgencia: Literal["ALTA", "MEDIA", "BAJA", "DESCONOCIDA", "AUTO"] = "AUTO"
    dano: Literal["SEVERO", "LEVE", "POCO_O_NULO", "DESCONOCIDO", "AUTO"] = "AUTO"


def exige(condicion, mensaje="Esta transición no está permitida", status=409):
    if not condicion:
        raise HTTPException(status, mensaje)


def tarea(f, regla, descripcion, origen=None):
    origen = origen or f["id"]
    if any(
        t["regla"] == regla and t.get("origen", f["id"]) == origen and not t["resuelta"]
        for t in f["tareas"]
    ):
        return
    f["tareas"].append(
        dict(
            regla=regla,
            clave=str(uuid4()),
            origen=origen,
            descripcion=descripcion,
            resuelta=False,
            estado="PENDIENTE",
            creada=ahora().isoformat(),
        )
    )


def normalizar(f):
    for lista, campo in (("necesidades", "codigo"), ("tareas", "regla")):
        for dato in f[lista]:
            dato.setdefault("origen", f["id"])
            dato.setdefault("clave", dato[campo])
            if campo == "regla":
                dato.setdefault(
                    "estado", "RESUELTA" if dato["resuelta"] else "PENDIENTE"
                )
    for mov in f["atenciones"]:
        mov.setdefault("origen", f["id"])
        mov.setdefault("accion", "atender")
    return f


def vencida(t):
    return bool(
        t.get("plazo")
        and not t["resuelta"]
        and datetime.fromisoformat(t["plazo"]) <= ahora()
    )


def presentar(f):
    normalizar(f)
    for t in f["tareas"]:
        t["vencida"] = vencida(t)
    return f


def validar_grupos(f):
    vistos = set()
    for n in f["necesidades"]:
        if n["estado"] == "DESCARTADA" or not n.get("grupo"):
            continue
        clave = tuple(
            str(n.get(k, "")).strip().casefold()
            for k in ("codigo", "grupo", "item", "periodo")
        )
        exige(
            clave not in vistos,
            "El mismo grupo, artículo y periodo ya figura en la ficha. Revisa los duplicados.",
        )
        vistos.add(clave)
    refs = [
        m["referencia"].casefold() for m in f["atenciones"] if m["accion"] == "atender"
    ]
    exige(len(set(refs)) == len(refs), "Hay entregas con referencias repetidas")


def operar_tarea(f, r, autor):
    t = next((x for x in f["tareas"] if x["clave"] == r.codigo), None)
    exige(t and not t["resuelta"], "La tarea ya no está activa")
    supervisor = autor == ADMIN
    if r.accion == "asignar":
        exige(
            supervisor
            or (r.responsable == autor and t.get("responsable", autor) == autor),
            "Solo el supervisor puede reasignar",
            403,
        )
        exige(
            r.responsable and r.plazo and r.plazo > ahora(),
            "Elige responsable y un vencimiento futuro",
        )
        t.update(
            estado="ASIGNADA", responsable=r.responsable, plazo=r.plazo.isoformat()
        )
    else:
        exige(
            supervisor or t.get("responsable") == autor,
            "La tarea pertenece a otro operador",
            403,
        )
        if r.accion == "empezar":
            exige(t["estado"] == "ASIGNADA")
            t["estado"] = "EN_CURSO"
        else:
            exige(
                r.accion != "cancelar" or supervisor,
                "Solo el supervisor puede cancelar",
                403,
            )
            t.update(
                estado="RESUELTA" if r.accion == "resolver" else "CANCELADA",
                resuelta=True,
                finalizada=ahora().isoformat(),
                por=autor,
            )


def mover(f, n, r, autor):
    exige(
        f["situacion"] in ("CONFIRMADO", "SEGUIMIENTO") and r.cantidad and r.referencia,
        "Confirma el incidente e indica la cantidad y la referencia",
    )
    if r.accion == "atender":
        exige(
            n["estado"] == "CONFIRMADA" and r.cantidad <= n["cantidad"] - n["atendido"],
            "Cantidad superior al saldo o necesidad sin confirmar",
        )
        delta = r.cantidad
    else:
        previos = [
            m
            for m in f["atenciones"]
            if m["codigo"] == n["clave"] and m["referencia"] == r.referencia
        ]
        disponible = sum(
            m["cantidad"] * (1 if m["accion"] == "atender" else -1) for m in previos
        )
        exige(disponible >= r.cantidad, "La reversión supera la entrega disponible")
        delta = -r.cantidad
    f["atenciones"].append(
        dict(
            id=str(r.operacion or uuid4()),
            accion=r.accion,
            codigo=n["clave"],
            cantidad=r.cantidad,
            referencia=r.referencia,
            motivo=r.motivo,
            autor=autor,
            hora=ahora().isoformat(),
            grupo=n["grupo"],
            unidad=n["unidad"],
            item=n.get("item", n["nombre"]),
            origen=n["origen"],
        )
    )
    n["atendido"] += delta
    n["estado"] = "ATENDIDA" if n["atendido"] == n["cantidad"] else "CONFIRMADA"


def aplicar(f, r, autor=ADMIN):
    normalizar(f)
    a, estado = r.accion, f["situacion"]
    if a == "reabrir":
        exige(estado in ("DESCARTADO", "CERRADO"))
        f["situacion"] = "EN_REVISION"
    else:
        exige(estado not in ("CERRADO", "DESCARTADO"))
        if a == "revisar":
            exige(estado == "PROPUESTO")
            f["situacion"] = "EN_REVISION"
        elif a in ("confirmar", "descartar"):
            exige(estado == "EN_REVISION")
            exige(
                a != "descartar" or not f["atenciones"],
                "Conserva el seguimiento de entregas",
            )
            f["situacion"] = "CONFIRMADO" if a == "confirmar" else "DESCARTADO"
        elif a == "seguimiento":
            exige(estado == "CONFIRMADO")
            f["situacion"] = "SEGUIMIENTO"
        elif a == "cerrar":
            exige(estado in ("CONFIRMADO", "SEGUIMIENTO"))
            exige(all(t["resuelta"] for t in f["tareas"]), "Hay tareas pendientes")
            exige(
                all(
                    n["estado"] in ("DESCARTADA", "ATENDIDA") for n in f["necesidades"]
                ),
                "Hay necesidades activas",
            )
            f["situacion"] = "CERRADO"
        elif a == "actualizar_urgencia":
            cambios = nuevas_alertas(f)
            exige(cambios, "No hay alertas nuevas para esta ficha")
            for _, salida in cambios:
                salida["resultado"].update(peligro_mencionado=True, urgencia="ALTA")
                salida["estado"] = "REVISAR"
                if "PELIGRO_MENCIONADO" not in salida["avisos"]:
                    salida["avisos"].append("PELIGRO_MENCIONADO")
            f["reglas_texto"] = VERSION_REGLAS
            tarea(f, "R01", "Revisar de inmediato la mención de peligro")
        elif a == "prioridad":
            exige(r.codigo in ("P1", "P2", "P3", "P4", "PV", "AUTO"))
            f["ajuste"] = None if r.codigo == "AUTO" else r.codigo
        elif a == "corregir":
            f["correccion"] = {
                "urgencia": r.urgencia,
                "dano": r.dano,
                "autor": autor,
                "motivo": r.motivo,
            }
        elif a in ("asignar", "resolver", "cancelar", "empezar"):
            operar_tarea(f, r, autor)
        elif a == "agregar":
            exige(r.codigo in NOMBRES)
            f["necesidades"].append(
                dict(
                    clave=str(uuid4()),
                    codigo=r.codigo,
                    nombre=NOMBRES[r.codigo],
                    estado="EN_VERIFICACION",
                    origen=f["id"],
                    atendido=0,
                    manual=True,
                )
            )
            if f["atenciones"]:
                tarea(f, "R07", "Revisar una nueva solicitud después de una entrega")
        else:
            n = next((x for x in f["necesidades"] if x["clave"] == r.codigo), None)
            exige(n, "No se encontró la necesidad")
            if a == "verificar":
                exige(n["estado"] == "DETECTADA")
                n["estado"] = "EN_VERIFICACION"
            elif a == "rechazar":
                exige(n["estado"] == "EN_VERIFICACION" and not n["atendido"])
                n["estado"] = "DESCARTADA"
            elif a == "reevaluar":
                exige(n["estado"] in ("DESCARTADA", "ATENDIDA", "CONFIRMADA"))
                n["estado"] = "EN_VERIFICACION"
                tarea(f, "R07", "Revisar la cobertura antes de reabrir la solicitud")
            elif a == "cuantificar":
                exige(
                    n["estado"] == "EN_VERIFICACION"
                    and r.grupo
                    and r.cantidad
                    and r.unidad,
                    "Indica el grupo, la cantidad y la unidad",
                )
                item = r.item or n["nombre"]
                if any(m["codigo"] == n["clave"] for m in f["atenciones"]):
                    exige(
                        (
                            n["grupo"],
                            n["unidad"],
                            n.get("item", n["nombre"]),
                            n.get("periodo", ""),
                        )
                        == (r.grupo, r.unidad, item, r.periodo),
                        "No cambies el grupo, la unidad, el artículo o el periodo de una entrega registrada",
                    )
                exige(
                    r.cantidad >= n["atendido"],
                    "La demanda queda por debajo de lo entregado. Revisa las entregas.",
                )
                n.update(
                    estado="ATENDIDA" if n["atendido"] == r.cantidad else "CONFIRMADA",
                    grupo=r.grupo,
                    cantidad=r.cantidad,
                    unidad=r.unidad,
                    item=item,
                    periodo=r.periodo,
                )
            elif a in ("atender", "revertir"):
                mover(f, n, r, autor)
            else:
                exige(False)
    validar_grupos(f)
    calcular(f)
