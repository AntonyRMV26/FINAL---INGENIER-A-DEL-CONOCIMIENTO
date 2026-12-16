from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import soundfile as sf


AUDIO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 16_000
DEFAULT_MODEL = "openai/whisper-small"
NUM_BEAMS = 5
CHUNK_LENGTH_S = 30
STRIDE_LENGTH_S = 5
SOURCE_MANIFEST_PATH = (
    AUDIO_ROOT / "data" / "manifests" / "corpus_urgencia_78_fuentes.csv"
)
SEGMENT_REVIEW_PATH = (
    AUDIO_ROOT / "data" / "manifests" / "segmentos_urgencia_revision.csv"
)
RESULTS_DIR = AUDIO_ROOT / "resultados"
CACHE_PATH = RESULTS_DIR / "cache_whisper_small_corpus_urgencia_78.jsonl"
TRANSCRIPTS_PATH = (
    RESULTS_DIR / "transcripciones_whisper_corpus_urgencia_78.csv"
)
TIMESTAMPS_PATH = (
    RESULTS_DIR / "transcripciones_whisper_corpus_urgencia_78_palabras.jsonl"
)


def _cache_record_matches(
    record: dict[str, Any],
    source_id: str,
    model_id: str,
    num_beams: int,
    file_size: int,
    modified_ns: int,
) -> bool:
    return (
        record.get("id_fuente") == source_id
        and record.get("modelo") == model_id
        and record.get("num_beams") == num_beams
        and record.get("tamano_bytes") == file_size
        and record.get("modificado_ns") == modified_ns
    )


def _load_cache(
    cache_path: Path,
    model_id: str,
    num_beams: int,
) -> dict[str, dict[str, Any]]:
    cached: dict[str, dict[str, Any]] = {}
    if not cache_path.is_file():
        return cached
    with cache_path.open(encoding="utf-8") as cache_file:
        for line in cache_file:
            record = json.loads(line)
            if (
                record.get("modelo") == model_id
                and record.get("num_beams") == num_beams
            ):
                cached[record["id_fuente"]] = record
    return cached


def _normalizar_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized_chunks = []
    for chunk in chunks:
        timestamp = chunk.get("timestamp")
        if timestamp is None:
            normalized_timestamp = None
        else:
            normalized_timestamp = [
                float(value) if value is not None else None
                for value in timestamp
            ]
        normalized_chunks.append(
            {
                "text": str(chunk.get("text", "")),
                "timestamp": normalized_timestamp,
            }
        )
    return normalized_chunks


def transcribir_audio(
    asr: Any,
    audio_path: Path,
    generation_kwargs: dict[str, Any],
) -> dict[str, Any]:
    audio, sample_rate = sf.read(audio_path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sample_rate != SAMPLE_RATE:
        raise ValueError(
            f"{audio_path} debe estar a {SAMPLE_RATE} Hz; está a {sample_rate} Hz."
        )
    if audio.size == 0:
        raise ValueError(f"El audio está vacío: {audio_path}")

    output = asr(
        {"array": np.asarray(audio, dtype=np.float32), "sampling_rate": sample_rate},
        generate_kwargs=generation_kwargs,
        return_timestamps="word",
    )
    text = str(output.get("text", "")).strip()
    chunks = output.get("chunks") or []
    if text and not chunks:
        raise ValueError(
            f"Whisper produjo texto sin marcas de tiempo por palabra para {audio_path}."
        )
    return {
        "texto": text,
        "palabras": _normalizar_chunks(chunks),
    }


def _save_outputs(
    source_manifest: pd.DataFrame,
    transcripts_by_id: dict[str, dict[str, Any]],
) -> None:
    source_manifest["transcripcion_whisper"] = (
        source_manifest["transcripcion_whisper"].fillna("").astype(str)
    )
    source_manifest["estado_transcripcion"] = (
        source_manifest["estado_transcripcion"].fillna("").astype(str)
    )
    transcript_rows = []
    for index, row in source_manifest.iterrows():
        transcript = transcripts_by_id.get(row["id_fuente"])
        if transcript is not None:
            text = transcript["texto"]
            status = (
                "transcrita_revisar"
                if text
                else "sin_texto_detectado_revisar"
            )
            source_manifest.at[index, "transcripcion_whisper"] = text
            source_manifest.at[index, "estado_transcripcion"] = status
        else:
            text = str(row["transcripcion_whisper"]).strip()
            status = str(row["estado_transcripcion"]).strip()
        transcript_rows.append(
            {
                "id_fuente": row["id_fuente"],
                "grupo_fuente": row["grupo_fuente"],
                "tipo_corpus": row["tipo_corpus"],
                "archivo_wav": row["archivo_wav"],
                "duracion_s": row["duracion_s"],
                "transcripcion_referencia": row["transcripcion_referencia"],
                "transcripcion_whisper": text,
                "urgencia": row["urgencia"],
                "particion_historica": row["particion_historica"],
                "particion_propuesta": row["particion_propuesta"],
                "estado_transcripcion": status,
            }
        )

    source_manifest.to_csv(
        SOURCE_MANIFEST_PATH,
        index=False,
        encoding="utf-8-sig",
    )
    pd.DataFrame(transcript_rows).to_csv(
        TRANSCRIPTS_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    if SEGMENT_REVIEW_PATH.is_file():
        segment_review = pd.read_csv(
            SEGMENT_REVIEW_PATH,
            encoding="utf-8-sig",
            keep_default_na=False,
        )
        for source_id, transcript in transcripts_by_id.items():
            mask = segment_review["id_fuente"].eq(source_id)
            segment_review.loc[mask, "transcripcion_fuente_completa"] = transcript[
                "texto"
            ]
            segment_review.loc[mask, "estado_transcripcion_fuente"] = (
                "transcrita_revisar"
                if transcript["texto"]
                else "sin_texto_detectado_revisar"
            )
        segment_review.to_csv(
            SEGMENT_REVIEW_PATH,
            index=False,
            encoding="utf-8-sig",
        )

    with TIMESTAMPS_PATH.open("w", encoding="utf-8") as timestamps_file:
        for source_id, transcript in transcripts_by_id.items():
            timestamps_file.write(
                json.dumps(
                    {
                        "id_fuente": source_id,
                        "palabras": transcript["palabras"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Transcribe las fuentes del corpus con Whisper-small. "
            "Guarda progreso y marcas de tiempo para reanudar ejecuciones."
        )
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--device",
        choices=("auto", "cpu", "cuda"),
        default="auto",
    )
    args = parser.parse_args()

    if not SOURCE_MANIFEST_PATH.is_file():
        raise FileNotFoundError(
            f"No existe {SOURCE_MANIFEST_PATH}. "
            "Ejecuta primero preparar_corpus_urgencia_78.py."
        )
    source_manifest = pd.read_csv(
        SOURCE_MANIFEST_PATH,
        encoding="utf-8-sig",
        keep_default_na=False,
    )
    if source_manifest["id_fuente"].duplicated().any():
        raise ValueError("El manifiesto de fuentes contiene IDs duplicados.")
    new_sources = source_manifest.loc[
        source_manifest["tipo_corpus"].eq("corpus_desastres")
    ]
    if new_sources.empty:
        raise ValueError("El manifiesto no contiene fuentes nuevas para transcribir.")

    import torch
    from transformers import pipeline

    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("Se solicitó CUDA, pero PyTorch no detecta una GPU.")
    device = (
        0
        if args.device == "cuda"
        or (args.device == "auto" and torch.cuda.is_available())
        else -1
    )
    dtype = torch.float16 if device == 0 else torch.float32
    asr = pipeline(
        "automatic-speech-recognition",
        model=args.model,
        device=device,
        dtype=dtype,
        chunk_length_s=CHUNK_LENGTH_S,
        stride_length_s=STRIDE_LENGTH_S,
    )
    generation_kwargs = {
        "language": "spanish",
        "task": "transcribe",
        "num_beams": NUM_BEAMS,
        "do_sample": False,
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    cache = _load_cache(CACHE_PATH, args.model, NUM_BEAMS)
    transcripts_by_id: dict[str, dict[str, Any]] = {}
    started = time.perf_counter()
    for row in new_sources.itertuples(index=False):
        audio_path = _resolve_path(AUDIO_ROOT, row.archivo_wav)
        if not audio_path.is_file():
            raise FileNotFoundError(
                f"No se encontró el WAV de {row.id_fuente}: {audio_path}"
            )
        stat = audio_path.stat()
        cached_record = cache.get(row.id_fuente)
        if cached_record is not None and _cache_record_matches(
            cached_record,
            row.id_fuente,
            args.model,
            NUM_BEAMS,
            stat.st_size,
            stat.st_mtime_ns,
        ):
            transcript = {
                "texto": cached_record["texto"],
                "palabras": cached_record["palabras"],
            }
            print(f"{row.id_fuente}: cache")
        else:
            transcript = transcribir_audio(asr, audio_path, generation_kwargs)
            record = {
                "id_fuente": row.id_fuente,
                "modelo": args.model,
                "num_beams": NUM_BEAMS,
                "tamano_bytes": stat.st_size,
                "modificado_ns": stat.st_mtime_ns,
                **transcript,
            }
            with CACHE_PATH.open("a", encoding="utf-8") as cache_file:
                cache_file.write(json.dumps(record, ensure_ascii=False) + "\n")
            cache[row.id_fuente] = record
            print(
                f"{row.id_fuente}: "
                f"{'transcrita' if transcript['texto'] else 'sin texto detectable'}"
            )
        transcripts_by_id[row.id_fuente] = transcript

    _save_outputs(source_manifest, transcripts_by_id)
    print(
        f"Fuentes transcritas: {len(transcripts_by_id)}; "
        f"tiempo: {(time.perf_counter() - started) / 60:.1f} min."
    )
    print(f"Transcripciones: {TRANSCRIPTS_PATH}")
    print(f"Marcas de tiempo: {TIMESTAMPS_PATH}")


def _resolve_path(audio_root: Path, relative_path: str) -> Path:
    normalized_path = str(relative_path).replace("\\", "/")
    return audio_root / Path(normalized_path)


if __name__ == "__main__":
    main()
