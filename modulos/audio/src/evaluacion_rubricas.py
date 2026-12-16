from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

try:
    from .texto import metricas_error_asr, normalizar
except ImportError:
    from texto import metricas_error_asr, normalizar

CONCEPT_FIELDS = ("cantidades", "ubicaciones", "proposiciones")
POLARITIES = {"AFIRMADA", "NEGADA", "DESCONOCIDA"}


def validar_particiones(
    datos: pd.DataFrame,
    group_columns: Sequence[str] = ("hablante_seudonimo", "familia_guion"),
) -> None:
    required = {"id_muestra", "particion", *group_columns}
    missing = required - set(datos.columns)
    if missing:
        raise ValueError(f"Faltan columnas para validar particiones: {sorted(missing)}")
    if datos["id_muestra"].fillna("").astype(str).str.strip().eq("").any():
        raise ValueError("Hay muestras sin id_muestra.")
    if datos["id_muestra"].duplicated().any():
        raise ValueError("Hay id_muestra duplicados.")
    partitions = datos["particion"].fillna("").astype(str).str.strip()
    if partitions.eq("").any():
        raise ValueError("Hay muestras sin partición final.")
    unexpected_partitions = set(partitions) - {"train", "validation", "test"}
    if unexpected_partitions:
        raise ValueError(f"Particiones no admitidas: {sorted(unexpected_partitions)}")

    for column in group_columns:
        groups = datos[column].fillna("").astype(str).str.strip()
        if groups.eq("").any():
            raise ValueError(
                f"Hay muestras sin {column}; no se puede descartar fuga de datos."
            )
        split_counts = pd.DataFrame(
            {"_group": groups, "_partition": partitions}
        ).groupby("_group")["_partition"].nunique()
        leaking_groups = split_counts[split_counts > 1].index.tolist()
        if leaking_groups:
            raise ValueError(
                f"{column} aparece en más de una partición: "
                f"{leaking_groups[:5]}"
            )


def validar_dataset_entrenable(datos: pd.DataFrame) -> None:
    required = {
        "id_muestra",
        "particion_final",
        "hablante_seudonimo",
        "familia_guion",
        "consentimiento_entrenamiento",
        "estado_revision_humana",
        "estado_licencia",
        "atribucion_fuente",
        "estado_atribucion",
        "transcripcion_literal_revisada",
        "transcripcion_normalizada",
    }
    missing = required - set(datos.columns)
    if missing:
        raise ValueError(
            "No se puede entrenar: faltan metadatos de permiso, revisión o "
            f"partición: {sorted(missing)}"
        )
    if datos.empty:
        raise ValueError("No hay muestras para entrenar.")
    if not datos["consentimiento_entrenamiento"].isin(
        {"AUTORIZADO", "NO_APLICA"}
    ).all():
        raise ValueError(
            "No se puede entrenar: hay muestras sin permiso de entrenamiento "
            "verificado."
        )
    if not datos["estado_licencia"].isin({"verificada", "no_aplica"}).all():
        raise ValueError(
            "No se puede entrenar: hay licencias pendientes de verificación."
        )
    if not datos["estado_atribucion"].isin({"verificada", "no_aplica"}).all():
        raise ValueError(
            "No se puede entrenar: hay atribuciones pendientes de registro."
        )
    if datos["atribucion_fuente"].astype(str).str.strip().eq("").any():
        raise ValueError("No se puede entrenar: faltan atribuciones de las fuentes.")
    if not datos["estado_revision_humana"].eq("REVISADO").all():
        raise ValueError(
            "No se puede entrenar: todas las transcripciones y etiquetas deben "
            "tener revisión humana documentada."
        )
    partitions = set(
        datos["particion_final"].fillna("").astype(str).str.strip()
    )
    required_partitions = {"train", "validation", "test"}
    if not required_partitions.issubset(partitions):
        raise ValueError(
            "La partición final debe contener train, validation y test."
        )
    unexpected_partitions = partitions - required_partitions
    if unexpected_partitions:
        raise ValueError(
            f"Particiones finales no admitidas: {sorted(unexpected_partitions)}"
        )
    for row in datos.itertuples(index=False):
        literal = str(row.transcripcion_literal_revisada).strip()
        normalized = str(row.transcripcion_normalizada).strip()
        if not literal or not normalized or normalizar(literal) != normalized:
            raise ValueError(
                f"{row.id_muestra}: falta la transcripción literal revisada o "
                "su versión normalizada reproducible."
            )
    split_data = datos.rename(columns={"particion_final": "particion"})
    validar_particiones(split_data)


def crear_grupos_independientes(
    datos: pd.DataFrame,
    group_columns: Sequence[str] = ("hablante_seudonimo", "familia_guion"),
) -> list[str]:
    missing = set(group_columns) - set(datos.columns)
    if missing:
        raise ValueError(f"Faltan columnas de agrupación: {sorted(missing)}")
    if datos.empty:
        raise ValueError("No hay muestras para formar grupos.")

    parents = list(range(len(datos)))

    def find(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(first: int, second: int) -> None:
        first_root = find(first)
        second_root = find(second)
        if first_root != second_root:
            parents[second_root] = first_root

    for column in group_columns:
        first_by_value: dict[str, int] = {}
        values = datos[column].fillna("").astype(str).str.strip()
        if values.eq("").any():
            raise ValueError(
                f"Hay muestras sin {column}; no se puede formar un grupo sin fuga."
            )
        for index, value in enumerate(values):
            if value in first_by_value:
                union(index, first_by_value[value])
            else:
                first_by_value[value] = index

    roots = [find(index) for index in range(len(datos))]
    return [f"grupo_{root + 1:04d}" for root in roots]


def _validate_concept_mapping(concepts: Mapping[str, Any]) -> dict[str, set[str]]:
    unknown = set(concepts) - set(CONCEPT_FIELDS)
    if unknown:
        raise ValueError(f"Campos de conceptos desconocidos: {sorted(unknown)}")

    normalized: dict[str, set[str]] = {}
    for field in ("cantidades", "ubicaciones"):
        values = concepts.get(field, [])
        if not isinstance(values, list):
            raise TypeError(f"{field} debe ser una lista.")
        normalized[field] = set()
        for value in values:
            if not isinstance(value, str) or not normalizar(value):
                raise ValueError(f"{field} solo admite conceptos de texto no vacíos.")
            normalized[field].add(normalizar(value))

    propositions = concepts.get("proposiciones", [])
    if not isinstance(propositions, list):
        raise TypeError("proposiciones debe ser una lista.")
    normalized["proposiciones"] = set()
    for proposition in propositions:
        if not isinstance(proposition, Mapping):
            raise TypeError("Cada proposición debe incluir id y polaridad.")
        proposition_id = proposition.get("id")
        polarity = proposition.get("polaridad")
        if not isinstance(proposition_id, str) or not proposition_id.strip():
            raise ValueError("Cada proposición necesita un id de concepto.")
        if polarity not in POLARITIES:
            raise ValueError(
                f"Polaridad no válida para {proposition_id}: {polarity!r}"
            )
        normalized["proposiciones"].add(
            f"{proposition_id.strip().casefold()}::{polarity}"
        )
    return normalized


def puntuar_conceptos(
    referencia: Mapping[str, Any],
    transcripcion_asr: Mapping[str, Any],
) -> dict[str, dict[str, int | float | None]]:
    expected = _validate_concept_mapping(referencia)
    predicted = _validate_concept_mapping(transcripcion_asr)
    scores: dict[str, dict[str, int | float | None]] = {}
    for field in CONCEPT_FIELDS:
        true_positive = len(expected[field] & predicted[field])
        false_positive = len(predicted[field] - expected[field])
        false_negative = len(expected[field] - predicted[field])
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else None
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else None
        )
        scores[field] = {
            "aciertos": true_positive,
            "inserciones_falsas": false_positive,
            "omisiones": false_negative,
            "precision": precision,
            "recall": recall,
        }
    return scores


def _parse_concepts(value: object, sample_id: str, column: str) -> Mapping[str, Any]:
    try:
        parsed = json.loads(str(value))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"{sample_id}: {column} debe ser JSON válido con anotaciones humanas."
        ) from error
    if not isinstance(parsed, Mapping):
        raise ValueError(f"{sample_id}: {column} debe ser un objeto JSON.")
    return parsed


def evaluar_asr(datos: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame]:
    required = {
        "id_muestra",
        "particion",
        "transcripcion_referencia",
        "transcripcion_asr",
        "conceptos_referencia_json",
        "conceptos_asr_json",
    }
    missing = required - set(datos.columns)
    if missing:
        raise ValueError(f"Faltan columnas para evaluar ASR: {sorted(missing)}")
    if datos.empty:
        raise ValueError("No hay muestras para evaluar.")
    if datos["id_muestra"].duplicated().any():
        raise ValueError("Hay id_muestra duplicados.")
    if datos[list(required - {"id_muestra"})].isna().any().any():
        raise ValueError(
            "Hay campos vacíos: la evaluación requiere referencias y anotaciones "
            "humanas tanto para referencia como para ASR."
        )

    details: list[dict[str, Any]] = []
    for row in datos.itertuples(index=False):
        reference_concepts = _parse_concepts(
            row.conceptos_referencia_json,
            row.id_muestra,
            "conceptos_referencia_json",
        )
        asr_concepts = _parse_concepts(
            row.conceptos_asr_json,
            row.id_muestra,
            "conceptos_asr_json",
        )
        concept_scores = puntuar_conceptos(reference_concepts, asr_concepts)
        details.append(
            {
                "id_muestra": row.id_muestra,
                "particion": row.particion,
                "conceptos": concept_scores,
            }
        )

    def aggregate(group: pd.DataFrame) -> dict[str, Any]:
        scores = metricas_error_asr(
            group["transcripcion_referencia"].tolist(),
            group["transcripcion_asr"].tolist(),
        )
        concept_totals: dict[str, dict[str, int]] = {}
        for field in CONCEPT_FIELDS:
            concept_totals[field] = {
                "aciertos": 0,
                "inserciones_falsas": 0,
                "omisiones": 0,
            }
        group_ids = set(group["id_muestra"])
        for detail in details:
            if detail["id_muestra"] not in group_ids:
                continue
            for field in CONCEPT_FIELDS:
                for count in concept_totals[field]:
                    concept_totals[field][count] += int(
                        detail["conceptos"][field][count]
                    )
        for field, counts in concept_totals.items():
            tp = counts["aciertos"]
            fp = counts["inserciones_falsas"]
            fn = counts["omisiones"]
            counts["precision"] = tp / (tp + fp) if tp + fp else None
            counts["recall"] = tp / (tp + fn) if tp + fn else None
        return {**scores, "conceptos": concept_totals}

    report: dict[str, Any] = {"total": aggregate(datos)}
    for partition, group in datos.groupby("particion", sort=True):
        report[str(partition)] = aggregate(group)
    return report, pd.DataFrame(details)


def evaluar_impacto_polmar(
    datos: pd.DataFrame,
    predictor: Callable[[str], str],
    labels: Sequence[str] | None = None,
) -> tuple[dict[str, Any], pd.DataFrame]:
    required = {
        "entrada_id",
        "texto_manual",
        "texto_asr",
        "etiqueta_referencia",
    }
    missing = required - set(datos.columns)
    if missing:
        raise ValueError(f"Faltan columnas para comparar Polmar: {sorted(missing)}")
    if datos.empty:
        raise ValueError("No hay reportes para comparar Polmar.")
    if datos["entrada_id"].duplicated().any():
        raise ValueError("entrada_id debe ser único para la comparación.")
    for column in ("texto_manual", "texto_asr", "etiqueta_referencia"):
        if datos[column].astype(str).str.strip().eq("").any():
            raise ValueError(f"Hay valores vacíos en {column}.")

    manual = [str(predictor(text)) for text in datos["texto_manual"]]
    asr = [str(predictor(text)) for text in datos["texto_asr"]]
    truth = datos["etiqueta_referencia"].astype(str).tolist()
    label_values = (
        list(labels)
        if labels is not None
        else sorted(set(truth) | set(manual) | set(asr))
    )
    if not label_values or len(label_values) != len(set(label_values)):
        raise ValueError("La lista de etiquetas debe ser no vacía y sin duplicados.")
    unknown_labels = (set(truth) | set(manual) | set(asr)) - set(label_values)
    if unknown_labels:
        raise ValueError(
            f"Polmar devolvió etiquetas fuera del inventario: {sorted(unknown_labels)}"
        )
    detail = datos[["entrada_id", "etiqueta_referencia"]].copy()
    detail["prediccion_texto_manual"] = manual
    detail["prediccion_texto_asr"] = asr
    detail["cambio_por_asr"] = detail["prediccion_texto_manual"].ne(
        detail["prediccion_texto_asr"]
    )
    manual_f1 = float(
        f1_score(truth, manual, labels=label_values, average="macro", zero_division=0)
    )
    asr_f1 = float(
        f1_score(truth, asr, labels=label_values, average="macro", zero_division=0)
    )
    return (
        {
            "n": len(datos),
            "f1_macro_texto_manual": manual_f1,
            "f1_macro_texto_asr": asr_f1,
            "diferencia_f1_macro_asr_menos_manual": asr_f1 - manual_f1,
            "predicciones_cambiadas": int(detail["cambio_por_asr"].sum()),
            "accuracy_texto_manual": float(accuracy_score(truth, manual)),
            "accuracy_texto_asr": float(accuracy_score(truth, asr)),
        },
        detail,
    )


def main() -> None:
    audio_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description=(
            "Calcula WER, CER y conservación de conceptos sobre transcripciones "
            "y anotaciones revisadas por personas."
        )
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=audio_root / "data" / "manifests" / "evaluacion_asr_revisada.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=audio_root / "resultados" / "evaluacion_asr_b9.json",
    )
    parser.add_argument(
        "--per-sample",
        type=Path,
        default=audio_root
        / "resultados"
        / "evaluacion_conceptos_asr_por_muestra.csv",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Permite reemplazar los resultados de una evaluación anterior.",
    )
    args = parser.parse_args()
    if not args.manifest.is_file():
        raise FileNotFoundError(f"No existe el manifiesto: {args.manifest}")
    existing = [path for path in (args.output, args.per_sample) if path.exists()]
    if existing and not args.overwrite:
        raise FileExistsError(
            "Ya existen resultados; usa --overwrite para reemplazarlos:\n"
            + "\n".join(str(path) for path in existing)
        )

    manifest = pd.read_csv(
        args.manifest,
        encoding="utf-8-sig",
        keep_default_na=False,
    )
    report, details = evaluar_asr(manifest)
    sample_rows: list[dict[str, Any]] = []
    for row in details.itertuples(index=False):
        sample = {"id_muestra": row.id_muestra, "particion": row.particion}
        for field in CONCEPT_FIELDS:
            sample.update(
                {
                    f"{field}_{metric}": value
                    for metric, value in row.conceptos[field].items()
                }
            )
        sample_rows.append(sample)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.per_sample.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    pd.DataFrame(sample_rows).to_csv(
        args.per_sample,
        index=False,
        encoding="utf-8-sig",
    )
    print(f"Evaluación ASR: {args.output}")
    print(f"Conceptos por muestra: {args.per_sample}")


if __name__ == "__main__":
    main()
