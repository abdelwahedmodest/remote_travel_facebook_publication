"""Exécution périodique du pipeline de publication."""

from __future__ import annotations

import argparse
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

from modules.common import BLOG_PROFILES, Settings, load_environment, validate_startup_settings

PROJECT_ROOT = Path(__file__).resolve().parent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger(__name__)
DEFAULT_INTERVAL_MINUTES = 20


def _run_pipeline(mock: bool, skip_other_pages: bool) -> dict[str, object]:
    from main import run_pipeline

    return run_pipeline(mock=mock, skip_other_pages=skip_other_pages)


def _get_interval_minutes() -> int:
    value = os.getenv("CRON_INTERVAL_MINUTES", str(DEFAULT_INTERVAL_MINUTES))
    try:
        interval = int(value)
    except ValueError as error:
        raise ValueError("CRON_INTERVAL_MINUTES doit être un nombre entier de minutes.") from error
    if interval <= 0:
        raise ValueError("CRON_INTERVAL_MINUTES doit être supérieur à zéro.")
    return interval


def run_scheduler(mock: bool = False, skip_other_pages: bool = False) -> int:
    interval_minutes = _get_interval_minutes()
    interval = timedelta(minutes=interval_minutes)
    interval_seconds = interval.total_seconds()
    logger.info(
        "Planificateur démarré à %s; intervalle actif : %s minute(s).",
        datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
        interval_minutes,
    )

    try:
        while True:
            cycle_started_clock = time.monotonic()
            cycle_started = datetime.now().astimezone()
            logger.info("Démarrage du pipeline à %s.", cycle_started.strftime("%Y-%m-%d %H:%M:%S %Z"))
            try:
                result = _run_pipeline(
                    mock=mock,
                    skip_other_pages=skip_other_pages,
                )
                if result.get("status") == "partial_failure":
                    logger.error("Pipeline terminé avec des échecs partiels; le prochain cycle reste planifié.")
                else:
                    logger.info("Pipeline terminé (statut=%s).", result.get("status", "inconnu"))
            except KeyboardInterrupt:
                raise
            except Exception:
                logger.exception("Échec du pipeline; le planificateur attendra le prochain cycle.")

            next_run_clock = cycle_started_clock + interval_seconds
            while next_run_clock <= time.monotonic():
                next_run_clock += interval_seconds
            wait_seconds = max(0, next_run_clock - time.monotonic())
            next_run = datetime.now().astimezone() + timedelta(seconds=wait_seconds)
            logger.info("Prochain passage prévu à %s.", next_run.strftime("%Y-%m-%d %H:%M:%S %Z"))
            time.sleep(wait_seconds)
    except KeyboardInterrupt:
        logger.info("Arrêt du planificateur demandé; fermeture propre.")
        return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lance périodiquement le pipeline Facebook.")
    parser.add_argument(
        "--blog",
        choices=BLOG_PROFILES,
        help="Profil à charger depuis .env.<blog> (prioritaire sur BLOG_ENV).",
    )
    parser.add_argument("--mock", action="store_true", help="Exécuter le pipeline sans appels externes.")
    parser.add_argument(
        "--skip-other-pages",
        action="store_true",
        help="Désactiver les publications sur les Pages secondaires.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        env_file = load_environment(args.blog, PROJECT_ROOT)
        settings = Settings()
        logger.info(
            "Configuration active : %s; Google Sheets : %s / %s",
            env_file.name if env_file else "variables système (aucun fichier .env)",
            settings.spreadsheet_id or "(non configuré)",
            settings.sheet_name or "(non configuré)",
        )
        if not args.mock:
            validate_startup_settings(settings, env_file)
        return run_scheduler(mock=args.mock, skip_other_pages=args.skip_other_pages)
    except (FileNotFoundError, ValueError) as error:
        logger.error("Configuration du planificateur invalide : %s", error)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
