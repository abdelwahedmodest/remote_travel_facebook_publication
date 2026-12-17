"""Configuration partagée, validation et accès aux services externes."""

# Les annotations différées évitent d'évaluer les types au chargement du module.
from __future__ import annotations

# Le chargeur d'environnement permet de lire les paramètres du fichier .env actif.
from dotenv import dotenv_values, load_dotenv
# Les fonctions de journalisation fournissent des messages cohérents dans les modules.
import logging
# Les variables d'environnement donnent accès aux identifiants sans les coder en dur.
import os
# Le type dataclass rassemble les paramètres de l'application.
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Les portées autorisent la lecture et la modification des cellules Google Sheets.
GOOGLE_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BLOG_PROFILES = ("automation", "travel", "diario24")


def load_environment(blog: str | None = None, project_root: Path = PROJECT_ROOT) -> Path:
    """Charge le fichier d'environnement choisi, en remplaçant les anciennes valeurs."""
    selected_blog = blog if blog is not None else os.getenv("BLOG_ENV", "").strip()
    if selected_blog not in BLOG_PROFILES:
        profiles = ", ".join(BLOG_PROFILES)
        raise ValueError(
            f"Profil de blog manquant ou invalide. Choisissez --blog parmi {profiles}, "
            f"ou définissez BLOG_ENV sur l'un de ces profils."
        )
    env_file = project_root / f".env.{selected_blog}"
    if not env_file.is_file():
        raise FileNotFoundError(
            f"Fichier d'environnement introuvable : {env_file.name}. "
            f"Créez-le à partir de .env.example."
        )

    load_dotenv(env_file, override=True)
    os.environ["BLOG_ENV"] = selected_blog
    return env_file


# Cette classe centralise toutes les valeurs configurables du projet.
@dataclass(frozen=True)
class Settings:
    # Cette propriété contient l'identifiant du tableur utilisé par le scénario.
    spreadsheet_id: str = field(default_factory=lambda: os.getenv("GOOGLE_SPREADSHEET_ID", ""))
    # Cette propriété contient le nom de l'onglet contenant les articles.
    sheet_name: str = field(default_factory=lambda: os.getenv("GOOGLE_SHEET_NAME", ""))
    # Cette propriété contient l'identifiant de la Page Facebook cible.
    facebook_page_id: str = field(default_factory=lambda: os.getenv("FACEBOOK_PAGE_ID", ""))
    # Cette propriété contient le jeton d'accès de la Page Facebook.
    facebook_page_access_token: str = field(default_factory=lambda: os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN", ""))
    # Cette propriété définit le délai entre deux publications sur les Pages secondaires.
    facebook_other_pages_delay_seconds: float = field(
        default_factory=lambda: float(os.getenv("FACEBOOK_OTHER_PAGES_DELAY_SECONDS", "2"))
    )
    # Cette propriété contient la version configurable de l'API Graph.
    facebook_graph_api_version: str = field(default_factory=lambda: os.getenv("FACEBOOK_GRAPH_API_VERSION", "v22.0"))
    # Cette propriété contient la clé du service Gemini.
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    # Cette propriété contient la clé d'accès Unsplash.
    unsplash_access_key: str = field(default_factory=lambda: os.getenv("UNSPLASH_ACCESS_KEY", ""))
    # Cette propriété contient le chemin de fichier du compte de service Google.
    google_service_account_file: str = field(default_factory=lambda: os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", ""))
    # Cette propriété contient l'identifiant client OAuth2 Google.
    google_oauth_client_id: str = field(default_factory=lambda: os.getenv("GOOGLE_OAUTH_CLIENT_ID", ""))
    # Cette propriété contient le secret client OAuth2 Google.
    google_oauth_client_secret: str = field(default_factory=lambda: os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", ""))
    # Cette propriété contient le jeton de rafraîchissement OAuth2 Google.
    google_oauth_refresh_token: str = field(default_factory=lambda: os.getenv("GOOGLE_OAUTH_REFRESH_TOKEN", ""))
    # Cette propriété contient l'URL de jeton OAuth2 Google.
    google_oauth_token_uri: str = field(
        default_factory=lambda: os.getenv("GOOGLE_OAUTH_TOKEN_URI", "https://oauth2.googleapis.com/token")
    )
    blog_name: str = field(default_factory=lambda: os.getenv("BLOG_NAME", ""))
    post_language: str = field(default_factory=lambda: os.getenv("POST_LANGUAGE", "français"))
    editorial_tone: str = field(default_factory=lambda: os.getenv("EDITORIAL_TONE", "informatif et engageant"))
    unsplash_query_suffix: str = field(default_factory=lambda: os.getenv("UNSPLASH_QUERY_SUFFIX", "landscape"))
    unsplash_orientation: str = field(default_factory=lambda: os.getenv("UNSPLASH_ORIENTATION", "landscape"))
    utm_source: str = field(default_factory=lambda: os.getenv("UTM_SOURCE", ""))
    utm_medium: str = field(default_factory=lambda: os.getenv("UTM_MEDIUM", ""))
    utm_campaign: str = field(default_factory=lambda: os.getenv("UTM_CAMPAIGN", ""))
    facebook_excluded_page_ids: str = field(
        default_factory=lambda: os.getenv("FACEBOOK_EXCLUDED_PAGE_IDS", "")
    )
    # IDs des Pages secondaires à cibler (séparés par des virgules; vide = toutes).
    facebook_target_page_ids: str = field(
        default_factory=lambda: os.getenv("FACEBOOK_TARGET_PAGE_IDS", "")
    )
    # Colonne Google Sheets où écrire « oui » après publication complète.
    # H par défaut (profils automation/travel); J pour le suivi Diario 24.
    sheet_shared_column: str = field(
        default_factory=lambda: os.getenv("GOOGLE_SHEET_SHARED_COLUMN", "").strip().upper() or "H"
    )


def validate_startup_settings(settings: Settings, env_file: Path | None = None) -> None:
    """Valide les paramètres nécessaires au pipeline réel avant ses appels externes."""
    required = (
        (settings.spreadsheet_id, "GOOGLE_SPREADSHEET_ID"),
        (settings.sheet_name, "GOOGLE_SHEET_NAME"),
        (settings.facebook_page_id, "FACEBOOK_PAGE_ID"),
        (settings.facebook_page_access_token, "FACEBOOK_PAGE_ACCESS_TOKEN"),
        (settings.gemini_api_key, "GEMINI_API_KEY"),
        (settings.unsplash_access_key, "UNSPLASH_ACCESS_KEY"),
    )
    profile_values = dotenv_values(env_file) if env_file is not None else None
    required_names = [name for _, name in required]
    has_service_account = bool(settings.google_service_account_file) and "VOTRE_" not in settings.google_service_account_file
    if has_service_account:
        required_names.append("GOOGLE_SERVICE_ACCOUNT_FILE")
    else:
        required_names.extend(
            (
                "GOOGLE_OAUTH_CLIENT_ID",
                "GOOGLE_OAUTH_CLIENT_SECRET",
                "GOOGLE_OAUTH_REFRESH_TOKEN",
                "GOOGLE_OAUTH_TOKEN_URI",
            )
        )
    if profile_values is not None:
        for name in required_names:
            if not profile_values.get(name) or not str(profile_values[name]).strip():
                raise ValueError(
                    f"La variable {name} est absente du fichier d'environnement sélectionné."
                )
    for value, name in required:
        require_config_value(value, name)

    service_account_file = settings.google_service_account_file
    if has_service_account:
        if not Path(service_account_file).is_file():
            raise ValueError(
                "GOOGLE_SERVICE_ACCOUNT_FILE pointe vers un fichier inexistant; "
                "corrigez le chemin ou configurez OAuth2."
            )
    else:
        for value, name in (
            (settings.google_oauth_client_id, "GOOGLE_OAUTH_CLIENT_ID"),
            (settings.google_oauth_client_secret, "GOOGLE_OAUTH_CLIENT_SECRET"),
            (settings.google_oauth_refresh_token, "GOOGLE_OAUTH_REFRESH_TOKEN"),
            (settings.google_oauth_token_uri, "GOOGLE_OAUTH_TOKEN_URI"),
        ):
            require_config_value(value, name)


def build_published_url(url: str, settings: Settings) -> str:
    """Ajoute les paramètres UTM configurés sans supprimer les autres paramètres URL."""
    utm_values = {
        "utm_source": settings.utm_source,
        "utm_medium": settings.utm_medium,
        "utm_campaign": settings.utm_campaign,
    }
    configured = {key: value for key, value in utm_values.items() if value}
    if not configured:
        return url

    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(configured)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


# Cette fonction transforme les valeurs d'exemple en une erreur lisible avant tout appel réel.
def require_config_value(value: str, name: str) -> str:
    # Cette condition repère les valeurs vides et les exemples non remplacés.
    if not value or not value.strip() or "VOTRE_" in value or "YOUR_" in value or value.startswith("<"):
        # L'erreur identifie précisément la variable à configurer dans .env.
        raise ValueError(f"La variable {name} est absente ou contient encore son placeholder dans le fichier d'environnement actif.")
    # La valeur est retournée une fois sa configuration vérifiée.
    return value


# Cette fonction enrichit les erreurs HTTP Graph avec le message Meta sans exposer le jeton.
def raise_for_graph_api_error(response: Any) -> None:
    import requests

    try:
        response.raise_for_status()
    except requests.HTTPError as error:
        try:
            response_body = response.json()
        except ValueError:
            response_body = {}
        graph_error = response_body.get("error", {}) if isinstance(response_body, dict) else {}
        if isinstance(graph_error, dict):
            details = [
                f"{key}={graph_error[key]}"
                for key in ("message", "type", "code", "error_subcode", "fbtrace_id")
                if graph_error.get(key) is not None
            ]
        else:
            details = []
        if details:
            raise requests.HTTPError(
                f"{error}; erreur Graph API Meta : {', '.join(details)}",
                response=response,
                request=error.request,
            ) from error
        raise


# Cette fonction choisit l'authentification Google par compte de service ou OAuth2.
def build_google_sheets_service(settings: Settings):
    # Ces imports sont locaux pour que les tests mockés n'exigent pas de créer de client Google.
    from googleapiclient.discovery import build
    # Ce test privilégie le compte de service si un chemin non placeholder est renseigné.
    service_account_file = settings.google_service_account_file
    # Le chemin d'exemple dans .env ne doit pas être pris pour un identifiant valide.
    has_service_account_path = bool(service_account_file) and "VOTRE_" not in service_account_file and not service_account_file.startswith("CHEMIN_")
    # Un chemin explicitement configuré mais inexistant est signalé sans basculer silencieusement vers OAuth.
    if has_service_account_path and not os.path.isfile(service_account_file):
        # L'erreur nomme le paramètre à corriger sans exposer de secret.
        raise FileNotFoundError(f"Fichier de compte de service introuvable : {service_account_file}")
    # Ce test choisit le compte de service lorsque son fichier JSON est présent.
    if has_service_account_path:
        # Cette importation charge les identifiants du compte de service.
        from google.oauth2 import service_account
        # Les identifiants obtiennent les droits Sheets demandés par ce projet.
        credentials = service_account.Credentials.from_service_account_file(
            service_account_file,
            scopes=GOOGLE_SCOPES,
        )
    # Cette branche utilise OAuth2 si aucune clé de compte de service exploitable n'est fournie.
    else:
        # Cette liste contient les paramètres OAuth2 requis pour renouveler un jeton.
        # Chaque valeur OAuth est vérifiée pour ignorer les placeholders .env.
        oauth_values = (
            require_config_value(settings.google_oauth_client_id, "GOOGLE_OAUTH_CLIENT_ID"),
            require_config_value(settings.google_oauth_client_secret, "GOOGLE_OAUTH_CLIENT_SECRET"),
            require_config_value(settings.google_oauth_refresh_token, "GOOGLE_OAUTH_REFRESH_TOKEN"),
        )
        # L'absence de fichier et de paramètres OAuth signale une configuration incomplète.
        # Les valeurs déjà validées sont réutilisées lors de la création des identifiants.
        # Cette importation construit des identifiants Google à partir du jeton de rafraîchissement.
        from google.oauth2.credentials import Credentials
        # Les identifiants OAuth2 sont limités à l'API Sheets configurée plus haut.
        credentials = Credentials(
            token=None,
            refresh_token=settings.google_oauth_refresh_token,
            token_uri=settings.google_oauth_token_uri,
            client_id=oauth_values[0],
            client_secret=oauth_values[1],
            scopes=GOOGLE_SCOPES,
        )
    # La découverte crée le client API Sheets sans journaliser les identifiants.
    return build("sheets", "v4", credentials=credentials, cache_discovery=False)


# Cette fonction retourne un logger portant le nom du module appelant.
def get_logger(name: str) -> logging.Logger:
    # Le format inclut l'heure, le niveau et le nom du module pour faciliter le suivi.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    # Le logger retourné utilise la configuration commune.
    return logging.getLogger(name)
