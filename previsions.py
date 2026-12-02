"""Lecture des classeurs et prédiction par demande, avant intervention."""

import io
import re
import unicodedata
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from modeliser_looma import CLE, FREQUENCE_OBJET, quart_heure, variables
from simuler_looma import EQUIPEMENTS, OPERATIONS

ACTIVITES = [CLE, "code_domaine", "objet_activite", "type_maintenance"]
EQUIP = [CLE, "code_equipement", "famille_equipement"]
ENTETES = {
    CLE: {"code_demande_service", "code_de_demande_de_service", "code_demande_de_service", "code_ds"},
    "code_domaine": {"code_domaine", "domaine"},
    "objet_activite": {"objet_activite", "objet_de_l_activite", "objet_de_lactivite", "objet"},
    "type_maintenance": {"type_maintenance", "type_de_maintenance"},
    "code_equipement": {"code_equipement", "code_de_l_equipement", "code_de_lequipement"},
    "famille_equipement": {"famille_equipement", "famille_de_l_equipement", "famille_de_lequipement", "famille"},
}
PUBLIC = [CLE, "code_domaine", "objet_activite", "nb_equipements", "statut", "duree_estimee_min", "creneau_min", "classe_directe_min"]
ELIGIBLE = "Estimée"


def texte(valeur):
    return "" if valeur is None or pd.isna(valeur) else " ".join(str(valeur).split())


def normaliser(valeur):
    decompose = unicodedata.normalize("NFKD", texte(valeur).casefold())
    sans_accents = "".join(c for c in decompose if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", sans_accents).strip("_")


def lire_classeur(contenu, colonnes, nom):
    """Lit la première feuille. Les dates, pointages et autres champs sont ignorés."""
    if len(contenu) > 32 * 1024**2:
        raise ValueError(f"{nom} dépasse la limite de 32 Mo.")
    flux = io.BytesIO(contenu)
    try:
        with ZipFile(flux) as archive:
            entrees = archive.infolist()
            noms = {entree.filename for entree in entrees}
            if "xl/workbook.xml" not in noms or len(entrees) > 1024 or any(n.lower().endswith("vbaproject.bin") for n in noms):
                raise ValueError(f"{nom} doit être un classeur XLSX sans macro.")
            if sum(entree.file_size for entree in entrees) > 200 * 1024**2:
                raise ValueError(f"{nom} dépasse la taille interne admise pour un classeur.")

        classeur = load_workbook(flux, read_only=True, data_only=True, keep_links=False)
        try:
            feuille = classeur.worksheets[0]
            if (feuille.max_row and feuille.max_row > 400_001) or (feuille.max_column and feuille.max_column > 150):
                raise ValueError(f"{nom} doit contenir au plus 400 000 lignes et 150 colonnes.")
            lignes = feuille.iter_rows(max_col=feuille.max_column or 150, values_only=True)
            entetes = [normaliser(valeur) for valeur in next(lignes, ())]
            positions = []
            for colonne in colonnes:
                possibles = [idx for idx, entete in enumerate(entetes) if entete in ENTETES[colonne]]
                if len(possibles) != 1:
                    etat = "manquante" if not possibles else "présente plusieurs fois"
                    raise ValueError(f"{nom} · colonne {colonne} {etat} sur la première feuille.")
                positions.append(possibles[0])
            selection = []
            for index, ligne in enumerate(lignes, 2):
                if index > 400_001:
                    raise ValueError(f"{nom} dépasse 400 000 lignes de données.")
                champs = tuple(texte(ligne[i]) for i in positions)
                if any(champs):
                    selection.append(champs)
        finally:
            classeur.close()
    except (BadZipFile, ParseError, InvalidFileException, KeyError, IndexError, OSError) as exc:
        raise ValueError(f"{nom} est illisible. Ouvre-le dans Excel et vérifie le format .xlsx.") from exc

    if not selection:
        raise ValueError(f"{nom} ne contient aucune ligne de données sur la première feuille.")
    donnees = pd.DataFrame.from_records(selection, columns=colonnes)
    if donnees[CLE].eq("").any():
        raise ValueError(f"{nom} contient des lignes sans code de demande de service.")
    return donnees


def charger_modeles(dossier: Path):
    modeles = CatBoostRegressor(), CatBoostClassifier()
    for modele, nom in zip(modeles, ("regression", "classification")):
        modele.load_model(str(dossier / f"catboost_{nom}.cbm"))
    return modeles


def predire_demandes(activites, actifs, modeles):
    """Le résultat conserve une ligne par demande, y compris les demandes exclues."""
    activites = activites[ACTIVITES].copy()
    actifs = actifs[EQUIP].copy()
    domaines = {normaliser(domaine): domaine for domaine in EQUIPEMENTS}
    familles = {normaliser(equip[0]): equip[0] for liste in EQUIPEMENTS.values() for equip in liste}
    operations = {
        (domaine, normaliser(libelle)): libelle
        for domaine, liste in OPERATIONS.items() for libelle, _ in liste
    }
    activites["code_domaine"] = activites["code_domaine"].map(normaliser).map(domaines).fillna(activites["code_domaine"])
    activites["type_maintenance"] = activites["type_maintenance"].map(normaliser)
    details = activites["objet_activite"].str.extract(FREQUENCE_OBJET, flags=re.IGNORECASE)
    canoniques = [operations.get((domaine, normaliser(op))) for domaine, op in zip(activites["code_domaine"], details[1])]
    objets = [f"{frequence.upper()} – {op}" if op else "" for frequence, op in zip(details[0], canoniques)]
    activites["objet_normalise"] = objets
    actifs["famille_equipement"] = actifs["famille_equipement"].map(normaliser).map(familles).fillna(actifs["famille_equipement"])

    groupes = activites.groupby(CLE, sort=False)
    demandes = groupes[["code_domaine", "objet_activite", "type_maintenance", "objet_normalise"]].first()
    demandes["statut"] = ELIGIBLE

    def signaler(condition, message):
        demandes.loc[condition & demandes["statut"].eq(ELIGIBLE), "statut"] = message

    champs = ["code_domaine", "objet_normalise", "type_maintenance"]
    signaler(groupes[champs].nunique().gt(1).any(axis=1), "Activités contradictoires")
    signaler(demandes["type_maintenance"].eq(""), "Type de maintenance manquant")
    signaler(demandes["type_maintenance"].ne("preventive"), "Hors préventif")
    signaler(~demandes["code_domaine"].isin(EQUIPEMENTS), "Domaine hors catalogue")
    signaler(demandes["objet_normalise"].eq(""), "Objet ou périodicité hors catalogue")

    actifs = actifs.loc[actifs[CLE].isin(demandes.index)].drop_duplicates()
    incomplets = actifs.loc[actifs["code_equipement"].eq("") | actifs["famille_equipement"].eq(""), CLE]
    contradictoires = actifs.loc[actifs.duplicated([CLE, "code_equipement"], keep=False), CLE]
    actifs = actifs.drop_duplicates([CLE, "code_equipement"], keep="first")
    effectifs = actifs.groupby(CLE)["code_equipement"].size()
    demandes["nb_equipements"] = effectifs.reindex(demandes.index, fill_value=0)
    signaler(demandes.index.isin(incomplets) | demandes.index.isin(contradictoires), "Équipements incomplets ou contradictoires")
    signaler(demandes["nb_equipements"].eq(0), "Aucun équipement associé")
    signaler(demandes["nb_equipements"].gt(16), "Plus de 16 équipements")

    familles_autorisees = {domaine: {equip[0] for equip in liste} for domaine, liste in EQUIPEMENTS.items()}
    domaine_actif = actifs[CLE].map(demandes["code_domaine"])
    valides = [famille in familles_autorisees.get(domaine, ()) for famille, domaine in zip(actifs["famille_equipement"], domaine_actif)]
    hors_catalogue = actifs.loc[np.logical_not(valides), CLE]
    signaler(demandes.index.isin(hors_catalogue), "Famille hors catalogue pour ce domaine")

    demandes["duree_estimee_min"] = pd.Series(pd.NA, index=demandes.index, dtype="Float64")
    for colonne in ("creneau_min", "classe_directe_min"):
        demandes[colonne] = pd.Series(pd.NA, index=demandes.index, dtype="Int64")
    admissibles = demandes["statut"].eq(ELIGIBLE)
    if admissibles.any():
        entrees = demandes.loc[admissibles, ["code_domaine", "objet_normalise"]].rename(columns={"objet_normalise": "objet_activite"})
        valeurs = variables(entrees, actifs.loc[actifs[CLE].isin(entrees.index)])
        regression, classification = modeles
        continue_min = regression.predict(valeurs.reindex(columns=regression.feature_names_, fill_value=0), thread_count=2)
        classe = classification.predict(valeurs.reindex(columns=classification.feature_names_, fill_value=0), thread_count=2)
        demandes.loc[admissibles, "duree_estimee_min"] = np.round(continue_min, 2)
        demandes.loc[admissibles, "creneau_min"] = quart_heure(continue_min)
        demandes.loc[admissibles, "classe_directe_min"] = np.ravel(classe).astype(int)
    return demandes.reset_index()[PUBLIC]


def exporter_csv(resultats):
    sur = resultats.copy()
    for colonne in (CLE, "code_domaine", "objet_activite"):
        sur[colonne] = sur[colonne].map(lambda valeur: "'" + valeur if valeur.startswith(("=", "+", "-", "@")) else valeur)
    return sur.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
