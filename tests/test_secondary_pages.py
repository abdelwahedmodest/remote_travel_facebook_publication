from __future__ import annotations

import importlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules.common import Settings


secondary_module = importlib.import_module(
    "modules.06_publish_other_facebook_pages"
)


class SecondaryPagesTests(unittest.TestCase):
    def _publish(self, pages, settings, target_page_ids=None):
        with tempfile.TemporaryDirectory() as directory:
            pages_file = Path(directory) / "facebook_pages.json"
            pages_file.write_text(json.dumps(pages), encoding="utf-8")
            with patch.object(secondary_module, "PAGES_FILE", pages_file):
                return secondary_module.publish_other_facebook_pages(
                    generated_text="Texte de test",
                    published_url="https://example.com/article",
                    photo_file={"file_name": "photo.jpg", "data": b"image"},
                    settings=settings,
                    mock=True,
                    target_page_ids=target_page_ids,
                )

    def test_target_page_ids_limits_secondary_publication(self):
        pages = [
            {"id": "main", "name": "Page principale", "access_token": "token"},
            {"id": "secondary-a", "name": "Page A", "access_token": "token"},
            {"id": "secondary-b", "name": "Page B", "access_token": "token"},
        ]
        settings = Settings(
            facebook_page_id="main",
            facebook_other_pages_delay_seconds=0,
            facebook_excluded_page_ids="",
        )

        summary = self._publish(pages, settings, target_page_ids="secondary-a")

        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["excluded"], 1)
        self.assertEqual(summary["not_targeted"], 1)
        self.assertEqual([page["id"] for page in summary["succeeded"]], ["secondary-a"])
        self.assertEqual(summary["failed"], [])
        self.assertEqual(summary["missing_targets"], [])

    def test_secondary_page_failure_does_not_stop_other_pages(self):
        pages = [
            {"id": "broken", "name": "Page sans jeton"},
            {"id": "working", "name": "Page valide", "access_token": "token"},
        ]
        settings = Settings(
            facebook_page_id="main",
            facebook_other_pages_delay_seconds=0,
            facebook_excluded_page_ids="",
        )

        summary = self._publish(pages, settings)

        self.assertEqual([page["id"] for page in summary["succeeded"]], ["working"])
        self.assertEqual([page["id"] for page in summary["failed"]], ["broken"])
        self.assertIn("jeton", summary["failed"][0]["error"])

    def test_settings_target_page_ids_is_used_when_argument_is_absent(self):
        pages = [
            {"id": "secondary-a", "name": "Page A", "access_token": "token"},
            {"id": "secondary-b", "name": "Page B", "access_token": "token"},
        ]
        settings = Settings(
            facebook_page_id="main",
            facebook_other_pages_delay_seconds=0,
            facebook_excluded_page_ids="",
            facebook_target_page_ids="secondary-b",
        )

        summary = self._publish(pages, settings)

        self.assertEqual([page["id"] for page in summary["succeeded"]], ["secondary-b"])
        self.assertEqual(summary["not_targeted"], 1)


if __name__ == "__main__":
    unittest.main()
