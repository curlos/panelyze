import re
import sys

import flet as ft
from panelyze import api_keys, storage
from panelyze.gui_classes import Nord
from panelyze.gui_classes.ProgressPanel import format_size
from panelyze.gui_classes.DropdownTextOptions import DropdownTextOptions
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
from panelyze.gui_classes.SettingsBase import SettingsBase
from panelyze.translate import (
    AUTOMATIC,
    AUTOMATIC_CHOICES,
    AUTOMATIC_FASTER,
    ENGINES,
    FONTS,
    MODEL_ORDER_JAPANESE_TO_ENGLISH,
    MODEL_ORDER_OTHER_PAIRS,
    OLLAMA_MODELS,
    TARGET_LANGUAGES,
    can_see_images,
    delete_ollama_model,
    format_gb,
    get_api_key,
    get_automatic_models_text,
    get_best_models,
    get_default_model,
    get_free_disk_gb,
    get_model_size_gb,
    get_models_used,
    get_ram_gb,
    is_pair_supported,
    is_too_big,
    list_installed_ollama_models,
    list_models,
)

ENGINE_DESCRIPTIONS = {
    # The choice already says it's free and on this computer (see "get_engine_descriptions" for a computer with little memory).
    "ollama": "",
    "gemini": "Has a free tier. Google may use what's sent to improve its products.",
    "chatgpt": "Paid per use.",
    "claude": "Paid per use (not part of a Claude Pro subscription).",
}


# The memory sizes the suggested Ollama models are grouped by (see "memory_gb" in OLLAMA_MODELS).
MEMORY_TIERS = (8, 16, 32)
# Shown under the Font list in the picked font.
FONT_SAMPLE = "HELLO, WORLD!"


class SettingsTranslate(SettingsBase):
    def __init__(self, page, parent_gui=None):
        super().__init__()
        self.page = page
        # For downloading and removing Ollama models: only one job at a time, shown in the Status view.
        self.parent_gui = parent_gui
        # While a download runs, "Manage Ollama models" shows a Cancel button.
        self.is_downloading = False

        self.model_dropdown = DropdownTextOptions(
            label="Model", options=[], value=None, on_change=self.handle_model_picked
        )
        self.api_key_textfield = ft.TextField(
            border_radius=0,
            label="API Key",
            border_color=Nord.BLUE,
            password=True,
            can_reveal_password=True,
            # Kept in the system's password store, not the settings file (see "api_keys.py").
            value=api_keys.read_saved_api_key(self.get_engine()),
            # Used as it's typed, and saved once it's typed in (saving on every key would ask the store each time).
            on_change=lambda e: api_keys.remember_api_key(
                self.get_engine(), (e.data or "").strip()
            ),
            on_blur=lambda e: self.handle_api_key_typed(),
            on_submit=lambda e: self.handle_api_key_typed(),
        )
        # Only Japanese pages have them (there's no From language: each page's is found when it's read).
        self.honorifics_checkbox = WrappingCheckbox(
            label="Keep Japanese honorifics on Japanese pages (-san, -chan, senpai)",
            value=bool(self.client_storage.get("translate_keep_honorifics")),
            on_change=lambda e: self.change_setting(
                "translate_keep_honorifics", e.data
            ),
            help_key="translate_keep_honorifics",
        )
        # The models that can see the page check who's speaking and fix reading mistakes from it. Without it, they're faster. Hidden for models that can't see images.
        self.send_page_image_checkbox = WrappingCheckbox(
            label="Send the page image (better translations, slower)",
            value=bool(self.client_storage.get("translate_send_page_image")),
            on_change=lambda e: self.change_setting(
                "translate_send_page_image", e.data
            ),
            help_key="translate_send_page_image",
        )
        self.manage_models_list = ft.Column(spacing=10)
        # The bundled fonts, so each can be shown in itself (Flet finds them in the "assets" folder).
        self.page.fonts = {
            **(self.page.fonts or {}),
            **{font: f"fonts/{file_name}" for font, file_name in FONTS.items()},
        }
        # A line of lettering in the picked font, in capitals like the lettering.
        self.font_sample = ft.Text(
            FONT_SAMPLE,
            font_family=self.client_storage.get("translate_font"),
            size=18,
            color=Nord.TEXT,
        )
        # Folded away: most people pick a model once.
        self.manage_models = ft.ExpansionTile(
            title=ft.Text("Manage Ollama models", color=Nord.TEXT, size=14),
            tile_padding=ft.padding.all(0),
            controls_padding=ft.padding.only(left=0, bottom=10),
            collapsed_icon_color=Nord.TEXT,
            icon_color=Nord.TEXT,
            controls=[self.manage_models_list],
            on_change=lambda e: self.refresh_manage_models(),
        )
        self.fill_model_dropdown()
        self.update_visibility()

        self.inner_content = [
            DropdownTextOptions(
                label="To",
                options=[
                    ft.dropdown.Option(key=key, text=text)
                    for key, text in TARGET_LANGUAGES.items()
                ],
                value=self.client_storage.get("translate_to"),
                on_change=self.handle_target_language_change,
            ),
            self.honorifics_checkbox,
            DropdownTextOptions(
                label="Translator",
                options=[
                    ft.dropdown.Option(key=key, text=text)
                    for key, text in ENGINES.items()
                ],
                value=self.get_engine(),
                on_change=self.handle_engine_change,
                descriptions=self.get_engine_descriptions(),
            ).with_description(),
            self.api_key_textfield,
            self.model_dropdown.with_description(),
            # A setting of the model (hidden for models that never see the page), then the occasional model downloads, then the lettering.
            self.send_page_image_checkbox,
            self.manage_models,
            DropdownTextOptions(
                label="Font",
                # Each font's name is written in that font.
                options=[
                    ft.dropdown.Option(
                        key=font,
                        text=font,
                        content=ft.Text(font, font_family=font, size=16),
                    )
                    for font in FONTS
                ],
                value=self.client_storage.get("translate_font"),
                on_change=self.handle_font_picked,
            ),
            self.font_sample,
            # A chapter already translated from the same pages with the same settings is kept (see "translate-info.json"), unless this is on.
            WrappingCheckbox(
                label="Translate again even if already translated",
                value=bool(self.client_storage.get("translate_again")),
                on_change=lambda e: self.change_setting("translate_again", e.data),
                help_key="translate_again",
            ),
        ]

        self.content = self.get_full_content()

    def handle_font_picked(self, event):
        self.change_setting("translate_font", event.data)
        self.font_sample.font_family = event.data
        self.font_sample.update()

    def get_engine_descriptions(self):
        descriptions = dict(ENGINE_DESCRIPTIONS)
        # A model that doesn't fit in memory runs very slowly or not at all.
        ram_gb = get_ram_gb()
        # Rounded, as it's shown: an 8 GB computer reports a bit less (e.g. 7.8 GB).
        if ram_gb is not None and round(ram_gb) < 8:
            # Too little for most free models: the cloud translators run on their own servers.
            descriptions["ollama"] = (
                f"This computer has {ram_gb:.0f} GB of RAM, so the free models may not run. "
                "Gemini (which has a free tier), ChatGPT or Claude can translate instead, with an API key."
            )
        elif ram_gb is not None and ram_gb < 15:
            descriptions["ollama"] = (
                f"This computer has {ram_gb:.0f} GB of RAM, so it may be slow."
            )
        return descriptions

    def get_ollama_model_text(self, model, ram_gb) -> tuple[str, bool]:
        """
        A suggested Ollama model as it's shown in the list (its name and the RAM it's made for, or why it can't be picked), and whether it can't be picked here (too big for this computer, or not for these languages). Download sizes and what's downloaded are in "Manage Ollama models". Flet shows a choice the same in the closed box, so this stays short.
        """
        info = OLLAMA_MODELS[model]
        too_big = is_too_big(get_model_size_gb(model), ram_gb)
        wrong_languages = not is_pair_supported(model, self.get_target_language())
        if too_big:
            return (
                f"{info['name']} (too big for this computer's {ram_gb:.0f} GB of RAM)",
                True,
            )
        if wrong_languages:
            return (
                f"{info['name']} (doesn't know {TARGET_LANGUAGES[self.get_target_language()]})",
                True,
            )
        return f"{info['name']} ({info['memory_gb']} GB RAM)", False

    @staticmethod
    def get_heading_option(key, text):
        # A heading in the list, which can't be picked.
        return ft.dropdown.Option(
            key=key,
            text=text,
            content=ft.Text(
                text, size=12, weight=ft.FontWeight.BOLD, color=Nord.ACCENT
            ),
            disabled=True,
        )

    def get_model_options(self):
        """
        The models to pick from, and a hint shown under the list. Ollama: Automatic (a model for each page), the recommended models for the target language, then the other suggested ones best first (greyed out when they clearly won't fit in this computer's memory, or don't know the target language), then any others installed. The others: the models the API key can use, or just the default one until a key is entered.
        """
        engine = self.get_engine()
        options, hint = [], ""
        if engine == "ollama":
            installed = list_installed_ollama_models() or {}
            ram_gb = get_ram_gb()
            target_language = self.get_target_language()
            target = TARGET_LANGUAGES[target_language]
            # Recommended: the ones Automatic picks from, the best for Japanese pages and for the others, for a 16 GB and for an 8 GB computer.
            recommended = []
            for japanese_pages in (True, False):
                picked = []
                for model in get_best_models(target_language, japanese_pages):
                    if OLLAMA_MODELS[model]["memory_gb"] not in [
                        OLLAMA_MODELS[other]["memory_gb"] for other in picked
                    ]:
                        picked.append(model)
                recommended += [model for model in picked if model not in recommended]
            order = (
                MODEL_ORDER_JAPANESE_TO_ENGLISH
                if target_language == "english"
                else MODEL_ORDER_OTHER_PAIRS
            )
            sections = (
                (
                    "heading-recommended",
                    f"RECOMMENDED FOR TRANSLATING INTO {target.upper()}",
                    recommended,
                ),
                (
                    "heading-other-models",
                    "OTHER MODELS",
                    [model for model in order if model not in recommended],
                ),
            )
            automatic_models = {
                choice: get_models_used(
                    {"model": choice, "target_language": target_language}
                )
                for choice in AUTOMATIC_CHOICES
            }
            for key, heading, models in sections:
                options.append(self.get_heading_option(key, heading))
                if key == "heading-recommended":
                    shown = [AUTOMATIC]
                    # The faster one only where it picks other models (on an 8 GB computer they're the same), or when it's the one picked.
                    if (
                        self.get_model() == AUTOMATIC_FASTER
                        or automatic_models[AUTOMATIC_FASTER]
                        != automatic_models[AUTOMATIC]
                    ):
                        shown.append(AUTOMATIC_FASTER)
                    for choice in shown:
                        # "Automatic (best quality, 16 GB RAM)": the RAM the bigger of the models it picks here is made for.
                        memory_gb = max(
                            OLLAMA_MODELS[model]["memory_gb"]
                            for model in automatic_models[choice]
                        )
                        quality = (
                            "fast" if choice == AUTOMATIC_FASTER else "best quality"
                        )
                        options.append(
                            ft.dropdown.Option(
                                key=choice,
                                text=f"Automatic ({quality}, {memory_gb} GB RAM)",
                            )
                        )
                # Best first, but the ones that can't be picked here (too big, or not for these languages) at the bottom of their section, greyed out.
                choices = [
                    (model, *self.get_ollama_model_text(model, ram_gb))
                    for model in models
                ]
                for model, text, disabled in sorted(
                    choices, key=lambda choice: choice[2]
                ):
                    # Flet draws a disabled choice like any other, so its text is greyed out by hand.
                    content = (
                        ft.Text(text, color=Nord.TEXT_MUTED, size=14)
                        if disabled
                        else None
                    )
                    options.append(
                        ft.dropdown.Option(
                            key=model, text=text, content=content, disabled=disabled
                        )
                    )
            others = [model for model in installed if model not in OLLAMA_MODELS]
            if others:
                options.append(
                    self.get_heading_option("heading-other", "OTHER INSTALLED MODELS")
                )
                options += [
                    ft.dropdown.Option(key=model, text=model) for model in others
                ]
            # The list says only how good Automatic is and the RAM it needs; the models it uses are said here.
            # Only which models it uses: Translate starts or installs Ollama and downloads them when it runs.
            if self.get_model() in AUTOMATIC_CHOICES:
                hint = (
                    f"{get_automatic_models_text(self.get_model(), target_language)}."
                )
            else:
                # A model the user downloaded with Ollama themselves.
                hint = OLLAMA_MODELS.get(self.get_model(), {}).get(
                    "about",
                    "Downloaded with Ollama outside Panelyze, so it hasn't been tested here.",
                )
                # The picked model translates every page; when it isn't a recommended one, say Automatic is usually better.
                if self.get_model() not in recommended:
                    hint = f"For translating into {target}, Automatic is usually better.\n{hint}"
        else:
            api_key = get_api_key(engine)
            available = list_models(engine, api_key)
            options = [
                ft.dropdown.Option(model)
                for model in available or [get_default_model(engine)]
            ]
            if not available:
                hint = (
                    "Enter your API key to see every model it can use."
                    if not api_key
                    else "Couldn't get the list of models: check the API key and the internet connection."
                )
        # The model picked before stays in the list, even if it isn't offered any more.
        if self.get_model() not in {option.key for option in options}:
            options.insert(0, ft.dropdown.Option(self.get_model()))
        # What's in brackets after a name (the RAM, "best quality") is grey: the name is what matters. Flet shows a choice the same in the open list and the closed box.
        for option in options:
            if option.disabled:
                continue
            match = re.fullmatch(
                r"(.*?)( \([^()]*\))?", option.text or option.key or ""
            )
            # Every text matches: the part in brackets is optional.
            assert match
            name, details = match.groups()
            if details:
                option.content = ft.Text(
                    spans=[
                        ft.TextSpan(name, ft.TextStyle(color=Nord.TEXT)),
                        ft.TextSpan(details, ft.TextStyle(color=Nord.TEXT_MUTED)),
                    ],
                    size=14,
                )
        return options, hint

    def fill_model_dropdown(self):
        options, hint = self.get_model_options()
        self.model_dropdown.options = options
        self.model_dropdown.value = self.get_model()
        self.model_dropdown.helper_text = hint

    def refresh_models(self):
        self.fill_model_dropdown()
        self.model_dropdown.update()

    def get_target_language(self):
        return self.client_storage.get("translate_to") or "english"

    def get_engine(self):
        return self.client_storage.get("translate_engine") or "ollama"

    def get_model(self):
        # Until one is picked: Automatic for Ollama (a model for each page), or the translator's default.
        return (self.client_storage.get("translate_models") or {}).get(
            self.get_engine()
        ) or get_default_model(self.get_engine())

    def save_model(self, model):
        models = dict(self.client_storage.get("translate_models") or {})
        models[self.get_engine()] = model
        self.client_storage.set("translate_models", models)

    def save_api_key(self, api_key):
        saved = api_keys.save_api_key(self.get_engine(), api_key)
        self.api_key_textfield.error_text = (
            None if saved else api_keys.STORE_FAILED_TEXT
        )

    def handle_api_key_typed(self):
        if api_keys.typed_names:
            self.api_key_textfield.error_text = (
                None if api_keys.save_typed_api_keys() else api_keys.STORE_FAILED_TEXT
            )
        self.api_key_textfield.update()
        # The model list is fetched again with the new key.
        self.refresh_models()

    def update_visibility(self):
        self.api_key_textfield.visible = self.get_engine() != "ollama"
        self.manage_models.visible = self.get_engine() == "ollama"
        # Models that can't see images (PLaMo, a text-only model installed in Ollama) never get the page.
        self.send_page_image_checkbox.visible = can_see_images(
            self.get_engine(), self.get_model()
        )
        # Automatic picks a model for each page: only the ones that can see get the image.
        self.send_page_image_checkbox.label_text.value = (
            "Send the page image to the models that can see it (better translations, slower)"
            if self.get_model() in AUTOMATIC_CHOICES
            else "Send the page image (better translations, slower)"
        )

    def handle_engine_change(self, e):
        self.change_setting("translate_engine", e.data)
        self.api_key_textfield.value = api_keys.read_saved_api_key(self.get_engine())
        self.api_key_textfield.error_text = None
        self.fill_model_dropdown()
        self.update_visibility()
        self.update()

    def handle_model_picked(self, e):
        # A heading in the list is never a model.
        if e.data.startswith("heading-"):
            return
        self.save_model(e.data)
        # The line under the list says what the new model is good and bad at.
        self.fill_model_dropdown()
        self.update_visibility()
        self.update()
        self.refresh_manage_models_if_open()

    def refresh_manage_models_if_open(self):
        # Only when it's on screen: it asks Ollama for the downloaded models.
        if self.manage_models.visible and self.manage_models_list.controls:
            self.refresh_manage_models()

    def use_recommended_model_for_new_languages(self):
        """
        After the target language changes, a model picked by hand for Ollama is dropped, so Automatic is used again (PLaMo picked for English would translate every page into Croatian, though it was only tested into English and can't see the page). A model picked after that stays until the language changes again. Either Automatic stays: it picks again for each language. The cloud translators' models don't depend on the languages.
        """
        models = dict(self.client_storage.get("translate_models") or {})
        if models.get("ollama") and models["ollama"] not in AUTOMATIC_CHOICES:
            models.pop("ollama")
            self.client_storage.set("translate_models", models)

    def handle_target_language_change(self, e):
        self.change_setting("translate_to", e.data)
        self.use_recommended_model_for_new_languages()
        # Automatic's models, and the ones that don't know the new language (e.g. PLaMo for Portuguese), change with it.
        self.update_visibility()
        self.fill_model_dropdown()
        self.update()
        self.refresh_manage_models_if_open()

    def refresh_manage_models(self):
        """
        Fill "Manage Ollama models": every suggested model grouped by the memory it needs, with its size, whether it's downloaded, and a Download or Uninstall button. Then any other downloaded models (Uninstall only).
        """
        installed = list_installed_ollama_models()
        if installed is None:
            self.manage_models_list.controls = self.get_ollama_not_running_controls()
            self.update()
            return
        ram_gb = get_ram_gb()
        # The model picked in the Model list stands out (with Automatic, the models it uses).
        self.selected_models = get_models_used(
            {"model": self.get_model(), "target_language": self.get_target_language()}
        )
        controls = []
        if self.is_downloading:
            controls.append(
                ft.TextButton(
                    "Cancel the download",
                    style=ft.ButtonStyle(color=Nord.RED_TEXT),
                    on_click=lambda e: storage.ollama_download_cancelled.set(),
                )
            )
        controls += [
            ft.Text(
                f"All free, and run on this computer. They're kept in your home folder, in .ollama/models. {format_gb(get_free_disk_gb())} free on this disk. Models you download yourself with Ollama (ollama pull) show up here too.",
                color=Nord.TEXT_MUTED,
                size=12,
            )
        ]
        for memory_gb in MEMORY_TIERS:
            controls.append(self.get_section_heading(f"For {memory_gb} GB RAM or more"))
            for model, info in OLLAMA_MODELS.items():
                if info["memory_gb"] == memory_gb:
                    controls.append(
                        self.get_manage_model_row(
                            model,
                            f"{info['name']} · {format_gb(get_model_size_gb(model))} on disk",
                            model in installed,
                            is_too_big(get_model_size_gb(model), ram_gb),
                        )
                    )
        others = [model for model in installed if model not in OLLAMA_MODELS]
        if others:
            controls.append(self.get_section_heading("Other downloaded models"))
            controls += [
                self.get_manage_model_row(
                    model,
                    f"{model} · {format_gb(installed[model])} on disk",
                    True,
                    False,
                )
                for model in others
            ]
        self.manage_models_list.controls = controls
        self.update()

    @staticmethod
    def get_section_heading(text):
        # Space above each group of models, so the groups don't run together.
        return ft.Container(
            ft.Text(text, color=Nord.TEXT, size=13, weight=ft.FontWeight.BOLD),
            margin=ft.margin.only(top=14),
        )

    def get_manage_model_row(self, model, text, is_installed, too_big):
        status = (
            "Downloaded"
            if is_installed
            else "Too big for this computer's RAM"
            if too_big
            else "Not downloaded"
        )
        is_selected = model in self.selected_models
        if is_selected:
            status += " · selected"
        # Nothing else can start while a model is downloaded or removed.
        busy = bool(self.parent_gui and self.parent_gui.is_job_running)
        if is_installed:
            button = ft.TextButton(
                "Uninstall",
                style=ft.ButtonStyle(color=Nord.TEXT_MUTED),
                disabled=busy,
                on_click=lambda e: self.ask_to_uninstall(model),
            )
        else:
            button = ft.TextButton(
                "Download",
                disabled=too_big or busy,
                on_click=lambda e: self.download_model(model),
            )
        return ft.Row(
            controls=[
                ft.Column(
                    [
                        ft.Text(
                            text,
                            color=Nord.ACCENT if is_selected else Nord.TEXT,
                            size=13,
                            weight=ft.FontWeight.BOLD if is_selected else None,
                        ),
                        ft.Text(status, color=Nord.TEXT_MUTED, size=12),
                    ],
                    spacing=0,
                    expand=True,
                ),
                button,
            ],
        )

    def ask_to_uninstall(self, model):
        """
        Removing a model means downloading it again to use it, so a dialog asks to be sure, with how much space it frees.
        """
        # Its name as the list shows it, and the space it takes (Ollama's own count of what's downloaded).
        name = OLLAMA_MODELS.get(model, {}).get("name", model)
        size_gb = (list_installed_ollama_models() or {}).get(model)
        frees = f"This frees {format_gb(size_gb)} of disk space. " if size_gb else ""
        page = self.page
        assert page, "Remove was clicked before the settings were on a page."

        def close(e=None):
            page.close(dialog)

        def remove(e=None):
            close()
            self.uninstall_model(model, name, size_gb)

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Remove {name}?"),
            content=ft.Text(f"{frees}Using it again means downloading it again."),
            actions=[
                ft.TextButton("Cancel", on_click=close),
                ft.TextButton(
                    "Remove", style=ft.ButtonStyle(color=Nord.RED_TEXT), on_click=remove
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.open(dialog)

    def uninstall_model(self, model, name, size_gb):
        def remove():
            delete_ollama_model(model)
            return f"Removed {name}. " + (
                f"{format_gb(size_gb)} of disk space freed."
                if size_gb
                else "Its disk space is free again."
            )

        self.run_model_job(f"Removing {name}...", remove)

    def get_ollama_not_running_controls(self):
        """
        Instead of the models when Ollama isn't running: a button that starts it, or installs it when it isn't installed (the same as Settings → Storage's).
        """
        from panelyze.ollama_setup import (
            INSTALLER_SIZES,
            can_install,
            get_install_question,
            find_ollama_app,
            is_ollama_installed,
        )

        is_installed = is_ollama_installed()
        # Only its app can be started: an "ollama" command alone (e.g. Homebrew's) is started by the user.
        can_start = find_ollama_app() is not None
        controls: list[ft.Control] = []
        if self.is_downloading:
            controls.append(
                ft.TextButton(
                    "Cancel the download",
                    style=ft.ButtonStyle(color=Nord.RED_TEXT),
                    on_click=lambda e: storage.ollama_download_cancelled.set(),
                )
            )
        if is_installed or not can_install():
            text = (
                "Ollama isn't running. It runs the free translators on this computer."
                + (
                    ""
                    if can_start or not is_installed
                    else " Start it yourself (ollama serve)."
                )
            )
        else:
            text = get_install_question()
        controls.append(ft.Text(text, color=Nord.TEXT_MUTED, size=12))
        if can_start or (not is_installed and can_install()):
            button_text = (
                "Start Ollama"
                if is_installed
                else f"Install Ollama ({format_size(INSTALLER_SIZES[sys.platform])})"
            )
            controls.append(
                ft.TextButton(
                    button_text,
                    disabled=self.is_downloading,
                    on_click=lambda e: self.start_or_install_ollama(is_installed),
                )
            )
        return controls

    def start_or_install_ollama(self, is_installed):
        def work():
            return "Ollama is running." if storage.start_or_install_ollama() else None

        self.run_model_job(
            "Starting Ollama..." if is_installed else "Installing Ollama...",
            work,
            is_download=not is_installed,
            # Ollama's installer is deleted when cancelled, unlike a model's download.
            cancelled_text="Cancelled.",
        )

    def download_model(self, model):
        name = OLLAMA_MODELS.get(model, {}).get("name", model)

        def download():
            # The same download as Settings → Storage's (progress, free space check, Cancel).
            finished = storage.download_ollama_model_with_progress(model)
            return f"Downloaded {name}." if finished else None

        self.run_model_job(
            f"Downloading {name} ({OLLAMA_MODELS.get(model, {}).get('size', '')})...",
            download,
            is_download=True,
        )

    def run_model_job(
        self,
        loading_text,
        work,
        is_download=False,
        cancelled_text="Download cancelled. What was downloaded is kept, so downloading it again carries on.",
    ):
        """
        Download or remove a model as a job: only when no other job runs, with its progress and result in the Status view (Cancel for a download is at the top of "Manage Ollama models"). "work" returns the result to show, or None if it was cancelled.
        """
        # The Translate tab always gives its settings the app (only some tests leave it out).
        parent_gui = self.parent_gui
        assert parent_gui, "A model job was started from settings without the app."
        if not parent_gui.try_to_start_job("Ollama model"):
            return
        terminal_output = parent_gui.terminal_output
        terminal_output.show_loading_text(loading_text)
        self.is_downloading = is_download
        # Shows the Cancel button, and turns the other buttons off while it runs.
        self.refresh_manage_models()
        try:
            result = work()
            if result:
                terminal_output.hide_loading_text(result)
            else:
                terminal_output.hide_loading_text(
                    cancelled_text,
                    success=False,
                    cancelled=True,
                )
        except Exception as error:
            terminal_output.hide_loading_text("Couldn't finish.", success=False)
            terminal_output.update_terminal_with_error_message(f"ERROR: {error}")
        finally:
            self.is_downloading = False
            parent_gui.set_job_running(False)
            self.refresh_manage_models()
            self.refresh_models()
