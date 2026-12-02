# Prévisions de maintenance préventive

L’application estime la durée d’une demande de maintenance préventive et propose un créneau par pas de 15 minutes. Ce démonstrateur académique utilise des données simulées. Les exemples et les modèles sont fournis, prêts à l’emploi. [Ouvrir la démonstration publique](https://pfe-maintenance-preventive.streamlit.app/)

## 1. Télécharger et ouvrir le projet sous Windows

1. Sur la page GitHub, clique sur le bouton vert **Code**, puis sur **Download ZIP**. Pour le ZIP de dépôt de la thèse, utilise l’archive `TCHATCHOUA_NJANJO_LIONEL_PROJET.zip` fournie avec le mémoire. [Ouvrir le dépôt GitHub](https://github.com/tchatchoualionel30/pfe-maintenance-preventive)
2. Dans l’Explorateur Windows, ouvre **Téléchargements**, fais un clic droit sur le ZIP, puis clique sur **Extraire tout** et **Extraire**.
3. Installe **VS Code** et **Python 3.13 pour Windows** si tu ne les as pas. Avec l’installateur classique de Python, coche **Add python.exe to PATH** si l’option apparaît. Ferme et rouvre VS Code après l’installation. [Télécharger VS Code](https://code.visualstudio.com/download) · [Télécharger Python pour Windows](https://www.python.org/downloads/windows/)
4. Dans VS Code, clique sur **Fichier → Ouvrir le dossier**. Choisis le dossier où tu vois ensemble `app.py` et `requirements.txt`. Dans le ZIP GitHub, ils sont à la racine du dossier extrait, généralement nommé `pfe-maintenance-preventive-main`. Dans le ZIP de dépôt, ils se trouvent dans le sous-dossier `code`.
5. Clique sur **Terminal → Nouveau terminal** dans VS Code. Choisis **PowerShell** si plusieurs profils sont proposés. Les commandes ci-dessous sont à coller dans le terminal, une par une, puis à valider avec **Entrée**.

Vérifie que le terminal est dans le bon dossier et utilise la bonne version de Python.

```powershell
Get-ChildItem app.py, requirements.txt
python --version
```

Le terminal doit lister les deux fichiers et afficher `Python 3.13.x`. Si le lanceur Windows `py -3.13 --version` affiche cette version, tu peux utiliser `py -3.13 -m venv .venv` à l’étape suivante.

## 2. Installer les bibliothèques

Ces commandes se lancent une seule fois après extraction. La première crée un environnement Python dans le dossier `.venv`. La seconde installe dans cet environnement les bibliothèques indiquées dans `requirements.txt`, dont Streamlit, CatBoost et openpyxl. Une connexion Internet est nécessaire pour télécharger les bibliothèques.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Attends que le terminal revienne à son invite PowerShell. Les commandes suivantes appellent directement le Python de `.venv`.

## 3. Lancer l’application sur ton ordinateur

La première commande configure le code de test du pilotage dans ce terminal. La seconde démarre l’application avec Streamlit.

```powershell
$env:LOOMA_ADMIN_CODE = 'jury-demo-local'
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Quand le terminal affiche l’adresse locale, garde-le ouvert et ouvre cette adresse dans Chrome ou Edge. Tu dois voir le titre **Prévisions de maintenance** et les quatre onglets. [Ouvrir l’application locale](http://127.0.0.1:8501)

Pour arrêter l’application, reviens au terminal et appuie sur **Ctrl+C**. Pour la relancer plus tard, répète les deux commandes de cette étape.

## 4. Obtenir et vérifier un premier résultat

**Calculer sur le jeu fourni**

1. Ouvre **Prédire par fichiers** et sélectionne **Jeu de démonstration**.
2. Clique sur **Calculer sur le jeu simulé**. Le bloc **Résultat du lot** doit afficher **36 demandes reçues**, **24 estimées** et **12 à vérifier ou hors périmètre**. Ces 12 lignes portent le statut **Hors préventif** et leurs cellules de durée sont vides.
3. Clique sur **Télécharger toutes les prédictions (CSV)**. Tu obtiens `previsions_preventif.csv`, avec une ligne par demande. La colonne **Créneau proposé (min)** du tableau correspond à la colonne `creneau_min` du CSV. C’est la durée proposée pour le planning.

**Vérifier l’import Excel avec les mêmes données**

1. Dans **Prédire par fichiers**, sélectionne **Mes deux classeurs XLSX**. Dans le dossier `exemples`, choisis `activites_simulees.xlsx` pour **Activités et pointages**, puis `equipements_simules.xlsx` pour **Demandes et équipements**.
2. Coche la confirmation d’utilisation de données simulées. Clique sur **Vérifier et calculer les créneaux**. Avec ces deux classeurs, les compteurs et le CSV doivent donner le même résultat que le calcul sur le jeu fourni.

**Estimer une seule intervention**

1. Ouvre **Cas unitaire**. Choisis **CVC**, **Contrôle ventilation** et **1M**. Saisis **2** dans *Traitement de l’air*, **0** dans *Chauffage* et **1** dans *Terminaux CVC*.
2. Clique sur **Estimer cette intervention**. L’application affiche **1 h 30** comme créneau proposé, **86,3 min** comme estimation brute et **1 h 15** pour la classification directe. Le créneau proposé vient de la régression arrondie au quart d’heure. La classification directe donne le résultat d’un second modèle qui choisit directement une classe de durée.

L’onglet **Qualité du modèle** présente la comparaison des méthodes sur les **12 063 demandes préventives simulées de 2026** réservées au test final.

## 5. Accéder au pilotage et à la base SQL

### Accès administrateur de test

Dans l’application **locale** démarrée à l’étape 3, clique sur **Pilotage**. Saisis `jury-demo-local` dans **Code d’accès local**, puis clique sur **Ouvrir le pilotage**. Le message **Session de pilotage ouverte** confirme l’accès. Tu peux examiner les indicateurs et télécharger le protocole et les résultats en JSON. Le bouton **Se déconnecter** ferme cette session. Le profil de pilotage est configuré pour le test sur ton ordinateur.

### Connexion SQLite et dump SQL

L’accès à SQLite se fait par un fichier sur le disque avec les droits de ton compte Windows. Les champs serveur, utilisateur et mot de passe SQL sont sans objet. La base est `base/maintenance_simulee.sqlite3` et son dump en texte SQL est `base/maintenance_simulee.sql`.

Dans le ZIP de dépôt, ces deux fichiers sont déjà dans `code/base`. À partir du ZIP GitHub, lance les commandes ci-dessous dans un terminal ouvert dans le dossier d’`app.py` pour les créer. Le générateur écrit les deux CSV simulés dans `donnees`.

```powershell
.\.venv\Scripts\python.exe simuler_looma.py --sortie donnees --nombre 100000 --graine 42
.\.venv\Scripts\python.exe construire_sqlite.py
```

Le second script vérifie l’intégrité de la base et réimporte le dump SQL en mémoire. Dans le rapport, cherche `controle_reimport_sql` avec la valeur **Réussi**. Pour interroger la base fournie ou générée, exécute la commande suivante. Elle doit afficher `(100000,)`.

```powershell
.\.venv\Scripts\python.exe -m sqlite3 .\base\maintenance_simulee.sqlite3 "SELECT COUNT(*) FROM demandes;"
```

## 6. Tester le code depuis le terminal

Si l’application tourne encore, ouvre un deuxième terminal avec le bouton **+** du panneau **Terminal**. Reste dans le dossier qui contient `app.py`.

**Lancer les tests automatiques**

```powershell
.\.venv\Scripts\python.exe recette.py
```

Attends `Ran 6 tests`, puis `OK`. Le script teste la lecture des classeurs, le regroupement des équipements par demande, les données invalides, les créneaux, l’export et plusieurs parcours de l’interface. Le rapport est écrit dans `resultats/recette_application.json`.

**Interroger les modèles depuis le terminal**

```powershell
.\.venv\Scripts\python.exe predire_looma.py --domaine CFO --objet "1M - Relevé des compteurs" --famille "Comptage électrique" --famille "Comptage électrique"
```

Chaque option `--famille` représente ici un compteur. Le résultat attendu est `25.44` pour `regression_min` et `30` pour chacun des deux champs de créneau.

**Vérifier l’import et l’export dans Chrome et Edge**

Laisse l’application locale tourner avec le code de pilotage de l’étape 3. Avec Chrome et Edge installés, lance ces commandes dans le deuxième terminal.

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe recette_navigateurs.py --url http://127.0.0.1:8501 --captures CapturesRecette
```

Les deux navigateurs doivent annoncer **36 demandes, 24 estimées et 12 hors préventif**. Le script contrôle le dépôt réel des XLSX, le téléchargement du CSV et l’affichage à 960 pixels. Il écrit le rapport dans `resultats/recette_navigateurs.json`.

## 7. Reproduire les résultats sur 100 000 demandes

Si le dossier `donnees` contient déjà les deux CSV simulés, passe directement aux deux dernières commandes. La génération complète, le réentraînement et le test de volume peuvent prendre plusieurs minutes selon le poste.

```powershell
.\.venv\Scripts\python.exe simuler_looma.py --sortie donnees --nombre 100000 --graine 42
.\.venv\Scripts\python.exe modeliser_looma.py --donnees donnees --sortie reproduction
.\.venv\Scripts\python.exe recette_volume.py
```

- `simuler_looma.py` crée l’historique fictif de 2021 à 2026.
- `modeliser_looma.py` entraîne les deux modèles CatBoost et compare leurs résultats sur les demandes préventives de 2026. Vérifie que le terminal affiche **60 794 demandes pour l’entraînement final** et **12 063 pour le test**. Les nouveaux modèles et résultats sont écrits dans `reproduction`.
- `recette_volume.py` crée les deux gros classeurs via `preparer_exemples.py`, les relit et utilise les modèles fournis dans `modeles`. Le résultat attendu est **100 000 demandes, 72 857 estimées et 27 143 hors préventif**.

Pour suivre le calcul dans le code, ouvre d’abord `app.py` pour l’interface, puis `previsions.py` pour la lecture des classeurs, le rapprochement par code de demande et le calcul des prédictions.

## Si une étape bloque

- **`python` introuvable ou ouverture du Microsoft Store.** Vérifie l’installation de Python 3.13, puis ferme et rouvre VS Code. Tu peux aussi essayer `py -3.13 --version`.
- **`app.py` ou `requirements.txt` introuvable.** Retourne à l’étape 1 et ouvre dans VS Code le dossier précis où les deux fichiers sont visibles.
- **`No module named streamlit`.** Relance l’installation des bibliothèques de l’étape 2, puis utilise le chemin `.\.venv\Scripts\python.exe` de la commande de démarrage.
- **Port 8501 déjà utilisé.** Remplace `8501` par `8502` dans la commande de démarrage et ouvre `http://127.0.0.1:8502`. Pour le test Chrome et Edge, utilise aussi cette adresse avec `--url`.
