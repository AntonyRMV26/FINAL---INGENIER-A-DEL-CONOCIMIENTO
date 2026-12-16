import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from crear_variantes_ruido import (
    crear_variantes,
    mezclar_ruido_gaussiano,
)


class VarianteRuidoTests(unittest.TestCase):
    def test_gaussian_mix_is_reproducible_at_target_snr(self) -> None:
        time = np.arange(16_000, dtype=np.float32) / 16_000
        clean = (0.2 * np.sin(2 * np.pi * 440 * time)).astype(np.float32)

        first, first_snr = mezclar_ruido_gaussiano(clean, 10.0, 123)
        second, second_snr = mezclar_ruido_gaussiano(clean, 10.0, 123)

        np.testing.assert_array_equal(first, second)
        self.assertAlmostEqual(first_snr, 10.0, delta=0.1)
        self.assertEqual(first_snr, second_snr)

    def test_variants_keep_split_and_record_clean_audio_noise_and_license(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            clean_dir = root / "clean"
            clean_dir.mkdir()
            clean_path = clean_dir / "A1.wav"
            time = np.arange(16_000, dtype=np.float32) / 16_000
            clean = (0.2 * np.sin(2 * np.pi * 440 * time)).astype(np.float32)
            sf.write(
                clean_path,
                clean,
                16_000,
                format="WAV",
                subtype="PCM_16",
            )
            manifest = pd.DataFrame(
                [
                    {
                        "id_fuente": "A1",
                        "archivo_wav": "clean/A1.wav",
                        "particion_final": "test",
                        "hablante_seudonimo": "H01",
                        "familia_guion": "F01",
                        "consentimiento_entrenamiento": "AUTORIZADO",
                        "estado_revision_humana": "REVISADO",
                        "estado_licencia": "verificada",
                        "atribucion_fuente": "Autoría documentada",
                        "estado_atribucion": "verificada",
                    }
                ]
            )
            output_dir = root / "variants"
            metadata_path = root / "variants.csv"

            variants = crear_variantes(
                manifest,
                root,
                output_dir,
                metadata_path,
                [10.0],
                seed=42,
            )
            self.assertTrue((output_dir / "A1__snr_10dB.wav").is_file())

        self.assertEqual(variants.loc[0, "particion"], "test")
        self.assertEqual(variants.loc[0, "archivo_limpio"], "clean/A1.wav")
        self.assertIn("gaussiano", variants.loc[0, "origen_ruido"])
        self.assertEqual(
            variants.loc[0, "licencia_ruido"],
            "GENERADO_POR_EL_EQUIPO",
        )
        self.assertEqual(len(variants.loc[0, "sha256_audio_limpio"]), 64)
        self.assertEqual(len(variants.loc[0, "sha256_audio_variante"]), 64)
        self.assertAlmostEqual(variants.loc[0, "snr_medido_db"], 10.0, delta=0.1)

    def test_pending_permission_or_leaked_groups_block_noise_generation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = pd.DataFrame(
                [
                    {
                        "id_fuente": "A1",
                        "archivo_wav": "missing.wav",
                        "particion_final": "train",
                        "hablante_seudonimo": "H01",
                        "familia_guion": "F01",
                        "consentimiento_entrenamiento": "PENDIENTE",
                        "estado_revision_humana": "REVISADO",
                        "estado_licencia": "verificada",
                        "atribucion_fuente": "Autoría documentada",
                        "estado_atribucion": "verificada",
                    }
                ]
            )

            with self.assertRaisesRegex(ValueError, "sin permiso"):
                crear_variantes(
                    manifest,
                    root,
                    root / "variants",
                    root / "variants.csv",
                    [10.0],
                )

            manifest.loc[0, "consentimiento_entrenamiento"] = "AUTORIZADO"
            manifest.loc[0, "particion_final"] = ""
            with self.assertRaisesRegex(ValueError, "sin partición"):
                crear_variantes(
                    manifest,
                    root,
                    root / "variants",
                    root / "variants.csv",
                    [10.0],
                )


if __name__ == "__main__":
    unittest.main()
