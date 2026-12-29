# PROJECT_MAP — ShortMaker IA

Carte de référence du projet (backend FastAPI + frontend Next.js).
Tenir à jour à chaque modification structurelle.

## Vue d'ensemble

```
main.py                     Point d'entrée FastAPI (legacy compatible)
app/
  config.py                 Chemins, seuils, presets qualité, limites
  db.py                     SQLite data/shortmaker.db (profils uniquement)
  services/
    face_engine.py          YuNet + SFace, embeddings 128-D, similarité
    media.py                ffprobe, extraction audio, posters, ZIP
    providers.py            Retry/backoff + bascule ordonnée des fournisseurs
    transcription.py        Groq Whisper -> Cloudflare Workers AI (secours)
    diarization.py          pyannote.audio ou fallback MFCC + k-means
    analysis.py             OpenRouter -> Gemini (secours), moments forts
    tracking.py             Suivi visage (images-clés puis passe fine)
    selection.py            Ciblage locuteur + highlights
    render.py               Crop 9:16 FFmpeg dynamique, ASS, retry
    jobs.py                 Pipeline, progression en mémoire, reprise par clip
  routers/
    faces.py                Profils et photos de référence
    jobs.py                 Upload, progression, WebSocket, téléchargements
    system.py               Statut moteur IA
  compressor/               Compression vidéo (upload, analyse, encodage, qualité)
shortmaker-frontend/        Next.js App Router + Tailwind 4
  app/page.tsx              Accueil
  app/studio/page.tsx       Orchestrateur du studio
  app/compression/page.tsx  Compresseur vidéo (components/compressor/)
  components/               UI (uistyles, panneaux, galerie, toasts)
  hooks/                    API hooks (jobs, profils, statut)
  lib/                      Client REST/WS, types, helpers vidéo
tests/                      Vérifications de non-régression ciblées
```

## Pipeline de génération

1. Upload + probe vidéo (`routers/jobs.py`, `media.probe_video`).
2. Extraction audio + transcription + analyse (`jobs.py`).
3. Mode `face` : profil, diarisation, présence du visage.
4. Sélection des highlights (`selection.py`) puis passe fine de cadrage
   visage par clip (`tracking.py`).
5. Rendu FFmpeg 1080×1920 (`render.py`), ZIP, indexation téléchargements.
6. Progression en mémoire, WebSocket + polling de secours (aucune
   persistance DB des jobs).

## Conventions

- API REST : `http://127.0.0.1:8000/api/*`.
- WebSocket : `/api/jobs/{id}/ws`, polling client 2 s en secours.
- Téléchargements clips indexés à partir de 1.
- Sorties : `output_shorts/<nom_sécurisé>_<job_id[:8]>/`.
- `NEXT_PUBLIC_API_URL` est figé à la compilation du frontend.

## Modification du 2026-12-08 (studio)

- **Modal scrollable** : `Modal` (`components/ui.tsx`) est rendu via
  `createPortal(..., document.body)`. Le panneau `glass` avec
  `backdrop-filter` créait un bloc conteneur pour `position: fixed`,
  ce qui rognait la modale « Créer un profil » et empêchait le scroll.
- **Jusqu'à 20 Shorts** : options UI `[3, 5, 10, 20]` (`settings-panel.tsx`)
  et validation backend `MAX_HIGHLIGHTS = {3, 5, 10, 20}` (`app/config.py`).
  Message d'erreur API mis à jour.
- **Sous-titres retirés du studio** : plus de section « Style de
  sous-titres », plus de mention dans le récapitulatif, le pipeline, le
  header ni la zone d'upload. Le frontend envoie toujours
  `subtitle_style="none"` ; aucun fichier ASS n'est donc généré.
- **Journalisation** : `app/routers/jobs.py` utilise
  `logging.getLogger("shortmaker.jobs")` et trace mode, nombre de Shorts,
  état des sous-titres et qualité à chaque création de job.
- **Tests** : `tests/test_surgical_changes.py` couvre ces trois objectifs.

## Modification du 2026-12-08 (fournisseurs IA)

- **Transcription** : Groq `whisper-large-v3` en principal, bascule
  automatique vers Cloudflare Workers AI `@cf/openai/whisper` en secours.
  Les timings mot-à-mot Cloudflare sont regroupés en segments compatibles
  avec le pipeline existant.
- **Analyse** : OpenRouter `openrouter/free` en principal, bascule
  automatique vers Gemini (`GEMINI_FALLBACK_MODEL`) en secours.
- **Robustesse** : `app/services/providers.py` centralise la classification
  des erreurs, le retry avec backoff exponentiel et la bascule ordonnée.
  Seules les erreurs transitoires (timeouts, quotas, 5xx) sont réessayées ;
  une erreur d'authentification ou une réponse invalide bascule
  immédiatement. La bascule est « collante » : après indisponibilité du
  principal, les chunks/analyses suivants utilisent directement le secours.
- **Journalisation** : `shortmaker.transcription` et `shortmaker.analysis`
  tracent chaque tentative, l'échec d'un fournisseur et le changement de
  fournisseur.
- **Configuration** : variables centralisées dans `app/config.py`
  (`GROQ_*`, `CLOUDFLARE_*`, `OPENROUTER_*`, `GEMINI_*`, `PROVIDER_*`).
  Modèle documenté dans `.env.example`.
- **Statut UI** : `/api/system/status` expose `groq`, `cloudflare`,
  `openrouter`, `gemini` ; `operational` accepte un couple
  principal/secours complet. Le header affiche les chaînes de repli.
- **Tests** : `tests/test_provider_fallback.py` couvre retry, bascule,
  sticky failover, parsing Cloudflare/OpenRouter et réponse invalide.

## Modification du 2026-12-09 (session UI + simplification)

- **Jobs sans base de données** : la table `jobs` est supprimée au
  démarrage (`DROP TABLE IF EXISTS` dans `app/db.py`). Les jobs vivent en
  mémoire serveur (`app/services/jobs.py`, store thread-safe) ; aucune
  écriture DB n'est effectuée pour les générations.
- **Persistance client des résultats** : les jobs terminés sont conservés
  dans `sessionStorage` (`shortmaker.gallery.v1`). Un refresh (F5/Ctrl+R)
  restaure la galerie ; la fermeture d'onglet nettoie naturellement la
  session.
- **Bouton « Fermer » (galerie)** : visible quand des Shorts sont affichés.
  C'est la seule action qui vide la session et retire les Shorts de
  l'interface (`clearStoredJobs()` + reset état). Le bouton « Fermer » du
  modal statut reste un simple fermeture de modale.
- **Curseur pointer global** : règle `@layer base` dans
  `shortmaker-frontend/app/globals.css` pour boutons, liens, labels,
  summary et contrôles interactifs ; les états désactivés forcent
  `not-allowed`.
- **Header simplifié** : boutons engrenage (Paramètres) et avatar/menu
  Profil supprimés de `components/header.tsx` ; la pastille statut conserve
  l'accès au modal d'état des services.
- **Nettoyage** : suppression des fonctions CRUD jobs DB, de
  `reset_interrupted_jobs()`, de l'import `listJobs` inutilisé côté
  frontend.
- **Tests** : `tests/test_jobs_memory_store.py` vérifie l'absence d'API
  jobs en DB et le round-trip du store mémoire.

## Modification du 2026-12-29 (compression vidéo)

- **Module intégré** : `app/compressor/` reprend Smart Video Compressor
  (analyse FFprobe, profils Quality First / Balanced / Maximum Compression,
  HEVC / AV1 / H.264, vérification VMAF ou SSIM, captures de comparaison).
- **API** : `/api/compressor/system`, `/api/compressor/videos/*`,
  `/api/compressor/jobs/*` et WebSocket `/api/ws/compressor/{id}`.
- **Sans base de données** : sessions et tâches en mémoire, fichiers
  temporaires dans `data/compressor/`, nettoyage automatique.
- **Hébergement** : même limite que le studio (`SHORTMAKER_MAX_UPLOAD_MB`,
  10 Go) et fragments de 8 Mo. Sur Hugging Face Spaces (`SPACE_ID`), le
  stockage est plafonné à 35 Go, les presets par défaut sont plus rapides et
  la détection d'encodeurs matériels est désactivée. Options
  `SHORTMAKER_COMPRESSOR_*` dans `app/compressor/config.py`.
- **Interface** : page `/compression`, import multiple, file de compression,
  reprise après rechargement via `sessionStorage`.

## Déprécié / en attente

- Le backend conserve `SUBTITLE_STYLES` et le rendu ASS (`render.py`) pour
  compatibilité avec d'anciens jobs et clients. À supprimer lors d'une
  migration d'API dédiée.
- `SubtitleStyle`, `subtitle_style` et `subtitle_styles` restent dans
  `lib/types.ts` et les réponses API (historique), mais l'UI ne les expose
  plus.
- Anciennes sorties de démonstration : `output_shorts/test_speech_*` et
  `output_shorts/DXN_Podcast_01_35af1de1` (validation manuelle).
- `GEMINI_ANALYSIS_MODEL` reste accepté comme alias historique de
  `GEMINI_FALLBACK_MODEL` pour les anciens `.env`.
- `gemini-2.5-flash` n'est plus accessible aux nouvelles clés Gemini ;
  `GEMINI_RESCUE_MODEL` (défaut `gemini-3.5-flash`) prend le relais
  automatiquement sur HTTP 404, puis le modèle est mémorisé comme
  indisponible pour éviter les appels répétés.
- Next.js 16.4.0 signale une vulnérabilité connue au build ; mise à jour
  « security » à planifier.
