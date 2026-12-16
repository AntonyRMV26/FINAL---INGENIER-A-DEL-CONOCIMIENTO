from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline


AUDIO_ROOT = Path(__file__).resolve().parents[1]
LABELS = ["Baja", "Media", "Alta"]
SEGMENTS_PATH = (
    AUDIO_ROOT / "data" / "manifests" / "segmentos_urgencia_revision.csv"
)
RUBRIC_SEGMENTS_PATH = (
    AUDIO_ROOT / "data" / "manifests" / "segmentos_urgencia_revision_rubrica.csv"
)
MODEL_PATH = (
    AUDIO_ROOT / "modelos" / "urgencia_tfidf_53_provisional.joblib"
)
RESULTS_DIR = AUDIO_ROOT / "resultados"
SUMMARY_PATH = RESULTS_DIR / "modelo_urgencia_53_provisional.json"
COMPARISON_PATH = RESULTS_DIR / "comparacion_urgencia_53_provisional.csv"
PREDICTIONS_PATH = RESULTS_DIR / "predicciones_cv_urgencia_53_provisional.csv"
SEED = 42

sys.path.insert(0, str(AUDIO_ROOT / "src"))
from texto import normalizar
from evaluacion_rubricas import (
    crear_grupos_independientes,
    validar_dataset_entrenable,
)


def preparar_datos(segmentos: pd.DataFrame) -> pd.DataFrame:
    required = {
        "id_muestra",
        "id_fuente",
        "grupo_fuente",
        "urgencia",
        "particion_final",
        "hablante_seudonimo",
        "familia_guion",
        "consentimiento_entrenamiento",
        "estado_revision_humana",
        "estado_licencia",
        "transcripcion_literal_revisada",
        "transcripcion_normalizada",
    }
    missing = required - set(segmentos.columns)
    if missing:
        raise ValueError(f"Faltan columnas en la plantilla: {sorted(missing)}")

    sample_rows = segmentos.loc[segmentos["id_muestra"].astype(str).str.strip().ne("")]
    if sample_rows["id_muestra"].duplicated().any():
        raise ValueError("Hay IDs de muestra duplicados en la plantilla.")
    validar_dataset_entrenable(sample_rows)

    rows: list[dict[str, str]] = []
    for row in sample_rows.itertuples(index=False):
        source_id = str(row.id_fuente).strip()
        group_id = str(row.grupo_fuente).strip()
        sample_id = str(row.id_muestra).strip()
        confirmed_label = str(row.urgencia).strip()
        if confirmed_label not in LABELS:
            raise ValueError(
                f"{sample_id} no tiene una etiqueta confirmada en urgencia; "
                "no se aceptan etiquetas inferidas de Whisper."
            )
        if not source_id or not group_id:
            raise ValueError(f"{sample_id} no tiene grupo de fuente.")
        if source_id != group_id:
            raise ValueError(
                f"{sample_id}: id_fuente y grupo_fuente deben identificar "
                "la grabación original."
            )

        text = str(row.transcripcion_literal_revisada).strip()
        if normalizar(text) != str(row.transcripcion_normalizada).strip():
            raise ValueError(
                f"{sample_id}: la transcripción normalizada no coincide con la "
                "literal revisada."
            )
        label_status = (
            "etiqueta_existente"
            if sample_id.startswith("G")
            else "etiqueta_externa_revisada"
        )
        if not sample_id.startswith(("G", "ND")):
            raise ValueError(f"{sample_id} no pertenece a una fuente conocida.")
        rows.append(
            {
                "id_muestra": sample_id,
                "id_fuente": source_id,
                "particion_final": str(row.particion_final).strip(),
                "hablante_seudonimo": str(row.hablante_seudonimo).strip(),
                "familia_guion": str(row.familia_guion).strip(),
                "texto": text,
                "urgencia": confirmed_label,
                "estado_etiqueta": label_status,
            }
        )

    data = pd.DataFrame(rows)
    data["grupo_independiente"] = crear_grupos_independientes(data)
    if len(data) != 53:
        raise ValueError(
            f"El prototipo espera 50 muestras controladas y 3 externas revisadas; "
            f"se encontraron {len(data)} muestras."
        )
    existing = data.loc[data["estado_etiqueta"].eq("etiqueta_existente")]
    external = data.loc[
        data["estado_etiqueta"].eq("etiqueta_externa_revisada")
    ]
    if len(existing) != 50 or len(external) != 3:
        raise ValueError(
            "Se requieren exactamente 50 etiquetas controladas y 3 etiquetas "
            "externas confirmadas por revisión humana."
        )
    external_test = data.loc[
        data["id_muestra"].str.startswith("ND")
        & data["particion_final"].eq("test"),
        "id_muestra",
    ]
    if not external_test.empty:
        raise ValueError(
            "Los tres segmentos externos ya se consultaron y no pueden ser test "
            f"intacto: {external_test.tolist()}."
        )
    if set(data["urgencia"]) != set(LABELS):
        raise ValueError("El conjunto debe contener las clases Baja, Media y Alta.")
    return data.reset_index(drop=True)


def crear_transformador(nombre: str) -> Any:
    word = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        min_df=1,
        max_features=20_000,
        sublinear_tf=True,
        preprocessor=normalizar,
    )
    char = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=1,
        max_features=50_000,
        sublinear_tf=True,
        preprocessor=normalizar,
    )
    if nombre == "word_1_2":
        return word
    if nombre == "char_wb_3_5":
        return char
    if nombre == "word_char":
        return FeatureUnion([("word", word), ("char", char)])
    raise ValueError(f"Representación TF-IDF desconocida: {nombre}")


def crear_clasificador(
    feature_name: str,
    c_value: float,
    class_weight: str | None,
) -> Pipeline:
    return Pipeline(
        [
            ("features", crear_transformador(feature_name)),
            (
                "classifier",
                LogisticRegression(
                    C=c_value,
                    class_weight=class_weight,
                    max_iter=3_000,
                    random_state=SEED,
                ),
            ),
        ]
    )


def comparar_modelos(
    data: pd.DataFrame,
) -> tuple[dict[str, Any], list[dict[str, Any]], pd.DataFrame]:
    selection_data = data.loc[
        data["particion_final"].isin({"train", "validation"})
    ].reset_index(drop=True)
    if selection_data.empty:
        raise ValueError("No hay datos train/validation para seleccionar el modelo.")
    texts = selection_data["texto"].tolist()
    labels = selection_data["urgencia"].to_numpy()
    groups = selection_data["grupo_independiente"].to_numpy()
    confirmed_mask = selection_data["estado_etiqueta"].eq(
        "etiqueta_existente"
    ).to_numpy()
    if not confirmed_mask.any():
        raise ValueError("No hay muestras controladas en train/validation.")
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    results: list[dict[str, Any]] = []

    for feature_name in ("word_1_2", "char_wb_3_5", "word_char"):
        for c_value in (0.1, 1.0, 10.0):
            for class_weight in (None, "balanced"):
                baseline_predictions_by_index: dict[int, str] = {}
                augmented_predictions_by_index: dict[int, str] = {}
                baseline_fold_scores: list[float] = []
                augmented_fold_scores: list[float] = []
                baseline_fold_accuracy: list[float] = []
                augmented_fold_accuracy: list[float] = []

                for train_indices, validation_indices in cv.split(
                    texts,
                    labels,
                    groups,
                ):
                    validation_confirmed = validation_indices[
                        confirmed_mask[validation_indices]
                    ]
                    train_confirmed = train_indices[confirmed_mask[train_indices]]
                    if not len(validation_confirmed) or not len(train_confirmed):
                        raise RuntimeError(
                            "Un pliegue de CV no contiene datos confirmados."
                        )

                    baseline = crear_clasificador(
                        feature_name,
                        c_value,
                        class_weight,
                    )
                    baseline.fit(
                        [texts[index] for index in train_confirmed],
                        labels[train_confirmed],
                    )
                    baseline_fold_predictions = baseline.predict(
                        [texts[index] for index in validation_confirmed]
                    )

                    augmented = crear_clasificador(
                        feature_name,
                        c_value,
                        class_weight,
                    )
                    augmented.fit(
                        [texts[index] for index in train_indices],
                        labels[train_indices],
                    )
                    augmented_fold_predictions = augmented.predict(
                        [texts[index] for index in validation_confirmed]
                    )
                    true_labels = labels[validation_confirmed]

                    for index, prediction in zip(
                        validation_confirmed,
                        baseline_fold_predictions,
                    ):
                        baseline_predictions_by_index[int(index)] = str(prediction)
                    for index, prediction in zip(
                        validation_confirmed,
                        augmented_fold_predictions,
                    ):
                        augmented_predictions_by_index[int(index)] = str(prediction)
                    baseline_fold_scores.append(
                        float(
                            f1_score(
                                true_labels,
                                baseline_fold_predictions,
                                labels=LABELS,
                                average="macro",
                                zero_division=0,
                            )
                        )
                    )
                    augmented_fold_scores.append(
                        float(
                            f1_score(
                                true_labels,
                                augmented_fold_predictions,
                                labels=LABELS,
                                average="macro",
                                zero_division=0,
                            )
                        )
                    )
                    baseline_fold_accuracy.append(
                        float(
                            accuracy_score(
                                true_labels,
                                baseline_fold_predictions,
                            )
                        )
                    )
                    augmented_fold_accuracy.append(
                        float(
                            accuracy_score(
                                true_labels,
                                augmented_fold_predictions,
                            )
                        )
                    )

                result = {
                    "representacion": feature_name,
                    "C": c_value,
                    "class_weight": class_weight or "none",
                    "macro_f1_confirmados_baseline": float(
                        np.mean(baseline_fold_scores)
                    ),
                    "macro_f1_confirmados_ampliado": float(
                        np.mean(augmented_fold_scores)
                    ),
                    "macro_f1_confirmados_ampliado_std": float(
                        np.std(augmented_fold_scores)
                    ),
                    "accuracy_confirmados_baseline": float(
                        np.mean(baseline_fold_accuracy)
                    ),
                    "accuracy_confirmados_ampliado": float(
                        np.mean(augmented_fold_accuracy)
                    ),
                }
                confirmed_indices = np.flatnonzero(confirmed_mask)
                if (
                    len(baseline_predictions_by_index) != len(confirmed_indices)
                    or len(augmented_predictions_by_index) != len(confirmed_indices)
                ):
                    raise RuntimeError(
                        "La validación cruzada no generó una predicción por muestra."
                    )
                results.append({
                    **result,
                    "_confirmed_true": [
                        str(labels[index]) for index in confirmed_indices
                    ],
                    "_baseline_predictions": [
                        baseline_predictions_by_index[int(index)]
                        for index in confirmed_indices
                    ],
                    "_augmented_predictions": [
                        augmented_predictions_by_index[int(index)]
                        for index in confirmed_indices
                    ],
                })

    best = max(
        results,
        key=lambda result: result["macro_f1_confirmados_ampliado"],
    )
    comparison = [
        {key: value for key, value in result.items() if not key.startswith("_")}
        for result in results
    ]
    predictions = pd.DataFrame(
        {
            "id_muestra": selection_data.loc[confirmed_mask, "id_muestra"].to_numpy(),
            "id_fuente": selection_data.loc[confirmed_mask, "id_fuente"].to_numpy(),
            "urgencia_real": best["_confirmed_true"],
            "prediccion_baseline_50": best["_baseline_predictions"],
            "prediccion_ampliado_53": best["_augmented_predictions"],
        }
    )
    return best, comparison, predictions


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Entrena el prototipo TF-IDF solo con transcripciones, etiquetas, "
            "permisos y particiones revisados; no produce una evaluación final."
        )
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Permite reemplazar los artefactos provisionales de una corrida previa.",
    )
    parser.add_argument(
        "--segments",
        type=Path,
        help="Manifiesto de segmentos con metadatos de permiso y revisión.",
    )
    args = parser.parse_args()

    segments_path = args.segments or (
        RUBRIC_SEGMENTS_PATH if RUBRIC_SEGMENTS_PATH.is_file() else SEGMENTS_PATH
    )
    if not segments_path.is_file():
        raise FileNotFoundError(f"No existe la plantilla: {segments_path}")
    output_paths = [
        MODEL_PATH,
        SUMMARY_PATH,
        COMPARISON_PATH,
        PREDICTIONS_PATH,
    ]
    existing_outputs = [str(path) for path in output_paths if path.exists()]
    if existing_outputs and not args.overwrite:
        raise FileExistsError(
            "Ya existen artefactos provisionales; usa --overwrite para "
            "reemplazarlos:\n" + "\n".join(existing_outputs)
        )

    segments = pd.read_csv(
        segments_path,
        encoding="utf-8-sig",
        keep_default_na=False,
    )
    data = preparar_datos(segments)
    best, comparison, predictions = comparar_modelos(data)

    selected_model = crear_clasificador(
        best["representacion"],
        best["C"],
        None if best["class_weight"] == "none" else best["class_weight"],
    )
    training_data = data.loc[
        data["particion_final"].isin({"train", "validation"})
    ]
    selected_model.fit(training_data["texto"], training_data["urgencia"])

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(selected_model, MODEL_PATH)
    pd.DataFrame(comparison).to_csv(
        COMPARISON_PATH,
        index=False,
        encoding="utf-8-sig",
    )
    predictions.to_csv(
        PREDICTIONS_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    confirmed_counts = (
        data.loc[data.estado_etiqueta.eq("etiqueta_existente"), "urgencia"]
        .value_counts()
        .reindex(LABELS, fill_value=0)
    )
    external_counts = (
        data.loc[
            data.estado_etiqueta.eq("etiqueta_externa_revisada"),
            "urgencia",
        ]
        .value_counts()
        .reindex(LABELS, fill_value=0)
    )
    summary = {
        "nombre": "urgencia_tfidf_53_provisional",
        "muestras_total": int(len(data)),
        "muestras_etiqueta_existente": int(
            data.estado_etiqueta.eq("etiqueta_existente").sum()
        ),
        "muestras_etiqueta_externa_revisada": int(
            data.estado_etiqueta.eq("etiqueta_externa_revisada").sum()
        ),
        "muestras_test_reservadas": int(
            data.particion_final.eq("test").sum()
        ),
        "grupos_independientes_hablante_guion": int(
            data.grupo_independiente.nunique()
        ),
        "clases_confirmadas": {
            label: int(confirmed_counts[label]) for label in LABELS
        },
        "clases_externas_revisadas": {
            label: int(external_counts[label]) for label in LABELS
        },
        "validacion": (
            "5-fold StratifiedGroupKFold sobre train/validation; "
            "evaluación CV diagnóstica."
        ),
        "mejor_configuracion": {
            key: best[key]
            for key in (
                "representacion",
                "C",
                "class_weight",
                "macro_f1_confirmados_baseline",
                "macro_f1_confirmados_ampliado",
                "macro_f1_confirmados_ampliado_std",
                "accuracy_confirmados_baseline",
                "accuracy_confirmados_ampliado",
            )
        },
        "advertencia": (
            "Las 3 muestras externas solo se admiten tras confirmar audio, "
            "transcripción y etiqueta. La selección usa solo train/validation; "
            "test queda excluido del ajuste, pero ya fue consultado en estudios "
            "anteriores y no es una evaluación intacta. No hay un test externo "
            "nuevo. Este artefacto sigue siendo exploratorio."
        ),
        "modelo": str(MODEL_PATH),
        "predicciones_cv": str(PREDICTIONS_PATH),
        "comparacion_cv": str(COMPARISON_PATH),
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("Configuración:", summary["mejor_configuracion"])
    print("Macro-F1 CV baseline 50:", best["macro_f1_confirmados_baseline"])
    print("Macro-F1 CV ampliado 53:", best["macro_f1_confirmados_ampliado"])
    print("Modelo experimental:", MODEL_PATH)
    print("No hay test externo nuevo; las 3 muestras externas deben estar revisadas.")


if __name__ == "__main__":
    main()
