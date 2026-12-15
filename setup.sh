#!/usr/bin/env bash
# Interrompt le script au premier échec, variable non définie ou erreur de pipeline.
set -euo pipefail

# Le répertoire du projet est déterminé depuis l'emplacement du script.
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Le shell passe à la racine du projet pour toutes les opérations suivantes.
cd "$PROJECT_DIR"
# Python 3.15 n'est pas encore compatible avec toutes les dépendances natives du projet.
python_is_usable() {
    "$@" -c "import ensurepip, sys, venv; raise SystemExit(0 if (3, 10) <= sys.version_info[:2] < (3, 15) else 1)" >/dev/null 2>&1
}
# L'exécutable Python peut être imposé par la variable PYTHON.
PYTHON_CMD=()
if [[ -n "${PYTHON:-}" ]]; then
    # Un chemin explicite est conservé comme un seul argument, même s'il contient des espaces.
    PYTHON_CMD=("$PYTHON")
    if ! python_is_usable "${PYTHON_CMD[@]}"; then
        echo "Python 3.10 à 3.14 avec venv/ensurepip requis; choisissez-le avec PYTHON." >&2
        exit 1
    fi
else
    # Les interpréteurs nommés sont préférés, du plus récent supporté au plus ancien.
    for CANDIDATE in python3.14 python3.13 python3.12 python3.11 python3.10 python3 python python.exe; do
        if command -v "$CANDIDATE" >/dev/null 2>&1 && python_is_usable "$CANDIDATE"; then
            PYTHON_CMD=("$CANDIDATE")
            break
        fi
    done
    # Git Bash peut sélectionner une installation versionnée via le lanceur Windows.
    PYTHON_LAUNCHER=""
    if command -v py >/dev/null 2>&1; then
        PYTHON_LAUNCHER=py
    elif command -v py.exe >/dev/null 2>&1; then
        PYTHON_LAUNCHER=py.exe
    fi
    if [[ ${#PYTHON_CMD[@]} -eq 0 ]] && [[ -n "$PYTHON_LAUNCHER" ]]; then
        for VERSION in 3.14 3.13 3.12 3.11 3.10; do
            if python_is_usable "$PYTHON_LAUNCHER" "-$VERSION"; then
                PYTHON_CMD=("$PYTHON_LAUNCHER" "-$VERSION")
                break
            fi
        done
    fi
fi
# Une installation compatible avec les dépendances est nécessaire au projet.
if [[ ${#PYTHON_CMD[@]} -eq 0 ]]; then
    echo "Python 3.10 à 3.14 avec venv/ensurepip introuvable; installez-le ou définissez PYTHON." >&2
    exit 1
fi
# Le chemin Python de l'environnement tient compte des noms de dossiers POSIX et Windows.
VENV_PYTHON=""
# Un environnement POSIX existant est réutilisé uniquement si pip fonctionne.
if [[ -x ".venv/bin/python" ]] && python_is_usable ".venv/bin/python" && ".venv/bin/python" -m pip --version >/dev/null 2>&1; then
    # L'interpréteur Linux utilisable est retenu.
    VENV_PYTHON=".venv/bin/python"
# Un environnement Windows existant est également réutilisé s'il est opérationnel.
elif [[ -x ".venv/Scripts/python.exe" ]] && python_is_usable ".venv/Scripts/python.exe" && ".venv/Scripts/python.exe" -m pip --version >/dev/null 2>&1; then
    # L'interpréteur Windows utilisable est retenu.
    VENV_PYTHON=".venv/Scripts/python.exe"
fi
# Un environnement absent ou incomplet est recréé avec le Python compatible détecté.
if [[ -z "$VENV_PYTHON" ]]; then
    # L'option --clear remplace uniquement le dossier d'environnement virtuel du projet.
    "${PYTHON_CMD[@]}" -m venv --clear .venv
    # Le script retient l'interpréteur qui vient d'être créé.
    if [[ -x ".venv/bin/python" ]]; then
        # Le chemin POSIX est utilisé sur Linux ou WSL avec Python Linux.
        VENV_PYTHON=".venv/bin/python"
    elif [[ -x ".venv/Scripts/python.exe" ]]; then
        # Le chemin Windows est utilisé avec Git Bash ou WSL et Python Windows.
        VENV_PYTHON=".venv/Scripts/python.exe"
    fi
fi
# L'installation est arrêtée si l'environnement nouvellement créé reste inutilisable.
if [[ -z "$VENV_PYTHON" ]] || ! "$VENV_PYTHON" -m pip --version >/dev/null 2>&1; then
    # Cette erreur aide à distinguer un problème de Python d'un problème de dépendance.
    echo "Impossible de créer un environnement virtuel Python opérationnel." >&2
    # Le script retourne un statut d'échec explicite.
    exit 1
fi
# Les dépendances du projet sont installées avant toute commande d'exécution.
"$VENV_PYTHON" -m pip install -r requirements.txt
# L'extension native CFFI doit correspondre à la version de Python du venv.
if ! "$VENV_PYTHON" -c "import _cffi_backend, cryptography" >/dev/null 2>&1; then
    # Une installation incohérente peut laisser un binaire natif d'une autre version de Python.
    echo "Réparation des dépendances natives CFFI/cryptography pour ce venv..."
    # La réinstallation cible l'interpréteur du venv et récupère les wheels compatibles.
    "$VENV_PYTHON" -m pip install --force-reinstall --no-cache-dir cffi cryptography
fi
# Cette vérification finale interrompt le script si l'extension reste inutilisable.
"$VENV_PYTHON" -c "import _cffi_backend, cryptography"
# Les dépendances Gemini sont importées avant tout appel réel aux services externes.
"$VENV_PYTHON" -c "from google import genai; import pydantic, pydantic_core"
# Le premier argument choisit l'action à exécuter.
COMMAND="${1:-run}"
# Cette branche lance le scénario complet en mode connecté.
if [[ "$COMMAND" == "run" ]]; then
    exec "$VENV_PYTHON" main.py "${@:2}"
# Cette branche exécute un module isolé avec données mock pour éviter les effets de bord.
elif [[ "$COMMAND" == "test-module" ]]; then
    # Un sélecteur de module est requis pour cette commande.
    if [[ $# -lt 2 ]]; then
        echo "Usage : ./setup.sh test-module <numero_ou_nom>" >&2
        exit 2
    fi
    # Le module demandé est exécuté sans appel aux services externes.
    exec "$VENV_PYTHON" main.py --module "$2" --mock
# Cette branche exécute le pipeline entier sans publier ni modifier le tableur.
elif [[ "$COMMAND" == "mock" ]]; then
    exec "$VENV_PYTHON" main.py --mock "${@:2}"
# Cette branche affiche l'aide disponible.
elif [[ "$COMMAND" == "help" || "$COMMAND" == "--help" || "$COMMAND" == "-h" ]]; then
    echo "Usage : ./setup.sh [run|mock|test-module <numero_ou_nom>] [options main.py]"
    echo "  run                    Exécute le scénario réel (ex. run --blog travel)."
    echo "  mock                   Simule le pipeline complet hors ligne."
    echo "  test-module <sélecteur> Simule un module précis."
# Toute autre commande est rejetée avec l'usage attendu.
else
    echo "Commande inconnue : $COMMAND" >&2
    echo "Usage : ./setup.sh [run|mock|test-module <numero_ou_nom>] [options main.py]" >&2
    exit 2
fi
