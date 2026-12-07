"""Téléchargement binaire de la photo Unsplash choisie."""

# Les annotations différées simplifient la signature du contenu téléchargé.
from __future__ import annotations

# Les utilitaires communs fournissent la configuration et le logger.
from modules.common import get_logger

# Ce logger identifie les téléchargements de fichiers.
logger = get_logger(__name__)


# Cette fonction télécharge l'image et la conserve en mémoire avec son nom de fichier.
def download_unsplash_photo(url: str, photo_id: str, mock: bool = False) -> dict[str, object]:
    # L'URL et l'identifiant sont requis même lorsque le téléchargement est mocké.
    if not url.strip() or not photo_id.strip():
        # Cette erreur empêche l'envoi d'une image sans source ou nom correct.
        raise ValueError("L'URL de la photo et son identifiant sont obligatoires.")
    # Le nom respecte le modèle du blueprint et garde l'extension .jpg.
    filename = f"{photo_id}.jpg"
    # Le logger renseigne le nom de fichier sans afficher le contenu binaire.
    logger.info("Téléchargement de la photo dans le tampon mémoire : %s", filename)
    # Cette branche utilise une petite charge utile fictive uniquement pour les tests locaux.
    if mock:
        # Les octets mockés ne sont jamais envoyés à Facebook.
        return {"file_name": filename, "data": b"mock-image-data"}
    # La bibliothèque Requests télécharge l'image sans stockage temporaire obligatoire.
    import requests
    # Le délai maximum évite qu'un serveur distant bloque indéfiniment le scénario.
    response = requests.get(url, timeout=60)
    # Une erreur HTTP interrompt le pipeline avant toute tentative de publication.
    response.raise_for_status()
    # Le corps de réponse contient les octets transmis à l'API Facebook.
    image_data = response.content
    # Un corps vide n'est pas une image téléchargeable.
    if not image_data:
        # Cette erreur indique précisément que le serveur n'a retourné aucun contenu.
        raise RuntimeError("Le téléchargement Unsplash a renvoyé un fichier vide.")
    # Le résultat contient le nom demandé et les données binaires en mémoire.
    return {"file_name": filename, "data": image_data}
