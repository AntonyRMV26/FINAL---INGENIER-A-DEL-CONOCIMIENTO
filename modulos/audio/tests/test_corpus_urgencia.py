import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import soundfile as sf

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from preparar_corpus_urgencia_78 import construir_manifiestos
from transcribir_corpus_urgencia import transcribir_audio


class CorpusUrgenciaTests(unittest.TestCase):
    def test_combines_existing_samples_and_unsegmented_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            existing_wav = root / "data" / "processed" / "G01.wav"
            new_wav = (
                root
                / "data"
                / "corpus_desastres"
                / "normalizados"
                / "ND006.wav"
            )
            existing_wav.parent.mkdir(parents=True)
            new_wav.parent.mkdir(parents=True)
            sf.write(existing_wav, [0.0] * 16_000, 16_000, subtype="PCM_16")
            sf.write(new_wav, [0.0] * 16_000, 16_000, subtype="PCM_16")

            existing = pd.DataFrame(
                [
                    {
                        "id": "G01",
                        "archivo": "data/processed/G01.wav",
                        "duracion_s": 1.0,
                        "tipo_desastre": "Sismo",
                        "formato": "Llamada",
                        "lugar": "Huancayo",
                        "particion": "test",
                        "urgencia": "Alta",
                        "texto_referencia": "Hay personas atrapadas.",
                    }
                ]
            )
            new_sources = pd.DataFrame(
                [
                    {
                        "id": "ND006",
                        "archivo_original": "data/original/nd006.mp3",
                        "archivo_wav": "data/corpus_desastres/normalizados/ND006.wav",
                        "duracion_s": 1.0,
                        "formato_original": "mp3",
                        "urgencia": "",
                        "transcripcion_whisper": "",
                    }
                ]
            )
            transcripts = pd.DataFrame(
                [
                    {
                        "id": "G01",
                        "transcripcion_whisper_small": "Hay personas atrapadas.",
                    }
                ]
            )
            review = pd.DataFrame(
                [
                    {
                        "id": "G01",
                        "audio_revisado": "revisado",
                        "transcripcion_corregida": "Hay personas atrapadas.",
                    }
                ]
            )

            sources, segments = construir_manifiestos(
                root,
                existing,
                new_sources,
                transcripts,
                review,
            )

        self.assertEqual(len(sources), 2)
        self.assertEqual(sources.loc[0, "urgencia"], "Alta")
        self.assertEqual(sources.loc[1, "urgencia"], "")
        self.assertEqual(sources.loc[0, "particion_propuesta"], "trainval")
        self.assertEqual(sources.loc[1, "particion_propuesta"], "pendiente_curacion")
        self.assertEqual(sources.loc[0, "particion_final"], "PENDIENTE")
        self.assertEqual(sources.loc[1, "consentimiento_entrenamiento"], "PENDIENTE")
        self.assertEqual(sources.loc[1, "licencia_fuente"], "CC BY-NC-SA 4.0")
        self.assertEqual(sources.loc[1, "estado_licencia"], "verificada")
        self.assertIn("radio-exitosa", sources.loc[1, "url_ficha"])
        self.assertEqual(segments.loc[0, "transcripcion_corregida"], "Hay personas atrapadas.")
        self.assertEqual(segments.loc[0, "particion_final"], "PENDIENTE")
        self.assertEqual(segments.loc[0, "conceptos_referencia_json"], "")
        self.assertEqual(segments.loc[1, "id_muestra"], "")
        self.assertEqual(segments.loc[1, "inicio_s"], "")
        self.assertEqual(segments.loc[1, "estado_curacion"], "pendiente_transcripcion_segmentacion_y_revision")

    def test_transcribes_audio_and_normalizes_word_timestamps(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            audio_path = Path(temp_dir) / "stereo.wav"
            sf.write(
                audio_path,
                [[0.1, -0.1], [0.2, -0.2]],
                16_000,
                subtype="PCM_16",
            )
            asr = Mock(
                return_value={
                    "text": "Aviso de inundación.",
                    "chunks": [
                        {"text": "Aviso", "timestamp": (0, 0.4)},
                        {"text": "de", "timestamp": (0.4, 0.6)},
                    ],
                }
            )

            result = transcribir_audio(
                asr,
                audio_path,
                {"language": "spanish", "task": "transcribe"},
            )

        self.assertEqual(result["texto"], "Aviso de inundación.")
        self.assertEqual(result["palabras"][0]["timestamp"], [0.0, 0.4])
        self.assertEqual(asr.call_args.kwargs["return_timestamps"], "word")
        self.assertEqual(asr.call_args.args[0]["sampling_rate"], 16_000)
        self.assertEqual(asr.call_args.args[0]["array"].ndim, 1)


if __name__ == "__main__":
    unittest.main()
