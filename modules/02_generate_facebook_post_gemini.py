"""Génération du texte Facebook selon le profil éditorial avec Gemini."""

# Les annotations différées simplifient l'annotation du dictionnaire reçu.
from __future__ import annotations

# Le type Mapping accepte les dictionnaires issus de la feuille Google.
from typing import Mapping, Any
# Les expressions régulières valident les hashtags et les points clés.
import re
import os
import time
from pathlib import Path
# Les utilitaires communs fournissent la configuration, le logger et la validation.
from modules.common import Settings, get_logger, require_config_value

# Ce logger identifie les messages de génération de contenu.
logger = get_logger(__name__)
DEFAULT_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.1-flash-lite",
)
RETRY_DELAYS_SECONDS = (5, 15)
MAX_MODEL_PASSES = len(RETRY_DELAYS_SECONDS) + 1
MIN_POST_WORDS = 60
MAX_POST_WORDS = 135
TARGET_POST_WORDS = "95 à 110"
PROMPT_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "prompts"
PROMPT_PLACEHOLDER_PATTERN = re.compile(
    r"\{(blog_name|post_language|editorial_tone|min_post_words|max_post_words|target_post_words|title|angle|summary)\}"
)


# Cette fonction adapte les consignes à la langue, au blog et au ton du profil actif.
def _system_instruction(settings: Settings, blog_profile: str | None = None) -> str:
    blog_context = f" pour le blog « {settings.blog_name} »" if settings.blog_name else ""
    if blog_profile == "travel":
        language_instruction = "dans la même langue que l'article fourni, sans le traduire"
    elif blog_profile == "diario24":
        language_instruction = "en espagnol (español)"
    else:
        language_instruction = f"en {settings.post_language}"
    return f"""Tu es un expert en marketing digital et gestionnaire de communauté spécialisé dans la rédaction de publications Facebook engageantes {language_instruction}.
Ton objectif est de rédiger un post Facebook court, fluide et percutant qui donne envie aux lecteurs de cliquer sur le lien de l'article joint{blog_context}.
Adopte un ton éditorial {settings.editorial_tone}.

Règles strictes à respecter :
- Rédige uniquement {language_instruction}, dans un style naturel, clair et dynamique.
- N'utilise aucune syntaxe Markdown, sauf le préfixe exact "- " obligatoire pour les 3 points-clés. Pas d'astérisques **, de titres # ni de guillemets autour du post.
- N'inclus AUCUNE URL ni lien dans le texte (le lien sera ajouté séparément dans le champ du post Facebook).
- Structure le post en 4 parties :
  1. Une accroche en deux lignes, chacune formant une phrase complète et percutante, avec 1 emoji pertinent.
  2. Exactement 3 points-clés, chacun sur sa propre ligne. Chaque ligne commence littéralement par le préfixe exact "- " (tiret ASCII suivi d'une espace), puis un emoji (✔️ ou 👉) et le texte. Aucune autre ligne du post ne commence par "- ".
  3. Un appel à l'action clair invitant à lire l'article via le lien ci-dessous, suivi d'une phrase de conclusion.
  4. Exactement 3 hashtags pertinents en fin de post.
- Longueur totale : entre {MIN_POST_WORDS} et {MAX_POST_WORDS} mots; vise {TARGET_POST_WORDS} mots,
  quelle que soit la langue, y compris pour les articles en anglais.
- Pour atteindre la longueur cible, vise 20 à 24 mots pour l'accroche, 10 à 12 mots par point clé et 40 à 50 mots pour l'appel à l'action et la conclusion.
- Renvoie uniquement le texte final du post Facebook, sans introduction ni commentaire."""


# Cette fonction charge le template du profil, ou conserve le prompt historique sans profil.
def _build_user_prompt(
    settings: Settings,
    title: str,
    angle: str,
    blog_profile: str | None = None,
    custom_prompt: str | None = None,
) -> str:
    if custom_prompt is not None and custom_prompt.strip():
        template = custom_prompt
    elif blog_profile in {"automation", "travel", "diario24"}:
        template_path = PROMPT_TEMPLATE_DIR / f"facebook_post_{blog_profile}.txt"
        template = template_path.read_text(encoding="utf-8")
    else:
        blog_context = f"Blog : {settings.blog_name}\n" if settings.blog_name else ""
        return (
            "Rédige un post Facebook promotionnel pour cet article de blog :\n\n"
            f"{blog_context}"
            f"Langue : {settings.post_language}\n"
            f"Longueur cible : {TARGET_POST_WORDS} mots (limite absolue : {MIN_POST_WORDS} à "
            f"{MAX_POST_WORDS} mots), même si l'article est en anglais.\n"
            f"Ton éditorial : {settings.editorial_tone}\n"
            f"Titre de l'article : {title}\n"
            f"Angle éditorial : {angle}"
        )

    values = {
        "blog_name": settings.blog_name
        or {
            "automation": "Automaintenance",
            "travel": "Travel",
            "diario24": "Diario Digital 24",
        }.get(blog_profile or "", ""),
        "post_language": settings.post_language,
        "editorial_tone": settings.editorial_tone,
        "min_post_words": MIN_POST_WORDS,
        "max_post_words": MAX_POST_WORDS,
        "target_post_words": TARGET_POST_WORDS,
        "title": title,
        "angle": angle,
        "summary": angle,
    }
    return PROMPT_PLACEHOLDER_PATTERN.sub(lambda match: str(values[match.group(1)]), template)


# Cette fonction lit la chaîne de modèles avec priorité à la configuration explicite.
def _configured_models() -> list[str]:
    # GEMINI_MODELS remplace les variables de modèle individuel lorsqu'il est défini.
    configured_models = [
        model.strip()
        for model in os.getenv("GEMINI_MODELS", "").split(",")
        if model.strip()
    ]
    if configured_models:
        models = configured_models
    else:
        # Les valeurs par défaut préservent l'ordre demandé tout en autorisant une surcharge.
        primary = os.getenv("GEMINI_MODEL", "").strip()
        fallback_models = [
            model.strip()
            for model in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",")
            if model.strip()
        ]
        models = [primary or DEFAULT_MODELS[0]]
        models.extend(fallback_models or DEFAULT_MODELS[1:])
    # Les doublons n'entraînent pas d'appels répétés pendant une même passe.
    return list(dict.fromkeys(models))


_DAILY_QUOTA_MARKERS = (
    "perday",
    "per day",
    "requests per day",
    "daily quota",
    "generaterequestsperday",
)
_LONG_RETRY_DELAY_SECONDS = 300.0


def _is_daily_quota_error(error: Exception) -> bool:
    """Détecte un quota journalier épuisé, y compris un long retryDelay."""
    text = str(error)
    details = getattr(error, "details", None)
    if details is not None:
        text += "\n" + str(details)
    lowered = text.casefold()
    if any(marker in lowered for marker in _DAILY_QUOTA_MARKERS):
        return True
    retry_delay = re.search(r"retrydelay\D{0,16}(\d+(?:\.\d+)?)s", text, re.IGNORECASE)
    if retry_delay and float(retry_delay.group(1)) >= _LONG_RETRY_DELAY_SECONDS:
        return True
    human_delay = re.search(
        r"retry in\s+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?",
        text,
        re.IGNORECASE,
    )
    if human_delay and any(human_delay.groups()):
        hours, minutes, seconds = human_delay.groups()
        total = int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)
        return total >= _LONG_RETRY_DELAY_SECONDS
    return False


# Cette fonction applique les reprises uniquement aux erreurs Gemini temporaires.
def _generate_with_fallback(client: Any, config: Any, contents: str, models: list[str], genai: Any) -> Any:
    try:
        import httpx
    except ImportError:
        import httpx2 as httpx

    retryable_server_codes = {500, 502, 503, 504}
    last_error: Exception | None = None
    exhausted_models: set[str] = set()
    for pass_number in range(MAX_MODEL_PASSES):
        if all(model in exhausted_models for model in models):
            break
        for model_index, model in enumerate(models):
            if model in exhausted_models:
                continue
            next_candidates = [
                candidate
                for candidate in models[model_index + 1 :]
                if candidate not in exhausted_models
            ] or [
                candidate
                for candidate in models
                if candidate not in exhausted_models and candidate != model
            ] or [model]
            next_model = next_candidates[0]
            try:
                return client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
            except (
                genai.errors.ServerError,
                genai.errors.ClientError,
                TimeoutError,
                httpx.TimeoutException,
                httpx.TransportError,
            ) as error:
                if isinstance(error, genai.errors.ServerError):
                    retryable = error.code in retryable_server_codes
                elif isinstance(error, genai.errors.ClientError):
                    retryable = error.code == 429
                else:
                    retryable = True
                if not retryable:
                    raise
                last_error = error
                if (
                    isinstance(error, genai.errors.ClientError)
                    and error.code == 429
                    and _is_daily_quota_error(error)
                ):
                    exhausted_models.add(model)
                    logger.warning(
                        "Quota journalier Gemini épuisé pour %s; modèle abandonné sans "
                        "nouvelles tentatives (%s).",
                        model,
                        error,
                    )
                    continue
                logger.warning(
                    "Modèle Gemini %s temporairement indisponible (%s); test du modèle suivant : %s",
                    model,
                    error,
                    next_model,
                )
        if pass_number < MAX_MODEL_PASSES - 1:
            remaining = [model for model in models if model not in exhausted_models]
            if not remaining:
                logger.error("Tous les modèles Gemini sont épuisés; arrêt des reprises.")
                break
            delay = RETRY_DELAYS_SECONDS[pass_number]
            logger.warning(
                "Tous les modèles Gemini ont échoué; nouvelle passe dans %s secondes "
                "avec %s modèle(s).",
                delay,
                len(remaining),
            )
            time.sleep(delay)
    if last_error is None:
        raise RuntimeError("Aucun modèle Gemini n'est configuré.")
    raise last_error


# Cette fonction vérifie les contraintes minimales avant de transmettre le texte à Facebook.
def _validate_post(text: str) -> str:
    # Les espaces de début et de fin ne doivent pas apparaître dans le texte publié.
    post = text.strip()
    # Le nombre de mots est évalué sur les espaces afin de respecter la limite du blueprint.
    word_count = len(post.split())
    # Les hashtags sont comptés sous la forme habituelle d'un mot commençant par #.
    hashtags = re.findall(r"(?<!\w)#[\w-]+", post)
    # Le contrôle d'URL empêche un lien intégré au texte de Gemini.
    has_url = "http://" in post.lower() or "https://" in post.lower() or "www." in post.lower()
    # Les points-clés doivent être les seules lignes en tiret et contenir du texte.
    key_point_lines = [line for line in post.splitlines() if line.startswith("- ")]
    key_points = [line for line in key_point_lines if line[2:].strip()]
    # La dernière ligne doit être composée exactement des trois hashtags.
    hashtags_at_end = bool(
        post.splitlines()
        and re.fullmatch(r"#[\w-]+\s+#[\w-]+\s+#[\w-]+", post.splitlines()[-1])
    )
    # Les marqueurs Markdown les plus fréquents sont interdits dans le texte généré.
    has_markdown = "**" in post or "```" in post
    if word_count < MIN_POST_WORDS:
        word_count_status = f"trop court ({word_count} mots; minimum {MIN_POST_WORDS})"
    elif word_count > MAX_POST_WORDS:
        word_count_status = f"trop long ({word_count} mots; maximum {MAX_POST_WORDS})"
    else:
        word_count_status = f"conforme ({word_count} mots)"
    # Ces conditions bloquent un résultat qui violerait les consignes de publication.
    if (
        not MIN_POST_WORDS <= word_count <= MAX_POST_WORDS
        or len(hashtags) != 3
        or len(key_point_lines) != 3
        or len(key_points) != 3
        or not hashtags_at_end
        or has_url
        or has_markdown
    ):
        # Cette erreur explicite évite de publier un texte hors contraintes.
        raise ValueError(
            f"Le texte Gemini ne respecte pas les contraintes "
            f"(longueur={word_count_status}, "
            f"hashtags={len(hashtags)}, points-clés={len(key_points)} "
            f"(lignes={len(key_point_lines)}), "
            f"hashtags-en-fin={'oui' if hashtags_at_end else 'non'}, "
            f"URL={'oui' if has_url else 'non'}, Markdown={'oui' if has_markdown else 'non'}). "
            f"La longueur doit être comprise entre {MIN_POST_WORDS} et {MAX_POST_WORDS} mots."
        )
    # Le texte validé est renvoyé à l'orchestrateur.
    return post


# Cette fonction demande à Gemini un post basé sur le titre D et l'angle éditorial E.
def generate_facebook_post(
    row: Mapping[str, Any],
    settings: Settings | None = None,
    mock: bool = False,
    custom_prompt: str | None = None,
) -> str:
    # Ce logger indique l'article utilisé pour la génération.
    logger.info("Génération du post pour : %s", row.get("Article title", "(titre absent)"))
    # Cette branche renvoie un texte local de test qui respecte les contraintes attendues.
    if mock:
        # Le contenu fixe évite toute requête Gemini lors d'un test mocké.
        return _validate_post(
            "Envie de découvrir une destination sous un nouvel angle ? ✨\n"
            "- ✔️ Des idées inspirantes pour préparer votre prochaine découverte\n"
            "- ✔️ Des conseils pratiques pour organiser un séjour à votre rythme\n"
            "- 👉 Des pistes utiles pour profiter pleinement de votre expérience\n"
            "Que vous prépariez une escapade ou rêviez déjà de nouveaux horizons, ce guide rassemble "
            "des informations concrètes pour choisir vos activités et organiser chaque étape sereinement.\n"
            "Laissez-vous inspirer et retrouvez tous les détails dans notre article !\n"
            "#Decouverte #Inspiration #Conseils"
        )
    # Les paramètres par défaut sont chargés depuis .env pour un appel réel.
    settings = settings or Settings()
    # La clé est vérifiée avant tout envoi de contenu à Gemini.
    api_key = require_config_value(settings.gemini_api_key, "GEMINI_API_KEY")
    # Le titre provient de la colonne D (index 3 dans le blueprint).
    title = str(row.get("Article title", "")).strip()
    # L'angle éditorial provient de la colonne E (index 4 dans le blueprint).
    angle = str(row.get("Suggested article angle", "")).strip()
    # Des entrées absentes rendraient la génération imprécise et sont donc refusées.
    if not title or not angle:
        # Cette erreur précise les deux champs nécessaires à Gemini.
        raise ValueError("Le titre de l'article et son angle éditorial sont obligatoires.")
    # Le profil est défini par load_environment; sans lui, le prompt générique reste utilisable.
    blog_profile = os.getenv("BLOG_ENV", "").strip().lower() or None
    prompt = _build_user_prompt(settings, title, angle, blog_profile, custom_prompt)
    # Le client officiel Gemini est importé seulement pour les appels réels.
    from google import genai
    # La liste est résolue une fois pour garder le même ordre pendant toute la génération.
    models = _configured_models()
    # Le client limite à 60 secondes la durée d'une requête bloquée.
    client = genai.Client(
        api_key=api_key,
        http_options=genai.types.HttpOptions(timeout=60_000),
    )
    # La configuration transmet l'instruction système et demande une réponse textuelle.
    config = genai.types.GenerateContentConfig(
        system_instruction=_system_instruction(settings, blog_profile),
        response_mime_type="text/plain",
    )
    # Les modèles configurés sont testés dans l'ordre en cas d'erreur temporaire.
    response = _generate_with_fallback(client, config, prompt, models, genai)
    # Une réponse vide est signalée au lieu de créer un post incomplet.
    if not response.text:
        # Cette erreur empêche de poursuivre avec une génération vide.
        raise RuntimeError("Gemini n'a renvoyé aucun texte.")
    # Le contenu généré doit respecter les contraintes avant de continuer le pipeline.
    try:
        return _validate_post(response.text)
    except ValueError as validation_error:
        # Une seule correction est demandée pour éviter de poursuivre avec un texte invalide.
        logger.warning("Réponse Gemini hors contraintes; nouvelle tentative : %s", validation_error)
        retry_response = _generate_with_fallback(
            client,
            config,
            (
                f"{prompt}\n\n"
                f"Défaut exact détecté par le validateur, à corriger en priorité : {validation_error}\n"
                "Réécris entièrement le brouillon ci-dessous en corrigeant ce défaut et en "
                "respectant toutes les règles. Vise "
                f"{TARGET_POST_WORDS} mots (sans dépasser {MAX_POST_WORDS}), avec une accroche "
                "complète sur deux lignes, exactement "
                "trois points-clés au format demandé, un appel à l'action suivi d'une phrase de conclusion et "
                "trois hashtags à la fin. N'ajoute aucun fait absent du titre ou de l'angle.\n\n"
                f"Brouillon à corriger :\n{response.text}"
            ),
            models,
            genai,
        )
        if not retry_response.text:
            raise RuntimeError("Gemini n'a renvoyé aucun texte lors de la correction.")
        return _validate_post(retry_response.text)
