from importlib import import_module
import unittest
from unittest.mock import patch

import requests

from modules.common import Settings

get_unsplash_photo = import_module("modules.03_get_unsplash_photo").get_unsplash_photo


class UnsplashPhotoTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            unsplash_access_key="test-key",
            unsplash_query_suffix="landscape",
        )
        self.row = {"Destination / geographic focus": "Côte d’Ivoire"}

    def test_normalizes_query_and_retries_with_a_generic_query_after_404(self):
        not_found = requests.Response()
        not_found.status_code = 404
        success = requests.Response()
        success.status_code = 200
        success._content = (
            b'{"id": "photo-123", "urls": {"regular": "https://images.example.com/photo.jpg"}}'
        )

        with patch("requests.get", side_effect=[not_found, success]) as get:
            photo = get_unsplash_photo(self.row, settings=self.settings)

        self.assertEqual(photo, {
            "id": "photo-123",
            "urls.regular": "https://images.example.com/photo.jpg",
        })
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["params"]["query"], "Cote d'Ivoire landscape")
        self.assertEqual(get.call_args_list[1].kwargs["params"]["query"], "Cote d'Ivoire")

    def test_raises_http_error_when_all_fallback_queries_return_404(self):
        not_found = requests.Response()
        not_found.status_code = 404

        with patch("requests.get", return_value=not_found) as get:
            with self.assertRaises(requests.HTTPError):
                get_unsplash_photo(self.row, settings=self.settings)

        self.assertEqual(get.call_count, 4)
        self.assertEqual(
            [call.kwargs["params"]["query"] for call in get.call_args_list],
            [
                "Cote d'Ivoire landscape",
                "Cote d'Ivoire",
                "travel landscape",
                "nature landscape",
            ],
        )

    def test_non_404_http_errors_are_not_retried(self):
        for status_code in (401, 403, 429, 500, 503):
            with self.subTest(status_code=status_code):
                error_response = requests.Response()
                error_response.status_code = status_code

                with patch("requests.get", return_value=error_response) as get:
                    with self.assertRaises(requests.HTTPError):
                        get_unsplash_photo(self.row, settings=self.settings)

                get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
