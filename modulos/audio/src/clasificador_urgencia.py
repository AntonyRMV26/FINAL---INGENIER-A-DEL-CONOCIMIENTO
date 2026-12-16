import argparse
import json
import sys
from pathlib import Path
from typing import Callable

import joblib
import mlflow
import numpy as np
import pandas as pd
import soundfile as sf
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.pipeline import Pipeline
from transformers import WhisperForConditionalGeneration, WhisperProcessor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from texto import normalizar
from evaluacion_rubricas import metricas_error_asr, validar_dataset_entrenable

LABELS = ["Baja", "Media", "Alta"]
DATASET_PATH = ROOT / "data" / "manifests" / "dataset_urgencia_borrador.csv"
WHISPER_DIR = ROOT / "modelos" / "whisper-base-slr73-sin-fuga-final"
MODEL_PATH = ROOT / "modelos" / "clasificador_urgencia_tfidf_prototipo.joblib"
RESULTS_DIR = ROOT / "resultados"


def crear_modelo_clasificador() -> Pipeline:
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=1,
                    sublinear_tf=True,
                ),
            ),
            (
                "clasificador",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=2000,
                    random_state=42,
                ),
            ),
        ]
    )


def predecir_transcripcion(texto: str, modelo: Pipeline) -> dict[str, object]:
    texto_normalizado = normalizar(texto)
    if not texto_normalizado:
        raise ValueError("La transcripción está vacía; no se puede clasificar.")

    probabilidades = modelo.predict_proba([texto_normalizado])[0]
    clases = modelo.named_steps["clasificador"].classes_
    indice = int(np.argmax(probabilidades))
    return {
        "urgencia": str(clases[indice]),
        "confianza": float(probabilidades[indice]),
        "probabilidades": {
            str(clase): float(probabilidad)
            for clase, probabilidad in zip(clases, probabilidades)
        },
    }


def clasificar_audio(
    ruta_audio: Path,
    transcriptor: Callable[[Path], str],
    clasificador_texto: Callable[[str], dict[str, object]],
) -> dict[str, object]:
    transcripcion = transcriptor(ruta_audio)
    prediccion = clasificador_texto(transcripcion)
    urgencia = prediccion.get("urgencia")
    if urgencia not in LABELS:
        raise ValueError(f"El clasificador devolvió una etiqueta no válida: {urgencia!r}")
    return {
        "archivo": str(ruta_audio),
        "transcripcion": transcripcion,
        **prediccion,
        "revision_humana_requerida": True,
    }


def cargar_whisper() -> tuple[WhisperProcessor, WhisperForConditionalGeneration, str, torch.dtype]:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    processor = WhisperProcessor.from_pretrained(str(WHISPER_DIR))
    model = WhisperForConditionalGeneration.from_pretrained(
        str(WHISPER_DIR),
        dtype=dtype,
    ).to(device).eval()
    model.generation_config.language = "spanish"
    model.generation_config.task = "transcribe"
    model.generation_config.forced_decoder_ids = None
    return processor, model, device, dtype


def transcribir_audio(
    ruta_audio: Path,
    processor: WhisperProcessor,
    model: WhisperForConditionalGeneration,
    device: str,
    dtype: torch.dtype,
) -> str:
    audio, sample_rate = sf.read(ruta_audio, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sample_rate != 16_000:
        raise ValueError(
            f"El audio debe estar a 16 kHz; {ruta_audio} está a {sample_rate} Hz."
        )

    inputs = processor(
        audio,
        sampling_rate=sample_rate,
        return_tensors="pt",
        truncation=False,
        padding="longest",
    )
    features = inputs.input_features.to(device=device, dtype=dtype)
    with torch.inference_mode():
        generated_ids = model.generate(
            input_features=features,
            return_timestamps=True,
            do_sample=False,
            num_beams=1,
        )
    return processor.batch_decode(generated_ids, skip_special_tokens=True)[0].strip()


def transcribir_dataset(
    data: pd.DataFrame,
    processor: WhisperProcessor,
    model: WhisperForConditionalGeneration,
    device: str,
    dtype: torch.dtype,
) -> list[str]:
    transcripciones = []
    for index, row in enumerate(data.itertuples(index=False), start=1):
        ruta_audio = (ROOT / row.archivo).resolve()
        if not ruta_audio.is_file():
            raise FileNotFoundError(f"No se encontró el audio: {ruta_audio}")
        transcripciones.append(
            transcribir_audio(ruta_audio, processor, model, device, dtype)
        )
        if index % 10 == 0 or index == len(data):
            print(f"Transcritos {index}/{len(data)} audios")
    return transcripciones


def entrenar_y_evaluar() -> None:
    data = pd.read_csv(DATASET_PATH)
    required = {"id", "archivo", "particion", "urgencia", "texto_referencia"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Faltan columnas en el manifiesto: {sorted(missing)}")
    if data["id"].duplicated().any() or data["texto_referencia"].isna().any():
        raise ValueError("El manifiesto tiene IDs duplicados o referencias vacías.")
    if set(data["urgencia"]) != set(LABELS):
        raise ValueError(f"Se esperaban las etiquetas {LABELS}.")

    training_audit = data.copy()
    if "id_muestra" not in training_audit.columns:
        training_audit["id_muestra"] = training_audit["id"]
    if "particion_final" not in training_audit.columns:
        training_audit["particion_final"] = training_audit["particion"]
    validar_dataset_entrenable(training_audit)
    data["particion"] = data["particion_final"]
    train_mask = data["particion"].eq("train")
    validation_mask = data["particion"].eq("validation")
    test_mask = data["particion"].eq("test")
    if not train_mask.any() or not validation_mask.any() or not test_mask.any():
        raise ValueError(
            "La partición final debe contener train, validation y test."
        )

    processor, whisper, device, dtype = cargar_whisper()
    data["transcripcion_whisper"] = transcribir_dataset(
        data, processor, whisper, device, dtype
    )
    del whisper
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    data["texto_modelo"] = data["transcripcion_whisper"].map(normalizar)
    if data["texto_modelo"].eq("").any():
        raise ValueError("Whisper produjo transcripciones vacías.")
    data["texto_manual_modelo"] = data["transcripcion_normalizada"]
    data["wer_whisper"] = [
        metricas_error_asr([reference], [hypothesis])["wer"]
        for reference, hypothesis in zip(
            data["transcripcion_literal_revisada"], data["transcripcion_whisper"]
        )
    ]
    data["cer_whisper"] = [
        metricas_error_asr([reference], [hypothesis])["cer"]
        for reference, hypothesis in zip(
            data["transcripcion_literal_revisada"], data["transcripcion_whisper"]
        )
    ]

    classifier = crear_modelo_clasificador()
    classifier.fit(data.loc[train_mask, "texto_modelo"], data.loc[train_mask, "urgencia"])

    validation_data = data.loc[validation_mask].copy()
    validation_predictions = classifier.predict(validation_data["texto_modelo"])
    test_data = data.loc[test_mask].copy()
    predictions = classifier.predict(test_data["texto_modelo"])
    manual_predictions = classifier.predict(test_data["texto_manual_modelo"])
    probabilities = classifier.predict_proba(test_data["texto_modelo"])
    report = classification_report(
        test_data["urgencia"],
        predictions,
        labels=LABELS,
        output_dict=True,
        zero_division=0,
    )
    metrics = {
        "accuracy_validation_asr": float(
            accuracy_score(validation_data["urgencia"], validation_predictions)
        ),
        "macro_f1_validation_asr": float(
            f1_score(
                validation_data["urgencia"],
                validation_predictions,
                labels=LABELS,
                average="macro",
                zero_division=0,
            )
        ),
        "accuracy": float(accuracy_score(test_data["urgencia"], predictions)),
        "accuracy_texto_manual": float(
            accuracy_score(test_data["urgencia"], manual_predictions)
        ),
        "macro_f1": float(
            f1_score(
                test_data["urgencia"],
                predictions,
                labels=LABELS,
                average="macro",
                zero_division=0,
            )
        ),
        "macro_f1_texto_manual": float(
            f1_score(
                test_data["urgencia"],
                manual_predictions,
                labels=LABELS,
                average="macro",
                zero_division=0,
            )
        ),
        "diferencia_macro_f1_asr_menos_manual": float(
            f1_score(
                test_data["urgencia"],
                predictions,
                labels=LABELS,
                average="macro",
                zero_division=0,
            )
            - f1_score(
                test_data["urgencia"],
                manual_predictions,
                labels=LABELS,
                average="macro",
                zero_division=0,
            )
        ),
        "wer_whisper_test": float(
            metricas_error_asr(
                test_data["transcripcion_literal_revisada"].tolist(),
                test_data["transcripcion_whisper"].tolist(),
            )["wer"]
        ),
        "cer_whisper_test": float(
            metricas_error_asr(
                test_data["transcripcion_literal_revisada"].tolist(),
                test_data["transcripcion_whisper"].tolist(),
            )["cer"]
        ),
        "n_train": int(train_mask.sum()),
        "n_validation": int(validation_mask.sum()),
        "n_test": int(test_mask.sum()),
        "classification_report": report,
    }

    data["urgencia_predicha"] = classifier.predict(data["texto_modelo"])
    data["urgencia_predicha_texto_manual"] = classifier.predict(
        data["texto_manual_modelo"]
    )
    data["confianza_prediccion"] = classifier.predict_proba(data["texto_modelo"]).max(axis=1)
    for index, label in enumerate(classifier.classes_):
        data[f"probabilidad_{label.lower()}"] = classifier.predict_proba(
            data["texto_modelo"]
        )[:, index]

    predictions_path = RESULTS_DIR / "predicciones_urgencia_test_prototipo.csv"
    transcripts_path = RESULTS_DIR / "transcripciones_urgencia_50.csv"
    report_path = RESULTS_DIR / "resumen_clasificador_urgencia_prototipo.json"
    confusion_path = RESULTS_DIR / "matriz_confusion_urgencia_prototipo.csv"
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(classifier, MODEL_PATH)

    data.to_csv(transcripts_path, index=False, encoding="utf-8")
    data.loc[test_mask].to_csv(predictions_path, index=False, encoding="utf-8")
    report_df = pd.DataFrame(
        confusion_matrix(test_data["urgencia"], predictions, labels=LABELS),
        index=LABELS,
        columns=LABELS,
    )
    report_df.index.name = "real"
    report_df.to_csv(confusion_path, encoding="utf-8")
    report_path.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    mlflow.set_tracking_uri(f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("clasificacion-urgencia-audio")
    with mlflow.start_run(run_name="tfidf-audio-prototipo"):
        mlflow.log_params(
            {
                "modelo_asr": WHISPER_DIR.name,
                "clasificador": "tfidf_logistic_regression",
                "n_train": metrics["n_train"],
                "n_validation": metrics["n_validation"],
                "n_test": metrics["n_test"],
                "particion": "grabaciones_reservadas",
                "etiquetas": ",".join(LABELS),
            }
        )
        mlflow.log_metrics(
            {
                "accuracy_test": metrics["accuracy"],
                "macro_f1_test": metrics["macro_f1"],
                "macro_f1_texto_manual_test": metrics["macro_f1_texto_manual"],
                "wer_whisper_test": metrics["wer_whisper_test"],
                "cer_whisper_test": metrics["cer_whisper_test"],
            }
        )
        for artifact in [
            MODEL_PATH,
            predictions_path,
            transcripts_path,
            report_path,
            confusion_path,
        ]:
            mlflow.log_artifact(str(artifact))

    print(f"WER Whisper test: {metrics['wer_whisper_test']:.4f}")
    print(f"CER Whisper test: {metrics['cer_whisper_test']:.4f}")
    print(f"Accuracy clasificación test: {metrics['accuracy']:.4f}")
    print(f"Macro-F1 clasificación test: {metrics['macro_f1']:.4f}")
    print(f"Macro-F1 texto manual test: {metrics['macro_f1_texto_manual']:.4f}")
    print(pd.DataFrame(report["macro avg"], index=["test"]).to_string())
    print("Matriz de confusión (filas=real, columnas=predicción):")
    print(report_df)
    print("Modelo:", MODEL_PATH)
    print("Predicciones:", predictions_path)


def predecir_audio(ruta_audio: Path) -> dict[str, object]:
    if not ruta_audio.is_file():
        raise FileNotFoundError(f"No se encontró el audio: {ruta_audio}")
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"Primero entrena el clasificador: no existe {MODEL_PATH}"
        )
    classifier = joblib.load(MODEL_PATH)
    processor, whisper, device, dtype = cargar_whisper()

    def predictor(text: str) -> dict[str, object]:
        return predecir_transcripcion(text, classifier)

    return clasificar_audio(
        ruta_audio,
        lambda path: transcribir_audio(path, processor, whisper, device, dtype),
        predictor,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prototipo experimental de clasificación de urgencia a partir de audio."
    )
    parser.add_argument("--entrenar-evaluar", action="store_true")
    parser.add_argument("--audio", type=Path)
    args = parser.parse_args()

    if args.entrenar_evaluar == (args.audio is not None):
        parser.error("Usa exactamente una opción: --entrenar-evaluar o --audio RUTA.")
    if args.entrenar_evaluar:
        entrenar_y_evaluar()
    else:
        resultado = predecir_audio(args.audio.resolve())
        print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
