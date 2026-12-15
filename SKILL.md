---
name: facebook-publication
description: Pipeline automatisé multi-blogs de publication depuis Google Sheets vers des Pages Facebook, avec génération de texte par Gemini et illustration via Unsplash.
---

# Facebook Publication Pipeline

Ce projet automatise le cycle complet de sélection d'un article publié dans Google Sheets, de rédaction d'un post Facebook adapté au profil via Google Gemini, d'illustration via Unsplash, de publication multi-Pages et de mise à jour du statut dans Google Sheets. Chaque blog utilise un fichier `.env.<blog>` chargé avec `python main.py --blog <blog>` ou `BLOG_ENV=<blog>`. `scheduler.py` peut répéter ce pipeline automatiquement.

---

## 1. Architecture du Pipeline (`main.py` & `./setup.sh`)

L'exécution s'effectue via `./setup.sh run --blog <blog>` (ou `python main.py --blog <blog> [--mock] [--step-by-step]`), qui installe les dépendances dans `.venv` et enchaîne séquentiellement les modules du dossier `modules/`. Pour l'exécution périodique, utilisez `python scheduler.py --blog <blog> [--mock] [--skip-other-pages]` :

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
   * Publie le post photo (`multipart/form-data`) via Meta Graph API à la version indiquée par `FACEBOOK_GRAPH_API_VERSION`.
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
* **`.env.<blog>`** : contient les identifiants Sheets/Facebook, les clés API et les paramètres de contenu propres au blog. Le fichier est ignoré par Git; seul `.env.example` est versionné.
* **`credentials.json` / `token.json`** : identifiants OAuth ou compte de service Google Sheets.
* **`facebook_pages*.json`** : liste locale des Pages Facebook (utilisez le fichier défini par `FACEBOOK_PAGES_FILE`, un par profil) au format :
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

Le planificateur lance un cycle immédiatement, puis répète le pipeline toutes les `CRON_INTERVAL_MINUTES` du profil choisi; redémarrez-le après une modification. Les erreurs du pipeline sont journalisées sans arrêter les passages suivants. Les cycles ne se chevauchent pas et les créneaux manqués pendant une longue exécution sont ignorés. `Ctrl+C` arrête proprement le processus.

```bash
# Windows
.venv\Scripts\python.exe scheduler.py --blog travel

# Linux, macOS, Git Bash ou WSL
.venv/bin/python scheduler.py --blog travel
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