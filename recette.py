"""Vérifie les parcours de l’application et le traitement des deux classeurs."""

import io
import json
import os
import time
import unittest
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

from previsions import ACTIVITES, ELIGIBLE, EQUIP, charger_modeles, exporter_csv, lire_classeur, predire_demandes

RACINE = Path(__file__).resolve().parent
ESSAIS = []


def classeur(lignes):
    fichier = Workbook()
    for ligne in lignes:
        fichier.active.append(ligne)
    tampon = io.BytesIO()
    fichier.save(tampon)
    return tampon.getvalue()


class Recette(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modeles = charger_modeles(RACINE / "modeles")

    def test_exemple_xlsx_et_agregation(self):
        activites = lire_classeur((RACINE / "exemples/activites_simulees.xlsx").read_bytes(), ACTIVITES, "Activités")
        equipements = lire_classeur((RACINE / "exemples/equipements_simules.xlsx").read_bytes(), EQUIP, "Équipements")
        r = predire_demandes(activites, equipements, self.modeles)
        self.assertEqual(len(r), 36)
        self.assertEqual(r["statut"].eq(ELIGIBLE).sum(), 24)
        self.assertEqual(r["statut"].eq("Hors préventif").sum(), 12)
        self.assertTrue(r["creneau_min"].dropna().mod(15).eq(0).all())
        self.assertTrue(r["classe_directe_min"].dropna().mod(15).eq(0).all())

    def test_classeur_invalide_et_entetes_alias(self):
        with self.assertRaisesRegex(ValueError, "illisible"):
            lire_classeur(b"un fichier texte", ACTIVITES, "Activités")
        with self.assertRaisesRegex(ValueError, "famille_equipement manquante"):
            lire_classeur(classeur([["Code DS", "Code équipement"], ["001", "Eq1"]]), EQUIP, "Équipements")
        resultat = lire_classeur(classeur([["Code DS", "Code équipement", "Famille de l’équipement"], ["001", "Eq1", "Comptage électrique"]]), EQUIP, "Équipements")
        self.assertEqual(resultat.iloc[0, 0], "001")

    def test_cas_limites_et_export(self):
        activites = pd.DataFrame([
            ["=A", "cfo", "1m - Relevé des compteurs", "Preventive"],
            ["B", "CFO", "1M - Relevé des compteurs", "Préventive"],
            ["C", "CFO", "1M - Relevé des compteurs", "Préventive"],
            ["D", "CFO", "1M - Relevé des compteurs", "Préventive"],
        ], columns=ACTIVITES)
        equipements = pd.DataFrame([
            ["=A", "E1", "Comptage électrique"], ["=A", "E1", "Comptage électrique"],
            ["C", "E3", "Chauffage"], ["D", "E4", "Comptage électrique"],
            ["D", "E4", "Distribution électrique"],
        ], columns=EQUIP)
        resultat = predire_demandes(activites, equipements, self.modeles)
        self.assertEqual(resultat.iloc[0]["nb_equipements"], 1)
        self.assertEqual(resultat["statut"].tolist(), [ELIGIBLE, "Aucun équipement associé", "Famille hors catalogue pour ce domaine", "Équipements incomplets ou contradictoires"])
        self.assertIn("'=A", exporter_csv(resultat).decode("utf-8-sig"))

    def test_interface_jeu_demonstration(self):
        at = AppTest.from_file(str(RACINE / "app.py"), default_timeout=15).run()
        self.assertEqual(len(at.exception), 0)
        at.button[0].click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual([x.value for x in at.metric[:3]], ["36", "24", "12"])
        at.radio[1].set_value("Mes deux classeurs XLSX").run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(len(at.get("file_uploader")), 2)
        self.assertEqual(len(at.metric), 0)

    def test_interface_cas_unitaire_et_qualite(self):
        at = AppTest.from_file(str(RACINE / "app.py"), default_timeout=15).run()
        at.radio[0].set_value("Cas unitaire").run()
        at.number_input[0].set_value(2)
        at.button[0].click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(at.metric[0].label, "Créneau proposé")
        at.radio[0].set_value("Qualité du modèle").run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(at.metric[2].value, "12 063")

    def test_interface_pilotage(self):
        os.environ["LOOMA_ADMIN_CODE"] = "test-recette-locale"
        self.addCleanup(os.environ.pop, "LOOMA_ADMIN_CODE", None)
        at = AppTest.from_file(str(RACINE / "app.py"), default_timeout=15).run()
        at.radio[0].set_value("Pilotage").run()
        at.text_input[0].set_value("incorrect")
        at.button[0].click().run()
        self.assertEqual(at.error[0].value, "Code d’accès invalide.")
        at.text_input[0].set_value("test-recette-locale")
        at.button[0].click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(at.success[0].value, "Session de pilotage ouverte.")
        at.button[0].click().run()
        self.assertEqual(len(at.text_input), 1)


class Resultats(unittest.TextTestResult):
    def addSuccess(self, test):
        super().addSuccess(test)
        ESSAIS.append({"test": test._testMethodName, "statut": "Réussi"})


if __name__ == "__main__":
    debut = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Recette)
    recette = unittest.TextTestRunner(verbosity=2, resultclass=Resultats).run(suite)
    rapport = {"testes": recette.testsRun, "reussis": len(ESSAIS), "secondes": round(time.perf_counter() - debut, 2), "resultats": ESSAIS}
    (RACINE / "resultats" / "recette_application.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    raise SystemExit(0 if recette.wasSuccessful() else 1)
