import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

import soundfile as sf

from predictor_urgencia import (
    PredictorUrgenciaAudio,
    cargar_clasificador,
    predecir_transcripcion,
)


class PredictorUrgenciaTests(unittest.TestCase):
    def test_bundled_model_loads_and_predicts_three_classes(self) -> None:
        model = cargar_clasificador()

        result = predecir_transcripcion(
            "No hay personas en peligro; solo se solicita información.",
            model,
        )

        self.assertIn(result["urgencia_predicha"], {"Baja", "Media", "Alta"})
        self.assertEqual(
            set(result["probabilidades"]),
            {"Baja", "Media", "Alta"},
        )
        self.assertTrue(result["revision_humana_requerida"])

    def test_empty_transcript_is_rejected(self) -> None:
        model = cargar_clasificador()

        with self.assertRaises(ValueError):
            predecir_transcripcion("   ", model)

    def test_audio_path_transcribes_and_returns_model_prediction(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            audio_path = Path(temp_dir) / "sample.wav"
            sf.write(audio_path, [0.0] * 16_000, 16_000)
            transcriber = Mock(return_value={"text": "No hay peligro inmediato."})
            with patch(
                "predictor_urgencia.pipeline",
                return_value=transcriber,
            ) as load_pipeline:
                predictor = PredictorUrgenciaAudio()
                result = predictor.predecir_audio(audio_path)

        self.assertIn(result["urgencia_predicha"], {"Baja", "Media", "Alta"})
        self.assertEqual(result["transcripcion"], "No hay peligro inmediato.")
        self.assertEqual(
            load_pipeline.call_args.kwargs["revision"],
            "973afd24965f72e36ca33b3055d56a652f456b4d",
        )
        self.assertEqual(
            transcriber.call_args.kwargs["generate_kwargs"]["do_sample"],
            False,
        )


if __name__ == "__main__":
    unittest.main()
