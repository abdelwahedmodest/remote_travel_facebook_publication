"""Publication d'une photo avec son message sur la Page Facebook."""

# Les annotations différées simplifient les types de données de fichier.
from __future__ import annotations

# Les types Mapping et Any décrivent les métadonnées et le fichier binaire.
from typing import Mapping, Any
# Les utilitaires communs gèrent les paramètres, logs et placeholders.
from modules.common import (
    Settings,
    build_published_url,
    get_logger,
    raise_for_graph_api_error,
    require_config_value,
)

# Ce logger identifie les publications Facebook.
logger = get_logger(__name__)


# Cette fonction assemble le texte, téléverse la photo et crée le post de Page.
def publish_facebook_photo_post(
    generated_text: str,
    published_url: str,
    photo_file: Mapping[str, Any],
    settings: Settings | None = None,
    mock: bool = False,
) -> dict[str, str]:
    # Le texte généré et le lien d'article sont obligatoires avant publication.
    if not generated_text.strip() or not published_url.strip():
        # Cette erreur évite de créer une publication incomplète.
        raise ValueError("Le texte Facebook et l'URL de l'article sont obligatoires.")
    # La structure du fichier téléchargé est validée avant l'appel à Facebook.
    if not photo_file.get("file_name") or not photo_file.get("data"):
        # Cette erreur évite de transmettre une pièce jointe vide.
        raise ValueError("Le fichier photo doit contenir un nom et des données binaires.")
    # Le message respecte le format exact du mapper Make.
    settings = settings or Settings()
    published_url = build_published_url(published_url, settings)
    message = f"{generated_text}\nconsultez le lien :\n{published_url}"
    # Le mode mock affiche uniquement des données non sensibles et ne publie rien.
    if mock:
        # Le résultat fictif permet de vérifier les dépendances des modules suivants.
        logger.info("Mode mock : publication Facebook simulée pour %s.", photo_file["file_name"])
        # L'identifiant n'est pas un véritable identifiant Graph Facebook.
        return {"id": "mock-facebook-post-id", "message": message}
    # Les paramètres par défaut sont chargés à partir du fichier .env.
    # Chaque paramètre sensible ou cible est validé avant de construire la requête.
    page_id = require_config_value(settings.facebook_page_id, "FACEBOOK_PAGE_ID")
    # Le jeton est nécessaire pour publier au nom de la Page.
    access_token = require_config_value(
        settings.facebook_page_access_token,
        "FACEBOOK_PAGE_ACCESS_TOKEN",
    )
    # La bibliothèque Requests gère l'envoi multipart de la photo.
    import requests
    # L'URL utilise la version Graph configurée dans .env.
    endpoint = (
        f"https://graph.facebook.com/{settings.facebook_graph_api_version}/"
        f"{page_id}/photos"
    )
    # Les données incluent la légende et le jeton pour publier directement la photo.
    form_data = {"message": message, "access_token": access_token}
    # Le fichier est joint comme le type « data » du module Make.
    files = {
        "source": (
            str(photo_file["file_name"]),
            photo_file["data"],
            "image/jpeg",
        )
    }
    # La requête crée un post photo sur la Page identifiée.
    response = requests.post(endpoint, data=form_data, files=files, timeout=90)
    # Cette fonction ajoute le motif de refus Meta sans divulguer le jeton d'accès.
    raise_for_graph_api_error(response)
    # La réponse JSON fournit l'identifiant de la photo ou du post créé.
    result = response.json()
    # Une réponse vide est anormale et doit empêcher la mise à jour Google Sheets.
    if not result.get("id") and not result.get("post_id"):
        # Cette erreur garantit qu'un échec ne sera pas marqué comme partagé.
        raise RuntimeError("Facebook n'a pas renvoyé d'identifiant de publication.")
    # Le logger confirme l'envoi sans révéler le jeton ou le message complet.
    logger.info("Publication Facebook créée (id=%s).", result.get("post_id", result.get("id")))
    # Le résultat normalisé permet de confirmer la publication à l'orchestrateur.
    return {"id": str(result.get("post_id", result.get("id"))), "message": message}
