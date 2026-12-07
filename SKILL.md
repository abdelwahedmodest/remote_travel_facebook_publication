---
name: travel-facebook-publication
description: Pipeline automatisé de publication d'articles de voyage depuis Google Sheets vers une Page Facebook principale et un réseau de plus de 30 Pages Facebook secondaires, avec génération de texte par Gemini et illustration via Unsplash.
---

# Travel Facebook Publication Pipeline

Ce projet automatise le cycle complet de sélection d'un article publié dans Google Sheets, de rédaction d'un post Facebook optimisé par Google Gemini, d'illustration via Unsplash, de publication multi-Pages sur Facebook (Page principale + 30+ Pages secondaires) et de mise à jour du statut dans Google Sheets. `scheduler.py` peut répéter ce pipeline automatiquement.

---

## 1. Architecture du Pipeline (`main.py` & `./setup.sh`)

L'exécution s'effectue via `./setup.sh run` (ou `python main.py [--mock] [--step-by-step]`), qui installe les dépendances dans `.venv` et enchaîne séquentiellement les modules du dossier `modules/`. Pour l'exécution périodique, utilisez `python scheduler.py [--mock] [--skip-other-pages]` :

1. **`modules/01_filter_sheets_rows.py`** — *Sélection de l'article*
   * Interroge Google Sheets via l'API Google Sheets (`google-api-python-client`).
   * Filtre les lignes admissibles : article publié (`statut = publié`) et non encore partagé sur Facebook.
   * Retourne la ligne cible à traiter.

2. **`modules/02_generate_facebook_post_gemini.py`** — *Rédaction IA (Google Gemini)*
   * Utilise le SDK `google-genai` (ex. `gemini-3.5-flash-lite` ou modèle configuré dans `.env`).
   * Génère un post engageant à partir du titre/contenu de l'article.
   * Applique une validation stricte (`_validate_post`) avant d'accepter le texte :
     * Longueur comprise entre **60 et 110 mots** (cible prompt : 75–90 mots).
     * **3 points-clés** sur des lignes distinctes commençant chacune par `- `, suivis d'un emoji et du texte.
     * **3 hashtags** placés uniquement en fin de post.
     * **Aucune URL brute** et **aucune syntaxe Markdown** (`**`, `#`, etc.).
   * Effectue automatiquement une nouvelle tentative (rewrite) si le premier brouillon échoue à la validation ; interrompt le pipeline si le second essai est également invalide.

3. **`modules/03_get_unsplash_photo.py`** — *Recherche d'illustration*
   * Interroge l'API Unsplash à partir des mots-clés liés à la destination ou au sujet de l'article.
   * Sélectionne une photo libre de droits adaptée.

4. **`modules/04_download_unsplash_photo.py`** — *Téléchargement en mémoire*
   * Télécharge l'image sélectionnée dans un tampon mémoire (`BytesIO` / octets) sans écriture disque inutile.
   * Ce tampon mémoire est réutilisé tel quel pour la Page principale et toutes les Pages secondaires.

5. **`modules/05_publish_facebook_photo_post.py`** — *Publication sur la Page principale*
   * Publie le post photo (`multipart/form-data`) via Meta Graph API (`POST /v22.0/{MAIN_PAGE_ID}/photos`).
   * Remonte explicitement les détails d'erreur JSON de Meta (`message`, `code`, `error_subcode`, `fbtrace_id`) en cas d'échec HTTP.

6. **`modules/06_publish_other_facebook_pages.py`** — *Diffusion multi-Pages (30+ Pages)*
   * Charge la liste des Pages secondaires depuis un fichier JSON local (`facebook_pages.json`).
   * **Exclusion anti-doublon** : ignore systématiquement la Page principale déjà publiée à l'étape 05 (ex. `260926148110006` — *Apprendre a comprendre ma Voiture*).
   * Réutilise les octets de la photo téléchargée à l'étape 04 pour chaque envoi.
   * Applique une pause configurable entre chaque requête (ex. `2` secondes par défaut) pour limiter les risques de rate-limit et de blocage anti-spam.
   * **Résilience** : isole les erreurs par Page (journalise l'erreur d'une Page en échec et poursuit la boucle sur les Pages suivantes) et retourne un rapport complet (`succès` / `échecs`).

7. **Mise à jour Google Sheets** — *Clôture du cycle*
   * Marque la ligne comme publiée dans Google Sheets uniquement si les conditions de succès définies sont réunies (ne pas marquer comme publié globalement si des Pages critiques ont échoué).

---

## 2. Configuration & Sécurité

### Fichiers sensibles (toujours ignorés par Git dans `.gitignore`)
* **`.env`** : contient les clés API (`GEMINI_API_KEY`, `UNSPLASH_ACCESS_KEY`), l'ID du Google Sheet, l'ID de la Page principale (`FACEBOOK_PAGE_ID`) et son jeton (`FACEBOOK_PAGE_ACCESS_TOKEN`), le délai inter-pages et `CRON_INTERVAL_MINUTES` (en minutes, `20` par défaut).
* **`credentials.json` / `token.json`** : identifiants OAuth ou compte de service Google Sheets.
* **`facebook_pages.json`** : liste locale des Pages Facebook au format :
  ```json
  [
    {
      "id": "PAGE_ID",
      "name": "Nom de la Page",
      "access_token": "PAGE_ACCESS_TOKEN"
    }
  ]
  ```

## 3. Planificateur périodique (`scheduler.py`)

Le planificateur lance un cycle immédiatement, puis répète le pipeline toutes les `CRON_INTERVAL_MINUTES`. Cette variable est lue depuis `.env` au démarrage; redémarrez le planificateur après l'avoir modifiée. Les erreurs du pipeline sont journalisées sans arrêter les passages suivants. Les cycles ne se chevauchent pas et les créneaux manqués pendant une longue exécution sont ignorés. `Ctrl+C` arrête proprement le processus.

```bash
# Windows
.venv\Scripts\python.exe scheduler.py

# Linux, macOS, Git Bash ou WSL
.venv/bin/python scheduler.py
.venv/bin/python scheduler.py --mock
.venv/bin/python scheduler.py --skip-other-pages
```

En arrière-plan sous Linux, macOS, Git Bash ou WSL :

```bash
nohup .venv/bin/python scheduler.py > scheduler.log 2>&1 &
```

Sous Windows PowerShell :

```powershell
Start-Process -FilePath ".\.venv\Scripts\python.exe" `
  -ArgumentList @("scheduler.py", "--skip-other-pages") `
  -WorkingDirectory (Get-Location) `
  -RedirectStandardOutput "scheduler.log" `
  -RedirectStandardError "scheduler-error.log" `
  -WindowStyle Hidden
```