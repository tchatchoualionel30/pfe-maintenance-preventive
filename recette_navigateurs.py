"""Teste l’import réel dans Chrome et Edge et capture l’application."""

import argparse
import csv
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

RACINE = Path(__file__).resolve().parent
CADRE_STREAMLIT = 'iframe[title="streamlitApp"]'


def verifier(navigateur, url, captures, *, dans_iframe=False):
    page = navigateur.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1, accept_downloads=True)
    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    application = page.frame_locator(CADRE_STREAMLIT) if dans_iframe else page
    expect(application.get_by_role("heading", name="Prévisions de maintenance")).to_be_visible(timeout=60_000)
    application.get_by_text("Mes deux classeurs XLSX", exact=True).click()
    champs = application.locator("input[type=file]")
    expect(champs).to_have_count(2)
    chemins = [RACINE / "exemples/activites_simulees.xlsx", RACINE / "exemples/equipements_simules.xlsx"]
    for i, chemin in enumerate(chemins):
        champs.nth(i).set_input_files(str(chemin))
        expect(application.get_by_role("button", name=f"Remove {chemin.name}")).to_be_visible(timeout=25_000)
    application.get_by_text("Je confirme que ces fichiers contiennent uniquement des données simulées.", exact=True).click()
    if captures:
        page.screenshot(path=str(captures / "capture_import.png"), animations="disabled")
    demarrer = application.get_by_role("button", name="Vérifier et calculer les créneaux")
    demarrer.focus()
    demarrer.press("Enter")
    try:
        expect(application.get_by_role("heading", name="Résultat du lot")).to_be_visible(timeout=25_000)
    except AssertionError as erreur:
        raise AssertionError(application.locator("body").inner_text(timeout=5_000)[:2000]) from erreur
    chiffres = application.locator('[data-testid="stMetricValue"]')
    expect(chiffres).to_have_text(["36", "24", "12"])
    if captures:
        application.locator('[data-testid="stDataFrame"] canvas').first.wait_for(state="visible", timeout=20_000)
        application.get_by_role("heading", name="Résultat du lot").evaluate("titre => titre.scrollIntoView({block: 'start'})")
        page.screenshot(path=str(captures / "capture_resultat.png"), animations="disabled")
    with page.expect_download() as transfert:
        application.get_by_role("button", name="Télécharger toutes les prédictions (CSV)").click()
    with transfert.value.path().open(encoding="utf-8-sig", newline="") as fichier:
        lignes = list(csv.DictReader(fichier, delimiter=";"))
    assert len(lignes) == 36
    assert sum(ligne["statut"] == "Estimée" for ligne in lignes) == 24
    assert all(int(ligne["creneau_min"]) % 15 == 0 for ligne in lignes if ligne["creneau_min"])
    application.get_by_text("Qualité du modèle", exact=True).click()
    expect(application.get_by_role("heading", name="Comparer les modèles")).to_be_visible()
    expect(application.locator('[data-testid="stMetricValue"]').nth(2)).to_have_text("12 063")
    if captures:
        application.locator('[data-testid="stDataFrame"] canvas').first.wait_for(state="visible", timeout=20_000)
        page.screenshot(path=str(captures / "capture_qualite.png"), animations="disabled")
    page.set_viewport_size({"width": 960, "height": 650})
    application.get_by_text("Cas unitaire", exact=True).click()
    expect(application.get_by_role("heading", name="Tester une intervention")).to_be_visible()
    expect(application.get_by_role("button", name="Estimer cette intervention")).to_be_enabled()
    if captures:
        page.set_viewport_size({"width": 1920, "height": 1080})
        application.get_by_text("Pilotage", exact=True).click()
        application.get_by_label("Code d’accès local").fill("test-invalide")
        application.get_by_role("button", name="Ouvrir le pilotage").click()
        expect(application.get_by_text("Code d’accès invalide.", exact=True)).to_be_visible()
        page.screenshot(path=str(captures / "capture_pilotage.png"), animations="disabled")
    return {"demandes": len(lignes), "estimees": 24, "hors_preventif": 12,
            "import_xlsx": "Réussi", "soumission_clavier": "Réussie", "export_csv": "Réussi", "vue_960px": "Affichée"}


if __name__ == "__main__":
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--url", default="http://127.0.0.1:8502")
    arguments.add_argument("--captures", type=Path, required=True)
    args = arguments.parse_args()
    args.captures.mkdir(parents=True, exist_ok=True)
    mesures = {}
    with sync_playwright() as lecteur:
        for canal in ("chrome", "msedge"):
            navigateur = lecteur.chromium.launch(channel=canal, headless=True)
            try:
                mesures[canal] = {"version": navigateur.version,
                    **verifier(navigateur, args.url, args.captures if canal == "chrome" else None)}
                print(canal, mesures[canal], flush=True)
            finally:
                navigateur.close()
    (RACINE / "resultats" / "recette_navigateurs.json").write_text(json.dumps(mesures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
