"""Atelier Streamlit de démonstration pour la planification préventive."""

import hmac
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from modeliser_looma import CLE
from previsions import ACTIVITES, ELIGIBLE, EQUIP, charger_modeles, exporter_csv, lire_classeur, predire_demandes
from simuler_looma import EQUIPEMENTS, FREQUENCES, OPERATIONS

RACINE = Path(__file__).resolve().parent
EXEMPLES = RACINE / "exemples"
FICHIERS = ("activites_simulees.xlsx", "equipements_simules.xlsx")
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TITRES = {
    CLE: "Demande", "code_domaine": "Domaine", "objet_activite": "Activité",
    "nb_equipements": "Équipements", "statut": "Statut",
    "duree_estimee_min": "Estimation (min)", "creneau_min": "Créneau proposé (min)",
    "classe_directe_min": "Classification (min)",
}


@st.cache_resource
def modeles():
    return charger_modeles(RACINE / "modeles")


@st.cache_data
def rapport():
    chemin = RACINE / "resultats" / "protocole_et_mesures.json"
    return json.loads(chemin.read_text(encoding="utf-8"))


def lire_et_predire(activites, equipements):
    activites = lire_classeur(activites, ACTIVITES, "Activités et pointages")
    equipements = lire_classeur(equipements, EQUIP, "Demandes et équipements")
    return predire_demandes(activites, equipements, modeles())


def duree(minute):
    heures, minutes = divmod(int(minute), 60)
    if heures and minutes:
        return f"{heures} h {minutes:02}"
    return f"{heures} h" if heures else f"{minutes} min"


def afficher_resultats(resultats):
    valides = resultats.loc[resultats["statut"].eq(ELIGIBLE)]
    st.subheader("Résultat du lot")
    a, b, c = st.columns(3)
    a.metric("Demandes reçues", len(resultats))
    b.metric("Demandes estimées", len(valides))
    c.metric("À vérifier ou hors périmètre", len(resultats) - len(valides))
    if not valides.empty:
        charge = valides["creneau_min"].sum()
        st.caption(f"Charge indicative du lot estimé · {duree(charge)}. Les créneaux sont exprimés en temps de travail.")
    st.dataframe(resultats.head(500).rename(columns=TITRES), hide_index=True, width="stretch")
    if len(resultats) > 500:
        st.caption("Les 500 premières demandes sont affichées. Le CSV contient l’ensemble des résultats.")
    st.download_button("Télécharger toutes les prédictions (CSV)", exporter_csv(resultats),
                       file_name="previsions_preventif.csv", mime="text/csv", on_click="ignore")


def par_fichiers():
    st.header("Estimer un lot de demandes")
    st.write("Importe les deux classeurs Excel ou lance un exemple simulé. Le résultat présente une ligne par demande de service.")
    mode = st.radio("Source des données", ["Jeu de démonstration", "Mes deux classeurs XLSX"], horizontal=True)
    if mode == "Jeu de démonstration":
        exemples = [(EXEMPLES / nom).read_bytes() for nom in FICHIERS]
        a, b = st.columns(2)
        a.download_button("Classeur Activités et pointages", exemples[0], file_name=FICHIERS[0], mime=MIME_XLSX)
        b.download_button("Classeur Demandes et équipements", exemples[1], file_name=FICHIERS[1], mime=MIME_XLSX)
        traiter = st.button("Calculer sur le jeu simulé", type="primary")
        sources = exemples
    else:
        with st.form("import_lot"):
            gauche, droite = st.columns(2)
            activites = gauche.file_uploader("Activités et pointages (.xlsx)", type=["xlsx"], key="fichier_activites")
            equipements = droite.file_uploader("Demandes et équipements (.xlsx)", type=["xlsx"], key="fichier_equipements")
            accepte = st.checkbox("Je confirme que ces fichiers contiennent uniquement des données simulées.")
            traiter = st.form_submit_button("Vérifier et calculer les créneaux", type="primary")
        sources = [fichier.getvalue() for fichier in (activites, equipements) if fichier is not None] if traiter and accepte else []
        if traiter and not accepte:
            st.error("Confirme l’usage de données simulées pour lancer le calcul.")
        elif traiter and len(sources) != 2:
            st.error("Ajoute les deux classeurs avant de lancer le calcul.")

    if st.session_state.get("mode_lot") != mode or traiter:
        st.session_state.pop("resultats_lot", None)
        st.session_state["mode_lot"] = mode
    if traiter and len(sources) == 2:
        try:
            with st.spinner("Lecture des classeurs et calcul des créneaux…"):
                st.session_state["resultats_lot"] = lire_et_predire(*sources)
        except ValueError as exc:
            st.error(str(exc))
    if "resultats_lot" in st.session_state:
        afficher_resultats(st.session_state["resultats_lot"])

    with st.expander("Colonnes attendues et contrôles"):
        st.markdown(
            "**Activités et pointages** · code de demande de service, domaine, objet de l’activité et type de maintenance.\n\n"
            "**Demandes et équipements** · code de demande de service, code équipement et famille de l’équipement.\n\n"
            "Place les en-têtes sur la première ligne de la première feuille. Utilise des codes au format texte et un objet "
            "tel que `1M - Relevé des compteurs`. Chaque classeur peut contenir jusqu’à 400 000 lignes de données et 32 Mo. "
            "L’export distingue les cas hors préventif, les pièces manquantes et les valeurs hors du catalogue simulé."
        )


def cas_unitaire():
    st.header("Tester une intervention")
    st.write("Choisis une opération du catalogue simulé et la composition des équipements à traiter.")
    a, b = st.columns(2)
    domaine = a.selectbox("Domaine technique", list(EQUIPEMENTS))
    operation = b.selectbox("Objet de l’activité", [valeur[0] for valeur in OPERATIONS[domaine]])
    frequence = st.selectbox("Périodicité", FREQUENCES, index=1)
    avec_quantites = []
    for (famille, *_), colonne in zip(EQUIPEMENTS[domaine], st.columns(3)):
        avec_quantites.append((famille, colonne.number_input(famille, min_value=0, max_value=16, value=0, step=1, key=f"{domaine}:{famille}")))
    if not st.button("Estimer cette intervention", type="primary"):
        return
    familles = [famille for famille, quantite in avec_quantites for _ in range(quantite)]
    if not 1 <= len(familles) <= 16:
        st.error("Saisis entre 1 et 16 équipements au total.")
        return
    activite = pd.DataFrame([["DEMO-UNITE", domaine, f"{frequence} – {operation}", "Préventive"]], columns=ACTIVITES)
    equipements = pd.DataFrame([["DEMO-UNITE", f"E{i:02}", famille] for i, famille in enumerate(familles, 1)], columns=EQUIP)
    prediction = predire_demandes(activite, equipements, modeles()).iloc[0]
    a, b, c = st.columns(3)
    a.metric("Créneau proposé", duree(prediction["creneau_min"]))
    b.metric("Estimation en minutes", f"{prediction['duree_estimee_min']:.1f} min".replace(".", ","))
    c.metric("Classification directe", duree(prediction["classe_directe_min"]))
    st.caption("L’estimation est indicative. Le planificateur garde la décision sur le créneau à retenir.")


def resultats_modele():
    st.header("Comparer les modèles")
    r = rapport()
    a, b, c = st.columns(3)
    a.metric("Demandes simulées", format(r["demandes"], ",").replace(",", " "))
    b.metric("Préventives pour l’entraînement", format(r["entrainement_final_2021_2025"], ",").replace(",", " "))
    c.metric("Préventives réservées au test", format(r["test_2026"], ",").replace(",", " "))
    st.write("Test temporel en 2026. Le créneau attendu est la durée pointée simulée arrondie au quart d’heure.")
    noms = {"regression": "Régression puis arrondi", "classification": "Classification directe",
            "methodes_simulees": "Règle Méthodes simulée", "mediane_historique": "Médiane historique"}
    mesures = pd.DataFrame.from_dict(r["mesures_test"], orient="index").rename(index=noms)
    mesures = mesures.rename(columns={"mae_min": "MAE (min)", "rmse_min": "RMSE (min)", "mse_min2": "MSE (min²)",
        "accuracy": "Créneau exact (%)", "a_un_quart_ou_moins": "À un quart ou moins (%)"}).drop(columns="ecart_creneau_mae_min")
    for colonne in ("Créneau exact (%)", "À un quart ou moins (%)"):
        mesures[colonne] *= 100
    st.dataframe(mesures.round(2), width="stretch")
    st.bar_chart(mesures["MAE (min)"], horizontal=True, x_label="Erreur absolue moyenne en minutes", y_label="Approche")
    st.caption("Ces valeurs décrivent uniquement le jeu synthétique 2026.")


def pilotage():
    st.header("Pilotage")
    code = os.environ.get("LOOMA_ADMIN_CODE", "")
    if not code:
        st.info("L’accès au pilotage est activé dans le profil local de démonstration.")
        return
    if st.session_state.get("admin_autorise"):
        if st.button("Se déconnecter"):
            st.session_state.pop("admin_autorise", None)
            st.rerun()
        st.success("Session de pilotage ouverte.")
        st.write("Le pilote métier examine l’erreur, la sous-estimation et les demandes rejetées avant d’élargir le périmètre.")
        st.dataframe(pd.DataFrame([
            ["Erreur de durée", "MAE ≤ 20 min", "Simulation 2026 · 16,2 min"],
            ["Créneaux proches", "≥ 70 % à un quart ou moins", "Simulation 2026 · 74,6 %"],
            ["Essai terrain", "Mesure parallèle avec le service Méthodes", "À programmer"],
        ], columns=["Indicateur", "Seuil pilote proposé", "Observation"]), hide_index=True, width="stretch")
        chemin = RACINE / "resultats" / "protocole_et_mesures.json"
        st.download_button("Exporter le protocole et les résultats", chemin.read_bytes(), file_name=chemin.name, mime="application/json")
        return
    with st.form("connexion_pilotage", clear_on_submit=True):
        saisi = st.text_input("Code d’accès local", type="password")
        ouvrir = st.form_submit_button("Ouvrir le pilotage")
    if ouvrir:
        if hmac.compare_digest(saisi.encode(), code.encode()):
            st.session_state["admin_autorise"] = True
            st.rerun()
        st.error("Code d’accès invalide.")


st.set_page_config(page_title="Prévisions de maintenance", layout="wide", initial_sidebar_state="collapsed")
st.title("Prévisions de maintenance")
st.caption("Maintenance préventive · scénario d’étude sur données simulées")
navigation = st.radio("Navigation", ["Prédire par fichiers", "Cas unitaire", "Qualité du modèle", "Pilotage"], horizontal=True)
if navigation == "Prédire par fichiers":
    par_fichiers()
elif navigation == "Cas unitaire":
    cas_unitaire()
elif navigation == "Qualité du modèle":
    resultats_modele()
else:
    pilotage()
