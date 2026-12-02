"""Estime la durée d’une demande préventive fictive à partir de ses caractéristiques."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor

from modeliser_looma import CLE, FREQUENCE_OBJET, quart_heure, variables
from simuler_looma import EQUIPEMENTS


def estimer(dossier, domaine, objet, familles):
    possibles = {equipement[0] for equipement in EQUIPEMENTS[domaine]}
    inconnues = set(familles) - possibles
    if inconnues:
        raise ValueError(f"Familles inconnues pour {domaine} : {', '.join(sorted(inconnues))}. Valeurs possibles : {', '.join(sorted(possibles))}.")
    if not pd.Series([objet]).str.match(FREQUENCE_OBJET).iat[0]:
        raise ValueError("Indique une périodicité en début d’objet, par exemple '1M – Relevé des compteurs'.")
    demande = pd.DataFrame({"code_domaine": [domaine], "objet_activite": [objet]}, index=pd.Index(["simulation"], name=CLE))
    equipements = pd.DataFrame({CLE: ["simulation"] * len(familles), "famille_equipement": familles})
    entrees = variables(demande, equipements)

    regression = CatBoostRegressor()
    regression.load_model(str(dossier / "catboost_regression.cbm"))
    classification = CatBoostClassifier()
    classification.load_model(str(dossier / "catboost_classification.cbm"))
    duree = float(regression.predict(entrees.reindex(columns=regression.feature_names_, fill_value=0))[0])
    creneau = np.ravel(classification.predict(entrees.reindex(columns=classification.feature_names_, fill_value=0)))[0]
    return {
        "regression_min": round(duree, 2),
        "regression_creneau_min": int(quart_heure(duree)),
        "classification_creneau_min": int(creneau),
    }


if __name__ == "__main__":
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--modeles", type=Path, default=Path("modeles"))
    arguments.add_argument("--domaine", choices=list(EQUIPEMENTS), required=True)
    arguments.add_argument("--objet", required=True)
    arguments.add_argument("--famille", action="append", required=True, help="Répéter l’option une fois par équipement.")
    args = arguments.parse_args()
    try:
        print(json.dumps(estimer(args.modeles, args.domaine, args.objet, args.famille), indent=2))
    except ValueError as exc:
        arguments.error(str(exc))
