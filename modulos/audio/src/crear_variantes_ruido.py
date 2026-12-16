from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

try:
    from .evaluacion_rubricas import validar_particiones
except ImportError:
    from evaluacion_rubricas import validar_particiones

AUDIO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 16_000
REQUIRED_COLUMNS = {
    "id_fuente",
    "archivo_wav",
    "particion_final",
    "hablante_seudonimo",
    "familia_guion",
    "consentimiento_entrenamiento",
    "estado_revision_humana",
    "estado_licencia",
    "atribucion_fuente",
    "estado_atribucion",
}


def _validate_sources(manifest: pd.DataFrame) -> None:
    missing = REQUIRED_COLUMNS - set(manifest.columns)
    if missing:
        raise ValueError(
            "El manifiesto no tiene metadatos suficientes para crear variantes: "
            f"{sorted(missing)}"
        )
    if manifest.empty:
        raise ValueError("El manifiesto no contiene audios.")
    if manifest["id_fuente"].duplicated().any():
        raise ValueError("id_fuente debe ser único antes de crear variantes.")

    eligible_permission = manifest["consentimiento_entrenamiento"].isin(
        {"AUTORIZADO", "NO_APLICA"}
    )
    eligible_license = manifest["estado_licencia"].isin(
        {"verificada", "no_aplica"}
    )
    eligible_attribution = manifest["estado_atribucion"].isin(
        {"verificada", "no_aplica"}
    )
    attribution_present = manifest["atribucion_fuente"].astype(str).str.strip().ne("")
    reviewed = manifest["estado_revision_humana"].eq("REVISADO")
    if not (
        eligible_permission
        & eligible_license
        & eligible_attribution
        & attribution_present
        & reviewed
    ).all():
        pending = manifest.loc[
            ~(
                eligible_permission
                & eligible_license
                & eligible_attribution
                & attribution_present
                & reviewed
            ),
            "id_fuente",
        ].astype(str).tolist()
        raise ValueError(
            "No se generan variantes de muestras sin permiso, licencia, atribución "
            "y revisión "
            f"confirmados. Pendientes: {pending[:10]}"
        )

    split_data = manifest.rename(
        columns={
            "id_fuente": "id_muestra",
            "particion_final": "particion",
        }
    )
    validar_particiones(split_data)


def _load_clean_wav(path: Path, sample_id: str) -> np.ndarray:
    if not path.is_file():
        raise FileNotFoundError(f"No se encontró el WAV de {sample_id}: {path}")
    info = sf.info(path)
    if (
        info.format != "WAV"
        or info.subtype != "PCM_16"
        or info.samplerate != SAMPLE_RATE
        or info.channels != 1
    ):
        raise ValueError(
            f"{sample_id} debe ser WAV PCM16 mono a {SAMPLE_RATE} Hz."
        )
    audio, sample_rate = sf.read(path, dtype="float32")
    if sample_rate != SAMPLE_RATE or audio.ndim != 1 or audio.size == 0:
        raise ValueError(f"{sample_id} no es un WAV mono válido.")
    if not np.isfinite(audio).all():
        raise ValueError(f"{sample_id} contiene valores no finitos.")
    return audio


def _variant_seed(seed: int, sample_id: str, snr_db: float) -> int:
    material = f"{seed}:{sample_id}:{snr_db:.6f}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as audio_file:
        for chunk in iter(lambda: audio_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mezclar_ruido_gaussiano(
    audio: np.ndarray,
    snr_db: float,
    seed: int,
) -> tuple[np.ndarray, float]:
    if not np.isfinite(audio).all() or audio.ndim != 1 or audio.size == 0:
        raise ValueError("El audio limpio debe ser una señal mono finita y no vacía.")
    if not np.isfinite(snr_db):
        raise ValueError("El SNR debe ser un número finito.")
    signal_rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    if signal_rms == 0:
        raise ValueError("No se puede mezclar ruido con un audio limpio silencioso.")

    rng = np.random.default_rng(seed)
    noise = rng.normal(size=audio.size)
    noise_rms = float(np.sqrt(np.mean(np.square(noise, dtype=np.float64))))
    target_noise_rms = signal_rms / (10 ** (snr_db / 20))
    noise = noise * (target_noise_rms / noise_rms)
    mixed = audio.astype(np.float64) + noise

    peak = float(np.max(np.abs(mixed)))
    if peak > 0.999:
        scale = 0.999 / peak
        mixed *= scale
        audio_for_measurement = audio.astype(np.float64) * scale
    else:
        audio_for_measurement = audio.astype(np.float64)

    measured_noise = mixed - audio_for_measurement
    measured_signal_rms = float(
        np.sqrt(np.mean(np.square(audio_for_measurement)))
    )
    measured_noise_rms = float(np.sqrt(np.mean(np.square(measured_noise))))
    measured_snr_db = 20 * np.log10(measured_signal_rms / measured_noise_rms)
    return mixed.astype(np.float32), float(measured_snr_db)


def crear_variantes(
    manifest: pd.DataFrame,
    audio_root: Path,
    output_dir: Path,
    metadata_path: Path,
    snr_values: list[float],
    seed: int = 42,
) -> pd.DataFrame:
    _validate_sources(manifest)
    if not snr_values or any(not np.isfinite(value) for value in snr_values):
        raise ValueError("Indica al menos un SNR finito.")
    if len(set(snr_values)) != len(snr_values):
        raise ValueError("No repitas valores SNR.")

    output_dir = Path(output_dir)
    metadata_path = Path(metadata_path)
    if metadata_path.exists():
        raise FileExistsError(
            f"No se sobrescriben metadatos existentes: {metadata_path}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    for row in manifest.itertuples(index=False):
        sample_id = str(row.id_fuente)
        relative_audio_path = str(row.archivo_wav).replace("\\", "/")
        clean_path = Path(audio_root) / Path(relative_audio_path)
        clean = _load_clean_wav(clean_path, sample_id)
        for snr_db in snr_values:
            output_path = output_dir / f"{sample_id}__snr_{snr_db:g}dB.wav"
            if output_path.exists():
                raise FileExistsError(
                    f"No se sobrescribe una variante existente: {output_path}"
                )
            sample_seed = _variant_seed(seed, sample_id, snr_db)
            mixed, measured_snr = mezclar_ruido_gaussiano(
                clean,
                snr_db,
                sample_seed,
            )
            sf.write(
                output_path,
                mixed,
                SAMPLE_RATE,
                format="WAV",
                subtype="PCM_16",
            )
            rows.append(
                {
                    "id_muestra": f"{sample_id}__snr_{snr_db:g}dB",
                    "id_fuente_limpia": sample_id,
                    "archivo_limpio": relative_audio_path,
                    "archivo_variante": str(
                        output_path.relative_to(Path(audio_root))
                    ),
                    "sha256_audio_limpio": _sha256_file(clean_path),
                    "sha256_audio_variante": _sha256_file(output_path),
                    "particion": row.particion_final,
                    "hablante_seudonimo": row.hablante_seudonimo,
                    "familia_guion": row.familia_guion,
                    "origen_ruido": "Ruido gaussiano blanco sintetizado localmente",
                    "licencia_ruido": "GENERADO_POR_EL_EQUIPO",
                    "snr_objetivo_db": snr_db,
                    "snr_medido_db": measured_snr,
                    "semilla": sample_seed,
                }
            )

    result = pd.DataFrame(rows)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(metadata_path, index=False, encoding="utf-8-sig")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Crea variantes reproducibles de ruido gaussiano. Exige revisión "
            "humana, permiso/licencia y particiones por hablante/guion."
        )
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=AUDIO_ROOT / "data" / "manifests" / "corpus_urgencia_78_fuentes.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=AUDIO_ROOT / "data" / "variantes_ruido",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=AUDIO_ROOT / "data" / "manifests" / "variantes_ruido.csv",
    )
    parser.add_argument("--snr-db", nargs="+", type=float, default=[20.0, 10.0, 5.0])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.manifest.is_file():
        raise FileNotFoundError(f"No existe el manifiesto: {args.manifest}")
    manifest = pd.read_csv(args.manifest, encoding="utf-8-sig", keep_default_na=False)
    result = crear_variantes(
        manifest,
        AUDIO_ROOT,
        args.output_dir,
        args.metadata,
        args.snr_db,
        args.seed,
    )
    print(f"Variantes creadas: {len(result)}")
    print(f"Metadatos: {args.metadata}")


if __name__ == "__main__":
    main()
