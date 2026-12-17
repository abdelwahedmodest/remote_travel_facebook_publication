from importlib import import_module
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

    def test_diario24_profile_can_be_selected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.diario24").write_text(
                "BLOG_NAME=Diario Digital 24\n", encoding="utf-8"
            )
            with patch.dict(os.environ, {}, clear=True):
                selected = load_environment("diario24", root)
                self.assertEqual(selected, root / ".env.diario24")
                self.assertEqual(Settings().blog_name, "Diario Digital 24")

    def test_shared_column_defaults_to_h_and_accepts_j(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(Settings().sheet_shared_column, "H")
        with patch.dict(
            os.environ, {"GOOGLE_SHEET_SHARED_COLUMN": " j "}, clear=True
        ):
            self.assertEqual(Settings().sheet_shared_column, "J")

    def test_diario24_filter_reads_ten_column_sheet(self):
        module = import_module("modules.01_filter_sheets_rows")
        rows = [
            [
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
            ],
            [
                "2026-12-17",
                "friday",
                "Cultura",
                "Título uno",
                "slug-1",
                "https://example.com/1",
                "https://images.example/1.jpg",
                "gemini-3.6-flash",
                "published",
                "",
            ],
            [
                "2026-12-17",
                "friday",
                "Cultura",
                "Título dos",
                "slug-2",
                "https://example.com/2",
                "https://images.example/2.jpg",
                "gemini-3.6-flash",
                "published",
                "oui",
            ],
            [
                "2026-12-17",
                "friday",
                "Cultura",
                "Título tres",
                "slug-3",
                "",
                "https://images.example/3.jpg",
                "gemini-3.6-flash",
                "published",
                "",
            ],
            [
                "2026-12-17",
                "friday",
                "Cultura",
                "Título cuatro",
                "slug-4",
                "https://example.com/4",
                "https://images.example/4.jpg",
                "gemini-3.6-flash",
                "draft",
                "",
            ],
        ]

        candidates = module._diario24_candidates(rows)

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate["Article title"], "Título uno")
        self.assertEqual(candidate["Suggested article angle"], "Cultura")
        self.assertEqual(candidate["Destination / geographic focus"], "Cultura")
        self.assertEqual(candidate["Published URL"], "https://example.com/1")
        self.assertEqual(candidate["PartageFB"], "")
        self.assertEqual(candidate["__ROW_NUMBER__"], 2)

    def test_update_sheets_row_uses_configured_shared_column(self):
        module = import_module("modules.07_update_sheets_row")

        result = module.update_sheets_row(
            2, Settings(sheet_shared_column="J"), mock=True
        )

        self.assertEqual(result, {"row_number": 2, "column": "J", "value": "oui"})


if __name__ == "__main__":
    unittest.main()
