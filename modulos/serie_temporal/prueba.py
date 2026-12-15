"""Prueba offline del paquete restaurado, ejecutable desde cualquier directorio."""
import json
import math
from pathlib import Path

from inferencia import cargar_modelo, predecir


def probar():
    base = Path(__file__).resolve().parent
    modelo = cargar_modelo(base / "artefactos")

    def leer(nombre):
        return json.loads((base / "ejemplos" / nombre).read_text(encoding="utf-8"))

    entrada = leer("entrada.json")
    patron = leer("salida_esperada.json")
    real = predecir(modelo, entrada)
    assert real == predecir(modelo, entrada)
    json.dumps(real, allow_nan=False)
    assert real["estado"] == "OK"
    mm = real["resultado"].pop("acumulado_mm")
    esperado = patron["resultado"].pop("acumulado_mm")
    assert real == patron and math.isclose(mm, esperado, abs_tol=1e-4, rel_tol=1e-5)
    casos = [
        (leer("entrada_invalida.json"), "SIN_DATOS", "VENTANA_INCOMPLETA"),
        (leer("fuera_cobertura.json"), "SIN_DATOS", "FUERA_COBERTURA"),
        (dict(entrada, variables=entrada["variables"][::-1]), "ERROR", "ESQUEMA_INVALIDO"),
        (dict(entrada, corte="2025-11-09T12:30:00-05:00"), "ERROR", "ESQUEMA_INVALIDO"),
        (dict(entrada, filas=[[0, 10, 1000, None]] + entrada["filas"][1:]),
         "SIN_DATOS", "VENTANA_INCOMPLETA"),
    ]
    for x, estado, aviso in casos:
        r = predecir(modelo, x)
        json.dumps(r, allow_nan=False)
        assert r["estado"] == estado and r["resultado"] is None
        assert r["avisos"] == [aviso] and r["entrada_id"] == x["entrada_id"]
    print(f"Contrato 1.0 verificado en CPU | {entrada['corte']} | {mm:.4f} mm en 6 horas")


if __name__ == "__main__":
    probar()
