# ParkAI

ParkAI est une application web locale de démonstration. La carte et la liste mènent à un parking, à son plan intérieur et à un trajet vers une place libre compatible avec le gabarit du véhicule. L’interface indique la provenance des états de chaque parking.

## Installation et lancement Windows

Avec Git, Node.js (20.19+ ou 22.12+), npm et uv disponibles dans PowerShell. Le projet utilise Python 3.12.

```powershell
git clone --branch parkai-dev https://github.com/Steffi1007/HACKATHON.git parkai
cd parkai
./scripts/setup.ps1
./scripts/start.ps1 -Mode scenario
```

Ouvrir [ParkAI](http://127.0.0.1:8000/) pour tester la carte, le profil véhicule et le guidage avec les données du scénario. Pour contribuer, créer une branche depuis `parkai-dev` avec `git switch -c prenom/nom-changement`, puis ouvrir une pull request vers `parkai-dev`.

### Démonstration avec les vidéos

Placer `ParkAI_videos_et_zones.zip` à côté du dossier cloné si l’équipe dispose de l’archive. Sinon, créer le dossier `data/raw/videos` et y enregistrer les vidéos A et B depuis leurs sources.

```powershell
New-Item -ItemType Directory -Force data/raw/videos | Out-Null
curl.exe --fail --location --output data/raw/videos/parking_1920_1080.mp4 https://raw.githubusercontent.com/naveeen0308/Parking-space-detector-and-counter/main/parking_1920_1080.mp4
curl.exe --fail --location --output data/raw/videos/parking_cctv.mp4 https://raw.githubusercontent.com/sanjarbek1030/ParkingSpaceDetector/main/parking_cctv.mp4
```

Arrêter le mode scénario avec `Ctrl+C`, puis lancer la démonstration vidéo.

```powershell
./scripts/setup.ps1 -Vision
./scripts/start.ps1 -Demo
```

Ouvrir [ParkAI](http://127.0.0.1:8000/). La relecture expérimentale démarre à 09:00:00 et analyse les deux clips au fil de la lecture. Le clip A fixe la durée du cycle (28,30 s). Le clip B (14,41 s) reboucle pendant le cycle, puis les deux clips repartent ensemble à 09:00:00. Les deux parkings sans clip restent consultables avec une source indisponible.

Le bouton **Carte États-Unis** ouvre deux sites d’étude avec 150 s et 50 s de vidéo native. Leur horloge de 150 s est indépendante du cycle parisien. Les plans américains affichent l’occupation des zones calibrées une fois les clips préparés. Les parcours restent disponibles sur les plans parisiens. [Données américaines et reproduction](docs/donnees-usa.md)

`-Demo` autorise les commandes et l’aperçu de la page **Démo** sur l’interface de bouclage. Le plan de chaque parking équipé affiche l’image annotée utilisée pour ses états, y compris sur le même réseau Wi-Fi avec `./scripts/start.ps1 -Lan`. Sur HTTP via le réseau local, la géolocalisation du navigateur peut être indisponible. `-OfflineMap` active la carte schématique locale.

### Lecture vidéo

```powershell
./scripts/start.ps1 -Mode video -Source A -Demo
```

Ouvrir [le diagnostic](http://127.0.0.1:8000/demo). La source B est accessible depuis le diagnostic ou avec `-Source B`. Le worker produit les états et les JPEG annotés dans la même transaction, à partir de la même image. La commande de démarrage initialise le scénario ou la source voulue et affiche l’URL. Les logs du worker sont dans `data/runtime/`.

### Entraînement reproductible

Les poids du modèle entraîné pour cette remise se trouvent dans `models/occupancy.safetensors`. Pour les reconstruire à partir des sources, exécuter les commandes suivantes après l’installation vision. Le téléchargement de PKLot occupe environ 4,9 Go.

```powershell
uv run --no-sync python -m ml.assets download pklot cnr vehicles weights
uv run --no-sync python -m ml.assets videos  # Si l’archive est disponible à côté du dépôt
uv run --no-sync python -m ml.datasets pklot
uv run --no-sync python -m ml.datasets cnr
uv run --no-sync python -m ml.vehicles
uv run --no-sync python -m ml.train
uv run --no-sync python -m ml.video_review
uv run --no-sync python -m ml.evaluate_video
```

Le manifeste PKLot livré fige le sous-ensemble utilisé. `python -m ml.datasets pklot --new-split` permet de préparer un autre tirage. `ml.assets verify` recalcule les empreintes des corpus téléchargés. Le fichier `models/occupancy.json` indique l’empreinte des poids, les seuils et la configuration de la campagne.

### Notebook Jupyter

[Entraînement et évaluation du modèle](notebooks/entrainement_parkai.ipynb) contient les exemples, courbes et résultats déjà calculés pour la présentation. Pour exécuter les cellules, ouvrir le notebook avec le Python de `.venv` dans VS Code ou lancer JupyterLab depuis la racine du dépôt sous PowerShell.

```powershell
uv sync --locked --group vision --inexact
uv pip install --python .\.venv\Scripts\python.exe jupyterlab matplotlib
.\.venv\Scripts\python.exe -m jupyterlab notebooks/entrainement_parkai.ipynb
```

La section **Relancer sur CPU** donne les commandes de préparation des données. Mettre `RELANCER_SUR_CPU = True` dans cette cellule pour entraîner le modèle et écrire les résultats de la relance dans `data/runtime/notebook-training/`.

### Tests

Les tests Python et frontend s’exécutent depuis la racine du dépôt.

```powershell
uv run --no-sync pytest -q
npm --prefix apps/web test
npm --prefix apps/web run build
```

Pour les tests navigateur en mode scénario, installer Chromium et WebKit avec `./scripts/setup.ps1 -Browsers`, lancer `./scripts/start.ps1 -Mode scenario -Demo` et exécuter `npm --prefix apps/web run e2e` dans un second terminal.

Pour inclure les tests vidéo, utiliser `./scripts/setup.ps1 -Vision -Browsers`, puis `./scripts/start.ps1 -Demo` avec les clips A et B. Dans le second terminal, activer les tests vidéo avant de lancer Playwright.

```powershell
$env:PARKAI_TEST_VISION = '1'
npm --prefix apps/web run e2e
```

Sous Linux ou macOS, les commandes `uv sync --locked --group vision`, `npm --prefix apps/web ci` et `npm --prefix apps/web run build` préparent l’environnement. Puis lancer le worker et l’API dans deux terminaux depuis la racine.

```sh
uv run --no-sync python -m ml.assets videos  # Si l’archive est disponible à côté du dépôt
uv run --no-sync python -c "from apps.api.store import init_db, command; init_db(); command({'action': 'experiment'})"
uv run --no-sync python -m workers.vision
# Dans un autre terminal
PARKAI_DEMO_CONTROLS=1 uv run --no-sync uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

## Documentation

- [Démonstration en deux minutes](docs/demo-guide.md)
- [Évaluation vision](docs/evaluation.md)
- [Origine des données](docs/data-sources.md)
- [Architecture et API](docs/architecture.md)
- [Limites](docs/limitations.md)
