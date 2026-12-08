import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")
GRAPH_VERSION = os.getenv("FACEBOOK_USER_GRAPH_API_VERSION", "v21.0")
OUTPUT_FILE = Path(
    os.getenv("FACEBOOK_PAGES_OUTPUT_FILE", str(PROJECT_ROOT / "facebook_pages.json"))
)


def fetch_all_pages(user_token: str) -> list[dict[str, str]]:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/me/accounts"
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
    user_token = os.getenv("FACEBOOK_USER_ACCESS_TOKEN")
    if not user_token:
        raise SystemExit(
            "FACEBOOK_USER_ACCESS_TOKEN doit être défini dans .env ou l'environnement."
        )

    all_pages = fetch_all_pages(user_token)
    OUTPUT_FILE.write_text(
        json.dumps(all_pages, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"{len(all_pages)} page(s) enregistrée(s) dans {OUTPUT_FILE}")