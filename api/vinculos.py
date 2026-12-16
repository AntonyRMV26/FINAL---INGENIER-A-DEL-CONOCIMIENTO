"""Asociaciones explícitas en estrella. Solo la raíz posee los saldos operativos."""

from uuid import UUID
import hashlib
from .core import guardar, MEDIA
from .reglas import calcular, textos_de
from .revisiones import exige, normalizar, tarea, validar_grupos


def asociar(c, uid, r, autor):
    try:
        oid = UUID(r.codigo)
    except ValueError:
        exige(False, "Selecciona la segunda ficha")
    exige(oid != uid, "Elige una ficha distinta")
    filas = c.execute(
        "SELECT * FROM reportes WHERE id IN (%s,%s) ORDER BY id FOR UPDATE", (uid, oid)
    ).fetchall()
    exige(len(filas) == 2 and all(x["ficha"] for x in filas), "Ficha no disponible")
    por_id = {x["id"]: x for x in filas}
    a, b = por_id[uid], por_id[oid]
    f, g = normalizar(a["ficha"]), normalizar(b["ficha"])
    exige(
        not a["vinculo"]
        and a["revision"] == r.revision
        and b["revision"] == r.otra_revision,
        "Cambió alguna de las fichas. Vuelve a abrirla.",
    )
    exige(
        f["situacion"] not in ("DESCARTADO", "CERRADO"),
        "Reabre el incidente antes de operar",
    )
    origen = str(oid)
    fuentes = f.setdefault("fuentes", [])
    if r.accion == "vincular":
        exige(
            not b["vinculo"] and not g.get("fuentes"),
            "Evita vínculos en cadena. Separa primero las fuentes.",
        )
        exige(
            g["situacion"] not in ("DESCARTADO", "CERRADO"),
            "Reabre el otro incidente antes de vincularlo",
        )
        for lista in ["tareas", "necesidades", "atenciones"]:
            for dato in g[lista]:
                key = "codigo" if lista == "atenciones" else "clave"
                f[lista].append({**dato, key: origen + "/" + dato[key]})
            g[lista] = []
        validar_grupos(f)
        g["vinculado_a"] = str(uid)
        c.execute("UPDATE reportes SET vinculo=%s WHERE id=%s", (uid, oid))
        fuente = {
            k: g[k]
            for k in (
                "id",
                "numero",
                "meta",
                "modelos",
                "foto",
                "espera_h",
                "versiones",
                "situacion",
            )
        }
        fuente["revision"] = b["revision"] + 1
        fuente["audio"] = g.get("audio", False)
        firma = g["modelos"].get("audio", {}).get("sha256")
        fuente["repetida"] = a["huella"] == b["huella"] or any(
            (x["meta"].get("texto") == g["meta"].get("texto") and g["meta"].get("texto"))
            or (firma and x["modelos"].get("audio", {}).get("sha256") == firma)
            for x in [f, *fuentes]
        )
        if b["foto"]:
            repetida = hashlib.sha256((MEDIA / b["foto"]).read_bytes()).digest()
            for foto in c.execute(
                "SELECT foto FROM reportes WHERE (id=%s OR vinculo=%s) AND id<>%s AND foto IS NOT NULL",
                (uid, uid, oid),
            ):
                if (
                    hashlib.sha256((MEDIA / foto["foto"]).read_bytes()).digest()
                    == repetida
                ):
                    fuente["repetida"] = True
        f.setdefault("notas", []).extend(g.pop("notas", []))
        fuentes.append(fuente)
        tarea(f, "R04", "Verificar el vínculo y la identidad del grupo", origen)
        if f["atenciones"] and textos_de(g):
            tarea(
                f,
                "R07",
                "Comprobar si la nueva solicitud exige reabrir la atención",
                origen,
            )
        intenciones = {}
        for x in [f, *fuentes]:
            for texto in textos_de(x):
                for n in texto.get("necesidades", []):
                    intenciones.setdefault(n["codigo"], set()).add(n["intencion"])
        if (
            any(
                "SOLICITA" in v and v & {"NIEGA", "RECIBIDA"}
                for v in intenciones.values()
            )
            or len(danos(f)) > 1
        ):
            tarea(
                f,
                "R05",
                "Contrastar evidencias incompatibles sin sobrescribirlas",
                origen,
            )
    else:
        exige(b["vinculo"] == uid, "La fuente ya no está vinculada")
        fuentes[:] = [x for x in fuentes if x["id"] != origen]
        g.pop("vinculado_a", None)
        g["notas"] = [x for x in f.get("notas", []) if x["reporte"] == origen]
        f["notas"] = [x for x in f.get("notas", []) if x["reporte"] != origen]
        for lista in ["necesidades", "tareas", "atenciones"]:
            key = "codigo" if lista == "atenciones" else "clave"
            for dato in f[lista]:
                if dato.get("origen") == origen and not (
                    lista == "tareas"
                    and dato.get("descripcion")
                    != "Revisar información adicional del reportante"
                    and dato["regla"] in ("R03", "R04", "R05", "R07")
                    and not dato[key].startswith(origen + "/")
                ):
                    g[lista].append({**dato, key: dato[key].removeprefix(origen + "/")})
            f[lista] = [d for d in f[lista] if d.get("origen") != origen]
        if g["atenciones"]:
            g["situacion"] = "SEGUIMIENTO"
        c.execute("UPDATE reportes SET vinculo=NULL WHERE id=%s", (oid,))
        calcular(g)
    calcular(f)
    guardar(c, b, g, autor, f"{r.accion} con I-{f['numero']:03} · {r.motivo}")
    return guardar(c, a, f, autor, f"{r.accion} I-{g['numero']:03} · {r.motivo}")


def danos(f):
    return {
        x["modelos"]["imagen"]["resultado"]["severidad"]
        for x in [f, *f.get("fuentes", [])]
        if x["modelos"]["imagen"]["estado"] == "OK"
    }
