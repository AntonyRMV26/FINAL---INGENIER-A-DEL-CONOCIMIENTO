from uuid import uuid4
from datetime import timedelta
from fastapi.testclient import TestClient
from api import main, core, worker
from api.revisiones import vencida
from test_sira import entorno  # noqa: F401
import json


def test_turno_completo(entorno):
    admin = entorno
    base = "/api/v1"
    assert admin.post(base + "/sesion", json={"clave": core.CLAVE}).status_code == 200

    def crear(nombre):
        r = admin.post(base + "/equipo", json={"nombre": nombre})
        assert r.status_code == 201
        cliente = TestClient(main.app)
        assert (
            cliente.post(
                base + "/sesion", json={"clave": r.json()["clave"]}
            ).status_code
            == 200
        )
        return cliente

    op = crear("Jhordan")
    otro = crear("Polmar")
    assert op.post(base + "/equipo", json={"nombre": "Otra"}).status_code == 403

    def caso(texto):
        res = admin.post(
            base + "/reportes",
            data={"meta": json.dumps({"texto": texto})},
            headers={"Idempotency-Key": str(uuid4())},
        )
        t = worker.tomar()
        assert str(t["id"]) == res.json()["id"]
        f = worker.analizar(t, {"estado": "OK"})
        f["necesidades"] = [
            dict(codigo="FOOD", nombre="Alimentos", estado="DETECTADA", atendido=0)
        ]
        with core.db() as c:
            core.guardar(c, t, f, "SIRA", "Simulación")
        return base + "/incidentes/" + f["id"], res.json()

    a, ra = caso("Necesitamos alimentos.")
    b, rb = caso("Faltan kits de alimentos.")

    def ficha(url):
        return admin.get(url).json()

    def revisar(url, accion, codigo="", cliente=admin, **kw):
        return cliente.post(
            url + "/revisiones",
            json=dict(
                accion=accion,
                codigo=codigo,
                revision=ficha(url)["revision"],
                motivo="Ensayo simulado",
                **kw,
            ),
        )

    assert (
        revisar(a, "ubicar", lat=-12.05, lon=-75.2, referencia="Prueba").status_code
        == 200
    )
    assert (
        revisar(
            a,
            "asignar",
            "REVISIÓN",
            responsable="Jhordan",
            plazo=(core.ahora() + timedelta(hours=1)).isoformat(),
        ).status_code
        == 200
    )
    assert revisar(a, "resolver", "REVISIÓN", cliente=otro).status_code == 403
    assert revisar(a, "empezar", "REVISIÓN", cliente=op).status_code == 200
    assert revisar(a, "resolver", "REVISIÓN", cliente=op).status_code == 200
    assert vencida(
        {"resuelta": False, "plazo": (core.ahora() - timedelta(minutes=1)).isoformat()}
    )
    for ruta, grupo in [(a, "G1"), (b, "G2")]:
        assert (
            revisar(ruta, "revisar").is_success
            and revisar(ruta, "confirmar").is_success
        )
        assert revisar(ruta, "verificar", "FOOD").is_success
        assert revisar(
            ruta, "cuantificar", "FOOD", cantidad=45, grupo=grupo, unidad="kits"
        ).is_success
    payload = dict(
        accion="atender",
        revision=ficha(b)["revision"],
        codigo="FOOD",
        cantidad=30,
        referencia="E-01",
        motivo="Prueba",
        operacion=str(uuid4()),
    )
    url = base + "/necesidades/" + rb["id"] + "/atenciones"
    for _ in range(2):
        assert admin.post(url, json=payload).status_code == 200
    assert admin.post(url, json={**payload, "cantidad": 1}).status_code == 409
    assert revisar(
        a, "vincular", rb["id"], otra_revision=ficha(b)["revision"]
    ).is_success
    assert admin.get(base + "/incidentes").json()["total"] == 1
    assert revisar(b, "resolver", "R06").status_code == 409
    assert revisar(a, "independiente", rb["id"]).is_success
    codigo = ficha(a)["necesidades"][1]["clave"]
    assert revisar(a, "revertir", codigo, cantidad=2, referencia="E-01").is_success
    assert (
        revisar(a, "revertir", codigo, cantidad=29, referencia="E-01").status_code
        == 409
    )
    assert revisar(
        a, "separar", rb["id"], otra_revision=ficha(b)["revision"]
    ).is_success
    assert len(ficha(a)["necesidades"]) == 1 and not ficha(a)["atenciones"]
    assert (
        ficha(b)["necesidades"][0]["atendido"] == 28
        and len(ficha(b)["atenciones"]) == 2
    )
    assert admin.get(base + "/incidentes").json()["total"] == 2
    assert (
        revisar(a, "corregir", dano="LEVE", urgencia="MEDIA").json()["prioridad"][
            "factores"
        ]["D"]
        == 0.5
    )
    alerta = rb["consulta"] + "/aclaraciones"
    dato = {"texto": "La entrega fue parcial", "id": str(uuid4())}
    assert (
        op.post(alerta, json=dato, headers={"X-Acuse": ra["acuse"]}).status_code == 403
    )
    for _ in range(2):
        assert op.post(alerta, json=dato, headers={"X-Acuse": rb["acuse"]}).is_success
    assert len(ficha(b)["aclaraciones"]) == 1
    assert admin.patch(base + "/equipo/Jhordan?activo=false").is_success
    assert op.get(a).status_code == 403
    assert (
        op.post(base + "/sesion", json={"clave": "clave-incorrecta"}).status_code == 403
    )
