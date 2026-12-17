"""Lecture et filtrage de la première ligne admissible du tableur."""

# Les annotations différées simplifient les types de retour des fonctions.
from __future__ import annotations

# Les types dict et list décrivent les lignes filtrées sans dépendance de modèle externe.
from typing import Any
import os
# Les utilitaires communs fournissent configuration, journalisation et client Google.
from modules.common import Settings, build_google_sheets_service, get_logger, require_config_value

# Ce logger identifie les messages produits par le module de filtrage.
logger = get_logger(__name__)
# Ces clés reproduisent les noms des colonnes A à H présents dans le blueprint.
COLUMN_NAMES = (
    "Continent",
    "Destination / geographic focus",
    "Editorial theme",
    "Article title",
    "Suggested article angle",
    "Status",
    "Published URL",
    "PartageFB",
)
# Colonnes du classeur publication_automatique_diario24 (A à J).
DIARIO24_COLUMN_NAMES = (
    "date",
    "jour",
    "rubrique",
    "nom_article",
    "slug",
    "published_url",
    "image_url",
    "modele_gemini",
    "statut_publication",
    "facebook_partage",
)


def _diario24_indexes(header_row: list[Any]) -> dict[str, int]:
    headers = [str(value).strip() for value in header_row]
    missing = [name for name in DIARIO24_COLUMN_NAMES if name not in headers]
    if missing:
        raise ValueError(
            "En-têtes Google Sheets Diario 24 inattendus; colonnes manquantes : "
            + ", ".join(missing)
        )
    return {name: headers.index(name) for name in DIARIO24_COLUMN_NAMES}


def _diario24_candidates(rows: list[list[Any]]) -> list[dict[str, Any]]:
    """Sélectionne les lignes Diario 24 publiées et pas encore partagées."""
    if not rows:
        return []
    indexes = _diario24_indexes(rows[0])
    candidates: list[dict[str, Any]] = []
    for row_number, values in enumerate(rows[1:], start=2):
        status = _cell(values, indexes["statut_publication"]).strip().casefold()
        if status not in {"published", "publié", "publie"}:
            continue
        if not _cell(values, indexes["published_url"]).strip():
            continue
        if _cell(values, indexes["facebook_partage"]).strip().casefold() == "oui":
            continue
        rubrique = _cell(values, indexes["rubrique"]).strip()
        candidates.append(
            {
                "date": _cell(values, indexes["date"]),
                "jour": _cell(values, indexes["jour"]),
                "rubrique": rubrique,
                "Article title": _cell(values, indexes["nom_article"]),
                "Suggested article angle": rubrique,
                "Destination / geographic focus": rubrique,
                "Editorial theme": rubrique,
                "Status": _cell(values, indexes["statut_publication"]),
                "Published URL": _cell(values, indexes["published_url"]),
                "PartageFB": _cell(values, indexes["facebook_partage"]),
                "slug": _cell(values, indexes["slug"]),
                "image_url": _cell(values, indexes["image_url"]),
                "modele_gemini": _cell(values, indexes["modele_gemini"]),
                "__ROW_NUMBER__": row_number,
            }
        )
    return candidates


# Cette fonction normalise une cellule manquante en chaîne vide.
def _cell(values: list[Any], index: int) -> str:
    # Cette condition évite l'indexation hors limites des lignes incomplètes.
    if index >= len(values) or values[index] is None:
        # Une cellule absente équivaut à une valeur vide pour les filtres.
        return ""
    # Google renvoie le contenu formaté; la conversion conserve la comparaison textuelle exacte.
    return str(values[index])


# Cette fonction sélectionne au plus une ligne publiée qui n'a pas encore été partagée.
def filter_rows(settings: Settings | None = None, mock: bool = False) -> list[dict[str, Any]]:
    # Ce logger annonce le début du filtrage.
    logger.info("Recherche d'un article publié non partagé sur Facebook.")
    # Cette branche renvoie une ligne de test déterministe sans accès réseau.
    if mock:
        # La donnée de démonstration respecte les colonnes attendues par les étapes suivantes.
        return [{
            "Continent": "Europe",
            "Destination / geographic focus": "Destination de démonstration",
            "Editorial theme": "Découverte et conseils pratiques",
            "Article title": "Découvrir une nouvelle destination",
            "Suggested article angle": "Des idées accessibles pour préparer un séjour",
            "Status": "Publié",
            "Published URL": "https://example.com/destination",
            "PartageFB": "",
            "__ROW_NUMBER__": 2,
        }]
    # Les paramètres par défaut sont chargés uniquement pour un appel réel.
    settings = settings or Settings()
    # L'identifiant du classeur est vérifié avant d'initialiser la connexion Google.
    spreadsheet_id = require_config_value(settings.spreadsheet_id, "GOOGLE_SPREADSHEET_ID")
    # Le client Google utilise l'un des mécanismes configurés dans le fichier .env.
    service = build_google_sheets_service(settings)
    # La plage lit les cellules A à Z à partir de la ligne des en-têtes.
    range_name = f"'{settings.sheet_name}'!A:Z"
    # La requête récupère les valeurs formatées, comme dans le scénario Make.
    response = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=range_name,
        valueRenderOption="FORMATTED_VALUE",
    ).execute()
    # Les lignes sans contenu renvoyées par Google sont remplacées par une liste vide.
    rows = response.get("values", [])
    # Le classeur Diario 24 utilise ses propres colonnes A à J et le statut « published ».
    if os.getenv("BLOG_ENV", "").strip().lower() == "diario24":
        selected = _diario24_candidates(rows)[:1]
        logger.info("%s ligne(s) admissible(s) retenue(s) pour Diario 24.", len(selected))
        return selected
    # La première ligne contient les en-têtes et ne doit pas être évaluée comme un article.
    data_rows = rows[1:]
    # L'énumération commence à la ligne 2 pour conserver le numéro réel dans Sheets.
    candidates = []
    for row_number, values in enumerate(data_rows, start=2):
        # Seules les lignes dont le statut est exactement « Publié » sont conservées.
        if _cell(values, 5) != "Publié":
            # Cette ligne ne correspond pas au statut recherché.
            continue
        # Une URL vide ou composée d'espaces n'est pas considérée comme publiée.
        if not _cell(values, 6).strip():
            # Cette ligne ne possède pas de lien d'article publiable.
            continue
        # La valeur exacte « oui » dans la colonne H exclut une ligne déjà partagée.
        if _cell(values, 7) == "oui":
            # Cette ligne a déjà été partagée selon le marqueur du blueprint.
            continue
        # Le dictionnaire conserve uniquement A à H et le numéro de ligne Make.
        candidate = {name: _cell(values, index) for index, name in enumerate(COLUMN_NAMES)}
        # Cette métadonnée permet à la dernière étape de modifier la ligne exacte.
        candidate["__ROW_NUMBER__"] = row_number
        # La ligne admissible est ajoutée dans l'ordre croissant du tableur.
        candidates.append(candidate)
    # La première ligne admissible correspond à la limite 1 et au tri ascendant du scénario.
    selected = candidates[:1]
    # Le résultat est annoncé sans exposer de données confidentielles.
    logger.info("%s ligne(s) admissible(s) retenue(s).", len(selected))
    # Le pipeline consomme une liste pour gérer proprement l'absence de ligne.
    return selected
