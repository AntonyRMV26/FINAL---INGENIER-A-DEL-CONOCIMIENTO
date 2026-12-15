import json, math
from pathlib import Path
from inferencia import cargar_modelo, predecir

base = Path(__file__).resolve().parent
e = base / "ejemplos"


def comparar(real, patron, tol=1e-3):
    if isinstance(patron, dict):
        assert isinstance(real, dict) and real.keys() == patron.keys(), (real, patron)
        for clave, valor in patron.items():
            comparar(real[clave], valor, tol)
    elif isinstance(patron, list):
        assert isinstance(real, list) and len(real) == len(patron), (real, patron)
        for a, b in zip(real, patron):
            comparar(a, b, tol)
    elif type(patron) in (int, float):
        assert type(real) in (int, float)
        assert math.isclose(real, patron, rel_tol=tol, abs_tol=tol), (real, patron)
    else:
        assert type(real) is type(patron) and real == patron, (real, patron)


def leer(nombre):
    return json.loads((e / nombre).read_text(encoding="utf-8"))


modelo = cargar_modelo(base / "artefactos")

# 1) caso válido mixto (solicitud + entrega)
x = leer("entrada.json")
r = predecir(modelo, x)
assert r["entrada_id"] == x["entrada_id"] and r["estado"] == "OK"
json.dumps(r, allow_nan=False)
esperado = leer("salida_esperada.json")
comparar(r, esperado)
comparar(predecir(modelo, x), esperado)          # mismo objeto, misma respuesta

# 2) transcripción sin puntuación
xt = leer("entrada_transcripcion.json")
comparar(predecir(modelo, xt), leer("salida_esperada_transcripcion.json"))

# 3) entrada inválida (texto vacío)
inval = leer("entrada_invalida.json")
fallo = predecir(modelo, inval)
assert fallo["estado"] in {"SIN_DATOS", "ERROR", "REVISAR"}
assert fallo["avisos"] and fallo["entrada_id"] == inval["entrada_id"] and fallo["resultado"] is None
json.dumps(fallo, allow_nan=False)

# 4) una entrega de agua mencionada NO es una solicitud de agua (no abre ni cierra necesidad por sí sola)
nec = {(n["codigo"], n["intencion"]) for n in r["resultado"]["necesidades"]}
assert ("WATER", "SOLICITA") not in nec, nec

# Casos de aceptación con mensajes escritos. Un incidente puede no contener una solicitud.
for texto, pares in [
    ("Ofrecemos agua", {("WATER", "OFRECE")}),
    ("No falta agua, falta abrigo", {("WATER", "NIEGA"), ("CLOTHING", "SOLICITA")}),
    ("Se inundó la calle", set()),
]:
    respuesta = predecir(modelo, dict(x, texto=texto, origen="ESCRITO"))
    assert respuesta["estado"] in ("OK", "REVISAR"), respuesta
    recibidos = {(n["codigo"], n["intencion"]) for n in respuesta["resultado"]["necesidades"]}
    assert recibidos == pares, (texto, recibidos)

print("prueba.py OK ·", len(r["resultado"]["necesidades"]), "necesidades en el caso mixto")
