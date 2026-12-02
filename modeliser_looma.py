"""Entraîne et évalue deux modèles CatBoost sur les demandes préventives fictives."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor, Pool

CLE = "code_demande_service"
CATEGORIES = ["code_domaine", "frequence", "operation"]
FREQUENCE_OBJET = r"^(1S|1M|3M|6M|1A)\s*[-–]\s*(.+)$"


def quart_heure(minutes):
    """Arrondit au quart le plus proche, demi-quarts vers le haut, minimum 15 min."""
    return np.maximum(15, np.floor((np.asarray(minutes) + 7.5) / 15).astype("int64") * 15)


def variables(demandes, equipements):
    details = demandes["objet_activite"].str.extract(FREQUENCE_OBJET)
    details.columns = ["frequence", "operation"]
    details["operation"] = details["operation"].fillna(demandes["objet_activite"])
    details["frequence"] = details["frequence"].fillna("Inconnue")
    effectifs = pd.crosstab(equipements[CLE], equipements["famille_equipement"])
    effectifs.columns = [f"nb_famille__{famille}" for famille in effectifs.columns]
    effectifs["nb_equipements"] = effectifs.sum(axis=1)
    effectifs["nb_familles"] = (effectifs.drop(columns="nb_equipements") > 0).sum(axis=1)
    contexte = demandes[["code_domaine"]].join(details)
    return contexte.join(effectifs).fillna(0)


def charger(dossier):
    activites = pd.read_csv(
        dossier / "looma_activites_et_pointages.csv",
        parse_dates=["date_debut_activite", "date_fin_activite"],
    )
    equipements = pd.read_csv(dossier / "looma_demandes_et_equipements.csv")
    if activites.isna().any().any() or equipements.isna().any().any():
        raise ValueError("Les exports simulés contiennent des valeurs manquantes.")
    if activites["code_activite"].duplicated().any() or equipements.duplicated([CLE, "code_equipement"]).any():
        raise ValueError("Les clés d’activité ou les liens demande–équipement contiennent des doublons.")
    if set(activites[CLE]) != set(equipements[CLE]):
        raise ValueError("Les deux exports ne couvrent pas les mêmes demandes.")
    durees = (activites["date_fin_activite"] - activites["date_debut_activite"]).dt.total_seconds() / 60
    if not ((durees == activites["duree_pointee_min"]) & (durees > 0)).all():
        raise ValueError("Certaines durées ne concordent pas avec les horodatages.")

    colonnes_communes = ["code_domaine", "objet_activite", "type_maintenance", "duree_estimee_methodes_min"]
    groupes = activites.groupby(CLE, sort=False)
    if (groupes[colonnes_communes].nunique() > 1).any().any():
        raise ValueError("Les activités d’une demande ont des informations de planification différentes.")

    demandes = groupes[colonnes_communes].first()
    demandes["date_debut"] = groupes["date_debut_activite"].min()
    demandes["date_fin"] = groupes["date_fin_activite"].max()
    demandes["reel_min"] = groupes["duree_pointee_min"].sum()
    demandes = demandes.sort_values("date_debut")
    effectifs = demandes.groupby([demandes["date_debut"].dt.year.rename("annee"), "type_maintenance"]).size()
    base = {
        "demandes": len(demandes),
        "activites": len(activites),
        "liens_demande_equipement": len(equipements),
        "demandes_multi_equipements": int((equipements.groupby(CLE).size() > 1).sum()),
        "demandes_multi_activites": int((groupes.size() > 1).sum()),
        "effectifs_annuels": effectifs.unstack(fill_value=0).to_dict(orient="index"),
    }
    demandes = demandes.loc[demandes["type_maintenance"].eq("Préventive")].copy()
    equipements = equipements.loc[equipements[CLE].isin(demandes.index)]
    return demandes, variables(demandes, equipements), base


def scores(reel, continu, creneau):
    erreurs = np.asarray(continu) - np.asarray(reel)
    ecarts = np.abs(np.asarray(creneau) - quart_heure(reel))
    return {
        "mae_min": float(np.abs(erreurs).mean()),
        "rmse_min": float(np.sqrt(np.square(erreurs).mean())),
        "mse_min2": float(np.square(erreurs).mean()),
        "accuracy": float((ecarts == 0).mean()),
        "a_un_quart_ou_moins": float((ecarts <= 15).mean()),
        "ecart_creneau_mae_min": float(ecarts.mean()),
    }


def entrainer(variables_modele, reel, apprentissage, validation, final, threads):
    candidats = [{"depth": 4, "learning_rate": .15}, {"depth": 6, "learning_rate": .12}]
    commun = dict(random_seed=42, thread_count=threads, verbose=False, allow_writing_files=False)
    modeles = {}
    essais = []

    for libelle, classe_modele, cible, objectif, mesure in [
        ("regression", CatBoostRegressor, reel, "RMSE", "MAE"),
        ("classification", CatBoostClassifier, pd.Series(quart_heure(reel), index=reel.index), "MultiClass", "MultiClass"),
    ]:
        # Tous les champs catégoriels ont une faible cardinalité dans la simulation.
        # L’encodage natif évite le calcul coûteux de statistiques par classe.
        configuration = {}
        if libelle == "classification":
            configuration = {
                "one_hot_max_size": 32, "border_count": 16, "boosting_type": "Plain",
                "leaf_estimation_method": "Gradient", "leaf_estimation_iterations": 1,
            }
        train = Pool(variables_modele.loc[apprentissage], cible.loc[apprentissage], cat_features=CATEGORIES)
        val = Pool(variables_modele.loc[validation], cible.loc[validation], cat_features=CATEGORIES)
        comparaisons = []
        for parametres in candidats:
            print(f"Validation {libelle} avec depth={parametres['depth']}", flush=True)
            modele = classe_modele(
                iterations=210, loss_function=objectif, eval_metric=mesure,
                **commun, **configuration, **parametres,
            )
            modele.fit(train, eval_set=val, early_stopping_rounds=24, use_best_model=True)
            prediction = np.ravel(modele.predict(val))
            if libelle == "regression":
                critere = float(np.abs(prediction - cible.loc[validation].to_numpy()).mean())
            else:
                critere = 1 - float((prediction == cible.loc[validation].to_numpy()).mean())
            options = {**configuration, **parametres, "iterations": int(modele.tree_count_)}
            comparaisons.append((critere, options))
            essais.append({"modele": libelle, "critere": "mae" if libelle == "regression" else "1_accuracy", "valeur": critere, **options})

        _, choix = min(comparaisons, key=lambda ligne: ligne[0])
        print(f"Réentraînement {libelle} sur 2021–2025 avec {choix}", flush=True)
        modele = classe_modele(loss_function=objectif, eval_metric=mesure, **commun, **choix)
        modele.fit(Pool(variables_modele.loc[final], cible.loc[final], cat_features=CATEGORIES))
        modeles[libelle] = modele

    return modeles, essais


def analyser(donnees, dossier, threads):
    demandes, entrees, volume = charger(donnees)
    debut_validation = pd.Timestamp("2025-01-01")
    debut_test = pd.Timestamp("2026-01-01")
    apprentissage = demandes["date_fin"].lt(debut_validation)
    validation = demandes["date_debut"].ge(debut_validation) & demandes["date_fin"].lt(debut_test)
    final = demandes["date_fin"].lt(debut_test)
    test = demandes["date_debut"].ge(debut_test)
    reel = demandes["reel_min"]
    assert final.mean() >= .70 and int(test.sum()) > 0
    print(f"Préventif : {len(demandes)} demandes, {final.sum()} pour l’entraînement final et {test.sum()} pour le test", flush=True)

    # Le vocabulaire des familles est établi sur l’entraînement uniquement.
    familles_observees = entrees.loc[apprentissage].filter(like="nb_famille__").sum()
    entrees = entrees.drop(columns=familles_observees.index[familles_observees.eq(0)])
    modeles, essais = entrainer(entrees, reel, apprentissage, validation, final, threads)
    reg = modeles["regression"].predict(entrees.loc[test])
    cla = np.ravel(modeles["classification"].predict(entrees.loc[test])).astype(int)
    methodes = demandes.loc[test, "duree_estimee_methodes_min"].to_numpy()
    cles_medianes = ["code_domaine", "operation", "frequence"]
    medianes = entrees.loc[final, cles_medianes].assign(reel_min=reel.loc[final]).groupby(cles_medianes)["reel_min"].median()
    index_test = pd.MultiIndex.from_frame(entrees.loc[test, cles_medianes])
    historique = medianes.reindex(index_test).fillna(reel.loc[final].median()).to_numpy()

    resultats = {"regression": reg, "classification": cla, "methodes_simulees": methodes, "mediane_historique": historique}
    creneaux = {nom: quart_heure(pred) for nom, pred in resultats.items()}
    mesures = {nom: scores(reel.loc[test], pred, creneaux[nom]) for nom, pred in resultats.items()}
    predictions = demandes.loc[test, ["code_domaine", "objet_activite", "date_debut", "reel_min"]].copy()
    predictions["creneau_reel_min"] = quart_heure(predictions["reel_min"])
    for nom, pred in resultats.items():
        predictions[f"{nom}_min"] = np.round(pred, 4)
        predictions[f"{nom}_creneau_min"] = creneaux[nom]

    dossier_modeles = dossier / "modeles"
    dossier_modeles.mkdir(parents=True, exist_ok=True)
    for nom, modele in modeles.items():
        modele.save_model(str(dossier_modeles / f"catboost_{nom}.cbm"))
    dossier_resultats = dossier / "resultats"
    dossier_resultats.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(dossier_resultats / "predictions_test_2026.csv", encoding="utf-8-sig")
    pd.DataFrame.from_dict(mesures, orient="index").rename_axis("modele").to_csv(
        dossier_resultats / "comparaison_modeles.csv", encoding="utf-8-sig", float_format="%.6f",
    )
    par_domaine = []
    for domaine in predictions["code_domaine"].unique():
        masque = predictions["code_domaine"].eq(domaine).to_numpy()
        for nom, pred in resultats.items():
            par_domaine.append({"domaine": domaine, "demandes": int(masque.sum()), "modele": nom,
                                **scores(predictions.loc[masque, "reel_min"], pred[masque], creneaux[nom][masque])})
    pd.DataFrame(par_domaine).to_csv(dossier_resultats / "comparaison_par_domaine.csv", index=False, encoding="utf-8-sig", float_format="%.6f")
    detail = {
        **volume,
        "preventif": len(demandes),
        "entrainement_avant_validation": int(apprentissage.sum()),
        "validation_2025": int(validation.sum()),
        "entrainement_final_2021_2025": int(final.sum()),
        "proportion_entrainement_final": float(final.mean()),
        "test_2026": int(test.sum()),
        "classes_entrainement_min": modeles["classification"].classes_.tolist(),
        "essais_validation": essais,
        "variables": entrees.columns.tolist(),
        "mesures_test": mesures,
    }
    rapport = json.dumps(detail, ensure_ascii=False, indent=2)
    (dossier_resultats / "protocole_et_mesures.json").write_text(rapport + "\n", encoding="utf-8")
    print(pd.DataFrame.from_dict(mesures, orient="index").round(4).to_string())


if __name__ == "__main__":
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--donnees", type=Path, default=Path("donnees"))
    arguments.add_argument("--sortie", type=Path, default=Path("."))
    arguments.add_argument("--threads", type=int, default=5)
    args = arguments.parse_args()
    analyser(args.donnees, args.sortie, args.threads)
