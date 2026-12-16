import sys
import tempfile
import unittest
from pathlib import Path

import joblib
import pandas as pd

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "src"))

from entrenar_modelo_urgencia_provisional import (
    crear_clasificador,
    preparar_datos,
)


class EntrenarModeloUrgenciaProvisionalTests(unittest.TestCase):
    def test_prepares_only_reviewed_and_authorized_labels(self) -> None:
        rows = []
        existing_labels = ["Baja"] * 19 + ["Media"] * 9 + ["Alta"] * 22
        for index, label in enumerate(existing_labels, start=1):
            source_id = f"G{index:02}"
            rows.append(
                {
                    "id_muestra": source_id,
                    "id_fuente": source_id,
                    "grupo_fuente": source_id,
                    "particion_final": ["train", "validation", "test"][index % 3],
                    "hablante_seudonimo": f"H{index:02}",
                    "familia_guion": f"F{index:02}",
                    "consentimiento_entrenamiento": "AUTORIZADO",
                    "estado_revision_humana": "REVISADO",
                    "estado_licencia": "no_aplica",
                    "atribucion_fuente": "NO_APLICA",
                    "estado_atribucion": "no_aplica",
                    "transcripcion_literal_revisada": "Reporte de prueba.",
                    "transcripcion_normalizada": "reporte de prueba",
                    "urgencia": label,
                }
            )
        for source_id, proposed_label in (
            ("ND006", "Media"),
            ("ND009", "Alta"),
            ("ND010", "Media"),
        ):
            rows.append(
                {
                    "id_muestra": f"{source_id}-001",
                    "id_fuente": source_id,
                    "grupo_fuente": source_id,
                    "particion_final": (
                        "validation" if source_id == "ND009" else "train"
                    ),
                    "hablante_seudonimo": f"H-{source_id}",
                    "familia_guion": f"F-{source_id}",
                    "consentimiento_entrenamiento": "AUTORIZADO",
                    "estado_revision_humana": "REVISADO",
                    "estado_licencia": "verificada",
                    "atribucion_fuente": "Autoría documentada",
                    "estado_atribucion": "verificada",
                    "transcripcion_literal_revisada": "Reporte nuevo.",
                    "transcripcion_normalizada": "reporte nuevo",
                    "urgencia": proposed_label,
                }
            )
        rows.append(
            {
                "id_muestra": "",
                "id_fuente": "ND011",
                "grupo_fuente": "ND011",
                "particion_final": "PENDIENTE",
                "hablante_seudonimo": "",
                "familia_guion": "",
                "consentimiento_entrenamiento": "PENDIENTE",
                "estado_revision_humana": "PENDIENTE",
                "estado_licencia": "pendiente_verificar",
                "transcripcion_literal_revisada": "",
                "transcripcion_normalizada": "",
                "urgencia": "",
            }
        )

        data = preparar_datos(pd.DataFrame(rows))

        self.assertEqual(len(data), 53)
        self.assertEqual(
            data["estado_etiqueta"].value_counts().to_dict(),
            {"etiqueta_existente": 50, "etiqueta_externa_revisada": 3},
        )
        self.assertEqual(data.loc[data.id_muestra.eq("ND006-001"), "urgencia"].item(), "Media")
        self.assertEqual(data.grupo_independiente.nunique(), 53)
        self.assertNotIn("ND011", set(data.id_fuente))

    def test_model_accepts_raw_text_and_survives_joblib_round_trip(self) -> None:
        texts = [
            "La situación está controlada, no hay personas en peligro.",
            "Se reporta una emergencia que requiere evaluación.",
            "Hay personas atrapadas y se necesita rescate urgente.",
            "No se reportan daños ni amenaza inmediata.",
            "El incidente continúa y podría empeorar.",
            "Hay heridos graves dentro del edificio.",
        ]
        labels = ["Baja", "Media", "Alta", "Baja", "Media", "Alta"]
        model = crear_clasificador("char_wb_3_5", 1.0, "balanced")
        model.fit(texts, labels)

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "modelo.joblib"
            joblib.dump(model, path)
            loaded = joblib.load(path)
            probabilities = loaded.predict_proba(
                ["No hay personas en peligro; solo se solicita información."]
            )[0]

        self.assertEqual(len(probabilities), 3)
        self.assertAlmostEqual(float(probabilities.sum()), 1.0)


if __name__ == "__main__":
    unittest.main()
