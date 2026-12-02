"""Construit deux exports fictifs. Aucune donnée ni règle interne n'est utilisée."""

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd


# Pour chaque domaine, familles, noms, fonctions et temps unitaires fictifs.
EQUIPEMENTS = {
    "CVC": [
        ("Traitement de l’air", "Centrale de traitement d’air", "Ventilation", 22),
        ("Chauffage", "Chaudière", "Production de chaleur", 30),
        ("Terminaux CVC", "Ventilo-convecteur", "Émission de chaleur et de froid", 12),
    ],
    "CFO": [
        ("Distribution électrique", "Tableau divisionnaire", "Distribution électrique", 19),
        ("Comptage électrique", "Compteur électrique", "Mesure de consommation", 7),
        ("Éclairage de sécurité", "Bloc autonome", "Éclairage de secours", 9),
    ],
    "CFA": [
        ("Contrôle d’accès", "Lecteur de badges", "Gestion des accès", 13),
        ("Vidéosurveillance", "Caméra IP", "Surveillance", 18),
        ("Interphonie", "Interphone", "Communication", 11),
    ],
    "SSI": [
        ("Détection incendie", "Détecteur de fumée", "Détection", 10),
        ("Alarme incendie", "Déclencheur manuel", "Alerte", 8),
        ("Désenfumage", "Volet de désenfumage", "Évacuation des fumées", 26),
    ],
    "MMT": [
        ("Comptage des fluides", "Compteur d’énergie", "Mesure de consommation", 10),
        ("Supervision", "Automate de bâtiment", "Pilotage des installations", 23),
        ("Accès motorisés", "Porte automatique", "Gestion des accès", 18),
    ],
    "Second œuvre": [
        ("Menuiserie", "Fenêtre", "Fermeture de baie", 11),
        ("Serrurerie", "Ferme-porte", "Fermeture de porte", 15),
        ("Protections solaires", "Store intérieur", "Protection solaire", 13),
    ],
    "Plomberie": [
        ("Eau froide", "Compteur d’eau", "Mesure de consommation", 7),
        ("Eau chaude sanitaire", "Ballon d’eau chaude", "Production d’eau chaude", 23),
        ("Sanitaires", "Robinet d’arrêt", "Distribution d’eau", 11),
    ],
    "GTB": [
        ("Automatisation", "Automate GTB", "Pilotage des installations", 25),
        ("Instrumentation", "Sonde de température", "Mesure de température", 12),
        ("Communications GTB", "Passerelle réseau", "Transmission de données", 17),
    ],
}

OPERATIONS = {
    "CVC": [("Contrôle ventilation", 24), ("Entretien chauffage", 38), ("Essai des terminaux", 15)],
    "CFO": [("Inspection électrique", 24), ("Relevé des compteurs", 10), ("Essai éclairage de sécurité", 15)],
    "CFA": [("Essai contrôle d’accès", 19), ("Contrôle vidéo", 23), ("Essai interphonie", 14)],
    "SSI": [("Essai de détection", 23), ("Test des déclencheurs", 16), ("Test désenfumage", 34)],
    "MMT": [("Relevé des compteurs", 11), ("Ronde technique", 29), ("Essai des accès", 19)],
    "Second œuvre": [("Inspection menuiseries", 15), ("Contrôle des fermetures", 20), ("Contrôle des stores", 15)],
    "Plomberie": [("Relevé des compteurs", 10), ("Contrôle eau chaude", 24), ("Inspection des sanitaires", 15)],
    "GTB": [("Contrôle de la supervision", 32), ("Contrôle des sondes", 20), ("Essai de communication", 24)],
}

DOMAINES = list(EQUIPEMENTS)
TYPES = ["Préventive", "Corrective", "Prestation complémentaire"]
FREQUENCES = ["1S", "1M", "3M", "6M", "1A"]
AJUSTEMENT_FREQUENCE = {"1S": -5, "1M": 0, "3M": 7, "6M": 17, "1A": 27}
COLONNES_ACTIVITES = [
    "code_demande_service", "code_activite", "code_domaine", "objet_activite",
    "type_maintenance", "date_debut_activite", "date_fin_activite",
    "duree_pointee_min", "duree_estimee_methodes_min",
]
COLONNES_EQUIPEMENTS = [
    "code_demande_service", "code_equipement", "nom_equipement",
    "famille_equipement", "fonction_equipement",
]


def generer(dossier: Path, nombre: int, graine: int) -> None:
    rng = np.random.default_rng(graine)
    debut = datetime(2021, 1, 1)
    jours = (datetime(2027, 1, 1) - debut).days
    jours_tires = np.sort(rng.integers(0, jours, size=nombre))
    domaines = rng.choice(DOMAINES, nombre, p=[.27, .20, .09, .11, .13, .07, .08, .05])
    types = rng.choice(TYPES, nombre, p=[.73, .22, .05])
    activites = []
    liens_equipements = []

    for i, (jour, domaine, type_maintenance) in enumerate(zip(jours_tires, domaines, types), 1):
        code = f"X112{i:08d}"
        date = debut + timedelta(days=int(jour))
        operation = int(rng.integers(3))
        libelle, forfait = OPERATIONS[domaine][operation]
        catalogue = EQUIPEMENTS[domaine]
        preventive = type_maintenance == "Préventive"
        nombre_equipements = min(16, 1 + int(rng.negative_binomial(2, .43 if preventive else .67)))
        familles = rng.choice(3, size=nombre_equipements, p=[.22 if j != operation else .56 for j in range(3)])
        numeros = rng.choice(320, size=nombre_equipements, replace=False)
        for famille, numero in zip(familles, numeros):
            nom_famille, nom, fonction, _ = catalogue[famille]
            code_equipement = f"EQ{DOMAINES.index(domaine) + 1:02d}{famille + 1}{numero + 1:04d}"
            liens_equipements.append((code, code_equipement, nom, nom_famille, fonction))

        distinctes = len(set(familles))
        temps_unitaire = sum(catalogue[j][3] for j in familles)
        if preventive:
            p = [.34, .48, .12, .04, .02] if "Relevé" in libelle else [.07, .31, .29, .20, .13]
            frequence = str(rng.choice(FREQUENCES, p=p))
            objet = f"{frequence} – {libelle}"
            base = forfait + AJUSTEMENT_FREQUENCE[frequence] + temps_unitaire * (0.90 + 0.075 * distinctes)
            # La règle Méthodes fictive utilise un temps moyen par domaine.
            estimation = forfait + 0.55 * AJUSTEMENT_FREQUENCE[frequence]
            estimation += nombre_equipements * float(np.mean([ligne[3] for ligne in catalogue]))
            bruit = rng.normal(0, 7 + 0.13 * base)
            duree = base + bruit + (rng.gamma(2.1, 10) if rng.random() < .08 else 0)
        else:
            estimation = forfait + 18 * nombre_equipements + 12
            qualificatif = "Remise en service" if type_maintenance == "Corrective" else "Contrôle complémentaire"
            objet = f"{qualificatif} – {catalogue[operation][1]}"
            duree = forfait + temps_unitaire * rng.uniform(.7, 1.5) + rng.gamma(2.0, 23)

        travail = int(np.clip(round(duree), 5, 480))
        estimation = max(5, int(round(estimation / 5)) * 5)
        heure = date + timedelta(minutes=int(rng.integers(420, 840)))
        segments = [travail]
        if travail >= 40 and rng.random() < .12:
            premier = int(round(travail * rng.uniform(.3, .7)))
            segments = [premier, travail - premier]
        for k, minutes in enumerate(segments, 1):
            fin = heure + timedelta(minutes=minutes)
            activites.append((code, f"{code}-A{k}", domaine, objet, type_maintenance, heure, fin, minutes, estimation))
            heure = fin + timedelta(minutes=int(rng.integers(15, 46)))

    dossier.mkdir(parents=True, exist_ok=True)
    actions = pd.DataFrame(activites, columns=COLONNES_ACTIVITES)
    actifs = pd.DataFrame(liens_equipements, columns=COLONNES_EQUIPEMENTS)
    actions.to_csv(dossier / "looma_activites_et_pointages.csv", index=False, encoding="utf-8-sig")
    actifs.to_csv(dossier / "looma_demandes_et_equipements.csv", index=False, encoding="utf-8-sig")
    print(f"{nombre} demandes, {len(actions)} activités, {len(actifs)} liens équipements")


if __name__ == "__main__":
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--sortie", type=Path, default=Path("donnees"))
    arguments.add_argument("--nombre", type=int, default=100_000)
    arguments.add_argument("--graine", type=int, default=42)
    args = arguments.parse_args()
    generer(args.sortie, args.nombre, args.graine)
