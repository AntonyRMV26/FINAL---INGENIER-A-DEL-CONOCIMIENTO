"""Control de calidad local del paquete de IMAGEN. Uso: python prueba.py"""
import io
import json
import math
import socket
import sys
import tempfile
from pathlib import Path

from PIL import Image

from inferencia import CLASES, cargar_modelo, predecir

base = Path(__file__).resolve().parent
e = base / "ejemplos"
TOL = 1e-4  # tolerancia entre CPUs para los scores
CAMPOS = {"contrato", "modulo", "version", "entrada_id", "estado", "resultado", "avisos"}


def comparar(real, patron, tol=TOL):
    """Comparación de la plantilla SIRA p. 63."""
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
    x = json.loads((e / nombre).read_text(encoding="utf-8"))
    if x.get("ruta"):
        x["ruta"] = str((e / x["ruta"]).resolve())
    return x


def validar_envoltura(r, x, estado):
    assert set(r) == CAMPOS, r
    assert r["contrato"] == "1.0" and r["modulo"] == "imagen" and r["version"] == "1.0.0"
    assert r["entrada_id"] == x.get("entrada_id") and r["estado"] == estado, r
    assert isinstance(r["avisos"], list)
    if estado in ("ERROR", "SIN_DATOS"):
        assert r["resultado"] is None and r["avisos"]
    json.dumps(r, allow_nan=False)  # sin NaN, tensores ni escalares NumPy


def sin_red(*args, **kwargs):
    raise AssertionError("La inferencia intentó usar la red")


def main():
    socket.socket.connect = sin_red
    modelo = cargar_modelo(base / "artefactos")

    # 1. Caso válido: reproduce la salida esperada, dos veces con el mismo objeto.
    x, esperado = leer("entrada.json"), leer("salida_esperada.json")
    r = predecir(modelo, x)
    validar_envoltura(r, x, "OK")
    comparar(r, esperado)
    comparar(predecir(modelo, x), esperado)
    scores = r["resultado"]["scores"]
    assert set(scores) == set(CLASES) and abs(sum(scores.values()) - 1) < 1e-3
    assert r["resultado"]["severidad"] == max(scores, key=scores.get)
    print("OK  caso válido y repetición")

    # 2. Archivo dañado.
    mala = leer("entrada_invalida.json")
    r_mala = predecir(modelo, mala)
    validar_envoltura(r_mala, mala, "ERROR")
    assert r_mala["avisos"] == ["IMAGEN_INVALIDA"]
    print("OK  archivo dañado")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 3. Archivo inexistente y JPEG truncado.
        bytes_jpg = io.BytesIO()
        Image.open(x["ruta"]).convert("RGB").save(bytes_jpg, "JPEG")
        (tmp / "cortada.jpg").write_bytes(bytes_jpg.getvalue()[: len(bytes_jpg.getvalue()) // 2])
        for nombre in ("no_existe.jpg", "cortada.jpg"):
            y = {"entrada_id": "E-X", "ruta": str(tmp / nombre)}
            validar_envoltura(predecir(modelo, y), y, "ERROR")
        print("OK  inexistente y truncado")

        # 4. La misma foto rotada con etiqueta EXIF debe dar la misma salida.
        original = Image.open(x["ruta"]).convert("RGB")
        original.save(tmp / "recta.png")
        exif = Image.Exif()
        exif[274] = 6  # orientación: girar 90° en sentido horario al mostrar
        original.transpose(Image.Transpose.ROTATE_90).save(tmp / "rotada.png", exif=exif)
        a, b = (predecir(modelo, {"entrada_id": "E-R", "ruta": str(tmp / n)})
                for n in ("recta.png", "rotada.png"))
        comparar(b, a)
        print("OK  orientación EXIF")

        if modelo.get("lado_minimo", 0) > 0:
            original.resize((24, 24)).save(tmp / "mini.png")
            mini = {"entrada_id": "E-MINI", "ruta": str(tmp / "mini.png")}
            reducida = predecir(modelo, mini)
            validar_envoltura(reducida, mini, "REVISAR")
            assert "RESOLUCION_BAJA" in reducida["avisos"]

    # 5. Sin ruta.
    for y in ({"entrada_id": "E-0"}, {"entrada_id": "E-0", "ruta": ""}):
        r0 = predecir(modelo, y)
        validar_envoltura(r0, y, "SIN_DATOS")
        assert r0["avisos"] == ["RUTA_NO_PROPORCIONADA"]
    print("OK  sin ruta")

    # 6. Abstención: se fuerza con un umbral imposible sobre una copia.
    dudoso = predecir({**modelo, "umbral": 1.01}, x)
    validar_envoltura(dudoso, x, "REVISAR")
    assert dudoso["resultado"]["severidad"] is None
    assert dudoso["resultado"]["calidad"] == "DUDOSA"
    assert dudoso["avisos"] == ["EVIDENCIA_INSUFICIENTE"]
    print("OK  abstención")
    print("\nPaquete aceptado.")


if __name__ == "__main__":
    sys.exit(main())
