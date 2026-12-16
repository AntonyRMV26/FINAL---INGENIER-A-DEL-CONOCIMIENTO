import sys
import unittest
from pathlib import Path

import pandas as pd

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from preparar_manifiestos_rubrica import enriquecer_manifiestos


class PrepararManifiestosRubricaTests(unittest.TestCase):
    def test_enrichment_preserves_annotations_and_only_verifies_documented_sources(self) -> None:
        sources = pd.DataFrame(
            [
                {
                    "id_fuente": "G01",
                    "tipo_corpus": "guion_controlado",
                    "archivo_wav": "data/G01.wav",
                    "estado_licencia": "no_aplica_guion",
                    "nota_manual": "conservar",
                },
                {
                    "id_fuente": "ND006",
                    "tipo_corpus": "corpus_desastres",
                    "archivo_wav": "data/ND006.wav",
                    "estado_licencia": "pendiente_verificar",
                },
                {
                    "id_fuente": "ND015",
                    "tipo_corpus": "corpus_desastres",
                    "archivo_wav": "data/ND015.wav",
                    "estado_licencia": "pendiente_verificar",
                },
            ]
        )
        segments = pd.DataFrame(
            [
                {
                    "id_muestra": "G01",
                    "id_fuente": "G01",
                    "urgencia": "Alta",
                    "transcripcion_corregida": "texto manual existente",
                },
                {
                    "id_muestra": "ND006-001",
                    "id_fuente": "ND006",
                    "urgencia_propuesta": "Media",
                    "estado_curacion": "candidato_provisional_confirmar_audio",
                },
            ]
        )

        updated_sources, updated_segments = enriquecer_manifiestos(sources, segments)

        self.assertEqual(updated_sources.loc[0, "nota_manual"], "conservar")
        self.assertEqual(
            updated_sources.loc[0, "consentimiento_entrenamiento"],
            "PENDIENTE",
        )
        self.assertEqual(updated_sources.loc[0, "estado_atribucion"], "no_aplica")
        self.assertEqual(updated_sources.loc[1, "estado_licencia"], "verificada")
        self.assertEqual(
            updated_sources.loc[1, "licencia_fuente"],
            "CC BY-NC-SA 4.0",
        )
        self.assertEqual(
            updated_sources.loc[2, "estado_licencia"],
            "pendiente_verificar",
        )
        self.assertEqual(updated_sources.loc[1, "estado_atribucion"], "pendiente")
        self.assertEqual(
            updated_segments.loc[0, "transcripcion_corregida"],
            "texto manual existente",
        )
        self.assertEqual(updated_segments.loc[1, "urgencia_propuesta"], "Media")
        self.assertEqual(
            updated_segments.loc[1, "estado_licencia"],
            "verificada",
        )
        self.assertEqual(
            updated_segments.loc[1, "consentimiento_entrenamiento"],
            "PENDIENTE",
        )
        self.assertEqual(
            updated_segments.loc[1, "particion_final"],
            "PENDIENTE",
        )


if __name__ == "__main__":
    unittest.main()
