from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch
from scipy.signal import resample_poly
from transformers import pipeline

from audio_utils import leer_audio

AUDIO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = (
    AUDIO_ROOT / "artefactos" / "urgencia_tfidf_53_provisional.joblib"
)
WHISPER_MODEL = "openai/whisper-small"
WHISPER_REVISION = "973afd24965f72e36ca33b3055d56a652f456b4d"
SAMPLE_RATE = 16_000
LABELS = {"Baja", "Media", "Alta"}


def cargar_clasificador(model_path: Path = DEFAULT_MODEL_PATH) -> Any:
    model_path = Path(model_path)
    if not model_path.is_file():
        raise FileNotFoundError(f"No se encontró el modelo: {model_path}")

    model = joblib.load(model_path)
    if not hasattr(model, "predict_proba"):
        raise TypeError("El modelo debe ofrecer predict_proba.")
    if set(str(label) for label in model.classes_) != LABELS:
        raise ValueError(f"El modelo debe contener las clases {sorted(LABELS)}.")
    return model


def predecir_transcripcion(text: str, model: Any) -> dict[str, object]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("La transcripción debe ser texto no vacío.")

    probabilities = np.asarray(model.predict_proba([text])[0], dtype=np.float64)
    labels = [str(label) for label in model.classes_]
    best = int(np.argmax(probabilities))
    return {
        "urgencia_predicha": labels[best],
        "probabilidades": {
            labels[index]: float(probability)
            for index, probability in enumerate(probabilities)
        },
        "revision_humana_requerida": True,
        "advertencia": (
            "Prototipo experimental; no usar para decisiones reales de "
            "emergencia. Las probabilidades no están calibradas y las tres "
            "muestras añadidas al entrenamiento tienen etiquetas provisionales."
        ),
    }


class PredictorUrgenciaAudio:
    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH) -> None:
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        pipeline_device = 0 if self.device.type == "cuda" else -1
        whisper_dtype = (
            torch.float16 if self.device.type == "cuda" else torch.float32
        )
        self.transcriber = pipeline(
            "automatic-speech-recognition",
            model=WHISPER_MODEL,
            revision=WHISPER_REVISION,
            device=pipeline_device,
            dtype=whisper_dtype,
        )
        self.classifier = cargar_clasificador(model_path)

    @staticmethod
    def _preparar_audio(audio_path: Path) -> np.ndarray:
        audio, sample_rate = leer_audio(audio_path)
        if audio.ndim == 2:
            audio = audio.mean(axis=1)
        elif audio.ndim != 1:
            raise ValueError("El audio debe tener uno o dos canales.")
        if audio.size == 0 or not np.isfinite(audio).all():
            raise ValueError("El audio está vacío o contiene valores no finitos.")
        if sample_rate <= 0:
            raise ValueError(f"Frecuencia de muestreo no válida: {sample_rate}")

        if sample_rate != SAMPLE_RATE:
            divisor = math.gcd(int(sample_rate), SAMPLE_RATE)
            audio = resample_poly(
                audio,
                up=SAMPLE_RATE // divisor,
                down=int(sample_rate) // divisor,
            ).astype(np.float32, copy=False)
        return audio

    def predecir_audio(self, audio_path: Path) -> dict[str, object]:
        audio = self._preparar_audio(Path(audio_path))
        result = self.transcriber(
            {"array": audio, "sampling_rate": SAMPLE_RATE},
            return_timestamps="word",
            generate_kwargs={
                "language": "spanish",
                "task": "transcribe",
                "num_beams": 5,
                "do_sample": False,
            },
        )
        transcription = str(result.get("text", "")).strip()
        if not transcription:
            raise ValueError("Whisper no produjo una transcripción para el audio.")
        return {
            "archivo": str(Path(audio_path).resolve()),
            "transcripcion": transcription,
            "modelo_asr": WHISPER_MODEL,
            "revision_asr": WHISPER_REVISION,
            **predecir_transcripcion(transcription, self.classifier),
        }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Transcribe audio en español y estima urgencia con un prototipo "
            "experimental."
        )
    )
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, default=DEFAULT_MODEL_PATH)
    args = parser.parse_args()

    predictor = PredictorUrgenciaAudio(args.model_path)
    result = predictor.predecir_audio(args.audio)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
