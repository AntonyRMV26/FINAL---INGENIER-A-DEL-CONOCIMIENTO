"""Pruebas aisladas en un esquema de PostgreSQL exclusivo de esta ejecución."""

from uuid import uuid4
import json
import pytest
from fastapi.testclient import TestClient
from api.reglas import intervalo, banda
from api import worker, main, core


def test_casos_del_motor():
    factores = dict(U=0.5, D=1, N=1, M=1, T=0.5)
    assert intervalo(factores)["nivel"] == "P1"
    assert intervalo(factores)["min"] == 80
    assert intervalo(dict(factores, M=0))["min"] == 65
    caso = intervalo(dict(factores, D=None))
    assert (caso["nivel"], caso["min"], caso["max"]) == ("PV", 55, 80)
    assert intervalo(factores, excluir=["M"])["min"] == pytest.approx(76.470588)
    assert intervalo({}, True)["nivel"] == "P1"
    assert [banda(v) for v in [34.9, 35, 60, 79.99, 80]] == [
        "P4",
        "P3",
        "P2",
        "P2",
        "P1",
    ]


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    schema = "prueba_" + uuid4().hex
    with core.db() as c:
        c.execute("CREATE SCHEMA " + schema)
    try:
        monkeypatch.setenv("PGOPTIONS", "-c search_path=" + schema + ",public")
        for m in [main, worker, core]:
            monkeypatch.setattr(m, "MEDIA", tmp_path)
        with TestClient(main.app) as cliente:
            yield cliente
    finally:
        with core.db() as c:
            c.execute("DROP SCHEMA " + schema + " CASCADE")


def test_flujo(entorno):
    cli = entorno
    pref = "/api/v1"

    def enviar(meta, archivo=None, clave=None):
        return cli.post(
            pref + "/reportes",
            data={"meta": json.dumps(meta)},
            files={"foto": ("ejemplo.png", archivo, "image/png")} if archivo else None,
            headers={"Idempotency-Key": str(clave or uuid4())},
        )

    datos = {
        "texto": "Ya recibimos agua. Falta alojamiento.",
        "lat": -12.062,
        "lon": -75.21,
    }
    assert enviar({}).status_code == 422
    assert enviar({"texto": "x", "lat": 90}).status_code == 422
    assert enviar(datos, b"invalido").status_code == 422
    assert enviar(datos, b"x" * (8 * 1024**2 + 1)).status_code == 413
    clave = uuid4()
    foto = (core.MOD / "imagen/ejemplos/patron.png").read_bytes()
    acuse = enviar(datos, foto, clave)
    assert acuse.status_code == 202
    r = acuse.json()
    assert enviar(datos, foto, clave).json()["id"] == r["id"]
    assert enviar({"texto": "Otro reporte"}, foto, clave).status_code == 409
    assert cli.get(r["consulta"]).status_code == 403
    assert cli.get(r["consulta"], headers={"X-Acuse": r["acuse"]}).status_code == 200
    ruta = pref + "/incidentes/" + r["id"]
    assert cli.get(ruta + "/foto").status_code == 403
    assert (
        cli.post(
            ruta + "/revisiones",
            json={
                "accion": "prioridad",
                "codigo": "P2",
                "motivo": "prueba",
                "revision": 1,
            },
        ).status_code
        == 403
    )
    trabajador = worker.tomar()
    assert str(trabajador["id"]) == r["id"] and worker.tomar() is None
    worker.cargar()
    ventana = json.loads(
        (core.MOD / "serie_temporal/ejemplos/entrada.json").read_bytes()
    )
    clima = worker.ejecutar("serie_temporal", ventana)
    f = worker.analizar(trabajador, clima)
    assert f["modelos"]["imagen"]["estado"] == "OK"
    assert f["modelos"]["serie_temporal"]["resultado"]["acumulado_mm"] == pytest.approx(
        3.940078
    )
    assert f["prioridad"]["factores"]["M"] is None
    assert [n["codigo"] for n in f["necesidades"]] == ["SHELTER"]
    with core.db() as c:
        core.guardar(c, trabajador, f, "SIRA", "Análisis original")
    token = cli.post(pref + "/acceso", json={"clave": core.CLAVE}).json()["codigo"]
    assert cli.post(pref + "/sesion", json={"clave": token}).status_code == 200
    assert cli.post(pref + "/sesion", json={"clave": token}).status_code == 403
    assert cli.get(ruta + "/foto").status_code == 200
    pdf = cli.get(ruta + "/informe?revision=1").content
    assert pdf.startswith(b"%PDF")

    def revisar(a, codigo="", **kwargs):
        v = cli.get(ruta).json()["revision"]
        return cli.post(
            ruta + "/revisiones",
            json=dict(
                accion=a, codigo=codigo, motivo="Ensayo de prueba", revision=v, **kwargs
            ),
        )

    assert revisar("revisar").status_code == 200
    assert revisar("confirmar").status_code == 200
    assert revisar("cerrar").status_code == 409
    assert revisar("verificar", "SHELTER").status_code == 200
    assert (
        revisar(
            "cuantificar", "SHELTER", cantidad=2, grupo="G1", unidad="plazas"
        ).status_code
        == 200
    )
    assert revisar("atender", "SHELTER", cantidad=1, referencia="E1").status_code == 200
    assert revisar("atender", "SHELTER", cantidad=1, referencia="E1").status_code == 409
    assert revisar("atender", "SHELTER", cantidad=1, referencia="E2").status_code == 200
    for t in f["tareas"]:
        assert revisar("resolver", t["regla"]).status_code == 200
    assert revisar("cerrar").status_code == 200
    assert cli.get(ruta + "/informe?revision=1").content == pdf
    assert cli.get(ruta).json()["situacion"] == "CERRADO"
    assert cli.delete(pref + "/sesion").status_code == 200
    assert cli.get(ruta).status_code == 403


def test_coincidencias(entorno):
    from api.coincidencias import similitud, sugerir
    from api.demo import sembrar
    from psycopg.types.json import Jsonb

    assert similitud("agua", "agua", 50, 24) == pytest.approx(0.915)
    assert similitud("", "", 50, 24) is None
    with core.db() as c:
        sembrar(c)
        sembrar(c)
        assert c.execute("SELECT count(*) AS n FROM reportes").fetchone()["n"] == 8
        primero = c.execute(
            "SELECT id FROM reportes ORDER BY numero LIMIT 1"
        ).fetchone()["id"]
        c.execute(
            """INSERT INTO reportes (id, clave, huella, meta, punto, ficha)
            SELECT %s, 'caso-doble', huella, meta, punto, %s FROM reportes WHERE id=%s""",
            (uuid4(), Jsonb({"situacion": "PROPUESTO"}), primero),
        )
        pares = sugerir(c, primero)
        assert len(pares) == 1
        assert pares[0]["similitud"] == pytest.approx(1)


def test_fuera_de_cobertura():
    r = {
        "meta": {"lat": -12.75, "lon": -77.34},
        "foto": None,
        "id": uuid4(),
        "numero": 101,
        "recibido": core.ahora(),
    }
    resultado = worker.analizar(r, {"estado": "OK"})
    assert resultado["modelos"]["serie_temporal"]["avisos"] == ["FUERA_COBERTURA"]
    assert resultado["prioridad"]["factores"]["M"] is None
