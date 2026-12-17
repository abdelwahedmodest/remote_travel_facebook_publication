# Publication Facebook multi-blogs

Pipeline Python multi-blogs : il sélectionne un article Google Sheets publié, génère son texte selon le profil éditorial avec Gemini, recherche et télécharge une photo Unsplash, publie un post photo avec lien sur la Page Facebook du profil, puis marque la colonne H comme partagée.

> **Attention :** `python main.py` et `./setup.sh run` effectuent de vrais appels API. Ils peuvent publier publiquement sur Facebook et modifier Google Sheets. Testez d'abord avec le mode mock.

## Architecture

| Fichier | Module Make | Fonction |
| --- | --- | --- |
| `modules/01_filter_sheets_rows.py` | `google-sheets:filterRows` (ID 1) | Lit A:Z, filtre les articles et retourne A:H plus `__ROW_NUMBER__`. |
| `modules/02_generate_facebook_post_gemini.py` | `gemini-ai:createACompletionGeminiPro` (ID 2) | Génère et valide un post de 60 à 135 mots selon le template éditorial automation, travel ou diario24, avec exactement trois hashtags. |
| `modules/03_get_unsplash_photo.py` | `unsplash:getRandomPhoto` (ID 3) | Recherche une image avec le sujet de la feuille et les mots-clés/orientation Unsplash du profil. |
| `modules/04_download_unsplash_photo.py` | `http:DownloadFile` (ID 5) | Télécharge l'image en mémoire sous le nom `{photo_id}.jpg`. |
| `modules/05_publish_facebook_photo_post.py` | `facebook-pages:CreatePostWithPhotos` (ID 4) | Publie le binaire et le message sur la Page Facebook. |
| `modules/06_publish_other_facebook_pages.py` | Publication Graph API | Publie le même texte, le lien et le binaire photo en mémoire sur les Pages secondaires. |
| `modules/07_update_sheets_row.py` | `google-sheets:updateRow` (ID 6) | Écrit `oui` uniquement en colonne H après toutes les publications activées. |
| `main.py` | Orchestrateur | Enchaîne les modules; les échecs de Pages secondaires sont isolés et résumés. |
| `scheduler.py` | Planificateur | Relance le pipeline à intervalle configurable et poursuit après les erreurs. |
| `modules/common.py` | Configuration partagée | Charge le profil `.env.<blog>`, valide les paramètres et configure Google Sheets. |

Le filtre garde les lignes dont F vaut exactement `Publié`, dont G n'est pas vide et dont H ne vaut pas exactement `oui`. La recherche se fait dans l'ordre des lignes et est limitée à une ligne, comme dans le blueprint. Après la Page principale, le pipeline publie sur les Pages du fichier configuré par `FACEBOOK_PAGES_FILE`, en excluant la Page principale et les identifiants éventuellement listés dans `FACEBOOK_EXCLUDED_PAGE_IDS`. Le même binaire photo téléchargé à l'étape 04 est réutilisé. Un échec est journalisé par Page et n'empêche pas les tentatives suivantes. Si une Page secondaire échoue, la colonne H n'est pas modifiée afin que la ligne ne soit pas déclarée entièrement publiée; les Pages déjà réussies pourront donc recevoir un doublon lors d'une nouvelle tentative.

## Configuration des accès

1. **Créer un profil de blog (2 étapes)** :
   1. Copiez `.env.example` vers `.env.<blog>` (par exemple `.env.travel`, `.env.automation` ou `.env.diario24`) et renseignez ses valeurs, identifiants et jetons. Les exemples `.env.travel`, `.env.automation` et `.env.diario24` sont des modèles locaux à compléter.
   2. Lancez `python main.py --blog <blog>` (par exemple `python main.py --blog travel`) ou définissez `BLOG_ENV` sur `automation`, `travel` ou `diario24`. Le profil passé avec `--blog` est prioritaire sur `BLOG_ENV`; le choix est obligatoire et aucun repli sur `.env` n'est effectué. Un choix invalide ou un profil absent provoque une erreur immédiate. `python scheduler.py --blog travel` et `python updatefacebookpages.py --blog travel` acceptent aussi ce paramètre.

   Le profil sélectionné remplace (`override=True`) les valeurs préexistantes de même nom dans l'environnement du processus. Les paramètres requis doivent être présents dans ce profil; des variables système résiduelles ne peuvent pas les remplacer. Le programme journalise le nom du fichier actif et l'identifiant/onglet Sheets, jamais les jetons. `.env` et `.env.*` sont ignorés par Git; seul `.env.example` est versionné.
   Une exécution réelle valide avant tout appel externe l'identifiant et l'onglet Sheets, l'identifiant et le jeton Facebook, les clés Gemini/Unsplash ainsi qu'une méthode d'authentification Google complète. Le mode `--mock` ne requiert pas ces credentials.
2. **Google Sheets** : créez un projet dans Google Cloud Console, activez l'API Google Sheets et choisissez une méthode d'authentification :
   - **Compte de service** (recommandé pour une automatisation) : créez un compte de service, téléchargez sa clé JSON et placez-la dans un emplacement local protégé. Renseignez `GOOGLE_SERVICE_ACCOUNT_FILE` avec son chemin absolu. Partagez le tableur avec l'adresse e-mail du compte de service en lui accordant le droit de modification.
   - **OAuth2** : renseignez `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` et `GOOGLE_OAUTH_REFRESH_TOKEN`; le jeton doit avoir la portée `https://www.googleapis.com/auth/spreadsheets`. `GOOGLE_OAUTH_TOKEN_URI` garde l'URL standard Google. Le classeur et l'onglet sont configurés par `GOOGLE_SPREADSHEET_ID` et `GOOGLE_SHEET_NAME`.
3. **Gemini** : créez une clé API dans Google AI Studio et renseignez `GEMINI_API_KEY`. Par défaut, le pipeline essaie dans cet ordre `gemini-3.5-flash-lite`, `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.6-flash`, puis `gemini-3.1-flash-lite`; vérifiez que les modèles sont disponibles pour votre projet et votre compte. Configurez `GEMINI_MODELS` comme liste séparée par des virgules pour remplacer toute la chaîne, ou utilisez `GEMINI_MODEL` et `GEMINI_FALLBACK_MODELS` pour définir le modèle principal et ses secours. Pour les deux méthodes, les modèles sont retentés jusqu'à trois passes complètes en cas d'erreur temporaire (500/502/503/504, 429 ou timeout), avec des pauses de 5 puis 15 secondes et un timeout de requête de 60 secondes.
4. **Unsplash** : créez une application dans Unsplash Developers et renseignez sa clé d'accès dans `UNSPLASH_ACCESS_KEY`. Respectez les conditions d'utilisation et les exigences d'attribution Unsplash applicables à votre usage.
5. **Facebook** : créez/configurez une application Meta, ajoutez l'accès aux Pages et demandez les permissions requises pour votre cas d'usage, notamment `pages_manage_posts` et, selon les opérations et la configuration de l'application, `pages_read_engagement`. Un administrateur de Page doit autoriser l'application et disposer des tâches de Page nécessaires.
   - Obtenez un jeton utilisateur via le flux OAuth Meta avec les permissions approuvées.
   - Échangez le jeton utilisateur de courte durée contre un jeton utilisateur longue durée avec le point d'accès officiel `GET /oauth/access_token` (paramètres `grant_type=fb_exchange_token`, `client_id`, `client_secret`, `fb_exchange_token`). Faites cet échange côté serveur et ne publiez jamais le secret client.
   - Utilisez ensuite le jeton utilisateur longue durée pour interroger `GET /me/accounts` et récupérer le jeton de la Page du blog. Renseignez le jeton dans `FACEBOOK_PAGE_ACCESS_TOKEN` et son identifiant dans `FACEBOOK_PAGE_ID` du profil concerné.
   - Les durées, permissions disponibles et exigences de vérification Meta varient selon l'application et peuvent changer. Vérifiez les informations dans Meta for Developers; un jeton dit longue durée n'est pas nécessairement permanent. Renouvelez-le et stockez-le de façon sécurisée.
   - `FACEBOOK_GRAPH_API_VERSION` est configurable. Vérifiez dans la documentation Meta la version prise en charge par votre application avant la mise en production.
   - Pour les Pages secondaires, copiez `facebook_pages.example.json` vers le fichier défini dans `FACEBOOK_PAGES_FILE` (un fichier différent par profil) et renseignez `id` (ou `page_id`), `name` et `access_token` (ou `page_access_token`) pour toutes les Pages à diffuser. La Page principale du profil (`FACEBOOK_PAGE_ID`) est exclue automatiquement des publications secondaires. Les fichiers `facebook_pages*.json` locaux sont ignorés par Git.
   - Pour régénérer ce fichier à partir des Pages accessibles à votre compte, définissez `FACEBOOK_USER_ACCESS_TOKEN` dans le profil, puis exécutez `python updatefacebookpages.py --blog travel`. La sortie est enregistrée dans `FACEBOOK_PAGES_OUTPUT_FILE`.
   - `FACEBOOK_OTHER_PAGES_DELAY_SECONDS` définit la pause entre les envois (2 secondes par défaut). Utilisez `--skip-other-pages` pour désactiver cette étape ponctuellement.
   - Chaque Page secondaire est traitée indépendamment : un jeton expiré ou une erreur Graph sur une Page est journalisé et n'empêche pas les autres tentatives. Le résumé final contient pour chaque Page son `id`, son `name`, son `post_id` en cas de succès ou son `error` en cas d'échec. La colonne de suivi n'est marquée `oui` que si toutes les Pages activées ont réussi.
6. **Paramètres par blog** : `BLOG_NAME`, `POST_LANGUAGE` et `EDITORIAL_TONE` personnalisent le prompt Gemini. `UNSPLASH_QUERY_SUFFIX` et `UNSPLASH_ORIENTATION` adaptent la recherche d'image à la niche. `UTM_SOURCE`, `UTM_MEDIUM` et `UTM_CAMPAIGN` sont ajoutés au lien publié lorsqu'ils ne sont pas vides. `FACEBOOK_EXCLUDED_PAGE_IDS` accepte des identifiants séparés par des virgules. `FACEBOOK_TARGET_PAGE_IDS` limite les Pages secondaires à une liste d'IDs séparés par des virgules (vide = toutes). `GOOGLE_SHEET_SHARED_COLUMN` choisit la colonne du marqueur « oui » (`H` par défaut, `J` pour Diario 24). `CRON_INTERVAL_MINUTES` définit l'intervalle du planificateur (`20` minutes par défaut).

Ne partagez pas `.env`, les clés JSON de compte de service ni les jetons d'accès. N'ajoutez jamais ces valeurs au dépôt.

### Exécution planifiée avec GitHub Actions

Le workflow `.github/workflows/scheduled-publication.yml` lance les trois profils toutes les 20 minutes. Depuis l'onglet Actions, l'exécution manuelle permet de choisir `blog` = `all` (Automaintenance, Travel puis Diario 24), `travel`, `automaintenance` ou `diario24`, ainsi que :
- `publish_secondary` (booléen, `true` par défaut) pour activer/désactiver la diffusion sur les Pages secondaires ;
- `target_pages` (liste d'IDs séparés par des virgules, vide par défaut = toutes les Pages secondaires du profil) pour cibler une ou plusieurs Pages.

Ajoutez dans **Settings > Secrets and variables > Actions** les secrets `ENV_AUTOMATION`, `ENV_TRAVEL` et `ENV_DIARIO24`, contenant chacun le contenu complet du fichier `.env.<profil>` correspondant, ainsi que `FACEBOOK_PAGES_JSON_AUTOMATION`, `FACEBOOK_PAGES_JSON_TRAVEL` et `FACEBOOK_PAGES_JSON_DIARIO24`, contenant chacun la liste JSON de toutes les Pages accessibles du blog correspondant, Page principale incluse (elle est exclue automatiquement; une liste vide `[]` est valide), et `GOOGLE_SERVICE_ACCOUNT_JSON_DIARIO24`, contenant la clé JSON du compte de service Google pour le profil Diario 24. Dans chaque profil, `FACEBOOK_PAGES_FILE` doit pointer respectivement vers `facebook_pages.automation.json`, `facebook_pages.travel.json` ou `facebook_pages.diario24.json`. Le workflow matérialise ces fichiers uniquement sur le runner, valide les JSON, puis supprime les fichiers temporaires. En mode `all` et en planification, l'échec d'un blog est signalé, mais n'empêche pas l'exécution des deux autres. Ces exécutions publient réellement sur Facebook et mettent à jour Google Sheets.

Aucun secret individuel par Page secondaire n'est nécessaire : les jetons des Pages sont stockés dans le JSON de profil `FACEBOOK_PAGES_JSON_<PROFIL>`. Pour ajouter/retirer une Page secondaire ou renouveler un jeton, modifiez ce JSON puis mettez à jour le secret GitHub correspondant. Le profil `diario24` est configuré pour diffuser sur toutes les Pages secondaires accessibles (31 Pages, la Page Diario Digital 24 étant la Page principale exclue).

**Profil `diario24`** : il lit le classeur Diario Digital 24 (onglet `Publicaciones`) dont les en-têtes sont `date`, `jour`, `rubrique`, `nom_article`, `slug`, `published_url`, `image_url`, `modele_gemini`, `statut_publication`, `facebook_partage`. Il sélectionne les lignes dont `statut_publication` vaut `published` et dont `published_url` est renseignée, puis marque `facebook_partage` (colonne J) avec `oui`. Le fichier `.env.diario24` doit donc définir `GOOGLE_SHEET_SHARED_COLUMN=J`, `FACEBOOK_PAGES_FILE=facebook_pages.diario24.json`, `FACEBOOK_PAGES_OUTPUT_FILE=facebook_pages.diario24.json`, `BLOG_NAME=Diario Digital 24`, `POST_LANGUAGE=espagnol` et `GOOGLE_SERVICE_ACCOUNT_FILE=service_account.diario24.json` (chemin matérialisé sur le runner depuis le secret `GOOGLE_SERVICE_ACCOUNT_JSON_DIARIO24`). Les profils `automation` et `travel` conservent leur format A:H existant et `GOOGLE_SHEET_SHARED_COLUMN=H` par défaut.

## Installation et exécution

Prérequis : Python 3.10 à 3.14 et Bash. Sur Windows, lancez le fichier via Git Bash ou WSL. Le script choisit un interpréteur compatible disponible et recrée `.venv` s'il utilise une version non prise en charge. Pour imposer un interpréteur, définissez `PYTHON` avant de lancer le script.

```bash
./setup.sh run --blog travel
```

Le script crée `.venv` si nécessaire, installe `requirements.txt` et exécute le pipeline réel. Équivalent après installation :

```bash
python main.py --blog travel
```

### Interface graphique

Lancez l’interface avec `python launcher_gui.py`. Elle permet de sélectionner un profil, modifier les paramètres utilisés par les étapes, personnaliser le prompt Gemini du pipeline et restaurer le modèle du profil, de sauvegarder les réglages non sensibles dans `gui_config.json`, et d’exécuter le pipeline, le planificateur, un test mock d’étape ou la récupération des Pages Facebook. Le prompt accepte les placeholders `{title}`, `{angle}` (alias `{summary}`), `{blog_name}`, `{post_language}`, `{editorial_tone}`, `{min_post_words}`, `{max_post_words}` et `{target_post_words}`. Les contraintes de validation restent appliquées par le pipeline. Les champs secrets ne sont pas sauvegardés par l’interface : conservez-les dans le fichier de profil. Le mode mock est activé par défaut ; toute action réelle demande confirmation.

Les chemins du fichier de Pages secondaires et du fichier généré par `updatefacebookpages.py` peuvent être modifiés dans l'interface. Les scripts lisent ces chemins dans `FACEBOOK_PAGES_FILE` et `FACEBOOK_PAGES_OUTPUT_FILE`. Dans l'onglet Gemini, `GEMINI_MODEL` définit le modèle principal, `GEMINI_FALLBACK_MODELS` les modèles de secours, et `GEMINI_MODELS` permet de remplacer toute la chaîne.

Pour interrompre brièvement le pipeline et inspecter chaque étape :

```bash
.venv/bin/python main.py --step-by-step
```

Sous Windows/Git Bash, l'exécutable de l'environnement se trouve dans `.venv/Scripts/python.exe`.

### Planification continue

`scheduler.py` lance immédiatement un cycle, puis relance le pipeline selon `CRON_INTERVAL_MINUTES`. Les cycles ne se chevauchent pas; si un cycle dépasse l'intervalle, les passages manqués sont ignorés. Une erreur de pipeline est journalisée sans arrêter le planificateur. `Ctrl+C` l'arrête proprement.

```bash
# Windows
.venv\Scripts\python.exe scheduler.py --blog travel

# Linux, macOS, Git Bash ou WSL
.venv/bin/python scheduler.py --blog travel
.venv/bin/python scheduler.py --mock
.venv/bin/python scheduler.py --skip-other-pages
```

Pour le laisser tourner en arrière-plan :

```bash
# Linux, macOS, Git Bash ou WSL
nohup .venv/bin/python scheduler.py > scheduler.log 2>&1 &

# Windows PowerShell
Start-Process -FilePath ".\.venv\Scripts\python.exe" `
  -ArgumentList @("scheduler.py", "--skip-other-pages") `
  -WorkingDirectory (Get-Location) `
  -RedirectStandardOutput "scheduler.log" `
  -RedirectStandardError "scheduler-error.log" `
  -WindowStyle Hidden
```

Ajoutez `--mock` ou `--skip-other-pages` aux arguments pour ces modes. Les journaux `scheduler*.log` sont ignorés par Git.

## Tests sans effets de bord

Le mode mock utilise des données locales et n'appelle aucune API, ne publie rien et ne modifie pas le tableur.

```bash
./setup.sh mock
./setup.sh test-module 1
./setup.sh test-module 02_generate_facebook_post_gemini
```

Après installation, les commandes équivalentes sont :

```bash
python main.py --mock
python main.py --module 3 --mock
python main.py --module 06_publish_other_facebook_pages --mock
python main.py --module 07 --mock
```

Le sélecteur accepte un numéro de module (`1` à `7`) ou une partie du nom du fichier. Le test individuel démarre avec des entrées de démonstration correspondant à l'étape sélectionnée; il ne vérifie donc pas les clés ou permissions des services réels. Une exécution isolée sans `--mock` est volontairement refusée : les effets réels doivent suivre le pipeline complet, dans l'ordre.
