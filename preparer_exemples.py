"""Crée les deux classeurs Excel de démonstration à partir des exports fictifs."""

import argparse
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

from previsions import ACTIVITES, CLE, EQUIP


def ecrire_classeur(tableau, chemin, titre):
    classeur = Workbook(write_only=True)
    feuille = classeur.create_sheet(titre)
    feuille.freeze_panes = "A2"
    feuille.append(tableau.columns.tolist())
    for ligne in tableau.itertuples(index=False, name=None):
        feuille.append(ligne)
    classeur.save(chemin)


def preparer(racine, entier=False):
    donnees = racine / "donnees"
    exemples = racine / ("exemples_complets" if entier else "exemples")
    exemples.mkdir(exist_ok=True)
    activites = pd.read_csv(donnees / "looma_activites_et_pointages.csv", usecols=ACTIVITES, dtype=str)
    equipements = pd.read_csv(donnees / "looma_demandes_et_equipements.csv", usecols=EQUIP, dtype=str)
    if not entier:
        demandes = activites.drop_duplicates(CLE)
        selections = [
            demandes.loc[demandes["type_maintenance"].eq("Préventive")].sample(24, random_state=21)[CLE],
            demandes.loc[demandes["type_maintenance"].eq("Corrective")].sample(6, random_state=22)[CLE],
            demandes.loc[demandes["type_maintenance"].eq("Prestation complémentaire")].sample(6, random_state=23)[CLE],
        ]
        codes = pd.concat(selections)
        activites = activites.loc[activites[CLE].isin(codes)]
        equipements = equipements.loc[equipements[CLE].isin(codes)]
    ecrire_classeur(activites[ACTIVITES], exemples / "activites_simulees.xlsx", "Activités et pointages")
    ecrire_classeur(equipements[EQUIP], exemples / "equipements_simules.xlsx", "Demandes et équipements")
    print(f"Classeurs XLSX prêts · {activites[CLE].nunique()} demandes, {len(activites)} activités, {len(equipements)} liens")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entier", action="store_true", help="Convertit les 100 000 demandes pour l’essai de charge.")
    options = parser.parse_args()
    preparer(Path(__file__).resolve().parent, options.entier)
