"""SIRA · módulo texto · contrato 1.0 (necesidad, intención y urgencia). Inferencia propia en CPU."""
from __future__ import annotations
import json, re, unicodedata
from pathlib import Path

CONTRATO = "1.0"
MODULO = "texto"
VERSION_PAQUETE = "1.0.0"
VERSION_REGLAS = "r1.2"
MAX_CARACTERES = 4000


def _plano(s: str) -> str:
    """Minúsculas y sin tildes, conservando la longitud (para mapear posiciones)."""
    out = []
    for ch in s:
        c = ch.lower()[:1] or ch
        base = "".join(x for x in unicodedata.normalize("NFD", c) if not unicodedata.combining(x))
        out.append(base[:1] if base else c)
    return "".join(out)


# ───────── Intención (reglas) ─────────
_PAT = {
    "NIEGA": re.compile(r"\b(?:ya )?no (?:nos |se )?(?:falta|faltan|hace falta|hacen falta|necesitamos|necesito|necesitan|pedimos|pido|requerimos|requiere|hay necesidad)\b"),
    "INCIERTA": re.compile(r"\b(?:dicen que|tal vez|quizas?|se rumorea|parece que|creo que|puede que|no estamos seguros de)\b"),
    "RECIBIDA": re.compile(r"\b(?:ya (?:nos )?(?:recibimos|recibi|llego|llegaron|entregaron|trajeron|dieron|repartieron)|nos (?:entregaron|trajeron|dieron|repartieron|llego|llegaron))\b"),
    "OFRECE": re.compile(r"\b(?:ofrecemos|ofrezco|ofrecen|donamos|podemos (?:donar|ayudar|llevar|brindar)|estamos repartiendo|disponemos de)\b"),
    "SOLICITA": re.compile(r"\b(?:seguimos sin|nos quedamos sin|todavia no|aun no|no tenemos|no hay|no llego|no llegaron|se acabo|se acabaron|hace falta|hacen falta|falta|faltan|necesitamos|necesito|necesitan|necesita|pedimos|pido|solicitamos|solicito|requerimos|urgen|urge|escasea|sin(?! embargo))\b"),
}
_PRIORIDAD = ["NIEGA", "INCIERTA", "RECIBIDA", "OFRECE", "SOLICITA"]


def _claves(plano: str):
    """Pistas de intención sin solapamiento: [(inicio, fin, intención)] ordenadas."""
    tomadas = []
    for it in _PRIORIDAD:
        for m in _PAT[it].finditer(plano):
            if all(m.end() <= a or m.start() >= b for a, b, _ in tomadas):
                tomadas.append((m.start(), m.end(), it))
    return sorted(tomadas)


_CORTE = re.compile(r"[.;!?¡¿\n]+|,|\s+(?:pero|aunque|sin embargo)\s+")


def fragmentar(texto: str):
    """Divide en fragmentos con posiciones. Corta por puntuación y, si el ASR no puntúa, al cambiar la pista de intención."""
    trozos, pos = [], 0
    for m in _CORTE.finditer(texto):
        trozos.append((pos, m.start())); pos = m.end()
    trozos.append((pos, len(texto)))
    plano = _plano(texto)
    res = []
    for a, b in trozos:
        if not texto[a:b].strip():
            continue
        cortes, prev = [a], None
        for ini, _fin, it in _claves(plano[a:b]):
            if prev is None:
                prev = it; continue
            if prev == "INCIERTA":      # la incertidumbre cubre el resto de la cláusula
                continue
            if it != prev:
                cortes.append(a + ini)
            prev = it
        cortes.append(b)
        for x, y in zip(cortes, cortes[1:]):
            t = texto[x:y]
            ini = x + (len(t) - len(t.lstrip())); fin = y - (len(t) - len(t.rstrip()))
            if fin - ini >= 2 and re.search(r"\w", texto[ini:fin]):
                res.append({"inicio": ini, "fin": fin, "texto": texto[ini:fin]})
    return res


def intenciones(fragmentos):
    """Intención por fragmento. Sin pista propia hereda la del anterior; sin antecedente, INCIERTA."""
    out, ultima = [], None
    for f in fragmentos:
        cl = _claves(_plano(f["texto"]))
        if cl:
            ultima = cl[0][2]; out.append(ultima)
        else:
            out.append(ultima or "INCIERTA")
    return out


# Léxico solo para EVALUAR las reglas de forma independiente del modelo (no se usa para predecir).
LEXICO = {
    "WATER": re.compile(r"\bagua\b|saneamiento|higiene"),
    "FOOD": re.compile(r"aliment|comida|racion|viveres|comedor|\bkits?\b"),
    "SHELTER": re.compile(r"alojamiento|carpa|techo|dormir|albergue|refugio"),
    "CLOTHING": re.compile(r"\bropa|abrigo|frazada|manta|cobija"),
    "HEALTH": re.compile(r"salud|medic|doctor|botiquin"),
    "RESCUE": re.compile(r"rescat"),
    "OTHER": re.compile(r"linterna|pala\b|palas|herramienta"),
}


def intencion_de_categoria(texto: str, codigo: str):
    """Intención del fragmento que menciona la categoría; prefiere fragmentos con pista propia (no heredada)."""
    fr = fragmentar(texto); its = intenciones(fr); cand = []
    for f, it in zip(fr, its):
        p = _plano(f["texto"])
        if LEXICO[codigo].search(p):
            cand.append((0 if _claves(p) else 1, it))
    return min(cand, key=lambda x: x[0])[1] if cand else None


# ───────── Urgencia y peligro (reglas) ─────────
_ALTA = re.compile(r"\b(?:urgente|urgentemente|urgencia|de inmediato|inmediatamente|ahora mismo|cuanto antes|a la brevedad|auxilio|socorro|emergencia)\b")
_PELIGRO = re.compile(r"\b(?:atrapad[oa]s?|ahog\w+|arrastr\w+|derrumb\w+|sepultad\w+|sangr\w+|herid[oa]s?|auxilio|socorro|rescat\w+)\b")
_RIESGO_PERSONAL = re.compile(
    r"\b(?:(?:me|nos|lo|la|los|las|le|les)\s+estan?\s+"
    r"(?:matando|agrediendo|atacando|golpeando)|"
    r"estan?\s+(?:matando|agrediendo|atacando|golpeando)(?:me|nos)|"
    r"(?:estoy|estamos|esta|estan)\s+en\s+peligro(?:\s+inminente)?)\b"
)

# Expresiones de peligro en mensajes escritos y dictados sin puntuación.
_RIESGO_VITAL = re.compile(
    r"\b(?:(?:me |te |se |nos )?(?:estoy|esta|estamos|estan) (?:me |se |nos )?"
    r"muriendo(?:me|se|nos)?|me muero|nos morimos|se muere(?:n)?|"
    r"(?:no (?:puedo|podemos|puede|pueden|logro|logramos) respirar|"
    r"no respira(?:n)?|(?:me |nos |se )?est(?:oy|a|amos|an) asfixiando(?:me|se|nos)?))\b"
    r"(?! de (?:la )?(?:risa|ganas|curiosidad|verguenza|sueno|amor|aburrimiento)\b)"
)
_ESCOMBROS = re.compile(
    r"\b(?:(?:estoy|esta|estamos|estan|quede|quedamos|quedo|quedaron|sigo|siguen|seguimos)"
    r"|(?:personas?|familias?|ninos?|gente|vecinos?|alguien|victimas?|sobrevivientes?)) "
    r"(?:debajo de|bajo|entre|dentro de) (?:los |las |unos |unas )?"
    r"(?:escombros|ruinas|lodo|barro|tierra|rocas|piedras)\b"
)
_PEDIDO_SOCORRO = re.compile(
    r"\b(?:(?:necesito|necesita|necesitamos|necesitan|pido|pedimos|piden?|solicito|solicitamos)"
    r" (?:que (?:me |nos )?envien )?(?:socorros?|auxilios?)|"
    r"(?:ayudame|ayudanos|ayudenme|ayudennos|ayuda) (?:por favor )?(?:urgente|ahora mismo|de inmediato))\b"
)


def _precede(plano: str, ini: int, patron: str, ventana: int = 16) -> bool:
    return re.search(patron, plano[max(0, ini - ventana):ini]) is not None


def detectar_peligro(texto: str) -> bool:
    p = " ".join(_plano(texto).split())
    for patron in (_RIESGO_PERSONAL, _RIESGO_VITAL, _ESCOMBROS, _PEDIDO_SOCORRO):
        for m in patron.finditer(p):
            if not _precede(p, m.start(), r"\b(?:no|nunca|tampoco|nadie|no hay|no quedan|sin|ningun[oa]?s?)\s*$", 24):
                return True
    for m in _PELIGRO.finditer(p):
        if not _precede(p, m.start(), r"\b(?:no (?:hay|hubo|tenemos|necesito|necesitamos|estoy|estamos|esta|estan)|sin|ningun[oa]?s?)\s*$", 24):
            return True
    return False


def _marca_alta(texto: str) -> bool:
    p = _plano(texto)
    return any(not _precede(p, m.start(), r"\b(?:no es|ya no es|sin)\s*$") for m in _ALTA.finditer(p))


def urgencia_desde(texto: str, necesidades, peligro: bool) -> str:
    ints = [n["intencion"] for n in necesidades]
    if peligro or ("SOLICITA" in ints and _marca_alta(texto)):
        return "ALTA"
    if "SOLICITA" in ints:
        return "MEDIA"
    if ints and all(i in ("RECIBIDA", "OFRECE", "NIEGA") for i in ints):
        return "BAJA"
    return "DESCONOCIDA"


# ───────── Modelo ONNX (necesidades) ─────────
class ModeloTexto:
    def __init__(self, ruta):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        ruta = Path(ruta)
        self.cfg = json.loads((ruta / "config.json").read_text(encoding="utf-8"))
        self.codigos = json.loads((ruta / "etiquetas.json").read_text(encoding="utf-8"))
        um = json.loads((ruta / "umbrales.json").read_text(encoding="utf-8"))
        self.umbrales = [float(um[c]) for c in self.codigos]
        self.tok = Tokenizer.from_file(str(ruta / "tokenizer.json"))
        self.tok.enable_truncation(max_length=int(self.cfg["max_len"]))
        self.tok.enable_padding(pad_id=self.tok.token_to_id("[PAD]"), pad_token="[PAD]")
        so = ort.SessionOptions(); so.intra_op_num_threads = int(self.cfg.get("hilos", 2))
        self.sess = ort.InferenceSession(str(ruta / self.cfg.get("onnx", "modelo.onnx")), so, providers=["CPUExecutionProvider"])

    def probs(self, textos):
        import numpy as np
        enc = self.tok.encode_batch(list(textos))
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mk = np.array([e.attention_mask for e in enc], dtype=np.int64)
        lg = self.sess.run(["logits"], {"input_ids": ids, "attention_mask": mk})[0]
        return 1.0 / (1.0 + np.exp(-lg))


def cargar_modelo(ruta_artefactos: Path):
    """Carga pesos, tokenizador y configuración una vez, en CPU."""
    return ModeloTexto(ruta_artefactos)


def predecir(modelo, entrada: dict) -> dict:
    eid = str(entrada.get("entrada_id")) if isinstance(entrada, dict) and entrada.get("entrada_id") is not None else "?"

    def env(estado, resultado, avisos):
        return {"contrato": CONTRATO, "modulo": MODULO, "version": VERSION_PAQUETE, "entrada_id": eid,
                "estado": estado, "resultado": resultado, "avisos": list(avisos)}
    try:
        if not isinstance(entrada, dict):
            return env("ERROR", None, ["ENTRADA_INVALIDA"])
        texto, origen = entrada.get("texto"), entrada.get("origen", "ESCRITO")
        if origen not in ("ESCRITO", "TRANSCRIPCION"):
            return env("ERROR", None, ["ORIGEN_INVALIDO"])
        if not isinstance(texto, str):
            return env("ERROR", None, ["TEXTO_INVALIDO"])
        if not texto.strip():
            return env("SIN_DATOS", None, ["TEXTO_VACIO"])
        if len(re.findall(r"\w", texto)) < 3:
            return env("REVISAR", None, ["TEXTO_INSUFICIENTE"])
        avisos = []
        if len(texto) > MAX_CARACTERES:
            texto = texto[:MAX_CARACTERES]; avisos.append("TEXTO_TRUNCADO")
        if entrada.get("idioma", "es") != "es":
            avisos.append("IDIOMA_NO_SOPORTADO")

        fr = fragmentar(texto); its = intenciones(fr)
        P = modelo.probs([f["texto"] for f in fr]) if fr else []
        mejores = {}
        for i, f in enumerate(fr):
            for j, c in enumerate(modelo.codigos):
                p = float(P[i][j])
                if p >= modelo.umbrales[j]:
                    k = (c, its[i])
                    if k not in mejores or p > mejores[k]["score"]:
                        mejores[k] = {"codigo": c, "intencion": its[i], "fragmento": f["texto"], "score": round(p, 4), "_pos": f["inicio"]}
        nec = sorted(mejores.values(), key=lambda d: (d["_pos"], d["codigo"]))
        for d in nec: d.pop("_pos")

        peligro = detectar_peligro(texto)
        urg = urgencia_desde(texto, nec, peligro)
        if any(n["intencion"] == "INCIERTA" for n in nec): avisos.append("INTENCION_INCIERTA")
        if any(n["codigo"] == "RESCUE" for n in nec): avisos.append("REQUIERE_REVISION_HUMANA")
        if peligro: avisos.append("PELIGRO_MENCIONADO")
        res = {"necesidades": nec, "urgencia": urg, "metodo_urgencia": "reglas", "metodo_intencion": "reglas",
               "peligro_mencionado": bool(peligro)}
        revisar = any(a in avisos for a in ("INTENCION_INCIERTA", "REQUIERE_REVISION_HUMANA", "PELIGRO_MENCIONADO", "IDIOMA_NO_SOPORTADO"))
        return env("REVISAR" if revisar else "OK", res, avisos)
    except Exception:
        return env("ERROR", None, ["ERROR_INTERNO"])
