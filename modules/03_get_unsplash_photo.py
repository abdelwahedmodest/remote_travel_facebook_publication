"""Recherche d'une photo paysage sur Unsplash."""

# Les annotations différées simplifient les types de retour des photos.
from __future__ import annotations

# Le type Mapping permet d'accepter les lignes du module Google Sheets.
from typing import Mapping, Any
import re
import unicodedata
# Les utilitaires communs donnent accès à la configuration et au journal.
from modules.common import Settings, get_logger, require_config_value

# Ce logger identifie les appels de recherche d'image.
logger = get_logger(__name__)
UNSPLASH_RANDOM_URL = "https://api.unsplash.com/photos/random"


def _normalize_search_text(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9'-]+", " ", ascii_text)).strip()


def _search_queries(destination: str, suffix: str) -> list[str]:
    specific_query = _normalize_search_text(" ".join(part for part in (destination, suffix) if part))
    destination_query = _normalize_search_text(destination)
    queries = [specific_query, destination_query, "travel landscape", "nature landscape"]
    return list(dict.fromkeys(query for query in queries if query))


# Cette fonction récupère une seule photo paysage liée à la destination de l'article.
def get_unsplash_photo(
    row: Mapping[str, Any],
    settings: Settings | None = None,
    mock: bool = False,
) -> dict[str, str]:
    # La destination est lue depuis la colonne B indiquée dans le blueprint.
    destination = str(row.get("Destination / geographic focus", "")).strip()
    # Une destination vide ne permet pas de construire une requête pertinente.
    if not destination:
        # L'erreur indique explicitement le champ manquant.
        raise ValueError("La destination de la colonne B est obligatoire pour rechercher une photo.")
    settings = settings or Settings()
    # Le suffixe de recherche est configurable pour les niches non liées au voyage.
    queries = _search_queries(destination, settings.unsplash_query_suffix.strip())
    # Le logger affiche la requête mais aucune clé d'API.
    logger.info("Recherche d'une photo Unsplash : %s", queries[0])
    # Cette branche renvoie une image de test sans solliciter Unsplash.
    if mock:
        # Les identifiants et URL fictifs assurent un test déterministe hors ligne.
        return {
            "id": "mock-photo-id",
            "urls.regular": "https://images.example.com/mock-landscape.jpg",
        }
    # Les paramètres par défaut sont chargés depuis .env pour un appel réel.
    # La clé est contrôlée avant la requête vers Unsplash.
    access_key = require_config_value(settings.unsplash_access_key, "UNSPLASH_ACCESS_KEY")
    # La bibliothèque Requests envoie la requête HTTPS vers l'API officielle.
    import requests
    response = None
    for query in queries:
        response = requests.get(
            UNSPLASH_RANDOM_URL,
            params={"query": query, "orientation": settings.unsplash_orientation, "count": 1},
            headers={"Authorization": f"Client-ID {access_key}"},
            timeout=30,
        )
        if response.status_code == 404:
            logger.warning("Unsplash n'a trouvé aucune photo pour « %s »; essai suivant.", query)
            continue
        response.raise_for_status()
        break
    else:
        if response is None:
            raise RuntimeError("Aucune requête de recherche Unsplash n'a été construite.")
        response.raise_for_status()

    if response is None:
        raise RuntimeError("Aucune réponse de recherche Unsplash n'a été reçue.")
    # L'API peut renvoyer une liste même si la limite demandée vaut un.
    payload = response.json()
    # La première photo est choisie lorsque le format de réponse est une liste.
    photo = payload[0] if isinstance(payload, list) and payload else payload
    # Les champs nécessaires aux étapes suivantes sont validés.
    photo_id = photo.get("id")
    regular_url = photo.get("urls", {}).get("regular")
    # Une réponse incomplète ne peut pas être téléchargée correctement.
    if not photo_id or not regular_url:
        # Cette erreur explicite expose la forme inattendue renvoyée par Unsplash.
        raise RuntimeError("Unsplash n'a pas renvoyé les champs id et urls.regular.")
    # Le résultat utilise une clé simple pour l'identifiant et la clé Make pour l'URL.
    return {"id": str(photo_id), "urls.regular": str(regular_url)}
