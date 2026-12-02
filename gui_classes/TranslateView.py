import os
from gui_classes.JobView import JobView
from gui_classes.ProgressPanel import report_progress
from gui_classes.SettingsTranslate import SettingsTranslate
from default_settings import DEFAULT_SETTINGS
from ollama_gpu import make_ollama_use_the_graphics_card
from ollama_setup import make_sure_ollama_runs
from storage import get_hugging_face_cache
from translate import (
    OLLAMA_MODELS,
    check_engine_ready,
    format_gb,
    get_model_size_gb,
    download_ollama_model,
    free_translate_models,
    get_api_key,
    get_default_model,
    get_models_used,
    get_page_model,
    get_usage_text,
    list_installed_ollama_models,
    get_missing_reading_models_size,
    reset_cloud_usage,
    translate_chapter,
    unload_ollama_models,
)
from utils import (
    DownloadCancelled,
    check_free_space,
    get_last_directory,
    get_relative_output_path,
    pluralize,
    save_folder_as_cbz,
)


def get_translate_settings(storage):
    """
    What "translate_chapter" needs, from the Translate tab's saved settings.
    """

    def get(key):
        value = storage.get(key)
        return DEFAULT_SETTINGS[key] if value is None or value == "" else value

    engine = get("translate_engine")
    return {
        "engine": engine,
        "model": (get("translate_models") or {}).get(engine)
        or get_default_model(engine),
        "api_key": get_api_key(engine, (get("translate_api_keys") or {}).get(engine)),
        # No From language: each page's is found when it's read.
        "target_language": get("translate_to"),
        "keep_honorifics": get("translate_keep_honorifics"),
        "font": get("translate_font"),
        "send_page_image": get("translate_send_page_image"),
    }


class TranslateView(JobView):
    submit_text = "Translate"
    loading_text = "Translating..."
    finished_text = "Translation finished!"
    failed_text = "Translation failed."
    next_view_names = ("MagiPanelByPanelView", "UpscaleImagesView", "ImagesToVideoView")
    open_output_directory_when_finished = True
    cancel_message = "Cancelling after the page being translated..."

    def __init__(self, parent_gui):
        # While the model is downloaded before translating (see "download_model_if_needed").
        self.is_downloading_model = False
        super().__init__(
            parent_gui,
            settings_container=SettingsTranslate(parent_gui.page, parent_gui),
            output_setting_key="output_directory_translate",
        )

    def get_next_tab_input_directory(self, input_directory, output_directory):
        return os.path.join(output_directory, get_last_directory(input_directory))

    def get_finished_text(self, chapter_count):
        # With a cloud translator: what the whole job used (an estimate: the account's usage page has the exact amount).
        usage = get_usage_text()
        used = (
            f" Used {usage} (an estimate: your account's usage page has the exact amount)."
            if usage
            else ""
        )
        if not self.skipped_pages:
            return self.finished_text + used
        listed = ", ".join(self.skipped_pages[:5]) + (
            ", ..." if len(self.skipped_pages) > 5 else ""
        )
        return f"Translation finished, but {pluralize(len(self.skipped_pages), 'page')} couldn't be translated and {'was kept as it was' if len(self.skipped_pages) == 1 else 'were kept as they were'} ({listed}): Translate again to retry them. The reason is in the Log.{used}"

    def start_job(self, input_directory, output_directory, only_folders=()):
        # The cloud translator's tokens are counted from zero for each job.
        reset_cloud_usage()
        finished = super().start_job(input_directory, output_directory, only_folders)
        # The memory Translate's own models took is freed as soon as the job ends (finished, failed or cancelled), and Ollama's model too, not 5 minutes later.
        free_translate_models()
        # The settings of this job, or the last one's if it stopped before reading them. Not there at all before the first job.
        settings = getattr(self, "settings", None)
        if settings and settings["engine"] == "ollama":
            unload_ollama_models(get_models_used(settings))
        # A job that stopped (an error, a usage limit, Cancel) has still paid for the pages asked so far: said in the Log.
        if not finished and get_usage_text():
            print(
                f"Used {get_usage_text()} before stopping (an estimate: your account's usage page has the exact amount)."
            )
        return finished

    def get_cancel_message(self):
        # A model download (or Ollama's start or install) stops at once; translating stops between pages.
        return (
            "Cancelling the download..."
            if self.is_downloading_model
            else self.cancel_message
        )

    def before_job(self):
        self.settings = get_translate_settings(self.parent_gui.page.client_storage)
        # The pages that couldn't be translated and were kept as they were (see "translate_chapter"), said at the end.
        self.skipped_pages = []
        # Hayai OCR and LaMa (about 840 MB) are downloaded the first time they're needed, into the Hugging Face cache: checked first, so a job doesn't stop half-way for lack of room (nor after downloading a translator).
        check_free_space(
            get_hugging_face_cache(),
            get_missing_reading_models_size(),
            "Translate's reading and erasing models (Hayai OCR and LaMa)",
        )
        if self.settings["engine"] == "ollama":
            # Ollama is started if it's closed, or installed (after asking) if it isn't (see "ollama_setup.py"). Otherwise "check_engine_ready" says it isn't running.
            # Cancel stops starting or installing it at once, like a model's download.
            self.is_downloading_model = True
            try:
                make_sure_ollama_runs(
                    ask=self.ask_to_install_ollama,
                    report=self.report_ollama_gpu,
                    is_cancelled=self.cancel_event.is_set,
                )
            finally:
                self.is_downloading_model = False
            # On a Windows PC with built-in graphics and a graphics card, Ollama may load its models on the built-in graphics: fixed before it loads one (see "ollama_gpu.py").
            make_ollama_use_the_graphics_card(report=self.report_ollama_gpu)
        self.download_model_if_needed()
        check_engine_ready(self.settings)

    def ask_to_install_ollama(self, question):
        from gui_classes.AskDialog import ask_and_wait

        return ask_and_wait(
            self.parent_gui.page,
            "Install Ollama?",
            question,
            "Install Ollama",
            is_cancelled=self.cancel_event.is_set,
        )

    @staticmethod
    def report_ollama_gpu(text):
        print(text)
        report_progress(detail=text)

    def download_model_if_needed(self):
        """
        An Ollama model that isn't downloaded yet is downloaded first, as part of the job (with its progress, and Cancel stops it at once), so Translate works without visiting "Manage Ollama models". Ollama keeps what's downloaded, so a cancelled download carries on next time. With Automatic, both its models (see "get_models_used").
        """
        if self.settings["engine"] != "ollama":
            return
        # Each picked just before it's downloaded, so the second sees the disk space the first took (and a smaller model is picked if it no longer fits).
        models = []
        for is_japanese in (True, False):
            model = get_page_model(self.settings, is_japanese)
            if model not in models:
                models.append(model)
                self.download_one_model_if_needed(model)

    def download_one_model_if_needed(self, model):
        installed = list_installed_ollama_models()
        # Not running: "check_engine_ready" says so.
        if installed is None or model in installed or f"{model}:latest" in installed:
            return
        name = OLLAMA_MODELS.get(model, {}).get("name", model)
        size = format_gb(get_model_size_gb(model)) if model in OLLAMA_MODELS else ""
        print(
            f"{name} isn't downloaded yet, so it's downloaded first ({size}). Cancel stops the download; what's downloaded is kept for next time."
        )
        report_progress(
            chapter=1,
            chapters=1,
            group_label="Model",
            pages_done=0,
            pages_total=None,
            unit="GB",
            detail=f"Downloading {name} before translating",
        )
        self.is_downloading_model = True
        try:
            finished = download_ollama_model(
                model,
                report=lambda done_gb, total_gb: report_progress(
                    pages_done=round(done_gb, 1), pages_total=round(total_gb, 1)
                ),
                is_cancelled=self.cancel_event.is_set,
            )
        finally:
            self.is_downloading_model = False
            report_progress(
                chapter=None,
                chapters=None,
                pages_done=None,
                pages_total=None,
                unit=None,
                detail=None,
            )
        if not finished:
            raise DownloadCancelled(
                f"Cancelled the download of {name}. What was downloaded is kept, so translating again carries on."
            )
        print(f"Downloaded {name}.")

    def process_image_folder(
        self, image_folder, images, input_directory, output_directory
    ):
        output_folder = os.path.join(
            output_directory, get_relative_output_path(image_folder, input_directory)
        )
        # The glossary goes in the series folder, or next to the chapter when a single chapter was picked (so two series never share one).
        series_folder = os.path.dirname(os.path.normpath(output_folder))
        is_series_folder = os.path.normpath(series_folder) != os.path.normpath(
            output_directory
        )
        skipped = translate_chapter(
            image_folder,
            [image_info["name"] for image_info in images],
            output_folder,
            self.settings,
            glossary_folder=series_folder if is_series_folder else output_folder,
            report_progress=report_progress,
            raise_if_cancelled=self.raise_if_cancelled,
        )
        self.skipped_pages += [
            f"{os.path.basename(os.path.normpath(image_folder))}/{page}"
            for page in skipped
        ]

        comic_file_size = self.parent_gui.page.client_storage.get("save_as_cbz")
        if comic_file_size:
            save_folder_as_cbz(
                output_folder,
                size=comic_file_size,
                reading_direction=self.parent_gui.page.client_storage.get(
                    "reading_direction"
                ),
            )
