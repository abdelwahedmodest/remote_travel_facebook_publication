"""Publication d'un même post photo sur les Pages Facebook secondaires."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Mapping

from modules.common import Settings, build_published_url, get_logger, raise_for_graph_api_error

logger = get_logger(__name__)
PAGES_FILE = Path(
    os.getenv(
        "FACEBOOK_PAGES_FILE",
        str(Path(__file__).resolve().parent.parent / "facebook_pages.json"),
    )
)


def _read_pages() -> list[Any]:
    if not PAGES_FILE.is_file():
        raise FileNotFoundError(
            f"Fichier des Pages Facebook introuvable : {PAGES_FILE}. "
            "Créez-le à partir de facebook_pages.example.json."
        )
    with PAGES_FILE.open(encoding="utf-8-sig") as pages_file:
        pages = json.load(pages_file)
    if isinstance(pages, dict):
        pages = pages.get("pages")
    if not isinstance(pages, list):
        raise ValueError("facebook_pages.json doit contenir une liste de Pages.")
    return pages


def publish_other_facebook_pages(
    generated_text: str,
    published_url: str,
    photo_file: Mapping[str, Any],
    settings: Settings | None = None,
    mock: bool = False,
    target_page_ids: str | None = None,
) -> dict[str, object]:
    if not generated_text.strip() or not published_url.strip():
        raise ValueError("Le texte Facebook et l'URL de l'article sont obligatoires.")
    if not photo_file.get("file_name") or not photo_file.get("data"):
        raise ValueError("Le fichier photo doit contenir un nom et des données binaires.")

    settings = settings or Settings()
    published_url = build_published_url(published_url, settings)
    delay = settings.facebook_other_pages_delay_seconds
    if delay < 0:
        raise ValueError("FACEBOOK_OTHER_PAGES_DELAY_SECONDS doit être positif ou nul.")

    pages = _read_pages() if PAGES_FILE.is_file() or not mock else []
    excluded_page_ids = {
        page_id.strip()
        for page_id in settings.facebook_excluded_page_ids.split(",")
        if page_id.strip()
    }
    if settings.facebook_page_id:
        excluded_page_ids.add(str(settings.facebook_page_id))
    raw_targets = (
        target_page_ids
        if target_page_ids is not None
        else settings.facebook_target_page_ids
    )
    target_ids = {
        page_id.strip()
        for page_id in raw_targets.split(",")
        if page_id.strip()
    }

    message = f"{generated_text}\nconsultez le lien :\n{published_url}"
    succeeded: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    excluded = 0
    not_targeted = 0
    attempted = 0
    seen_page_ids: set[str] = set()

    for index, page in enumerate(pages, start=1):
        page_id = ""
        page_name = f"entrée {index}"
        try:
            if not isinstance(page, dict):
                raise ValueError("L'entrée doit être un objet JSON.")
            page_id = str(page.get("id") or page.get("page_id") or "").strip()
            page_name = str(page.get("name") or page_name).strip()
            if page_id:
                seen_page_ids.add(page_id)
            if page_id in excluded_page_ids:
                excluded += 1
                logger.info("Page exclue de la publication secondaire (id=%s).", page_id)
                continue
            if target_ids and page_id not in target_ids:
                not_targeted += 1
                logger.info(
                    "Page non ciblée ignorée : %s (id=%s).", page_name, page_id
                )
                continue

            access_token = str(
                page.get("access_token") or page.get("page_access_token") or ""
            ).strip()
            if not page_id or not access_token:
                raise ValueError("Identifiant de Page ou jeton d'accès manquant.")

            if attempted and not mock:
                time.sleep(delay)
            attempted += 1

            if mock:
                post_id = f"mock-facebook-post-{page_id}"
            else:
                import requests

                endpoint = (
                    f"https://graph.facebook.com/{settings.facebook_graph_api_version}/"
                    f"{page_id}/photos"
                )
                response = requests.post(
                    endpoint,
                    data={"message": message, "access_token": access_token},
                    files={
                        "source": (
                            str(photo_file["file_name"]),
                            photo_file["data"],
                            "image/jpeg",
                        )
                    },
                    timeout=90,
                )
                raise_for_graph_api_error(response)
                result = response.json()
                post_id = result.get("post_id") or result.get("id")
                if not post_id:
                    raise RuntimeError("Facebook n'a pas renvoyé d'identifiant de publication.")
                post_id = str(post_id)

            succeeded.append({"id": page_id, "name": page_name, "post_id": post_id})
            logger.info(
                "Publication réussie sur la Page %s (id=%s, post_id=%s).",
                page_name,
                page_id,
                post_id,
            )
        except Exception as error:
            failure = {
                "id": page_id or "inconnu",
                "name": page_name,
                "error": str(error),
            }
            failed.append(failure)
            logger.error(
                "Échec de publication sur la Page %s (id=%s) : %s",
                page_name,
                page_id or "inconnu",
                error,
            )

    missing_targets = sorted(target_ids - seen_page_ids) if target_ids else []
    if missing_targets:
        logger.warning(
            "IDs de Pages ciblés absents du fichier des Pages : %s",
            ", ".join(missing_targets),
        )

    summary: dict[str, object] = {
        "total": len(pages),
        "excluded": excluded,
        "not_targeted": not_targeted,
        "succeeded": succeeded,
        "failed": failed,
        "missing_targets": missing_targets,
    }
    logger.info(
        "Publications secondaires : %s succès, %s échec(s), %s Page(s) exclue(s), "
        "%s non ciblée(s).",
        len(succeeded),
        len(failed),
        excluded,
        not_targeted,
    )
    return summary
