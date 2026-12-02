"""Construit, mesure et exporte la base SQLite des données synthétiques."""

import csv
import json
import sqlite3
import statistics
import time
from contextlib import closing
from pathlib import Path

RACINE = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE demandes (
    code TEXT PRIMARY KEY NOT NULL,
    domaine TEXT NOT NULL,
    objet TEXT NOT NULL,
    type_maintenance TEXT NOT NULL CHECK (type_maintenance IN ('Préventive', 'Corrective', 'Prestation complémentaire')),
    estimation_methodes_min INTEGER NOT NULL CHECK (estimation_methodes_min > 0)
);
CREATE TABLE activites (
    code TEXT PRIMARY KEY NOT NULL,
    demande TEXT NOT NULL REFERENCES demandes(code),
    debut TEXT NOT NULL,
    fin TEXT NOT NULL CHECK (fin > debut),
    minutes_pointees INTEGER NOT NULL CHECK (minutes_pointees > 0)
);
CREATE TABLE equipements (
    code TEXT PRIMARY KEY NOT NULL,
    nom TEXT NOT NULL,
    famille TEXT NOT NULL,
    fonction TEXT NOT NULL
);
CREATE TABLE demande_equipement (
    demande TEXT NOT NULL REFERENCES demandes(code),
    equipement TEXT NOT NULL REFERENCES equipements(code),
    PRIMARY KEY (demande, equipement)
) WITHOUT ROWID;
CREATE VIEW charge_par_demande AS
WITH pointages AS (
    SELECT demande, COUNT(*) AS nb_activites, SUM(minutes_pointees) AS duree_min
    FROM activites GROUP BY demande
), actifs AS (
    SELECT demande, COUNT(*) AS nb_equipements FROM demande_equipement GROUP BY demande
)
SELECT d.code, d.domaine, d.objet, d.type_maintenance, d.estimation_methodes_min,
       p.nb_activites, p.duree_min, e.nb_equipements
FROM demandes AS d JOIN pointages AS p ON d.code = p.demande
JOIN actifs AS e ON d.code = e.demande;
"""
INDEX = """
CREATE INDEX ix_activites_demande ON activites (demande);
CREATE INDEX ix_activites_debut ON activites (debut, demande, minutes_pointees);
CREATE INDEX ix_demandes_type_domaine ON demandes (type_maintenance, domaine, code);
CREATE INDEX ix_demande_equipement_equipement ON demande_equipement (equipement, demande);
"""
REQUETES = {
    "bilan_preventif_hebdomadaire": ("""
        SELECT d.domaine, COUNT(DISTINCT a.demande), SUM(a.minutes_pointees)
        FROM activites AS a JOIN demandes AS d ON a.demande = d.code
        WHERE a.debut >= ? AND a.debut < ? AND d.type_maintenance = 'Préventive'
        GROUP BY d.domaine ORDER BY d.domaine
    """, ("2026-03-02", "2026-03-09")),
    "pointages_de_100_demandes": ("""
        SELECT demande, COUNT(*), SUM(minutes_pointees)
        FROM activites WHERE demande >= ? AND demande < ?
        GROUP BY demande ORDER BY demande
    """, ("X11200091000", "X11200091100")),
}


def peupler(db, dossier):
    demandes = {}
    activites = []
    with (dossier / "looma_activites_et_pointages.csv").open(encoding="utf-8-sig", newline="") as fichier:
        for ligne in csv.DictReader(fichier):
            code = ligne["code_demande_service"]
            attributs = (code, ligne["code_domaine"], ligne["objet_activite"], ligne["type_maintenance"], int(ligne["duree_estimee_methodes_min"]))
            if demandes.setdefault(code, attributs) != attributs:
                raise ValueError(f"Attributs contradictoires pour la demande {code}.")
            activites.append((ligne["code_activite"], code, ligne["date_debut_activite"], ligne["date_fin_activite"], int(ligne["duree_pointee_min"])))
    equipements = {}
    liens = []
    with (dossier / "looma_demandes_et_equipements.csv").open(encoding="utf-8-sig", newline="") as fichier:
        for ligne in csv.DictReader(fichier):
            code = ligne["code_equipement"]
            attributs = (code, ligne["nom_equipement"], ligne["famille_equipement"], ligne["fonction_equipement"])
            if equipements.setdefault(code, attributs) != attributs:
                raise ValueError(f"Attributs contradictoires pour l’équipement {code}.")
            liens.append((ligne["code_demande_service"], code))
    with db:
        db.executemany("INSERT INTO demandes VALUES (?, ?, ?, ?, ?)", demandes.values())
        db.executemany("INSERT INTO activites VALUES (?, ?, ?, ?, ?)", activites)
        db.executemany("INSERT INTO equipements VALUES (?, ?, ?, ?)", equipements.values())
        db.executemany("INSERT INTO demande_equipement VALUES (?, ?)", liens)


def mesurer(db):
    mesures = {}
    for nom, (requete, criteres) in REQUETES.items():
        plan = [ligne[3] for ligne in db.execute("EXPLAIN QUERY PLAN " + requete, criteres)]
        resultat = db.execute(requete, criteres).fetchall()
        if not resultat:
            raise ValueError(f"La requête {nom} doit sélectionner des lignes.")
        durees = []
        for _ in range(31):
            debut = time.perf_counter_ns()
            db.execute(requete, criteres).fetchall()
            durees.append((time.perf_counter_ns() - debut) / 1e6)
        mesures[nom] = {"plan": plan, "resultat": resultat, "mediane_ms": round(statistics.median(durees), 4)}
    return mesures


def publier(racine):
    dossier = racine / "base"
    dossier.mkdir(exist_ok=True)
    fichier = dossier / "maintenance_simulee.sqlite3"
    provisoire = dossier / "construction.sqlite3"
    provisoire.unlink(missing_ok=True)
    with closing(sqlite3.connect(provisoire)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA automatic_index=OFF")
        db.executescript(SCHEMA)
        peupler(db, racine / "donnees")
        tables = ["demandes", "activites", "equipements", "demande_equipement"]
        volumes = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
        assert volumes["demandes"] == 100_000
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        initial = mesurer(db)
        db.executescript(INDEX)
        db.execute("ANALYZE")
        optimise = mesurer(db)
        # La comparaison désactive les index éphémères. La vue de contrôle
        # rétablit le réglage ordinaire pour joindre ses deux agrégats.
        db.execute("PRAGMA automatic_index=ON")
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT COUNT(*) FROM charge_par_demande").fetchone()[0] == 100_000
        for nom in initial:
            assert initial[nom].pop("resultat") == optimise[nom].pop("resultat"), nom
        with (dossier / "maintenance_simulee.sql").open("w", encoding="utf-8", newline="\n") as flux:
            for ligne in db.iterdump():
                flux.write(ligne + "\n")
    provisoire.replace(fichier)
    with closing(sqlite3.connect(":memory:")) as reimport:
        reimport.executescript((dossier / "maintenance_simulee.sql").read_text(encoding="utf-8"))
        assert reimport.execute("PRAGMA foreign_key_check").fetchall() == []
        assert reimport.execute("SELECT COUNT(*) FROM demandes").fetchone()[0] == volumes["demandes"]
    rapport = {"sqlite": sqlite3.sqlite_version, "volumes": volumes, "mesures_par_requete": 31,
               "controle_reimport_sql": "Réussi", "sans_index_secondaire": initial, "avec_index_secondaires": optimise}
    (racine / "resultats" / "comparaison_sqlite.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rapport, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    publier(RACINE)
