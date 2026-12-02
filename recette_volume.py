"""Convertit les exports et vérifie l’inférence sur les 100 000 demandes."""

import json
from pathlib import Path
from time import perf_counter

from preparer_exemples import preparer
from previsions import ACTIVITES, ELIGIBLE, EQUIP, charger_modeles, lire_classeur, predire_demandes

RACINE = Path(__file__).resolve().parent
preparer(RACINE, entier=True)
dossier = RACINE / "exemples_complets"
debut = perf_counter()
activites = lire_classeur((dossier / "activites_simulees.xlsx").read_bytes(), ACTIVITES, "Activités")
equipements = lire_classeur((dossier / "equipements_simules.xlsx").read_bytes(), EQUIP, "Équipements")
temps_lecture = perf_counter() - debut
reponse = predire_demandes(activites, equipements, charger_modeles(RACINE / "modeles"))
temps_total = perf_counter() - debut
statuts = reponse["statut"].value_counts().to_dict()
assert len(reponse) == 100_000
assert statuts == {ELIGIBLE: 72_857, "Hors préventif": 27_143}, statuts
assert reponse["creneau_min"].dropna().mod(15).eq(0).all()
mesures = {"demandes": len(reponse), "statuts": statuts, "lecture_xlsx_secondes": round(temps_lecture, 2),
           "temps_total_local_secondes": round(temps_total, 2)}
(RACINE / "resultats/recette_volume.json").write_text(json.dumps(mesures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(mesures)
