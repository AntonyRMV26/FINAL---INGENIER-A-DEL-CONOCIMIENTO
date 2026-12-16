import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import soundfile as sf

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from contrato_audio import (
    adaptar_a_polmar,
    confirmar_transcripcion_humana,
    crear_revision_humana,
    predecir_entrada,
)


class ContratoAudioTests(unittest.TestCase):
    def test_silence_returns_no_data_without_calling_asr(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            silence_path = root / "silence.wav"
            sf.write(
                silence_path,
                np.zeros(16_000, dtype=np.float32),
                16_000,
                format="WAV",
                subtype="PCM_16",
            )
            transcriber = Mock()

            response = predecir_entrada(
                {
                    "entrada_id": "E-14",
                    "ruta": "silence.wav",
                    "idioma": "es",
                },
                transcriber,
                root,
            )

        self.assertEqual(response["estado"], "SIN_DATOS")
        self.assertIsNone(response["resultado"])
        self.assertEqual(response["aviso"], "SIN_VOZ")
        transcriber.assert_not_called()

    def test_valid_audio_returns_b9_shape_and_adapts_with_parent_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            audio_path = root / "report.wav"
            sf.write(
                audio_path,
                np.full(32_000, 0.1, dtype=np.float32),
                16_000,
                format="WAV",
                subtype="PCM_16",
            )
            transcriber = Mock(return_value={"text": "Ya llegó el agua."})

            response = predecir_entrada(
                {
                    "entrada_id": "E-14",
                    "ruta": "report.wav",
                    "idioma": "es",
                },
                transcriber,
                root,
            )

        self.assertEqual(response["estado"], "OK")
        self.assertEqual(
            set(response["resultado"]),
            {"transcripcion", "idioma", "duracion_s", "calidad"},
        )
        self.assertEqual(response["resultado"]["transcripcion"], "Ya llegó el agua.")
        self.assertEqual(response["resultado"]["calidad"], "APTA")
        adapted = adaptar_a_polmar(response, "E-14", "R-14")
        self.assertEqual(adapted["entrada_id"], "E-14-t1")
        self.assertEqual(adapted["entrada_audio_id"], "E-14")
        self.assertEqual(adapted["reporte_id"], "R-14")
        self.assertEqual(adapted["origen"], "TRANSCRIPCION")
        self.assertEqual(transcriber.call_args.kwargs["return_timestamps"], "word")

    def test_unusable_audio_is_invalid_and_review_states_cannot_reach_polmar(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            invalid_path = root / "wrong_rate.wav"
            sf.write(
                invalid_path,
                np.ones(8_000, dtype=np.float32) * 0.1,
                8_000,
                format="WAV",
                subtype="PCM_16",
            )
            response = predecir_entrada(
                {
                    "entrada_id": "E-15",
                    "ruta": "wrong_rate.wav",
                    "idioma": "es",
                },
                Mock(),
                root,
            )

        self.assertEqual(response["estado"], "ERROR")
        self.assertIsNone(response["resultado"])
        self.assertEqual(response["aviso"], "AUDIO_INVALIDO")
        with self.assertRaisesRegex(ValueError, "Solo se adapta"):
            adaptar_a_polmar(
                {"estado": "REVISAR", "resultado": {"transcripcion": "texto"}},
                "E-15",
                "R-15",
            )

    def test_long_audio_is_held_for_boundary_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            audio_path = root / "long.wav"
            sf.write(
                audio_path,
                np.full(31 * 16_000, 0.1, dtype=np.float32),
                16_000,
                format="WAV",
                subtype="PCM_16",
            )
            transcriber = Mock(
                return_value={
                    "text": "El reporte continúa.",
                    "chunks": [{"text": "reporte", "timestamp": (29.0, 29.5)}],
                }
            )

            response = predecir_entrada(
                {
                    "entrada_id": "E-18",
                    "ruta": "long.wav",
                    "idioma": "es",
                },
                transcriber,
                root,
            )

        self.assertEqual(response["estado"], "REVISAR")
        self.assertEqual(response["aviso"], "AUDIO_DUDOSO")
        self.assertEqual(response["resultado"]["calidad"], "DUDOSA")
        confirmed = confirmar_transcripcion_humana(
            response,
            "El reporte continúa.",
        )
        adapted = adaptar_a_polmar(confirmed, "E-18", "R-18")
        self.assertEqual(adapted["texto"], "El reporte continúa.")
        self.assertEqual(adapted["entrada_id"], "E-18-t1")

    def test_path_traversal_is_rejected_and_human_revision_keeps_parent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            response = predecir_entrada(
                {
                    "entrada_id": "E-16",
                    "ruta": "..\\outside.wav",
                    "idioma": "es",
                },
                Mock(),
                Path(temp_dir),
            )

        self.assertEqual(response["estado"], "ERROR")
        self.assertEqual(response["aviso"], "AUDIO_INVALIDO")
        corrected = crear_revision_humana(
            "E-16",
            "R-16",
            "Ya llegó la comida; falta techo.",
        )
        self.assertEqual(corrected["entrada_id"], "E-16-t2")
        self.assertEqual(corrected["entrada_audio_id"], "E-16")
        self.assertEqual(corrected["origen"], "TRANSCRIPCION")
        self.assertTrue(corrected["revision_humana"])

    def test_invalid_contract_fields_raise_explicit_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "idioma"):
            predecir_entrada(
                {"entrada_id": "E-17", "ruta": "audio.wav", "idioma": "en"},
                Mock(),
                Path("."),
            )


if __name__ == "__main__":
    unittest.main()
