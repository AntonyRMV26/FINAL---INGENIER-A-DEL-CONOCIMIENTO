"""SIRA r1. La incertidumbre de una evidencia nunca equivale a ausencia de daño."""

from decimal import Decimal

from modulos.texto.inferencia import VERSION_REGLAS, detectar_peligro

PESOS = {"U": 30, "D": 25, "N": 20, "M": 15, "T": 10}


def banda(n):
    return "P1" if n >= 80 else "P2" if n >= 60 else "P3" if n >= 35 else "P4"


def intervalo(factores, peligro=False, excluir=()):
    pesos = {k: w for k, w in PESOS.items() if k not in excluir}
    total = sum(pesos.values())
    if not total:
        return {"nivel": "P1" if peligro else "PV", "min": None, "max": None}
    conocidos = sum(
        w * Decimal(str(factores[k]))
        for k, w in pesos.items()
        if factores.get(k) is not None
    )
    faltan = sum(w for k, w in pesos.items() if factores.get(k) is None)
    a, b = conocidos * 100 / total, (conocidos + faltan) * 100 / total
    nivel = banda(a) if banda(a) == banda(b) else "PV"
    return {
        "nivel": "P1" if peligro else nivel,
        "min": float(a),
        "max": float(b),
        "provisional": bool(faltan),
        "peligro": peligro,
        "factores": factores,
        "version": "r1",
    }


def textos_de(f):
    modelos = f["modelos"]
    return [
        x["resultado"]
        for x in (modelos["texto"], modelos.get("audio", {}).get("analisis") or {})
        if x.get("resultado")
    ]


def nuevas_alertas(f):
    """Revisar la fuente propia sin mezclar datos de fichas asociadas."""
    if f.get("reglas_texto") == VERSION_REGLAS:
        return []
    modelos = f["modelos"]
    audio = modelos.get("audio") or {}
    transcripcion = (audio.get("correccion") or {}).get("texto")
    if not transcripcion and audio.get("estado") == "OK":
        transcripcion = (audio.get("resultado") or {}).get("transcripcion")
    entradas = [
        ("texto", f["meta"].get("texto"), modelos["texto"]),
        ("voz", transcripcion, audio.get("analisis") or {}),
    ]
    return [
        (fuente, salida)
        for fuente, mensaje, salida in entradas
        if mensaje
        and salida.get("resultado")
        and not salida["resultado"].get("peligro_mencionado")
        and detectar_peligro(mensaje)
    ]


def calcular(f):
    fuentes = [f, *f.get("fuentes", [])]
    textos = [t for x in fuentes for t in textos_de(x)]
    correccion = f.get("correccion", {})
    solicitudes = [
        n for n in f["necesidades"] if n["estado"] not in ("DESCARTADA", "ATENDIDA")
    ]
    confirmadas = [n for n in solicitudes if n["estado"] == "CONFIRMADA"]
    n = None
    if confirmadas:
        n = max(1 if not i.get("atendido") else 0.5 for i in confirmadas)
    elif not solicitudes and f["situacion"] in ("CONFIRMADO", "CERRADO", "SEGUIMIENTO"):
        n = 0
    escala = {"BAJA": 0, "MEDIA": 0.5, "ALTA": 1}
    urgencias = [
        escala[t["urgencia"]]
        for t in textos
        if t.get("urgencia") in escala
        and any(
            k["intencion"] == "SOLICITA"
            and any(k["codigo"] == n["codigo"] for n in solicitudes)
            for k in t.get("necesidades", [])
        )
    ]
    peligro = any(t.get("peligro_mencionado") for t in textos)
    u = 1 if peligro else max(urgencias, default=None)
    if correccion.get("urgencia", "AUTO") != "AUTO":
        u = escala.get(correccion["urgencia"])
    niveles = {"POCO_O_NULO": 0, "LEVE": 0.5, "SEVERO": 1}
    visual = {
        x["modelos"]["imagen"]["resultado"]["severidad"]
        for x in fuentes
        if x["modelos"]["imagen"]["estado"] == "OK"
    }
    d = niveles.get(next(iter(visual))) if len(visual) == 1 else None
    if correccion.get("dano", "AUTO") != "AUTO":
        d = niveles.get(correccion["dano"])
    # Simulación con reloj fijo al corte. No hay aporte de M por la sensibilidad de la GRU.
    espera = max(
        (
            x["espera_h"]
            for x in fuentes
            if any(
                not t["resuelta"] and t.get("origen", f["id"]) == x["id"]
                for t in f["tareas"]
            )
        ),
        default=0,
    )
    factores = {"U": u, "D": d, "N": n, "M": None, "T": min(1, espera / 6)}
    f["prioridad"] = intervalo(factores, peligro)
    f["prioridad"]["visible"] = f.get("ajuste") or f["prioridad"]["nivel"]
