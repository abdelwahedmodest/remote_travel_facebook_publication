"""Étape 07 : marquage de l'article comme partagé dans la colonne H."""

# Les annotations différées simplifient le type de numéro de ligne.
from __future__ import annotations

import re

# Les utilitaires communs chargent le client Google et valident la configuration.
from modules.common import Settings, build_google_sheets_service, get_logger, require_config_value

# Ce logger identifie les mises à jour de Google Sheets.
logger = get_logger(__name__)


# Cette fonction met uniquement la cellule H de la ligne passée au statut « oui ».
def update_sheets_row(
    row_number: int,
    settings: Settings | None = None,
    mock: bool = False,
) -> dict[str, object]:
    # Les numéros de ligne valides commencent à deux puisque la ligne 1 contient les en-têtes.
    if row_number < 2:
        # Cette erreur évite toute modification de la ligne des en-têtes.
        raise ValueError("Le numéro de ligne doit être supérieur ou égal à 2.")
    settings = settings or Settings()
    column = settings.sheet_shared_column.strip().upper()
    if not re.fullmatch(r"[A-Z]{1,3}", column):
        raise ValueError(
            "GOOGLE_SHEET_SHARED_COLUMN doit être une lettre de colonne "
            f"Google Sheets valide (reçu : {settings.sheet_shared_column!r})."
        )
    # Ce message annonce la cible de l'écriture sans exposer d'identifiants.
    logger.info("Mise à jour de la colonne %s à la ligne %s.", column, row_number)
    # Le mode mock renvoie le résultat attendu sans écrire dans le tableur.
    if mock:
        # La valeur retournée confirme le comportement simulé.
        return {"row_number": row_number, "column": column, "value": "oui"}
    # L'identifiant du tableur est contrôlé avant l'appel Google.
    spreadsheet_id = require_config_value(settings.spreadsheet_id, "GOOGLE_SPREADSHEET_ID")
    # Le client Google réutilise le mécanisme de compte de service ou OAuth2.
    service = build_google_sheets_service(settings)
    # Cette plage cible exclusivement la colonne configurée pour ce profil.
    range_name = f"'{settings.sheet_name}'!{column}{row_number}:{column}{row_number}"
    # USER_ENTERED correspond à la configuration du module updateRow dans Make.
    response = service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=range_name,
        valueInputOption="USER_ENTERED",
        body={"values": [["oui"]]},
    ).execute()
    # Le logger confirme le nombre de cellules actualisées.
    logger.info("%s cellule(s) mise(s) à jour dans Google Sheets.", response.get("updatedCells", 0))
    # Le résultat peut être exploité par l'orchestrateur ou l'utilisateur.
    return {"row_number": row_number, "column": column, "value": "oui"}
