"""Point d'entrée du scénario de publication Facebook automatisé."""

# Les annotations différées simplifient les types des résultats de pipeline.
from __future__ import annotations

# argparse fournit des commandes pour le pipeline et les tests individuels.
import argparse
# importlib charge les modules dont les noms commencent par un numéro.
import importlib
# json sérialise proprement les résultats des commandes de test.
import json
# sys transmet le code de sortie de l'orchestrateur au système.
import sys
# La configuration commune charge .env et gère le logger principal.
from modules.common import (
    BLOG_PROFILES,
    Settings,
    get_logger,
    load_environment,
    validate_startup_settings,
)

# Cette table garde l'ordre d'exécution visible et permet de cibler chaque étape par CLI.
MODULES = {
    "01": "modules.01_filter_sheets_rows",
    "02": "modules.02_generate_facebook_post_gemini",
    "03": "modules.03_get_unsplash_photo",
    "04": "modules.04_download_unsplash_photo",
    "05": "modules.05_publish_facebook_photo_post",
    "06": "modules.06_publish_other_facebook_pages",
    "07": "modules.07_update_sheets_row",
}
# Ce logger affiche la progression et les erreurs lisibles du scénario.
logger = get_logger("facebook_publication")


# Cette fonction accepte un numéro ou un nom de fichier et renvoie le numéro canonique.
def _resolve_module(selector: str) -> str:
    # Le numéro initial est extrait des sélecteurs tels que « 01 » ou « 01_filter... ».
    for number, module_path in MODULES.items():
        # Le nom court et le nom qualifié sont tous deux acceptés.
        if selector == number or selector == number.lstrip("0") or selector in module_path:
            # Le numéro canonique est utilisé pour les appels suivants.
            return number
    # Les sélecteurs inconnus produisent une erreur d'usage explicite.
    raise ValueError(f"Module inconnu : {selector}. Choisissez l'un des numéros 1 à 7.")


# Cette fonction importe un module numérique et retourne son objet Python.
def _load_module(number: str):
    # import_module accepte le nom de module construit depuis la table ci-dessus.
    return importlib.import_module(MODULES[number])


# Cette fonction crée les entrées mock appropriées pour le test isolé d'une étape.
def _mock_inputs(number: str) -> dict[str, object]:
    # La ligne fictive partagée représente une seule ligne conforme au filtre Google Sheets.
    row = {
        "Continent": "Europe",
        "Destination / geographic focus": "Destination de démonstration",
        "Editorial theme": "Découverte et conseils pratiques",
        "Article title": "Découvrir une nouvelle destination",
        "Suggested article angle": "Des idées accessibles pour préparer un séjour",
        "Status": "Publié",
        "Published URL": "https://example.com/destination",
        "PartageFB": "",
        "__ROW_NUMBER__": 2,
    }
    # Le texte fixe évite l'appel à Gemini lors d'un test individuel.
    post = (
        "Envie de découvrir une destination sous un nouvel angle ? ✨\n"
        "- ✔️ Des idées inspirantes pour préparer votre prochaine découverte\n"
        "- ✔️ Des conseils pratiques pour organiser un séjour à votre rythme\n"
        "- 👉 Des pistes utiles pour profiter pleinement de votre expérience\n"
        "Que vous prépariez une escapade ou rêviez déjà de nouveaux horizons, ce guide rassemble "
        "des informations concrètes pour choisir vos activités et organiser chaque étape sereinement.\n"
        "Laissez-vous inspirer et retrouvez tous les détails dans notre article !\n"
        "#Decouverte #Inspiration #Conseils"
    )
    # La photo mock correspond à la forme retournée par la recherche Unsplash.
    photo = {"id": "mock-photo-id", "urls.regular": "https://images.example.com/mock-landscape.jpg"}
    # Le fichier mock contient un petit binaire et le nom formaté par le blueprint.
    image_file = {"file_name": "mock-photo-id.jpg", "data": b"mock-image-data"}
    # Les entrées spécifiques évitent les appels réseau aux dépendances précédentes.
    inputs: dict[str, object] = {
        "01": {},
        "02": {"row": row},
        "03": {"row": row},
        "04": {"url": str(photo["urls.regular"]), "photo_id": str(photo["id"])},
        "05": {"generated_text": post, "published_url": str(row["Published URL"]), "photo_file": image_file},
        "06": {
            "generated_text": post,
            "published_url": str(row["Published URL"]),
            "photo_file": image_file,
        },
        "07": {"row_number": int(row["__ROW_NUMBER__"])},
    }
    # Le dictionnaire choisi correspond aux arguments de l'étape demandée.
    return inputs[number]


# Cette fonction exécute une seule étape avec des données mock ou ses dépendances configurées.
def run_module(selector: str, mock: bool = False) -> object:
    # Un module isolé s'exécute uniquement en mock pour éviter des effets de bord incomplets.
    if not mock:
        # La publication réelle doit passer par l'orchestrateur complet dans l'ordre attendu.
        raise ValueError("L'exécution isolée exige --mock; utilisez le pipeline complet pour un scénario réel.")
    # Le numéro est normalisé pour accepter aussi les noms de fichier.
    number = _resolve_module(selector)
    # Le module correspondant est chargé à la demande.
    module = _load_module(number)
    # Les paramètres et entrées communes sont associés aux fonctions de chaque étape.
    if number == "01":
        # L'étape 1 n'a pas de dépendance amont.
        return module.filter_rows(settings=Settings(), mock=mock)
    # L'étape 2 reçoit la ligne issue du module 1.
    if number == "02":
        # La ligne mockée évite de dépendre d'une feuille réelle.
        row = _mock_inputs(number)["row"]
        # Le texte est généré ou simulé selon le mode demandé.
        return module.generate_facebook_post(row=row, settings=Settings(), mock=mock)
    # L'étape 3 recherche une photo à partir de la destination de la ligne.
    if number == "03":
        # La ligne mockée est transmise au module.
        row = _mock_inputs(number)["row"]
        # La recherche suit le mode choisi.
        return module.get_unsplash_photo(row=row, settings=Settings(), mock=mock)
    # L'étape 4 télécharge la photo ou produit son binaire de test.
    if number == "04":
        # Les valeurs URL et identifiant proviennent du résultat Unsplash simulé.
        inputs = _mock_inputs(number)
        # La fonction de téléchargement traite la photo demandée.
        return module.download_unsplash_photo(
            url=str(inputs["url"]),
            photo_id=str(inputs["photo_id"]),
            mock=mock,
        )
    # L'étape 5 publie ou simule la création du post photo.
    if number == "05":
        # Les entrées de test incluent un texte, une URL et un fichier mock.
        inputs = _mock_inputs(number)
        # Cette fonction ne publie pas lorsque mock=True.
        return module.publish_facebook_photo_post(
            generated_text=str(inputs["generated_text"]),
            published_url=str(inputs["published_url"]),
            photo_file=inputs["photo_file"],
            settings=Settings(),
            mock=mock,
        )
    # L'étape 6 simule la publication sur les Pages secondaires.
    if number == "06":
        inputs = _mock_inputs(number)
        return module.publish_other_facebook_pages(
            generated_text=str(inputs["generated_text"]),
            published_url=str(inputs["published_url"]),
            photo_file=inputs["photo_file"],
            settings=Settings(),
            mock=mock,
        )
    # L'étape 7 marque la ligne mock ou réelle comme partagée.
    inputs = _mock_inputs(number)
    # La mise à jour Google est simulée si la commande est lancée avec --mock.
    return module.update_sheets_row(
        row_number=int(inputs["row_number"]),
        settings=Settings(),
        mock=mock,
    )


# Cette fonction enchaîne les étapes et diffère la mise à jour Sheets si une Page échoue.
def run_pipeline(
    mock: bool = False,
    pause_between_modules: bool = False,
    skip_other_pages: bool = False,
    custom_prompt: str | None = None,
    target_pages: str | None = None,
) -> dict[str, object]:
    # Les paramètres sont chargés une fois et partagés dans tout le pipeline.
    settings = Settings()
    # L'étape 1 sélectionne au plus une ligne admissible.
    rows = _load_module("01").filter_rows(settings=settings, mock=mock)
    # L'absence de contenu à traiter termine sans effectuer les autres appels.
    if not rows:
        # L'information est explicite et ne constitue pas un échec technique.
        logger.info("Aucune ligne à publier.")
        # Le résultat permet aux scripts appelants de distinguer ce cas d'une erreur.
        return {"status": "no_rows"}
    # La ligne retenue est réutilisée par les étapes Gemini, Unsplash et Google Sheets.
    row = rows[0]
    # Cette fonction de progression fournit une pause interactive facultative après chaque étape.
    def completed(number: str, label: str) -> None:
        # La progression est journalisée dans les modes mock et réel.
        logger.info("Étape %s terminée : %s", number, label)
        # La pause facilite les exécutions manuelles pas-à-pas.
        if pause_between_modules:
            # L'utilisateur peut inspecter l'étape avant de déclencher la suivante.
            input("Appuyez sur Entrée pour continuer...")
    # La sélection de la ligne est aussi marquée pour les exécutions pas-à-pas.
    completed("01", "ligne Sheets sélectionnée")
    # L'étape 2 génère et valide le contenu avant toute publication.
    generated_text = _load_module("02").generate_facebook_post(
        row,
        settings=settings,
        mock=mock,
        custom_prompt=custom_prompt,
    )
    # La progression confirme la génération du post.
    completed("02", "texte Facebook généré")
    # L'étape 3 choisit une photo correspondant à la destination.
    photo = _load_module("03").get_unsplash_photo(row, settings=settings, mock=mock)
    # La progression confirme le choix de l'image.
    completed("03", "photo Unsplash sélectionnée")
    # L'étape 4 télécharge l'image en mémoire sous le nom photo_id.jpg.
    image_file = _load_module("04").download_unsplash_photo(
        url=photo["urls.regular"],
        photo_id=photo["id"],
        mock=mock,
    )
    # La progression confirme le téléchargement.
    completed("04", "photo téléchargée")
    # L'étape 5 crée le post photo Facebook ou simule cette action.
    publication = _load_module("05").publish_facebook_photo_post(
        generated_text=generated_text,
        published_url=row["Published URL"],
        photo_file=image_file,
        settings=settings,
        mock=mock,
    )
    # La progression est annoncée avant toute écriture dans Google Sheets.
    completed("05", "photo publiée sur Facebook")
    if skip_other_pages:
        logger.info("Publication sur les Pages secondaires désactivée pour cette exécution.")
        other_publications: dict[str, object] = {
            "total": 0,
            "excluded": 0,
            "succeeded": [],
            "failed": [],
            "skipped": True,
        }
    else:
        other_publications = _load_module("06").publish_other_facebook_pages(
            generated_text=generated_text,
            published_url=row["Published URL"],
            photo_file=image_file,
            settings=settings,
            mock=mock,
            target_page_ids=target_pages,
        )
        completed("06", "publication sur les Pages secondaires traitée")
    if other_publications["failed"]:
        logger.error(
            "Google Sheets ne sera pas marqué comme publié : au moins une Page secondaire a échoué."
        )
        return {
            "status": "partial_failure",
            "row_number": row["__ROW_NUMBER__"],
            "photo_id": photo["id"],
            "facebook_post_id": publication["id"],
            "facebook_other_pages": other_publications,
            "sheet_update": "non effectué en raison d'échecs de publication",
        }
    # L'étape 7 n'est atteinte qu'après confirmation de toutes les publications activées.
    sheet_update = _load_module("07").update_sheets_row(
        row_number=int(row["__ROW_NUMBER__"]),
        settings=settings,
        mock=mock,
    )
    # La dernière progression confirme l'écriture du marqueur « oui ».
    completed("07", "colonne de suivi mise à jour")
    # Le résumé évite d'inclure le jeton, le binaire ou des valeurs inutiles.
    return {
        "status": "mock_completed" if mock else "completed",
        "row_number": row["__ROW_NUMBER__"],
        "photo_id": photo["id"],
        "facebook_post_id": publication["id"],
        "facebook_other_pages": other_publications,
        "sheet_update": sheet_update,
    }


# Cette fonction définit les options de commande du projet.
def _parse_args() -> argparse.Namespace:
    # L'analyseur documente les options utilisables depuis main.py et setup.sh.
    parser = argparse.ArgumentParser(description="Lance le pipeline de publication Facebook.")
    parser.add_argument(
        "--blog",
        choices=BLOG_PROFILES,
        help="Profil à charger depuis .env.<blog> (prioritaire sur BLOG_ENV).",
    )
    # Cette option permet de tester une étape par son numéro ou son nom de fichier.
    parser.add_argument("--module", help="Exécuter un module individuel (1 à 7 ou nom du fichier).")
    # Le mode mock remplace chaque appel externe et toute publication par des données locales.
    parser.add_argument("--mock", action="store_true", help="Tester sans appeler les API ni modifier les données.")
    # Cette option ajoute une pause entre les modules du pipeline complet.
    parser.add_argument("--step-by-step", action="store_true", help="Attendre Entrée entre les étapes du pipeline.")
    parser.add_argument(
        "--skip-other-pages",
        action="store_true",
        help="Désactiver la publication sur les Pages secondaires.",
    )
    parser.add_argument(
        "--target-pages",
        help="IDs des Pages secondaires à cibler, séparés par des virgules (vide = toutes).",
    )
    parser.add_argument(
        "--prompt-stdin",
        action="store_true",
        help="Lire le prompt Gemini personnalisé depuis l'entrée standard (pipeline complet uniquement).",
    )
    # L'analyseur convertit les arguments en attributs faciles à lire.
    return parser.parse_args()


# Cette fonction lance la commande demandée et expose les erreurs avec un code non nul.
def main() -> int:
    # Les options de la ligne de commande déterminent le parcours d'exécution.
    args = _parse_args()
    # Les appels de modules isolés renvoient leur sortie au format JSON pour le diagnostic.
    try:
        if args.prompt_stdin and args.module:
            raise ValueError("--prompt-stdin ne peut être utilisé qu'avec le pipeline complet.")
        custom_prompt = sys.stdin.read() if args.prompt_stdin else None
        # Le profil est chargé avant toute création de Settings ou exécution d'un module.
        env_file = load_environment(args.blog)
        settings = Settings()
        logger.info(
            "Configuration active : %s; Google Sheets : %s / %s",
            env_file.name if env_file else "variables système (aucun fichier .env)",
            settings.spreadsheet_id or "(non configuré)",
            settings.sheet_name or "(non configuré)",
        )
        if not args.mock:
            validate_startup_settings(settings, env_file)
        # Ce cas exécute une seule étape avec ses données mockées.
        if args.module:
            # L'exécution isolée refuse les effets de bord si --mock est absent.
            result = run_module(args.module, mock=args.mock)
            # Le JSON conserve les caractères français pour une lecture terminal agréable.
            print(json.dumps(result, ensure_ascii=True, indent=2, default=str))
            # Le code zéro signale une exécution réussie.
            return 0
        # Sans sélecteur de module, le scénario complet est exécuté.
        result = run_pipeline(
            mock=args.mock,
            pause_between_modules=args.step_by_step,
            skip_other_pages=args.skip_other_pages,
            custom_prompt=custom_prompt,
            target_pages=getattr(args, "target_pages", None),
        )
        # Le résumé indique l'état final sans afficher de secrets.
        print(json.dumps(result, ensure_ascii=True, indent=2, default=str))
        # Un échec secondaire est signalé sans interrompre les autres Pages.
        return 1 if result.get("status") == "partial_failure" else 0
    # Les erreurs sont journalisées avec leur trace et remontées à l'appelant par le code de sortie.
    except Exception as error:
        # L'exception explicite facilite le diagnostic sans masquer l'étape défaillante.
        logger.exception("Échec du scénario : %s", error)
        # Un code non nul permet aux scripts d'installation et tâches planifiées de détecter l'échec.
        return 1


# Ce garde-fou évite de lancer le scénario lors d'un simple import du fichier.
if __name__ == "__main__":
    # Le code de sortie de main est transmis au système d'exploitation.
    sys.exit(main())
