"""Flujo de voz en el esquema efímero de integración."""

import io
import json
import wave
from uuid import uuid4

import pytest
from test_sira import entorno  # noqa: F401

from api import core, worker
from modulos.texto.inferencia import detectar_peligro


@pytest.mark.parametrize(
    "frase",
    [
        "¡Nos están agrediendo!",
        "Están atacándome.",
        "Hay una persona que está en peligro",
        "No hay heridos, pero nos están golpeando",
        "Me estoy muriendo.",
        "Ayúdame, estoy muriendo",
        "Necesito socorros",
        "Estoy debajo de escombros",
        "Estamos bajo los escombros",
        "Una familia quedó entre las ruinas",
        "Hay gente debajo de los escombros",
        "No puedo respirar",
        "Se está asfixiando",
    ],
)
def test_riesgo_personal(frase):
    assert detectar_peligro(frase)


@pytest.mark.parametrize(
    "frase",
    [
        "Ya no estamos en peligro",
        "No me están agrediendo",
        "Nadie nos está atacando",
        "Ofrecemos ayuda para la inundación",
        "No hay personas bajo los escombros",
        "Estamos retirando los escombros",
        "No estoy debajo de escombros",
        "No necesito socorros",
        "Me estoy muriendo de risa",
        "No me estoy muriendo",
        "No hay heridos",
    ],
)
def test_sin_riesgo_afirmado(frase):
    assert not detectar_peligro(frase)


def test_reevaluar_conserva_original(entorno, monkeypatch):  # noqa: F811
    worker.cargar()
    modulo, (_, comparador) = worker.CARGADOS["audio"]
    monkeypatch.setitem(
        worker.CARGADOS,
        "audio",
        (modulo, (lambda *a, **k: "Estoy bajo los escombros.", comparador)),
    )
    envio = enviar(entorno, wav(), texto="Necesitamos socorros").json()
    ruta = "/api/v1/incidentes/" + envio["id"]
    fila = worker.tomar()
    f = worker.analizar(fila, {})
    assert f["prioridad"]["visible"] == "P1"
    assert f["prioridad"]["factores"]["U"] == 1
    # Simular la ficha conservada con las reglas anteriores.
    f.pop("reglas_texto")
    f["tareas"] = [t for t in f["tareas"] if t["regla"] != "R01"]
    f["prioridad"].update(nivel="PV", visible="PV", peligro=False)
    for salida in (f["modelos"]["texto"], f["modelos"]["audio"]["analisis"]):
        assert salida["resultado"]["peligro_mencionado"]
        salida["resultado"].update(peligro_mencionado=False, urgencia="MEDIA")
        salida["avisos"].remove("PELIGRO_MENCIONADO")
    with core.db() as c:
        core.guardar(c, fila, f, "SIRA", "Original")
    entorno.post("/api/v1/sesion", json={"clave": core.CLAVE})
    assert entorno.get(ruta).json()["alertas_nuevas"] == ["texto", "voz"]
    op = {
        "accion": "actualizar_urgencia",
        "revision": 1,
        "motivo": "Revisión del piloto",
    }
    actual = entorno.post(ruta + "/revisiones", json=op).json()
    assert actual["revision"] == 2 and actual["prioridad"]["visible"] == "P1"
    assert actual["prioridad"]["factores"]["U"] == 1
    assert len([t for t in actual["tareas"] if t["regla"] == "R01"]) == 1
    assert entorno.get(ruta).json()["alertas_nuevas"] == []
    assert entorno.get(envio["consulta"]).json()["resumen"]["prioridad"] == "PV"
    assert (
        entorno.post(ruta + "/revisiones", json={**op, "revision": 2}).status_code
        == 409
    )


def test_prioridad_de_voz_independiente_de_foto(entorno, monkeypatch):  # noqa: F811
    worker.cargar()
    modulo, (_, comparador) = worker.CARGADOS["audio"]
    monkeypatch.setitem(
        worker.CARGADOS,
        "audio",
        (modulo, (lambda *a, **k: "Ayuda, nos están matando", comparador)),
    )
    original = (core.MOD / "imagen/ejemplos/patron.png").read_bytes()
    resp = entorno.post(
        "/api/v1/reportes",
        data={"meta": "{}"},
        files={
            "audio": ("nota.wav", wav(), "audio/wav"),
            "foto": ("imagen.png", original, "image/png"),
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    r = worker.tomar()
    f = worker.analizar(r, {})
    assert f["modelos"]["audio"]["analisis"]["resultado"]["urgencia"] == "ALTA"
    assert f["prioridad"]["visible"] == "P1"
    assert any(t["regla"] == "R01" for t in f["tareas"])
    with core.db() as c:
        core.guardar(c, r, f, "SIRA", "Inicial")
    entorno.post("/api/v1/sesion", json={"clave": core.CLAVE})
    rev = entorno.post(
        "/api/v1/incidentes/" + resp.json()["id"] + "/revisiones",
        json={
            "accion": "corregir",
            "dano": "DESCONOCIDO",
            "motivo": "Patrón de prueba",
            "revision": 1,
        },
    ).json()
    assert rev["prioridad"]["factores"]["D"] is None
    assert rev["prioridad"]["visible"] == "P1"
    assert rev["modelos"]["imagen"] == f["modelos"]["imagen"]


def wav(segundos=1, muestra=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(muestra.to_bytes(2, "little") * 16000 * segundos)
    return buf.getvalue()


def enviar(cli, datos, clave=None, texto=""):
    return cli.post(
        "/api/v1/reportes",
        data={"meta": json.dumps({"texto": texto})},
        files={"audio": ("voz.wav", datos, "audio/wav")},
        headers={"Idempotency-Key": str(clave or uuid4())},
    )


def test_limites_y_silencio(entorno):  # noqa: F811
    assert enviar(entorno, b"falso").status_code == 422
    assert enviar(entorno, wav(61)).status_code == 413
    assert enviar(entorno, b"x" * (12 * 1024**2 + 1)).status_code == 413
    k = uuid4()
    r = enviar(entorno, wav(muestra=0), k)
    assert r.status_code == 202
    reintento = enviar(entorno, wav(muestra=0), k).json()
    assert reintento["id"] == r.json()["id"]
    assert reintento["numero"] == r.json()["numero"]
    assert enviar(entorno, wav(), k).status_code == 409
    worker.cargar()
    assert worker.VERSIONES["audio"] == "1.0.0"
    f = worker.analizar(worker.tomar(), {})
    assert f["modelos"]["audio"]["avisos"] == ["SIN_VOZ"]
    assert not f["necesidades"] and "analisis" not in f["modelos"]["audio"]


@pytest.mark.parametrize("duracion", [1, 31])
def test_voz_y_revision(entorno, monkeypatch, duracion):  # noqa: F811
    worker.cargar()
    modulo, (_, comparador) = worker.CARGADOS["audio"]
    assert comparador is not None
    original = "Ya recibimos agua. Falta alojamiento."
    monkeypatch.setitem(
        worker.CARGADOS, "audio", (modulo, (lambda *a, **k: original, comparador))
    )
    resp = enviar(entorno, wav(duracion), texto="Necesitamos agua.")
    ruta = "/api/v1/incidentes/" + resp.json()["id"]
    assert entorno.get(ruta + "/audio").status_code == 403
    r = worker.tomar()
    f = worker.analizar(r, {})
    a = f["modelos"]["audio"]
    if duracion > 30:
        assert a["estado"] == "REVISAR" and "analisis" not in a
        assert {n["codigo"] for n in f["necesidades"]} == {"WATER"}
    else:
        assert a["analisis"]["resultado"]["necesidades"]
        assert a["resultado"]["urgencia_experimental"]
        assert {n["codigo"] for n in f["necesidades"]} == {"SHELTER", "WATER"}
        assert "R05" in {t["regla"] for t in f["tareas"]}
    with core.db() as c:
        core.guardar(c, r, f, "SIRA", "Inicial")
    assert entorno.post("/api/v1/sesion", json={"clave": core.CLAVE}).status_code == 200
    assert (
        entorno.get(ruta + "/audio", headers={"Range": "bytes=0-3"}).content == b"RIFF"
    )
    op = {
        "accion": "transcribir",
        "transcripcion": "Necesitamos agua.",
        "revision": 1,
        "motivo": "Escucha de prueba",
        "operacion": str(uuid4()),
    }
    for _ in range(2):
        nueva = entorno.post(ruta + "/revisiones", json=op).json()
        assert nueva["revision"] == 2
        a = nueva["modelos"]["audio"]
        assert a["resultado"]["transcripcion"] == original
        assert (
            a["revision_texto"] == 2 and a["correccion"]["texto"] == op["transcripcion"]
        )
        assert [n["codigo"] for n in nueva["necesidades"]] == ["WATER"]
        assert all(t["resuelta"] for t in nueva["tareas"] if t["regla"] == "VOZ")
    assert entorno.get(ruta + "/informe?revision=2").content.startswith(b"%PDF")
    entorno.delete("/api/v1/sesion")
    consulta = resp.json()["consulta"]
    assert entorno.get(consulta).status_code == 403
    otro = enviar(entorno, wav()).json()["acuse"]
    assert entorno.get(consulta, headers={"X-Acuse": otro}).status_code == 403
    datos = entorno.get(consulta, headers={"X-Acuse": resp.json()["acuse"]}).json()
    assert datos["resumen"]["transcripcion"] == original
    assert datos["resumen"]["prioridad"] == f["prioridad"]["nivel"]
    assert "Escucha de prueba" not in json.dumps(datos)
    assert not {"historial", "fuentes", "modelos", "autor"} & datos["resumen"].keys()
