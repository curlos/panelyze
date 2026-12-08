import os
from panelyze.gui_classes.JobView import JobView
from panelyze.gui_classes.ProgressPanel import report_progress
from panelyze.gui_classes.SettingsTranslate import SettingsTranslate
from panelyze.default_settings import DEFAULT_SETTINGS
from panelyze.ollama_gpu import make_ollama_use_the_graphics_card
from panelyze.ollama_setup import make_sure_ollama_runs
from panelyze.storage import get_hugging_face_cache
from panelyze.translate import (
    OLLAMA_MODELS,
    TRANSLATION_FILE_NAME,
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
from panelyze.utils import (
    TRANSLATE_INFO_FILE_NAME,
    DownloadCancelled,
    check_free_space,
    get_file_hash,
    get_images_info,
    get_last_directory,
    get_relative_output_path,
    pluralize,
    read_info_file,
    write_info_file,
)

# The settings that change a translated page (not the API key), saved in each chapter's "translate-info.json".
TRANSLATE_INFO_SETTINGS = (
    "engine",
    "model",
    "target_language",
    "keep_honorifics",
    "font",
    "send_page_image",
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
    gpu_job = "translate"
    submit_text = "Translate"
    loading_text = "Translating..."
    finished_text = "Translation finished!"
    failed_text = "Translation failed."
    next_view_names = ("MagiPanelByPanelView", "UpscaleImagesView", "ImagesToVideoView")
    open_output_directory_when_finished = True
    cancel_message = "Stopping after the page being translated..."
    do_again_setting = "translate_again"
    kept_text = "Already translated (kept)"
    kept_words = "already translated"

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
            return JobView.get_finished_text(self, chapter_count) + used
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

    def get_unfinished_chapters(self):
        return self.failed_chapters + self.chapters_with_skipped_pages

    def get_cancel_message(self):
        # A model download (or Ollama's start or install) stops at once; translating stops between pages.
        return (
            "Stopping the download..."
            if self.is_downloading_model
            else self.cancel_message
        )

    def before_job(self):
        self.settings = get_translate_settings(self.parent_gui.page.client_storage)
        # The pages that couldn't be translated and were kept as they were (see "translate_chapter"), said at the end.
        self.skipped_pages = []
        # The chapters with such pages: not done, so they get no "translate-info.json" and a Pipeline's clean-up keeps their images (see "get_unfinished_chapters").
        self.chapters_with_skipped_pages = []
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
                runs = make_sure_ollama_runs(
                    ask=self.ask_to_install_ollama,
                    report=self.report_ollama_gpu,
                    is_cancelled=self.cancel_event.is_set,
                )
            finally:
                self.is_downloading_model = False
            # On a Windows PC with built-in graphics and a graphics card, Ollama may load its models on the built-in graphics: fixed before it loads one (see "ollama_gpu.py"). Not when it isn't running (it would only restart it again).
            if runs:
                make_ollama_use_the_graphics_card(report=self.report_ollama_gpu)
        self.download_model_if_needed()
        check_engine_ready(self.settings)

    def ask_to_install_ollama(self, question):
        from panelyze.gui_classes.AskDialog import ask_and_wait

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
            f"{name} isn't downloaded yet, so it's downloaded first ({size}). Stop ends the download; what's downloaded is kept for next time."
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
                f"Stopped the download of {name}. What was downloaded is kept, so translating again carries on."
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
        page_names = [image_info["name"] for image_info in images]
        reading_direction = self.parent_gui.page.client_storage.get("reading_direction")
        # A chapter already translated from the same pages with the same settings is kept (e.g. when a long job is run again after it stopped), unless "Translate again" is on.
        translation_path = os.path.join(output_folder, TRANSLATION_FILE_NAME)
        # Also its "translation.json" (made by the run): a line fixed there by hand is lettered on its own the next time.
        translate_info = {
            "pages": get_images_info(image_folder, page_names),
            **{key: self.settings[key] for key in TRANSLATE_INFO_SETTINGS},
            "translation": get_file_hash(translation_path),
        }
        if (
            not self.parent_gui.page.client_storage.get("translate_again")
            and read_info_file(output_folder, TRANSLATE_INFO_FILE_NAME)
            == translate_info
        ):
            print(f"{self.kept_text}: {output_folder}")
            self.kept_chapters.append(os.path.basename(os.path.normpath(image_folder)))
            report_progress(detail=self.kept_text)
            self.save_comic_file(output_folder, reading_direction=reading_direction)
            return
        # Not up to date: its old pages go (so a chapter that fails now doesn't leave old ones for the next step), and its info file until this run finished the chapter. Not "translation.json": the lines already translated are reused (see "translate_chapter"), so nothing is asked again.
        # Also the pages of the run before (a chapter downloaded again can have fewer pages, or other names).
        old_info = read_info_file(
            output_folder, TRANSLATE_INFO_FILE_NAME, needs_images=False
        )
        old_pages = [page[0] for page in (old_info or {}).get("pages", [])]
        # With "Translate again", also "translation.json", so every line is translated again (otherwise its lines are reused, e.g. when only the font changed).
        if self.parent_gui.page.client_storage.get("translate_again"):
            old_pages.append(TRANSLATION_FILE_NAME)
        for name in [TRANSLATE_INFO_FILE_NAME, *page_names, *old_pages]:
            if os.path.isfile(os.path.join(output_folder, name)):
                os.remove(os.path.join(output_folder, name))

        skipped = translate_chapter(
            image_folder,
            page_names,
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
        # A page that couldn't be translated was kept as it was: the chapter is done again next time, so it keeps its pages (even with "Keep only the comic files").
        if skipped:
            self.chapters_with_skipped_pages.append(
                os.path.basename(os.path.normpath(image_folder))
            )
        else:
            translate_info["translation"] = get_file_hash(translation_path)
            write_info_file(output_folder, TRANSLATE_INFO_FILE_NAME, translate_info)

        self.save_comic_file(
            output_folder,
            delete_images=not skipped,
            reading_direction=reading_direction,
        )
