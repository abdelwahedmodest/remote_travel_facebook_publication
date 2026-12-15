import json
import argparse
import os
from pathlib import Path
import requests
from modules.common import load_environment

PROJECT_ROOT = Path(__file__).resolve().parent


def fetch_all_pages(user_token: str, graph_version: str = "v22.0") -> list[dict[str, str]]:
    url = f"https://graph.facebook.com/{graph_version}/me/accounts"
    params = {
        "access_token": user_token,
        "fields": "id,name,access_token",
        "limit": 100,
    }
    pages: list[dict[str, str]] = []

    while url:
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("data", []):
            if item.get("id") and item.get("name") and item.get("access_token"):
                pages.append(
                    {
                        "id": str(item["id"]),
                        "name": str(item["name"]),
                        "access_token": str(item["access_token"]),
                    }
                )

        url = data.get("paging", {}).get("next")
        params = {}  # 'next' contient déjà les paramètres nécessaires

    return pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Récupère les Pages Facebook du profil actif.")
    parser.add_argument("--blog", help="Profil à charger depuis .env.<blog> (prioritaire sur BLOG_ENV).")
    args = parser.parse_args()
    env_file = load_environment(args.blog, PROJECT_ROOT)
    graph_version = os.getenv("FACEBOOK_USER_GRAPH_API_VERSION", os.getenv("FACEBOOK_GRAPH_API_VERSION", "v21.0"))
    output_file = Path(
        os.getenv("FACEBOOK_PAGES_OUTPUT_FILE", str(PROJECT_ROOT / "facebook_pages.json"))
    )
    user_token = os.getenv("FACEBOOK_USER_ACCESS_TOKEN")
    if not user_token:
        raise SystemExit(
            "FACEBOOK_USER_ACCESS_TOKEN doit être défini dans le fichier d'environnement actif."
        )

    all_pages = fetch_all_pages(user_token, graph_version)
    output_file.write_text(
        json.dumps(all_pages, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(
        f"{len(all_pages)} page(s) enregistrée(s) dans {output_file} "
        f"(profil={env_file.name if env_file else 'variables système'})."
    )