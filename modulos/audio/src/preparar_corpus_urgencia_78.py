from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import soundfile as sf

AUDIO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 16_000
SOURCE_MANIFEST_PATH = (
    AUDIO_ROOT / "data" / "manifests" / "corpus_urgencia_78_fuentes.csv"
)
SEGMENT_REVIEW_PATH = (
    AUDIO_ROOT / "data" / "manifests" / "segmentos_urgencia_revision.csv"
)
VERIFIED_LICENSES = {
    "ND006": {
        "license": "CC BY-NC-SA 4.0",
        "url": "https://radioteca.net/audio/entrevista-a-gilberto-romero-en-radio-exitosa/",
    },
    "ND009": {
        "license": "CC BY-NC-SA 4.0",
        "url": "https://radioteca.net/audio/fm-ciudad-885-salto-bajo-el-agua/",
    },
    "ND010": {
        "license": "CC BY-NC-SA 4.0",
        "url": "https://radioteca.net/audio/inundaciones-en-cordoba-daniel-bottero/",
    },
}


def _resolve_audio_path(audio_root: Path, relative_path: str) -> Path:
    normalized_path = str(relative_path).replace("\\", "/")
    return audio_root / Path(normalized_path)


def _text_or_empty(value: object) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _find_original_audio(audio_root: Path, source_id: str) -> str:
    raw_dir = audio_root / "data" / "raw"
    if not raw_dir.is_dir():
        return ""
    matches = [
        path
        for path in raw_dir.iterdir()
        if path.is_file() and path.stem.casefold() == source_id.casefold()
    ]
    if len(matches) > 1:
        raise ValueError(f"Hay varios audios originales para {source_id}.")
    return str(matches[0].relative_to(audio_root)) if matches else ""


def _verify_wav(audio_path: Path, source_id: str) -> None:
    if not audio_path.is_file():
        raise FileNotFoundError(f"No se encontró el WAV de {source_id}: {audio_path}")
    audio_info = sf.info(audio_path)
    if audio_info.samplerate != SAMPLE_RATE or audio_info.channels != 1:
        raise ValueError(
            f"{source_id} debe ser WAV mono a {SAMPLE_RATE} Hz; "
            f"se encontró {audio_info.channels} canal(es) a {audio_info.samplerate} Hz."
        )


def construir_manifiestos(
    audio_root: Path,
    audios_existentes: pd.DataFrame,
    audios_nuevos: pd.DataFrame,
    transcripciones_existentes: pd.DataFrame,
    revision_existente: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if audios_existentes["id"].duplicated().any():
        raise ValueError("El manifiesto de los 50 audios tiene IDs duplicados.")
    if audios_nuevos["id"].duplicated().any():
        raise ValueError("El manifiesto de audios nuevos tiene IDs duplicados.")
    if transcripciones_existentes["id"].duplicated().any():
        raise ValueError("Las transcripciones existentes tienen IDs duplicados.")
    if set(audios_existentes["id"]) & set(audios_nuevos["id"]):
        raise ValueError("Hay IDs repetidos entre los 50 audios y los audios nuevos.")
    if set(audios_existentes["id"]) != set(transcripciones_existentes["id"]):
        raise ValueError(
            "Las transcripciones existentes no coinciden con los IDs de los 50 audios."
        )

    transcript_by_id = transcripciones_existentes.set_index("id")
    review_by_id = (
        revision_existente.set_index("id")
        if revision_existente is not None and not revision_existente.empty
        else None
    )
    source_rows: list[dict[str, object]] = []
    segment_rows: list[dict[str, object]] = []

    for row in audios_existentes.itertuples(index=False):
        audio_wav = str(row.archivo)
        resolved_wav = _resolve_audio_path(audio_root, audio_wav)
        _verify_wav(resolved_wav, str(row.id))
        transcript_row = transcript_by_id.loc[row.id]
        asr_text = _text_or_empty(transcript_row["transcripcion_whisper_small"])
        reference_text = _text_or_empty(row.texto_referencia)

        source_rows.append(
            {
                "id_fuente": row.id,
                "grupo_fuente": row.id,
                "tipo_corpus": "guion_controlado",
                "archivo_original": _find_original_audio(audio_root, str(row.id)),
                "archivo_wav": audio_wav,
                "duracion_s": row.duracion_s,
                "tipo_desastre": row.tipo_desastre,
                "tipo_mensaje": row.formato,
                "lugar": row.lugar,
                "transcripcion_referencia": reference_text,
                "transcripcion_whisper": asr_text,
                "urgencia": str(row.urgencia),
                "particion_historica": row.particion,
                "particion_propuesta": "trainval",
                "particion_final": "PENDIENTE",
                "hablante_seudonimo": "",
                "familia_guion": "",
                "consentimiento_entrenamiento": "PENDIENTE",
                "consentimiento_demo_publica": "PENDIENTE",
                "dispositivo": "",
                "distancia_microfono_cm": "",
                "condiciones_acusticas": "PENDIENTE",
                "referencia_audio_limpio": audio_wav,
                "origen_ruido": "",
                "nivel_ruido_snr_db": "",
                "licencia_ruido": "",
                "estado_revision_humana": "PENDIENTE",
                "revisor_seudonimo": "",
                "fecha_revision": "",
                "licencia_fuente": "NO_APLICA",
                "url_ficha": "",
                "atribucion_fuente": "NO_APLICA",
                "estado_atribucion": "no_aplica",
                "estado_transcripcion": "existente_pendiente_revision",
                "estado_segmentacion": "segmento_existente",
                "estado_alcance": "incluido_guion_controlado",
                "estado_licencia": "no_aplica_guion",
            }
        )

        reviewed = (
            review_by_id.loc[row.id]
            if review_by_id is not None and row.id in review_by_id.index
            else None
        )
        reviewed_audio = (
            _text_or_empty(reviewed.get("audio_revisado", ""))
            if reviewed is not None
            else ""
        )
        corrected_text = (
            _text_or_empty(reviewed.get("transcripcion_corregida", ""))
            if reviewed is not None
            else ""
        )
        review_priority = (
            _text_or_empty(reviewed.get("prioridad_revision", ""))
            if reviewed is not None
            else ""
        )
        segment_rows.append(
            {
                "id_muestra": row.id,
                "id_fuente": row.id,
                "grupo_fuente": row.id,
                "inicio_s": 0.0,
                "fin_s": row.duracion_s,
                "transcripcion_fuente_completa": asr_text,
                "estado_transcripcion_fuente": "existente_revisar",
                "transcripcion_whisper_segmento": asr_text,
                "transcripcion_referencia": reference_text,
                "transcripcion_corregida": corrected_text,
                "transcripcion_literal_revisada": "",
                "transcripcion_normalizada": "",
                "conceptos_referencia_json": "",
                "conceptos_asr_json": "",
                "audio_revisado": reviewed_audio,
                "prioridad_revision": review_priority,
                "urgencia_propuesta": "",
                "apto_para_triaje": "si",
                "urgencia": str(row.urgencia),
                "particion_historica": row.particion,
                "particion_final": "PENDIENTE",
                "hablante_seudonimo": "",
                "familia_guion": "",
                "consentimiento_entrenamiento": "PENDIENTE",
                "estado_revision_humana": "PENDIENTE",
                "estado_licencia": "no_aplica",
                "estado_curacion": "segmento_existente_revisar",
                "notas_revision": "",
            }
        )

    for row in audios_nuevos.itertuples(index=False):
        audio_wav = str(row.archivo_wav)
        _verify_wav(_resolve_audio_path(audio_root, audio_wav), str(row.id))
        urgency = str(row.urgencia).strip() if pd.notna(row.urgencia) else ""
        verified_license = VERIFIED_LICENSES.get(str(row.id), {})
        license_name = verified_license.get("license", "PENDIENTE")
        license_url = verified_license.get("url", "")
        source_rows.append(
            {
                "id_fuente": row.id,
                "grupo_fuente": row.id,
                "tipo_corpus": "corpus_desastres",
                "archivo_original": row.archivo_original,
                "archivo_wav": audio_wav,
                "duracion_s": row.duracion_s,
                "tipo_desastre": "",
                "tipo_mensaje": row.formato_original,
                "lugar": "",
                "transcripcion_referencia": "",
                "transcripcion_whisper": _text_or_empty(row.transcripcion_whisper),
                "urgencia": urgency,
                "particion_historica": "",
                "particion_propuesta": "pendiente_curacion",
                "particion_final": "PENDIENTE",
                "hablante_seudonimo": "",
                "familia_guion": "",
                "consentimiento_entrenamiento": "PENDIENTE",
                "consentimiento_demo_publica": "PENDIENTE",
                "dispositivo": "",
                "distancia_microfono_cm": "",
                "condiciones_acusticas": "PENDIENTE",
                "referencia_audio_limpio": audio_wav,
                "origen_ruido": "",
                "nivel_ruido_snr_db": "",
                "licencia_ruido": "",
                "estado_revision_humana": "PENDIENTE",
                "revisor_seudonimo": "",
                "fecha_revision": "",
                "licencia_fuente": license_name,
                "url_ficha": license_url,
                "atribucion_fuente": "",
                "estado_atribucion": "pendiente",
                "estado_transcripcion": "pendiente",
                "estado_segmentacion": "pendiente_segmentar_por_incidente",
                "estado_alcance": "pendiente_revision",
                "estado_licencia": (
                    "verificada" if verified_license else "pendiente_verificar"
                ),
            }
        )
        segment_rows.append(
            {
                "id_muestra": "",
                "id_fuente": row.id,
                "grupo_fuente": row.id,
                "inicio_s": "",
                "fin_s": "",
                "transcripcion_fuente_completa": "",
                "estado_transcripcion_fuente": "pendiente",
                "transcripcion_whisper_segmento": "",
                "transcripcion_referencia": "",
                "transcripcion_corregida": "",
                "transcripcion_literal_revisada": "",
                "transcripcion_normalizada": "",
                "conceptos_referencia_json": "",
                "conceptos_asr_json": "",
                "audio_revisado": "",
                "prioridad_revision": "",
                "urgencia_propuesta": "",
                "apto_para_triaje": "pendiente",
                "urgencia": urgency,
                "particion_historica": "",
                "particion_final": "pendiente",
                "hablante_seudonimo": "",
                "familia_guion": "",
                "consentimiento_entrenamiento": "PENDIENTE",
                "estado_revision_humana": "PENDIENTE",
                "estado_licencia": (
                    "verificada" if verified_license else "pendiente_verificar"
                ),
                "estado_curacion": "pendiente_transcripcion_segmentacion_y_revision",
                "notas_revision": "",
            }
        )

    source_manifest = pd.DataFrame(source_rows)
    segment_review = pd.DataFrame(segment_rows)
    if source_manifest["id_fuente"].duplicated().any():
        raise ValueError("El manifiesto combinado contiene fuentes duplicadas.")
    if segment_review["id_muestra"].replace("", pd.NA).dropna().duplicated().any():
        raise ValueError("La plantilla contiene IDs de muestra duplicados.")
    return source_manifest, segment_review


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Integra las 50 muestras existentes y 28 fuentes nuevas."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=AUDIO_ROOT,
        help="Carpeta audio del proyecto (por defecto, la ruta de este script).",
    )
    args = parser.parse_args()
    audio_root = args.root.resolve()
    source_path = audio_root / "data" / "manifests" / "dataset_urgencia_borrador.csv"
    new_sources_path = (
        audio_root / "data" / "corpus_desastres" / "manifiesto_curacion.csv"
    )
    transcripts_path = (
        audio_root / "resultados" / "transcripciones_whisper_small_50.csv"
    )
    review_path = audio_root / "resultados" / "revision_transcripciones_urgencia.csv"
    source_manifest_path = (
        audio_root / "data" / "manifests" / "corpus_urgencia_78_fuentes.csv"
    )
    segment_review_path = (
        audio_root / "data" / "manifests" / "segmentos_urgencia_revision.csv"
    )

    if source_manifest_path.exists() or segment_review_path.exists():
        raise FileExistsError(
            "Los manifiestos combinados ya existen. No se sobrescriben para "
            "proteger anotaciones manuales."
        )

    existing = pd.read_csv(source_path, encoding="utf-8")
    new_sources = pd.read_csv(new_sources_path, encoding="utf-8")
    transcripts = pd.read_csv(transcripts_path, encoding="utf-8")
    review = (
        pd.read_csv(review_path, encoding="utf-8-sig")
        if review_path.is_file()
        else None
    )
    if len(existing) != 50 or len(new_sources) != 28:
        raise ValueError(
            f"Se esperaban 50 muestras existentes y 28 fuentes nuevas; "
            f"se encontraron {len(existing)} y {len(new_sources)}."
        )

    source_manifest, segment_review = construir_manifiestos(
        audio_root,
        existing,
        new_sources,
        transcripts,
        review,
    )
    source_manifest.to_csv(source_manifest_path, index=False, encoding="utf-8-sig")
    segment_review.to_csv(segment_review_path, index=False, encoding="utf-8-sig")
    print(
        f"Fuentes integradas: {len(source_manifest)} "
        f"(guiones: {len(existing)}, desastres: {len(new_sources)})."
    )
    print(f"Inventario: {source_manifest_path}")
    print(f"Plantilla de segmentos: {segment_review_path}")
    print("Las 28 fuentes nuevas siguen sin etiqueta hasta su revisión humana.")


if __name__ == "__main__":
    main()
