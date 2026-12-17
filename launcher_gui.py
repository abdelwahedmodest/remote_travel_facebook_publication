"""Interface graphique Tkinter pour configurer et lancer le projet."""

from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from dotenv import dotenv_values

from modules.common import BLOG_PROFILES


PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_FILE = PROJECT_ROOT / "gui_config.json"
PROMPT_TEMPLATE_DIR = PROJECT_ROOT / "prompts"
PYTHON_FILES = [
    "main.py",
    "scheduler.py",
    "modules/common.py",
    "modules/01_filter_sheets_rows.py",
    "modules/02_generate_facebook_post_gemini.py",
    "modules/03_get_unsplash_photo.py",
    "modules/04_download_unsplash_photo.py",
    "modules/05_publish_facebook_photo_post.py",
    "modules/06_publish_other_facebook_pages.py",
    "modules/07_update_sheets_row.py",
    "updatefacebookpages.py",
]

FIELD_DEFS = {
    "GOOGLE_SPREADSHEET_ID": ("Identifiant du tableur", "text", "", False),
    "GOOGLE_SHEET_NAME": ("Nom de l’onglet Sheets", "text", "Articles", False),
    "GOOGLE_SERVICE_ACCOUNT_FILE": ("Fichier JSON du compte de service", "file", "", False),
    "GOOGLE_OAUTH_CLIENT_ID": ("Client ID OAuth Google", "text", "", False),
    "GOOGLE_OAUTH_CLIENT_SECRET": ("Secret client OAuth Google", "secret", "", True),
    "GOOGLE_OAUTH_REFRESH_TOKEN": ("Jeton de rafraîchissement OAuth Google", "secret", "", True),
    "GOOGLE_OAUTH_TOKEN_URI": ("URL du jeton OAuth Google", "text", "https://oauth2.googleapis.com/token", False),
    "GOOGLE_SHEET_SHARED_COLUMN": ("Colonne Sheets du marqueur partagé", "text", "H", False),
    "GEMINI_API_KEY": ("Clé API Gemini", "secret", "", True),
    "GEMINI_MODEL": ("Modèle Gemini", "text", "gemini-3.5-flash-lite", False),
    "GEMINI_FALLBACK_MODELS": (
        "Modèles Gemini de secours (séparés par des virgules)",
        "text",
        "gemini-4-hydrogen,gemini-3.8-flash,gemini-3.6-flash,gemini-3.1-flash-lite",
        False,
    ),
    "GEMINI_MODELS": ("Chaîne Gemini complète (prioritaire)", "text", "", False),
    "UNSPLASH_ACCESS_KEY": ("Clé d’accès Unsplash", "secret", "", True),
    "UNSPLASH_QUERY_SUFFIX": ("Mots-clés Unsplash complémentaires", "text", "landscape", False),
    "UNSPLASH_ORIENTATION": ("Orientation Unsplash", "text", "landscape", False),
    "FACEBOOK_PAGE_ID": ("Identifiant de la Page principale", "text", "", False),
    "FACEBOOK_PAGE_ACCESS_TOKEN": ("Jeton d’accès de la Page principale", "secret", "", True),
    "FACEBOOK_GRAPH_API_VERSION": ("Version Graph API (publication)", "text", "v22.0", False),
    "FACEBOOK_OTHER_PAGES_DELAY_SECONDS": ("Pause entre Pages secondaires (secondes)", "number", "2", False),
    "FACEBOOK_TARGET_PAGE_IDS": ("IDs des Pages secondaires ciblées (virgules)", "text", "", False),
    "FACEBOOK_PAGES_FILE": ("Fichier JSON des Pages secondaires", "file", "", False),
    "CRON_INTERVAL_MINUTES": ("Intervalle du planificateur (minutes)", "number", "20", False),
    "FACEBOOK_USER_ACCESS_TOKEN": ("Jeton utilisateur Facebook", "secret", "", True),
    "FACEBOOK_USER_GRAPH_API_VERSION": ("Version Graph API (récupération des Pages)", "text", "v21.0", False),
    "FACEBOOK_PAGES_OUTPUT_FILE": ("Fichier JSON de sortie", "save_file", "", False),
}

TAB_FIELDS = {
    "main.py": [],
    "scheduler.py": ["CRON_INTERVAL_MINUTES"],
    "modules/common.py": [],
    "modules/01_filter_sheets_rows.py": [
        "GOOGLE_SPREADSHEET_ID",
        "GOOGLE_SHEET_NAME",
        "GOOGLE_SERVICE_ACCOUNT_FILE",
        "GOOGLE_OAUTH_CLIENT_ID",
        "GOOGLE_OAUTH_CLIENT_SECRET",
        "GOOGLE_OAUTH_REFRESH_TOKEN",
        "GOOGLE_OAUTH_TOKEN_URI",
    ],
    "modules/02_generate_facebook_post_gemini.py": [
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "GEMINI_FALLBACK_MODELS",
        "GEMINI_MODELS",
    ],
    "modules/03_get_unsplash_photo.py": [
        "UNSPLASH_ACCESS_KEY",
        "UNSPLASH_QUERY_SUFFIX",
        "UNSPLASH_ORIENTATION",
    ],
    "modules/04_download_unsplash_photo.py": [],
    "modules/05_publish_facebook_photo_post.py": [
        "FACEBOOK_PAGE_ID",
        "FACEBOOK_PAGE_ACCESS_TOKEN",
        "FACEBOOK_GRAPH_API_VERSION",
    ],
    "modules/06_publish_other_facebook_pages.py": [
        "FACEBOOK_GRAPH_API_VERSION",
        "FACEBOOK_OTHER_PAGES_DELAY_SECONDS",
        "FACEBOOK_TARGET_PAGE_IDS",
        "FACEBOOK_PAGES_FILE",
    ],
    "modules/07_update_sheets_row.py": ["GOOGLE_SHEET_SHARED_COLUMN"],
    "updatefacebookpages.py": [
        "FACEBOOK_USER_ACCESS_TOKEN",
        "FACEBOOK_USER_GRAPH_API_VERSION",
        "FACEBOOK_PAGES_OUTPUT_FILE",
    ],
}

TAB_HELP = {
    "main.py": (
        "Orchestrateur : enchaîne les étapes 01 à 07 dans l’ordre. "
        "Les options de lancement (mock et Pages secondaires) sont disponibles ci-dessus."
    ),
    "scheduler.py": "Lance le pipeline immédiatement puis à l’intervalle configuré.",
    "modules/common.py": (
        "Settings rassemble les variables d’environnement partagées. "
        "Les champs sont placés dans les onglets des étapes qui les utilisent."
    ),
    "modules/01_filter_sheets_rows.py": "Lit le tableur et sélectionne la première ligne admissible.",
    "modules/02_generate_facebook_post_gemini.py": (
        "Génère et valide le texte Facebook avec Gemini. GEMINI_MODELS remplace "
        "GEMINI_MODEL et GEMINI_FALLBACK_MODELS lorsqu’il est renseigné."
    ),
    "modules/03_get_unsplash_photo.py": "Recherche une image à partir du sujet et des mots-clés du profil.",
    "modules/04_download_unsplash_photo.py": (
        "Aucun paramètre utilisateur : l’URL et l’identifiant photo proviennent de l’étape 03."
    ),
    "modules/05_publish_facebook_photo_post.py": "Publie la photo et le texte sur la Page principale.",
    "modules/06_publish_other_facebook_pages.py": (
        "Publie sur les Pages secondaires trouvées dans le fichier JSON. "
        "Les jetons par Page restent dans ce fichier local."
    ),
    "modules/07_update_sheets_row.py": (
        "Réutilise le tableur et l’authentification configurés dans l’onglet étape 01."
    ),
    "updatefacebookpages.py": "Récupère les Pages accessibles et écrit leurs jetons dans un fichier JSON local.",
}

MODULE_SELECTORS = [
    ("01", "01 — Filtrage Sheets"),
    ("02", "02 — Génération Gemini"),
    ("03", "03 — Recherche Unsplash"),
    ("04", "04 — Téléchargement photo"),
    ("05", "05 — Publication principale"),
    ("06", "06 — Pages secondaires"),
    ("07", "07 — Mise à jour Sheets"),
]


class LauncherGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Publication Facebook — Lanceur")
        self.root.geometry("1020x900")
        self.root.minsize(820, 700)

        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.process: subprocess.Popen[str] | None = None
        self.process_thread: threading.Thread | None = None
        self.field_vars: dict[str, tk.StringVar] = {}
        self.field_defaults = self._load_initial_values()
        self.mock_var = tk.BooleanVar(value=True)
        self.skip_pages_var = tk.BooleanVar(value=False)
        selected_blog = os.environ.get("BLOG_ENV", "")
        self.blog_var = tk.StringVar(
            value=selected_blog if selected_blog in BLOG_PROFILES else "automation"
        )
        self.target_var = tk.StringVar(value="Pipeline")
        self.module_var = tk.StringVar(value=MODULE_SELECTORS[0][0])

        self._build_ui()
        self._load_saved_config()
        self._update_target_controls()
        self._load_default_prompt()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _load_initial_values(self) -> dict[str, str]:
        values: dict[str, str] = {}
        env_file = dotenv_values(PROJECT_ROOT / ".env")
        for key, (_label, _kind, default, _sensitive) in FIELD_DEFS.items():
            value = os.environ.get(key)
            if value is None:
                value = env_file.get(key)
            values[key] = str(value) if value is not None else default
        if not values["FACEBOOK_PAGES_FILE"]:
            values["FACEBOOK_PAGES_FILE"] = str(PROJECT_ROOT / "facebook_pages.json")
        if not values["FACEBOOK_PAGES_OUTPUT_FILE"]:
            values["FACEBOOK_PAGES_OUTPUT_FILE"] = str(PROJECT_ROOT / "facebook_pages.json")
        return values

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)
        top_frame = ttk.Frame(self.root)
        top_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        top_frame.columnconfigure(0, weight=1)
        controls = ttk.LabelFrame(top_frame, text="Exécution")
        controls.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        controls.columnconfigure(8, weight=1)

        ttk.Label(controls, text="Action :").grid(row=0, column=0, padx=(8, 4), pady=8)
        target_box = ttk.Combobox(
            controls,
            textvariable=self.target_var,
            values=("Pipeline", "Planificateur", "Tester un module (mock)", "Récupérer les Pages"),
            state="readonly",
            width=25,
        )
        target_box.grid(row=0, column=1, padx=4, pady=8)
        target_box.bind("<<ComboboxSelected>>", lambda _event: self._update_target_controls())

        ttk.Label(controls, text="Module :").grid(row=0, column=2, padx=(10, 4), pady=8)
        self.module_box = ttk.Combobox(
            controls,
            textvariable=self.module_var,
            values=[item[0] for item in MODULE_SELECTORS],
            state="readonly",
            width=6,
        )
        self.module_box.grid(row=0, column=3, padx=4, pady=8)
        ttk.Checkbutton(controls, text="Mode mock (sans effets externes)", variable=self.mock_var).grid(
            row=0, column=4, padx=10, pady=8
        )
        ttk.Checkbutton(controls, text="Ignorer les Pages secondaires", variable=self.skip_pages_var).grid(
            row=0, column=5, padx=8, pady=8
        )
        ttk.Label(controls, text="Profil :").grid(row=0, column=6, padx=(8, 4), pady=8)
        self.blog_box = ttk.Combobox(
            controls,
            textvariable=self.blog_var,
            values=BLOG_PROFILES,
            state="readonly",
            width=14,
        )
        self.blog_box.grid(row=0, column=7, sticky="w", padx=4, pady=8)
        ttk.Label(controls, text="(.env.<profil> prioritaire)").grid(
            row=0, column=8, sticky="w", padx=(2, 8), pady=8
        )
        self.blog_box.bind("<<ComboboxSelected>>", lambda _event: self._load_default_prompt())

        button_row = ttk.Frame(top_frame)
        button_row.grid(row=1, column=0, sticky="ew")
        self.run_button = ttk.Button(button_row, text="Lancer", command=self._start)
        self.run_button.pack(side="left", padx=(0, 6))
        self.stop_button = ttk.Button(button_row, text="Arrêter", command=self._stop, state="disabled")
        self.stop_button.pack(side="left", padx=6)
        ttk.Button(button_row, text="Sauvegarder la config", command=self._save_config).pack(side="left", padx=6)
        ttk.Button(button_row, text="Réinitialiser", command=self._reset_config).pack(side="left", padx=6)
        ttk.Button(button_row, text="Effacer les logs", command=self._clear_logs).pack(side="left", padx=6)
        self.status_var = tk.StringVar(value="Prêt")
        ttk.Label(button_row, textvariable=self.status_var).pack(side="right", padx=6)

        prompt_frame = ttk.LabelFrame(top_frame, text="Prompt Gemini")
        prompt_frame.grid(row=2, column=0, sticky="ew", pady=(5, 0))
        prompt_frame.columnconfigure(0, weight=1)
        prompt_toolbar = ttk.Frame(prompt_frame)
        prompt_toolbar.grid(row=0, column=0, sticky="ew", padx=6, pady=(5, 0))
        ttk.Button(
            prompt_toolbar,
            text="Réinitialiser le prompt",
            command=self._load_default_prompt,
        ).pack(side="right")
        self.prompt_text = ScrolledText(prompt_frame, wrap=tk.WORD, height=7)
        self.prompt_text.grid(row=1, column=0, sticky="ew", padx=6, pady=5)
        ttk.Label(
            prompt_frame,
            text=(
                "Contraintes obligatoires : 60 à 135 mots, exactement 3 points-clés (lignes « - »), "
                "3 hashtags sur la dernière ligne, sans URL ni Markdown. "
                "Placeholders disponibles : {title}, {angle} (ou {summary}), {blog_name}, {post_language}, "
                "{editorial_tone}, {min_post_words}, {max_post_words}, {target_post_words}."
            ),
            wraplength=950,
        ).grid(row=2, column=0, sticky="w", padx=8, pady=(0, 6))

        content = ttk.Panedwindow(self.root, orient=tk.VERTICAL)
        content.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        config_frame = ttk.Frame(content)
        logs_frame = ttk.LabelFrame(content, text="Journaux")
        content.add(config_frame, weight=3)
        content.add(logs_frame, weight=2)
        config_frame.columnconfigure(0, weight=1)
        config_frame.rowconfigure(0, weight=1)

        self.notebook = ttk.Notebook(config_frame)
        self.notebook.grid(row=0, column=0, sticky="nsew")
        for filename in PYTHON_FILES:
            tab = ttk.Frame(self.notebook)
            self.notebook.add(tab, text=Path(filename).name)
            self._build_tab(tab, filename)

        ttk.Label(
            logs_frame,
            text="Les clés et jetons ne sont pas enregistrés dans gui_config.json ; conservez-les dans .env.<blog>.",
        ).pack(anchor="w", padx=8, pady=(6, 2))
        self.log_text = ScrolledText(logs_frame, wrap=tk.WORD, state=tk.DISABLED, height=12)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=6, pady=(2, 6))

    def _load_default_prompt(self) -> None:
        prompt_path = PROMPT_TEMPLATE_DIR / f"facebook_post_{self.blog_var.get()}.txt"
        try:
            prompt = prompt_path.read_text(encoding="utf-8")
        except OSError as error:
            messagebox.showerror("Prompt introuvable", f"Impossible de lire {prompt_path.name} :\n{error}")
            return
        self.prompt_text.delete("1.0", tk.END)
        self.prompt_text.insert("1.0", prompt)

    def _build_tab(self, tab: ttk.Frame, filename: str) -> None:
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)
        canvas = tk.Canvas(tab, highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        body = ttk.Frame(canvas, padding=12)
        window_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window_id, width=event.width))
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text=TAB_HELP[filename], wraplength=760).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 10)
        )
        row = 1
        if filename == "main.py":
            ttk.Checkbutton(body, text="Mode mock", variable=self.mock_var).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=4
            )
            row += 1
            ttk.Checkbutton(body, text="Ignorer les Pages secondaires", variable=self.skip_pages_var).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=4
            )
            row += 1
            ttk.Label(
                body,
                text="Le mode mock est activé par défaut. Désactivez-le uniquement pour une publication réelle.",
                wraplength=760,
            ).grid(row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            row += 1
        if filename == "scheduler.py":
            ttk.Checkbutton(body, text="Mode mock", variable=self.mock_var).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=4
            )
            row += 1
            ttk.Checkbutton(body, text="Ignorer les Pages secondaires", variable=self.skip_pages_var).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=4
            )
            row += 1
            ttk.Label(body, text="Pour arrêter le planificateur, utilisez le bouton Arrêter.").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(8, 2)
            )
            row += 1

        for key in TAB_FIELDS[filename]:
            self._add_field(body, key, row)
            row += 1
        if filename == "modules/07_update_sheets_row.py":
            ttk.Label(body, text="Voir les identifiants Sheets et l’authentification dans l’onglet étape 01.").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=6
            )
        if filename == "modules/common.py":
            ttk.Label(
                body,
                text=(
                    "Valeurs centralisées : tableur et authentification Google, Page Facebook, "
                    "délai des Pages secondaires, version Graph API, Gemini et Unsplash."
                ),
                wraplength=760,
            ).grid(row=row, column=0, columnspan=3, sticky="w", pady=6)

    def _add_field(self, parent: ttk.Frame, key: str, row: int) -> None:
        label, kind, _default, _sensitive = FIELD_DEFS[key]
        if key not in self.field_vars:
            self.field_vars[key] = tk.StringVar(value=self.field_defaults[key])
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=5)

        if kind == "number":
            widget: tk.Widget = ttk.Entry(parent, textvariable=self.field_vars[key], width=34)
        elif kind in ("file", "save_file"):
            widget = ttk.Entry(parent, textvariable=self.field_vars[key], width=52)
        elif kind == "secret":
            widget = ttk.Entry(parent, textvariable=self.field_vars[key], show="*", width=52)
        else:
            widget = ttk.Entry(parent, textvariable=self.field_vars[key], width=52)
        widget.grid(row=row, column=1, sticky="ew", pady=5)
        if kind in ("file", "save_file"):
            ttk.Button(parent, text="Parcourir…", command=lambda: self._browse(key, kind)).grid(
                row=row, column=2, padx=(6, 0), pady=5
            )

    def _browse(self, key: str, kind: str) -> None:
        if kind == "save_file":
            selected = filedialog.asksaveasfilename(
                initialdir=PROJECT_ROOT,
                initialfile=Path(self.field_vars[key].get()).name or "facebook_pages.json",
                defaultextension=".json",
                filetypes=(("Fichiers JSON", "*.json"), ("Tous les fichiers", "*.*")),
            )
        else:
            selected = filedialog.askopenfilename(
                initialdir=PROJECT_ROOT,
                filetypes=(("Fichiers JSON", "*.json"), ("Tous les fichiers", "*.*")),
            )
        if selected:
            self.field_vars[key].set(selected)

    def _load_saved_config(self) -> None:
        if not CONFIG_FILE.exists():
            return
        try:
            with CONFIG_FILE.open(encoding="utf-8") as config_file:
                saved = json.load(config_file)
        except (OSError, json.JSONDecodeError) as error:
            messagebox.showwarning("Configuration ignorée", f"Impossible de lire {CONFIG_FILE.name} :\n{error}")
            return
        if not isinstance(saved, dict):
            messagebox.showwarning("Configuration ignorée", "Le fichier gui_config.json doit contenir un objet JSON.")
            return
        saved_fields = saved.get("fields", {})
        if isinstance(saved_fields, dict):
            for key, value in saved_fields.items():
                definition = FIELD_DEFS.get(key)
                if definition and not definition[3] and isinstance(value, str):
                    self.field_vars[key].set(value)
        if isinstance(saved.get("mock"), bool):
            self.mock_var.set(saved["mock"])
        if isinstance(saved.get("skip_other_pages"), bool):
            self.skip_pages_var.set(saved["skip_other_pages"])

    def _save_config(self) -> None:
        values = {
            key: variable.get()
            for key, variable in self.field_vars.items()
            if not FIELD_DEFS[key][3]
        }
        config = {
            "fields": values,
            "mock": self.mock_var.get(),
            "skip_other_pages": self.skip_pages_var.get(),
        }
        try:
            CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as error:
            messagebox.showerror("Sauvegarde impossible", f"Échec de sauvegarde :\n{error}")
            return
        self._log("Configuration sauvegardée (les champs secrets sont exclus).")
        self.status_var.set("Configuration sauvegardée")

    def _reset_config(self) -> None:
        if not messagebox.askyesno(
            "Réinitialiser",
            "Restaurer les valeurs de .env et les valeurs par défaut, puis supprimer la configuration sauvegardée ?",
        ):
            return
        for key, variable in self.field_vars.items():
            variable.set(self.field_defaults[key])
        self.mock_var.set(True)
        self.skip_pages_var.set(False)
        self._load_default_prompt()
        try:
            CONFIG_FILE.unlink(missing_ok=True)
        except OSError as error:
            messagebox.showerror("Réinitialisation incomplète", f"Impossible de supprimer gui_config.json :\n{error}")
            return
        self._log("Configuration réinitialisée.")
        self.status_var.set("Configuration réinitialisée")

    def _update_target_controls(self) -> None:
        target = self.target_var.get()
        self.module_box.configure(state="readonly" if target == "Tester un module (mock)" else "disabled")
        if target == "Tester un module (mock)":
            self.mock_var.set(True)

    def _validate_fields(self) -> bool:
        try:
            if int(self.field_vars["CRON_INTERVAL_MINUTES"].get()) <= 0:
                raise ValueError("L’intervalle du planificateur doit être supérieur à zéro.")
            if float(self.field_vars["FACEBOOK_OTHER_PAGES_DELAY_SECONDS"].get()) < 0:
                raise ValueError("Le délai des Pages secondaires ne peut pas être négatif.")
        except ValueError as error:
            messagebox.showerror("Valeur invalide", str(error))
            return False
        return True

    def _start(self) -> None:
        if self.process is not None:
            return
        if not self._validate_fields():
            return
        target = self.target_var.get()
        live_action = (target in ("Pipeline", "Planificateur") and not self.mock_var.get()) or (
            target == "Récupérer les Pages"
        )
        if live_action and not messagebox.askyesno(
            "Confirmer l’exécution réelle",
            "Cette action contactera des services externes. Le pipeline peut publier sur Facebook "
            "et modifier Google Sheets.\n\nContinuer ?",
        ):
            return

        script_args: list[str]
        if target == "Pipeline":
            script_args = [str(PROJECT_ROOT / "main.py")]
            custom_prompt = self.prompt_text.get("1.0", "end-1c")
            if custom_prompt.strip():
                script_args.append("--prompt-stdin")
            else:
                custom_prompt = ""
            if self.mock_var.get():
                script_args.append("--mock")
            if self.skip_pages_var.get():
                script_args.append("--skip-other-pages")
        elif target == "Planificateur":
            script_args = [str(PROJECT_ROOT / "scheduler.py")]
            if self.mock_var.get():
                script_args.append("--mock")
            if self.skip_pages_var.get():
                script_args.append("--skip-other-pages")
        elif target == "Tester un module (mock)":
            script_args = [
                str(PROJECT_ROOT / "main.py"),
                "--module",
                self.module_var.get(),
                "--mock",
            ]
        else:
            script_args = [str(PROJECT_ROOT / "updatefacebookpages.py")]
        if self.blog_var.get().strip():
            script_args.extend(("--blog", self.blog_var.get().strip()))

        environment = os.environ.copy()
        for key, variable in self.field_vars.items():
            environment[key] = variable.get()

        try:
            self.process = subprocess.Popen(
                [sys.executable, "-u"] + script_args,
                cwd=str(PROJECT_ROOT),
                env=environment,
                stdin=subprocess.PIPE if target == "Pipeline" and custom_prompt else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as error:
            self.process = None
            messagebox.showerror("Lancement impossible", f"Impossible de démarrer le script :\n{error}")
            return

        if target == "Pipeline" and custom_prompt and self.process.stdin is not None:
            try:
                self.process.stdin.write(custom_prompt)
                self.process.stdin.close()
            except OSError as error:
                if self.process.poll() is None:
                    self.process.terminate()
                self.process = None
                messagebox.showerror("Transmission impossible", f"Impossible de transmettre le prompt :\n{error}")
                return

        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status_var.set("En cours…")
        self._log(f"Démarrage : {Path(script_args[0]).name} {' '.join(script_args[1:])}".rstrip())
        self.process_thread = threading.Thread(target=self._read_process_output, daemon=True)
        self.process_thread.start()
        self.root.after(100, self._drain_events)

    def _read_process_output(self) -> None:
        process = self.process
        if process is None or process.stdout is None:
            return
        for line in process.stdout:
            self.events.put(("line", line.rstrip("\r\n")))
        self.events.put(("finished", process.wait()))

    def _drain_events(self) -> None:
        finished: int | None = None
        while True:
            try:
                event, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "line":
                self._log(str(payload))
            elif event == "finished":
                finished = int(payload)
        if finished is not None:
            self.process = None
            self.run_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.status_var.set(f"Terminé (code {finished})")
            self._log(f"Fin du processus — code de sortie : {finished}")
            return
        if self.process is not None:
            self.root.after(100, self._drain_events)

    def _stop(self) -> None:
        if self.process is None or self.process.poll() is not None:
            return
        self.status_var.set("Arrêt demandé…")
        self._log("Demande d’arrêt envoyée.")
        self.stop_button.configure(state="disabled")
        try:
            self.process.terminate()
        except OSError as error:
            self._log(f"Erreur lors de l’arrêt : {error}")
            return
        self.root.after(2000, self._kill_if_running)

    def _kill_if_running(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self._log("Le processus n’a pas terminé après l’arrêt ; fermeture forcée.")
            self.process.kill()

    def _log(self, message: str) -> None:
        timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _clear_logs(self) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _on_close(self) -> None:
        if self.process is not None and self.process.poll() is None:
            if not messagebox.askyesno("Quitter", "Un processus tourne. L’arrêter et quitter ?"):
                return
            self.process.terminate()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    LauncherGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
