import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from modules.common import (
    Settings,
    build_published_url,
    load_environment,
    validate_startup_settings,
)


class EnvironmentProfileTests(unittest.TestCase):
    def test_selected_profile_overrides_existing_environment_values(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.travel").write_text(
                "GOOGLE_SPREADSHEET_ID=travel-sheet\nBLOG_NAME=Travel\n",
                encoding="utf-8",
            )
            with patch.dict(
                os.environ,
                {"GOOGLE_SPREADSHEET_ID": "stale-sheet", "BLOG_NAME": "stale"},
                clear=True,
            ):
                selected = load_environment("travel", root)
                settings = Settings()

            self.assertEqual(selected, root / ".env.travel")
            self.assertEqual(settings.spreadsheet_id, "travel-sheet")
            self.assertEqual(settings.blog_name, "Travel")

    def test_missing_selected_profile_fails_instead_of_falling_back(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env").write_text("GOOGLE_SPREADSHEET_ID=default\n", encoding="utf-8")

            with self.assertRaisesRegex(FileNotFoundError, r"\.env\.travel"):
                load_environment("travel", root)

    def test_profile_selection_is_required_even_when_default_env_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env").write_text("GOOGLE_SPREADSHEET_ID=default\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(ValueError, "Profil de blog manquant"):
                    load_environment(project_root=root)

    def test_profile_name_cannot_escape_project_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "invalide"):
                load_environment("..\\outside", Path(directory))

    def test_system_profile_is_used_when_no_cli_profile_is_passed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.automation").write_text("BLOG_NAME=Automation\n", encoding="utf-8")
            with patch.dict(os.environ, {"BLOG_ENV": "automation"}, clear=True):
                selected = load_environment(project_root=root)
                self.assertEqual(os.environ["BLOG_ENV"], "automation")

            self.assertEqual(selected, root / ".env.automation")

    def test_required_settings_must_come_from_selected_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = root / ".env.travel"
            profile.write_text("GOOGLE_SPREADSHEET_ID=travel-sheet\n", encoding="utf-8")
            with patch.dict(os.environ, {"GOOGLE_SHEET_NAME": "stale-sheet"}, clear=True):
                selected = load_environment("travel", root)
                with self.assertRaisesRegex(ValueError, "GOOGLE_SHEET_NAME.*fichier d'environnement sélectionné"):
                    validate_startup_settings(Settings(), selected)

    def test_utm_parameters_preserve_existing_query_and_fragment(self):
        settings = Settings(
            utm_source="facebook",
            utm_medium="social",
            utm_campaign="travel",
        )

        self.assertEqual(
            build_published_url("https://example.com/article?ref=mail#details", settings),
            "https://example.com/article?ref=mail&utm_source=facebook&utm_medium=social"
            "&utm_campaign=travel#details",
        )

    def test_live_configuration_fails_fast_on_missing_sheet_settings(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "GOOGLE_SPREADSHEET_ID"):
                validate_startup_settings(Settings())


if __name__ == "__main__":
    unittest.main()
