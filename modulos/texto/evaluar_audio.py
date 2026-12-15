"""Compara referencia humana y Whisper con el mismo paquete ONNX de texto."""
import argparse
import csv
import json
from pathlib import Path

from inferencia import cargar_modelo, predecir


def clasificar(modelo, clip, texto):
    salida = predecir(modelo, {"entrada_id": clip, "idioma": "es",
                              "origen": "TRANSCRIPCION", "texto": texto})
    if salida["estado"] == "ERROR":
        raise RuntimeError(f"Error de inferencia en {clip} {salida['avisos']}")
    # Una transcripción vacía cuenta como una predicción sin necesidades.
    resultado = salida["resultado"] or {}
    return {(n["codigo"], n["intencion"]) for n in resultado.get("necesidades", [])}


def evaluar(modelo, ruta):
    esperados = {}
    predicciones = {"referencia": {}, "texto_asr": {}}
    cambios = []
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        filas = csv.DictReader(archivo)
        campos = {"clip_id", "particion", "referencia", "texto_asr", "necesidades"}
        faltan = campos.difference(filas.fieldnames or [])
        if faltan:
            raise ValueError(f"Faltan columnas {sorted(faltan)}")
        for fila in filas:
            if any(fila[k] is None for k in campos):
                raise ValueError(f"Fila incompleta en línea {filas.line_num}")
            if fila["particion"].strip().lower() != "prueba":
                continue
            clip = fila["clip_id"].strip()
            if not clip or clip in esperados or not fila["referencia"].strip():
                raise ValueError(f"ID vacío, repetido o sin referencia en línea {filas.line_num}")
            codigos = {s.split(":", 1)[0].strip() for s in fila["necesidades"].split(";") if s.strip()}
            if codigos.difference(modelo.codigos):
                raise ValueError(f"Categorías desconocidas en {clip}")
            esperados[clip] = codigos
            manual, asr = (clasificar(modelo, clip, fila[k]) for k in ("referencia", "texto_asr"))
            predicciones["referencia"][clip] = {c for c, _ in manual}
            predicciones["texto_asr"][clip] = {c for c, _ in asr}
            if manual != asr:
                cambios.append({"clip_id": clip, "referencia": sorted(manual), "texto_asr": sorted(asr)})

    if not esperados:
        raise ValueError("No hay filas de prueba")
    # El mismo conjunto de categorías con soporte humano para ambas entradas.
    soporte = sorted(set().union(*esperados.values()))
    if not soporte:
        raise ValueError("No hay categorías anotadas para calcular F1 macro")

    def f1_macro(pred):
        valores = []
        for categoria in soporte:
            reales = {i for i in esperados if categoria in esperados[i]}
            positivos = {i for i in pred if categoria in pred[i]}
            valores.append(2 * len(reales & positivos) / (len(reales) + len(positivos)))
        return sum(valores) / len(valores)

    manual = f1_macro(predicciones["referencia"])
    asr = f1_macro(predicciones["texto_asr"])
    return {"n": len(esperados), "categorias_evaluadas": soporte,
            "f1_macro_manual": manual, "f1_macro_asr": asr, "delta_f1": asr - manual,
            "cambios_de_categoria_o_intencion": cambios}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    modelo = cargar_modelo(Path(__file__).resolve().parent / "artefactos")
    print(json.dumps(evaluar(modelo, args.csv), ensure_ascii=False, indent=2))
