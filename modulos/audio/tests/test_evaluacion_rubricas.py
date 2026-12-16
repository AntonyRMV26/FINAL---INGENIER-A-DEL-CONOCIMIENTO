import sys
import json
import unittest
from pathlib import Path

import pandas as pd

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from evaluacion_rubricas import (
    crear_grupos_independientes,
    evaluar_asr,
    evaluar_impacto_polmar,
    puntuar_conceptos,
    validar_dataset_entrenable,
    validar_particiones,
)
from texto import cer, metricas_error_asr, wer


class TextoMetricTests(unittest.TestCase):
    def test_numeric_normalization_and_error_rates_keep_critical_word_errors(self) -> None:
        metrics = metricas_error_asr(
            ["Faltan 15 kits."],
            ["Faltan cincuenta kits."],
        )

        self.assertAlmostEqual(metrics["wer"], 1 / 3)
        self.assertGreater(metrics["cer"], 0)
        self.assertEqual(wer(["Faltan quince kits"], ["Faltan 15 kits"]), 0.0)
        self.assertEqual(cer(["Hola, mundo."], ["Hola mundo"]), 0.0)

    def test_rejects_misaligned_or_empty_references(self) -> None:
        with self.assertRaises(ValueError):
            wer(["uno", "dos"], ["uno"])
        with self.assertRaises(ValueError):
            cer([""], [""])


class RubricEvaluationTests(unittest.TestCase):
    def test_split_validator_rejects_speaker_or_script_family_leakage(self) -> None:
        data = pd.DataFrame(
            [
                {
                    "id_muestra": "A1",
                    "particion": "train",
                    "hablante_seudonimo": "H01",
                    "familia_guion": "G01",
                },
                {
                    "id_muestra": "A2",
                    "particion": "test",
                    "hablante_seudonimo": "H02",
                    "familia_guion": "G01",
                },
            ]
        )

        with self.assertRaisesRegex(ValueError, "familia_guion"):
            validar_particiones(data)

    def test_connected_groups_prevent_leakage_through_either_speaker_or_script(self) -> None:
        data = pd.DataFrame(
            [
                {"hablante_seudonimo": "H01", "familia_guion": "F01"},
                {"hablante_seudonimo": "H01", "familia_guion": "F02"},
                {"hablante_seudonimo": "H02", "familia_guion": "F02"},
                {"hablante_seudonimo": "H03", "familia_guion": "F03"},
            ]
        )

        groups = crear_grupos_independientes(data)

        self.assertEqual(groups[0], groups[1])
        self.assertEqual(groups[1], groups[2])
        self.assertNotEqual(groups[2], groups[3])

    def test_training_gate_blocks_unverified_consent_and_transcripts(self) -> None:
        data = pd.DataFrame(
            [
                {
                    "id_muestra": "G01",
                    "particion_final": "train",
                    "hablante_seudonimo": "H01",
                    "familia_guion": "F01",
                    "consentimiento_entrenamiento": "PENDIENTE",
                    "estado_revision_humana": "PENDIENTE",
                    "estado_licencia": "no_aplica",
                    "atribucion_fuente": "NO_APLICA",
                    "estado_atribucion": "no_aplica",
                    "transcripcion_literal_revisada": "Se necesita agua.",
                    "transcripcion_normalizada": "se necesita agua",
                }
            ]
        )

        with self.assertRaisesRegex(ValueError, "permiso de entrenamiento"):
            validar_dataset_entrenable(data)

    def test_scores_quantities_locations_and_polarity_without_hiding_insertions(self) -> None:
        scores = puntuar_conceptos(
            {
                "cantidades": ["15 kits"],
                "ubicaciones": ["Azapampa, Chilca"],
                "proposiciones": [
                    {"id": "necesita_agua", "polaridad": "NEGADA"}
                ],
            },
            {
                "cantidades": ["quince kits"],
                "ubicaciones": ["Azapampa, Chilca"],
                "proposiciones": [
                    {"id": "necesita_agua", "polaridad": "AFIRMADA"}
                ],
            },
        )

        self.assertEqual(scores["cantidades"]["aciertos"], 1)
        self.assertEqual(scores["ubicaciones"]["recall"], 1.0)
        self.assertEqual(scores["proposiciones"]["omisiones"], 1)
        self.assertEqual(scores["proposiciones"]["inserciones_falsas"], 1)

    def test_asr_evaluation_requires_human_annotations_and_reports_wer_cer(self) -> None:
        data = pd.DataFrame(
            [
                {
                    "id_muestra": "G01",
                    "particion": "test",
                    "transcripcion_referencia": "No pedimos más agua.",
                    "transcripcion_asr": "No pedimos más agua",
                    "conceptos_referencia_json": json.dumps(
                        {"proposiciones": [{"id": "pedir_agua", "polaridad": "NEGADA"}]}
                    ),
                    "conceptos_asr_json": json.dumps(
                        {"proposiciones": [{"id": "pedir_agua", "polaridad": "NEGADA"}]}
                    ),
                }
            ]
        )
        report, details = evaluar_asr(data)

        self.assertEqual(report["total"]["wer"], 0.0)
        self.assertEqual(report["test"]["cer"], 0.0)
        self.assertEqual(details.loc[0, "conceptos"]["proposiciones"]["recall"], 1.0)

    def test_polmar_comparison_uses_same_predictor_and_reports_changed_intent(self) -> None:
        data = pd.DataFrame(
            [
                {
                    "entrada_id": "E1",
                    "texto_manual": "No necesitamos agua",
                    "texto_asr": "Necesitamos agua",
                    "etiqueta_referencia": "SIN_NECESIDAD",
                }
            ]
        )

        def predictor(text: str) -> str:
            return "SIN_NECESIDAD" if text.lower().startswith("no ") else "NECESIDAD"

        report, details = evaluar_impacto_polmar(data, predictor)

        self.assertEqual(report["predicciones_cambiadas"], 1)
        self.assertEqual(report["f1_macro_texto_manual"], 0.5)
        self.assertEqual(report["f1_macro_texto_asr"], 0.0)
        self.assertTrue(details.loc[0, "cambio_por_asr"])


if __name__ == "__main__":
    unittest.main()
