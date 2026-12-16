# ShortMaker IA avec Docker

## Démarrage sur un deuxième PC

1. Sous Windows, installez Docker Desktop avec le moteur WSL 2 et activez les conteneurs Linux. Lancez Docker Desktop et attendez que le moteur soit prêt. Vérifiez-le avec `docker version` (sections Client et Server) et `docker compose version`. Consultez les [prérequis et instructions Windows de Docker](https://docs.docker.com/desktop/setup/install/windows-install/). Pour macOS et Linux, utilisez le [guide adapté au système](https://docs.docker.com/desktop/setup/install/).
2. Copiez les sources ou clonez une révision contenant le frontend, le backend, les Dockerfiles et les fichiers de configuration. Travaillez dans le dossier contenant `docker-compose.yml`. Python, Node.js, FFmpeg et un GPU ne sont pas requis sur l’hôte.
3. Sur le nouveau PC, créez votre configuration avec `Copy-Item .env.example .env` en PowerShell ou `cp .env.example .env` sous Linux/macOS. Renseignez au minimum une **solution de transcription** (Groq, ou compte et jeton Cloudflare) et une **solution d’analyse** (OpenRouter ou Gemini). Les deux fournisseurs de chaque famille peuvent être configurés pour activer le secours. Le studio démarre aussi sans identifiants et indique alors les services à configurer.
4. Construisez et démarrez depuis ce dossier.

```sh
docker compose up --build -d
docker compose ps
```

Lorsque les deux services affichent `healthy`, ouvrez le [studio](http://localhost:3000), la [documentation interactive de l’API](http://localhost:8000/docs) ou l’[état des services](http://localhost:8000/api/system/status). Ces liens utilisent les ports par défaut.

Prévoyez une connexion Internet pour la première construction (images, paquets Debian, PyPI, npm et polices Google) et pour le premier téléchargement des modèles. Après cela, le redémarrage réutilise les images et les volumes. La transcription et l’analyse sémantique nécessitent toujours leurs fournisseurs en ligne. Réservez de l’espace disque pour les sources, les fichiers de travail, les rendus et les ZIP. L’import est configuré par défaut à 3 Gio par vidéo.

## Architecture et configuration

| Composant | Rôle |
|---|---|
| `Dockerfile` | Image officielle Python 3.12 sur Debian Bookworm, API FastAPI/Uvicorn, SQLite via Python, NumPy, OpenCV headless, FFmpeg/FFprobe, polices Liberation pour les sous-titres. Exécution sous l’utilisateur `studio`. |
| `shortmaker-frontend/Dockerfile` | Node 22, Next.js 16.4 et React 19.3. Compilation avec `npm ci` et le lockfile, puis copie du serveur standalone et des ressources statiques dans l’image de production. Exécution sous l’utilisateur `node`. |
| `docker-compose.yml` | Réseau privé `studio`, volumes nommés, ports publiés en boucle locale. Le frontend attend que l’API réponde après l’initialisation des modèles et de SQLite. |
| Les deux `.dockerignore` | Sélection des fichiers de construction pour chaque contexte. Les vidéos locales, modèles, environnements virtuels, caches de développement et le fichier de secrets restent sur l’hôte. |
| `.env.example`, `.env` | Le premier décrit la configuration. Le second fournit les valeurs locales à Compose et au processus backend. Seule l’URL publique de l’API est compilée dans le frontend. |
| `requirements.txt`, `package-lock.json` | Versions des dépendances Python directes et graphe npm verrouillé. |
| `app/docker_start.py` | Vérifie le cache, initialise les deux réseaux OpenCV, puis lance l’API dans le même processus. |

**Qui appelle qui ?** Le JavaScript du studio s’exécute dans le navigateur. Il appelle le port publié du backend pour HTTP, WebSocket, les médias et les téléchargements. Depuis un autre conteneur du réseau, l’adresse est `http://backend:8000`. SQLite est un fichier ouvert directement par le backend. Il n’y a ni port SQL ni mot de passe de base à définir.

**Ports.** Modifiez `FRONTEND_PORT` et `BACKEND_PORT` dans `.env` si nécessaire. L’URL publique de l’API et les origines CORS suivent les ports automatiquement. Les valeurs explicites `NEXT_PUBLIC_API_URL` et `SHORTMAKER_ALLOWED_ORIGINS` ont priorité. Après une modification, relancez `docker compose up --build -d`. Chaque PC sert son propre navigateur sur la boucle locale.

**Données.** Compose monte les trois volumes ci-dessous au même chemin sur chaque installation. Conservez ces chemins lors d’une restauration, car certains profils référencent leurs photos par chemin. Le projet Compose porte par défaut le nom `shortmaker`. Un autre nom de projet crée un autre jeu de volumes.

| Volume | Emplacement | Contenu |
|---|---|---|
| `data` | `/app/data` | `shortmaker.db` (SQLite WAL), photos et empreintes des profils, uploads et temporaires |
| `outputs` | `/app/output_shorts` | Vidéos, rendus et archives créés par le moteur |
| `models` | `/app/models` | Modèles faciaux vérifiés et caches de diarisation optionnels |

Les anciennes données d’une installation native ou de l’ancien montage `./output_shorts` ne sont pas importées automatiquement. Le disque conserve les rendus selon le cycle de vie de l’application. Les tâches actives vivent en mémoire et la galerie dépend aussi de la session du navigateur. Attendez la fin d’une génération avant d’arrêter l’API.

## Modèles et ressources IA

| Modèle ou ressource | Source et téléchargement | Stockage |
|---|---|---|
| Détection faciale YuNet, `face_detection_yunet_2023mar.onnx` | [OpenCV](https://huggingface.co/opencv/face_detection_yunet), 232 589 octets | `/app/models`, premier démarrage |
| Reconnaissance SFace, `face_recognition_sface_2021dec.onnx` | [OpenCV](https://huggingface.co/opencv/face_recognition_sface), 38 696 353 octets | `/app/models`, premier démarrage |
| Whisper Large V3 / Whisper | Groq et Cloudflare Workers AI | Poids hébergés par les fournisseurs, 0 octet de modèle local |
| Analyse des moments forts | Route OpenRouter et modèles Gemini configurés dans `.env` | 0 octet de modèle local |
| Diarisation MFCC et k-means | Implémentation NumPy de l’application | Aucun poids à télécharger |
| Diarisation pyannote 3.1, optionnelle | [Pipeline et conditions d’accès](https://huggingface.co/pyannote/speaker-diarization-3.1). [Segmentation 3.0](https://huggingface.co/pyannote/segmentation-3.0/tree/main), environ 5,9 Mo, et [WeSpeaker ResNet34](https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM/tree/main), environ 26,6 Mo de poids, auxquels s’ajoutent PyTorch et ses bibliothèques dans l’image. | Cache persistant dans le volume `models`, au premier usage autorisé |

À chaque démarrage Docker, les SHA-256 des deux ONNX sont comparés aux empreintes attendues. Un fichier valide est réutilisé. Un fichier absent ou altéré est téléchargé depuis une révision fixe dans un temporaire, vérifié, puis remplacé atomiquement. Une erreur d’intégrité ou de connexion interrompt le démarrage et figure dans les logs du backend. Pour reprendre après rétablissement du réseau, lancez `docker compose up -d`. Pour transporter les modèles hors ligne, restaurez le volume avec la procédure ci-dessous.

L’image standard utilise la diarisation MFCC. Pour demander pyannote, acceptez sur Hugging Face les conditions du pipeline et de la segmentation, renseignez `HUGGINGFACE_TOKEN`, définissez `WITH_PYANNOTE=1` et reconstruisez. Cette variante installe la pile CPU supplémentaire. Comme dans le projet natif, la diarisation revient au calcul MFCC si pyannote est indisponible.

## Exploitation

```sh
docker compose up --build -d
docker compose ps
docker compose logs -f
docker compose logs -f backend
docker compose down
docker compose restart
docker compose build --no-cache
docker compose up -d
```

`down` conserve les volumes. `restart` relance les processus existants. Pour appliquer une modification de configuration ou d’image, utilisez `up --build -d`. Évitez de partager la sortie détaillée de `docker compose config`, qui résout les secrets du backend. Pour vérifier uniquement la syntaxe, utilisez `docker compose config --quiet`.

## Sauvegarder et restaurer sur Windows

Arrêtez les écritures le temps de la sauvegarde afin de conserver SQLite, son journal et les photos dans un état cohérent. Depuis PowerShell à la racine du projet, utilisez un nom d’archive neuf à chaque sauvegarde.

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
docker compose stop
docker compose run --rm --no-deps -v "./backups:/backup" backend tar -czf /backup/studio-01.tgz -C /app data models output_shorts
docker compose start
```

Transférez l’archive par un canal privé (elle contient vos profils et vos médias). Sur le PC cible, créez le dossier `backups`, déposez-y l’archive et préparez le fichier `.env`. Restaurez sur **des volumes neufs**, avant le premier lancement. Sur une machine déjà utilisée, choisissez un nouveau nom de projet Compose pour conserver l’installation précédente.

```powershell
docker compose build
docker compose run --rm --no-deps -v "./backups:/backup:ro" backend tar -xzf /backup/studio-01.tgz -C /app
docker compose up -d
```

La sauvegarde exclut les secrets, les images Docker et la session du navigateur. Pour transférer aussi les images déjà construites entre machines de même architecture, utilisez `docker image save -o shortmaker-images.tar shortmaker-backend shortmaker-frontend`, puis `docker image load -i shortmaker-images.tar` et `docker compose up --no-build -d` sur le PC cible, avec les mêmes ports publics.

## Vérifications et dépannage

- **Moteur inaccessible** : lancez Docker Desktop, vérifiez le mode conteneurs Linux et la section Server de `docker version`.
- **Port occupé** : modifiez le port hôte dans `.env`, puis reconstruisez le frontend pour actualiser l’adresse publique compilée.
- **Backend arrêté pendant le premier lancement** : utilisez `docker compose ps -a` et `docker compose logs backend`. Vérifiez le réseau vers Hugging Face, le proxy Docker Desktop, les certificats et l’espace disque. Relancez avec `docker compose up -d`.
- **Serveur sain, configuration IA incomplète** : les healthchecks vérifient la disponibilité HTTP. Le panneau du studio et `/api/system/status` indiquent les fournisseurs configurés. Les quotas et la validité des clés sont évalués par les fournisseurs lors d’une génération.
- **Vérifier le DNS interne** : `docker compose exec frontend node -e "fetch('http://backend:8000/api/system/config').then(r=>console.log(r.status))"` doit afficher 200.
- **Vérifier le cache** : après `docker compose restart backend`, consultez `docker compose logs --since 1m backend`. Chaque modèle valide doit afficher « Cache confirmé ».
- **Vérifier SQLite** : `docker compose exec backend python -c "import sqlite3; from app.config import DB_PATH; print(sqlite3.connect(DB_PATH).execute('PRAGMA integrity_check').fetchone()[0])"` doit afficher `ok`.
- **Vidéo lourde ou manque de mémoire** : augmentez les ressources de Docker Desktop, contrôlez l’espace du disque virtuel et réduisez `SHORTMAKER_JOB_WORKERS` à 1 si plusieurs rendus saturent la machine.
