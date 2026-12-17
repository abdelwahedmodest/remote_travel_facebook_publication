from io import StringIO
import os
from importlib import import_module
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from google.genai import errors
import main as pipeline_main
from modules.common import Settings

gemini_module = import_module("modules.02_generate_facebook_post_gemini")


def english_post(word_count):
    post = (
        "Explore Portugal's coast and discover a fresh perspective on your next escape. 🌊\n"
        "Every village offers a new story, inviting you to slow down and enjoy the journey. ✨\n"
        "- ✔️ Find scenic coastal paths and peaceful places to pause\n"
        "- ✔️ Learn how local food brings each destination to life\n"
        "- 👉 Plan a relaxed itinerary with memorable stops along the way\n"
        "Read the complete article for practical inspiration and thoughtful ideas for your next trip. "
        "Make time for meaningful moments, explore at your own pace, and start planning a journey "
        "that feels truly yours. {padding}\n"
        "#PortugalTravel #CoastalEscape #TravelIdeas"
    )
    padding_count = word_count - len(post.replace("{padding}", "").split())
    if padding_count < 0:
        raise ValueError("The base English post exceeds the requested word count.")
    return post.replace("{padding}", " ".join(["today"] * padding_count)).strip()


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.called_models = []

    def generate_content(self, **kwargs):
        self.called_models.append(kwargs["model"])
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class GeminiFallbackTests(unittest.TestCase):
    def setUp(self):
        self.sdk = SimpleNamespace(errors=errors)

    def test_validate_post_accepts_115_word_english_post(self):
        post = english_post(115)

        self.assertEqual(len(post.split()), 115)
        self.assertEqual(gemini_module._validate_post(post), post)

    def test_validate_post_reports_words_above_the_maximum(self):
        with self.assertRaisesRegex(ValueError, r"trop long \(136 mots; maximum 135\)"):
            gemini_module._validate_post(english_post(136))

    def test_validate_post_accepts_the_maximum_word_count(self):
        post = english_post(135)

        self.assertEqual(len(post.split()), 135)
        self.assertEqual(gemini_module._validate_post(post), post)

    def test_user_prompt_uses_automation_template(self):
        settings = Settings(blog_name="Automaintenance")

        prompt = gemini_module._build_user_prompt(
            settings,
            "Prévenir les pannes de batterie",
            "Les gestes simples d'entretien",
            "automation",
        )

        self.assertIn("expert en mécanique et en entretien automobile", prompt)
        self.assertIn("Prévenir les pannes de batterie", prompt)
        self.assertIn("Les gestes simples d'entretien", prompt)

    def test_user_prompt_uses_travel_template(self):
        settings = Settings(blog_name="Travel", post_language="English")

        prompt = gemini_module._build_user_prompt(
            settings,
            "What Zanzibar Can Teach Us About Travel",
            "Everyday benefits of travel",
            "travel",
        )

        self.assertIn("same language as the article", prompt)
        self.assertIn("What Zanzibar Can Teach Us About Travel", prompt)
        self.assertIn("Everyday benefits of travel", prompt)

    def test_user_prompt_uses_diario24_template(self):
        settings = Settings(blog_name="Diario Digital 24")

        prompt = gemini_module._build_user_prompt(
            settings,
            "El auge de la autoedición en España",
            "Cultura",
            "diario24",
        )

        self.assertIn("publicación de Facebook", prompt)
        self.assertIn("El auge de la autoedición en España", prompt)
        self.assertIn("Enfoque editorial: Cultura", prompt)
        self.assertIn("español", prompt.lower())

    def test_custom_prompt_substitutes_article_and_profile_placeholders(self):
        settings = Settings(
            blog_name="Travel",
            post_language="English",
            editorial_tone="warm and practical",
        )

        prompt = gemini_module._build_user_prompt(
            settings,
            "A title {with braces}",
            "A useful angle",
            "travel",
            "Write for {blog_name} in {post_language}. Article: {title}. Angle: {angle}. "
            "Summary: {summary}. Limit: {max_post_words}. Keep literal {unknown} unchanged.",
        )

        self.assertEqual(
            prompt,
            "Write for Travel in English. Article: A title {with braces}. Angle: A useful angle. "
            "Summary: A useful angle. "
            "Limit: 135. Keep literal {unknown} unchanged.",
        )

    def test_empty_custom_prompt_uses_the_selected_blog_template(self):
        prompt = gemini_module._build_user_prompt(
            Settings(blog_name="Automaintenance"),
            "Un titre",
            "Un angle",
            "automation",
            " \n ",
        )

        self.assertIn("expert en mécanique et en entretien automobile", prompt)
        self.assertIn("Titre de l'article : Un titre", prompt)

    def test_generate_facebook_post_sends_custom_prompt_to_gemini(self):
        settings = Settings(gemini_api_key="test-key")
        custom_prompt = "Article {title}; summary {summary}; tone {editorial_tone}"

        with patch.object(
            gemini_module,
            "_generate_with_fallback",
            return_value=SimpleNamespace(text=english_post(115)),
        ) as generate:
            with patch.dict(os.environ, {"BLOG_ENV": "travel"}):
                result = gemini_module.generate_facebook_post(
                    {
                        "Article title": "A journey through Portugal",
                        "Suggested article angle": "Slow travel and local culture",
                    },
                    settings=settings,
                    custom_prompt=custom_prompt,
                )

        self.assertEqual(result, english_post(115))
        self.assertEqual(
            generate.call_args.args[2],
            "Article A journey through Portugal; summary Slow travel and local culture; tone "
            "informatif et engageant",
        )

    def test_user_prompt_falls_back_when_profile_is_missing(self):
        prompt = gemini_module._build_user_prompt(
            Settings(),
            "A sample article",
            "A sample angle",
        )

        self.assertIn("Rédige un post Facebook promotionnel", prompt)
        self.assertIn("A sample article", prompt)

    def test_main_reads_gui_prompt_from_stdin_and_passes_it_to_pipeline(self):
        custom_prompt = "Exact prompt content\n"
        args = SimpleNamespace(
            prompt_stdin=True,
            module=None,
            mock=True,
            blog="travel",
            step_by_step=False,
            skip_other_pages=False,
            target_pages=None,
        )

        with (
            patch.object(pipeline_main, "_parse_args", return_value=args),
            patch.object(pipeline_main, "load_environment", return_value=None),
            patch.object(pipeline_main, "run_pipeline", return_value={"status": "mock_completed"}) as run,
            patch.object(pipeline_main.sys, "stdin", StringIO(custom_prompt)),
            patch.object(pipeline_main.sys, "stdout", StringIO()),
        ):
            self.assertEqual(pipeline_main.main(), 0)

        run.assert_called_once_with(
            mock=True,
            pause_between_modules=False,
            skip_other_pages=False,
            custom_prompt=custom_prompt,
            target_pages=None,
        )

    def test_retry_prompt_includes_exact_validation_failure(self):
        valid_post = english_post(115)
        invalid_post = english_post(136)
        responses = [SimpleNamespace(text=invalid_post), SimpleNamespace(text=valid_post)]
        settings = Settings(gemini_api_key="test-key", post_language="English")

        with patch.object(
            gemini_module,
            "_generate_with_fallback",
            side_effect=responses,
        ) as generate:
            with patch.dict(os.environ, {"BLOG_ENV": "travel"}):
                result = gemini_module.generate_facebook_post(
                    {
                        "Article title": "A journey along Portugal's coast",
                        "Suggested article angle": "Slow travel and local culture",
                    },
                    settings=settings,
                )

        self.assertEqual(result, valid_post)
        first_call_prompt = generate.call_args_list[0].args[2]
        retry_prompt = generate.call_args_list[1].args[2]
        self.assertIn("Target length: 95 à 110 words", first_call_prompt)
        self.assertIn("trop long (136 mots; maximum 135)", retry_prompt)
        self.assertIn("Défaut exact détecté par le validateur", retry_prompt)

    def test_default_and_environment_model_order(self):
        with patch.dict(
            os.environ,
            {
                "GEMINI_MODELS": "  , ",
                "GEMINI_MODEL": "  ",
                "GEMINI_FALLBACK_MODELS": "",
            },
            clear=True,
        ):
            self.assertEqual(gemini_module._configured_models(), list(gemini_module.DEFAULT_MODELS))

        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(gemini_module._configured_models(), list(gemini_module.DEFAULT_MODELS))

        with patch.dict(
            os.environ,
            {
                "GEMINI_MODELS": "",
                "GEMINI_MODEL": "gemini-3.5-flash-lite",
                "GEMINI_FALLBACK_MODELS": (
                    "gemini-4-hydrogen,gemini-3.8-flash,"
                    "gemini-3.6-flash,gemini-3.1-flash-lite"
                ),
            },
        ):
            self.assertEqual(gemini_module._configured_models(), list(gemini_module.DEFAULT_MODELS))

        with patch.dict(
            os.environ,
            {
                "GEMINI_MODELS": "custom-primary, custom-fallback",
                "GEMINI_MODEL": "ignored",
            },
        ):
            self.assertEqual(
                gemini_module._configured_models(),
                ["custom-primary", "custom-fallback"],
            )

        with patch.dict(
            os.environ,
            {
                "GEMINI_MODELS": " custom-primary, , custom-fallback, custom-primary ",
                "GEMINI_MODEL": "ignored",
            },
            clear=True,
        ):
            self.assertEqual(
                gemini_module._configured_models(),
                ["custom-primary", "custom-fallback"],
            )

        with patch.dict(
            os.environ,
            {
                "GEMINI_MODELS": " ",
                "GEMINI_MODEL": " custom-primary ",
                "GEMINI_FALLBACK_MODELS": " custom-fallback, , custom-primary ",
            },
            clear=True,
        ):
            self.assertEqual(
                gemini_module._configured_models(),
                ["custom-primary", "custom-fallback"],
            )

        with patch.dict(
            os.environ,
            {
                "GEMINI_MODELS": "",
                "GEMINI_MODEL": "custom-primary",
                "GEMINI_FALLBACK_MODELS": "custom-fallback",
            },
        ):
            self.assertEqual(
                gemini_module._configured_models(),
                ["custom-primary", "custom-fallback"],
            )

    def test_temporary_server_and_rate_limit_errors_switch_models(self):
        expected = object()
        try:
            import httpx
        except ImportError:
            import httpx2 as httpx

        for error in (
            errors.ServerError(503, {}),
            errors.ClientError(429, {}),
            TimeoutError("request timed out"),
            httpx.TimeoutException("request timed out"),
        ):
            with self.subTest(error=error):
                client = SimpleNamespace(models=FakeModels([error, expected]))
                result = gemini_module._generate_with_fallback(
                    client,
                    None,
                    "prompt",
                    ["primary", "fallback"],
                    self.sdk,
                )
                self.assertIs(result, expected)
                self.assertEqual(client.models.called_models, ["primary", "fallback"])

    def test_daily_quota_models_are_not_retried_in_later_passes(self):
        daily_error = errors.ClientError(
            429,
            {
                "error": {
                    "code": 429,
                    "message": (
                        "Quota exceeded for metric: "
                        "generativelanguage.googleapis.com/generate_content_free_tier_requests, "
                        "description: Generate content requests per day limit exceeded on Free Tier. "
                        "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier, "
                        "retryDelay: 62317s"
                    ),
                    "status": "RESOURCE_EXHAUSTED",
                }
            },
        )
        client = SimpleNamespace(models=FakeModels([daily_error, daily_error]))

        with patch.object(gemini_module.time, "sleep") as sleep:
            with self.assertRaises(errors.ClientError):
                gemini_module._generate_with_fallback(
                    client,
                    None,
                    "prompt",
                    ["primary", "fallback"],
                    self.sdk,
                )

        self.assertEqual(client.models.called_models, ["primary", "fallback"])
        sleep.assert_not_called()

    def test_daily_quota_detection_uses_per_day_and_long_retry_delay(self):
        per_day = errors.ClientError(
            429,
            {"error": {"message": "RESOURCE_EXHAUSTED: requests per day limit exceeded"}},
        )
        long_delay = errors.ClientError(
            429, {"error": {"message": "RESOURCE_EXHAUSTED. retryDelay: 7200s"}}
        )
        short_delay = errors.ClientError(
            429, {"error": {"message": "RESOURCE_EXHAUSTED. retryDelay: 5s"}}
        )

        self.assertTrue(gemini_module._is_daily_quota_error(per_day))
        self.assertTrue(gemini_module._is_daily_quota_error(long_delay))
        self.assertFalse(gemini_module._is_daily_quota_error(short_delay))

    def test_exhausted_passes_use_progressive_delays_then_raise(self):
        client = SimpleNamespace(
            models=FakeModels([errors.ServerError(503, {})] * 3)
        )
        with patch.object(gemini_module.time, "sleep") as sleep:
            with self.assertRaises(errors.ServerError):
                gemini_module._generate_with_fallback(
                    client,
                    None,
                    "prompt",
                    ["only-model"],
                    self.sdk,
                )

        self.assertEqual(client.models.called_models, ["only-model"] * 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [5, 15])

    def test_non_temporary_client_error_is_not_retried(self):
        client = SimpleNamespace(
            models=FakeModels([errors.ClientError(400, {}), object()])
        )
        with self.assertRaises(errors.ClientError):
            gemini_module._generate_with_fallback(
                client,
                None,
                "prompt",
                ["primary", "fallback"],
                self.sdk,
            )
        self.assertEqual(client.models.called_models, ["primary"])


if __name__ == "__main__":
    unittest.main()
