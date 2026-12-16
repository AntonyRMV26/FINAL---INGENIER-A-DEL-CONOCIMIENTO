from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

AUDIO_ROOT = Path(__file__).resolve().parents[1]
VERIFIED_LICENSES = {
    "ND006": (
        "CC BY-NC-SA 4.0",
        "https://radioteca.net/audio/entrevista-a-gilberto-romero-en-radio-exitosa/",
    ),
    "ND009": (
        "CC BY-NC-SA 4.0",
        "https://radioteca.net/audio/fm-ciudad-885-salto-bajo-el-agua/",
    ),
    "ND010": (
        "CC BY-NC-SA 4.0",
        "https://radioteca.net/audio/inundaciones-en-cordoba-daniel-bottero/",
    ),
}

METADATA_DEFAULTS: dict[str, object] = {
    "particion_final": "PENDIENTE",
    "hablante_seudonimo": "",
    "familia_guion": "",
    "consentimiento_entrenamiento": "PENDIENTE",
    "consentimiento_demo_publica": "PENDIENTE",
    "dispositivo": "",
    "distancia_microfono_cm": "",
    "condiciones_acusticas": "PENDIENTE",
    "referencia_audio_limpio": "",
    "origen_ruido": "",
    "nivel_ruido_snr_db": "",
    "licencia_ruido": "",
    "estado_revision_humana": "PENDIENTE",
    "revisor_seudonimo": "",
    "fecha_revision": "",
    "licencia_fuente": "PENDIENTE",
    "url_ficha": "",
    "atribucion_fuente": "",
    "estado_atribucion": "pendiente",
    "estado_licencia": "pendiente_verificar",
}


def _add_missing_columns(
    data: pd.DataFrame,
    defaults: dict[str, object],
) -> pd.DataFrame:
    result = data.copy()
    for column, default in defaults.items():
        if column not in result.columns:
            result[column] = default
    return result


def enriquecer_manifiestos(
    sources: pd.DataFrame,
    segments: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if "id_fuente" not in sources or "id_fuente" not in segments:
        raise ValueError("Ambos manifiestos deben incluir id_fuente.")
    if sources["id_fuente"].duplicated().any():
        raise ValueError("El manifiesto de fuentes contiene IDs duplicados.")

    sources_out = _add_missing_columns(sources, METADATA_DEFAULTS)
    if "archivo_wav" in sources_out.columns:
        missing_clean_reference = sources_out["referencia_audio_limpio"].astype(
            str
        ).str.strip().eq("")
        sources_out.loc[missing_clean_reference, "referencia_audio_limpio"] = (
            sources_out.loc[missing_clean_reference, "archivo_wav"]
        )
    if "tipo_corpus" in sources_out.columns:
        controlled = sources_out["tipo_corpus"].eq("guion_controlado")
        sources_out.loc[controlled, "licencia_fuente"] = "NO_APLICA"
        sources_out.loc[controlled, "estado_licencia"] = "no_aplica"
        sources_out.loc[controlled, "atribucion_fuente"] = "NO_APLICA"
        sources_out.loc[controlled, "estado_atribucion"] = "no_aplica"

    for source_id, (license_name, source_url) in VERIFIED_LICENSES.items():
        matches = sources_out["id_fuente"].astype(str).eq(source_id)
        if matches.sum() > 1:
            raise ValueError(f"{source_id} aparece más de una vez.")
        if matches.any():
            sources_out.loc[matches, "licencia_fuente"] = license_name
            sources_out.loc[matches, "url_ficha"] = source_url
            sources_out.loc[matches, "estado_licencia"] = "verificada"

    segment_defaults = {
        **METADATA_DEFAULTS,
        "transcripcion_literal_revisada": "",
        "transcripcion_normalizada": "",
        "conceptos_referencia_json": "",
        "conceptos_asr_json": "",
    }
    segments_out = _add_missing_columns(segments, segment_defaults)
    source_metadata = sources_out.set_index("id_fuente")
    for index, row in segments_out.iterrows():
        source_id = str(row["id_fuente"])
        if source_id not in source_metadata.index:
            raise ValueError(f"No existe {source_id} en el manifiesto de fuentes.")
        source_row = source_metadata.loc[source_id]
        for column in METADATA_DEFAULTS:
            if column not in segments.columns or not str(row[column]).strip():
                segments_out.at[index, column] = source_row[column]
        if source_id in VERIFIED_LICENSES:
            for column in (
                "licencia_fuente",
                "url_ficha",
                "estado_licencia",
            ):
                segments_out.at[index, column] = source_row[column]
        if not str(segments_out.at[index, "referencia_audio_limpio"]).strip():
            segments_out.at[index, "referencia_audio_limpio"] = source_row[
                "referencia_audio_limpio"
            ]
        if str(source_row["tipo_corpus"]) == "guion_controlado":
            segments_out.at[index, "estado_licencia"] = "no_aplica"

    return sources_out, segments_out


def _write_new_csv(data: pd.DataFrame, path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"No se sobrescriben anotaciones: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(path, index=False, encoding="utf-8-sig")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Crea copias de los manifiestos con columnas de permiso, revisión, "
            "partición y procedencia. No sobrescribe los originales."
        )
    )
    manifests_dir = AUDIO_ROOT / "data" / "manifests"
    parser.add_argument(
        "--sources",
        type=Path,
        default=manifests_dir / "corpus_urgencia_78_fuentes.csv",
    )
    parser.add_argument(
        "--segments",
        type=Path,
        default=manifests_dir / "segmentos_urgencia_revision.csv",
    )
    parser.add_argument(
        "--sources-output",
        type=Path,
        default=manifests_dir / "corpus_urgencia_78_fuentes_rubrica.csv",
    )
    parser.add_argument(
        "--segments-output",
        type=Path,
        default=manifests_dir / "segmentos_urgencia_revision_rubrica.csv",
    )
    args = parser.parse_args()

    for path in (args.sources, args.segments):
        if not path.is_file():
            raise FileNotFoundError(f"No existe el manifiesto: {path}")
    sources = pd.read_csv(args.sources, encoding="utf-8-sig", keep_default_na=False)
    segments = pd.read_csv(args.segments, encoding="utf-8-sig", keep_default_na=False)
    sources_out, segments_out = enriquecer_manifiestos(sources, segments)
    _write_new_csv(sources_out, args.sources_output)
    _write_new_csv(segments_out, args.segments_output)

    print(f"Fuentes con procedencia ampliada: {len(sources_out)}")
    print(f"Muestras/segmentos conservados: {len(segments_out)}")
    print(
        "Solo ND006, ND009 y ND010 tienen ficha/licencia Radioteca verificada; "
        "los demás permisos y revisiones permanecen pendientes."
    )
    print(f"Manifiestos nuevos: {args.sources_output} y {args.segments_output}")


if __name__ == "__main__":
    main()
