import os
import sys
from types import SimpleNamespace

import pytest

# Make the repo's root-level modules (utils.py, magi.py, etc.) importable from the tests.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from tests.fake_gui import make_gui  # noqa: E402,F401 (makes the "make_gui" fixture available to every test)


class FakeKeyStore:
    """
    Stands in for the system's password store (see "api_keys.py"), so no test reads or changes the real one.
    """

    def __init__(self):
        self.passwords = {}

    def get_password(self, service, username):
        return self.passwords.get((service, username))

    def set_password(self, service, username, password):
        self.passwords[(service, username)] = password

    def delete_password(self, service, username):
        from keyring.errors import PasswordDeleteError

        if (service, username) not in self.passwords:
            raise PasswordDeleteError("not found")
        del self.passwords[(service, username)]


@pytest.fixture(autouse=True)
def key_store(monkeypatch):
    from panelyze import api_keys

    store = FakeKeyStore()
    monkeypatch.setattr(api_keys, "store", store)
    monkeypatch.setattr(api_keys, "keys_this_run", {})
    monkeypatch.setattr(api_keys, "typed_names", set())
    return store


@pytest.fixture(autouse=True)
def act_like_the_packaged_app(monkeypatch):
    """
    The tests run the same wherever they're run from (from source, the app saves to the repo's own folder, see "get_dev_output_folder").
    """
    from panelyze import default_settings

    monkeypatch.setattr(default_settings, "DEV_OUTPUT_FOLDER", None)


@pytest.fixture(autouse=True)
def never_check_the_gpu_in_settings(monkeypatch):
    """
    The Settings page finds the GPU when it's opened, which loads PyTorch and sets up every GPU. Tests use a fixed answer instead, so they don't depend on this computer's GPUs.
    """
    from panelyze.gui_classes import AppSettingsView

    monkeypatch.setattr(
        AppSettingsView,
        "get_device_sentence",
        lambda: (
            "The AI models run on the Test GPU. Not used: the Old GPU (PyTorch can't run on it).",
            ["Test GPU", "Old GPU"],
        ),
    )


@pytest.fixture(autouse=True)
def no_supported_gpu_for_the_gpu_pytorch(monkeypatch):
    """
    Settings → Storage's GPU PyTorch row and the question before a job depend on this PC's cards (listing them asks Windows). Tests act like a PC without a supported one, unless they say otherwise (see "fake_gpu_pytorch_folder" in test_gpu_detection.py).
    """
    from panelyze import gpu_detection

    monkeypatch.setattr(gpu_detection, "get_this_pcs_build", lambda: None)


@pytest.fixture(autouse=True)
def start_with_no_cloud_tokens_counted():
    """
    The cloud translator's tokens are counted for the whole job (see "translate.count_tokens"), so each test starts from zero, as a job does.
    """
    from panelyze import translate

    translate.reset_cloud_usage()


@pytest.fixture(autouse=True)
def never_check_comix(monkeypatch, request):
    """
    The app checks whether Comix can be used (see "check_comix"), which asks the site. Tests act like it can, unless they say otherwise. The end-to-end tests ask the real site.
    """
    from panelyze import download_from_comix

    if request.node.get_closest_marker("e2e"):
        return

    monkeypatch.setattr(download_from_comix, "check_comix", lambda: None)
    monkeypatch.setattr(download_from_comix, "comix_problem", {})


@pytest.fixture(autouse=True)
def start_without_a_status_view(monkeypatch):
    """
    Each test starts without the Status view a test before it made (making one makes it the one that's reported to), so what one test reported never shows up in another.
    """
    from panelyze.gui_classes import ProgressPanel

    monkeypatch.setattr(ProgressPanel, "current_progress_panel", None)


@pytest.fixture(autouse=True)
def never_download_waifu2x(monkeypatch):
    """
    The Upscale tab downloads waifu2x when it isn't installed. Tests must never download it, and shouldn't depend on whether it's installed (the tests that run waifu2x fake it).
    """
    from panelyze.gui_classes import UpscaleImagesView

    monkeypatch.setattr(UpscaleImagesView, "download_waifu2x", lambda: "/fake/waifu2x")


@pytest.fixture(autouse=True)
def never_change_the_computers_sleep(monkeypatch):
    """
    Every job keeps the computer awake while it runs (see "keep_awake.py"). Tests don't touch the real setting (Windows) or start "caffeinate" (Mac).
    """
    from panelyze import keep_awake

    monkeypatch.setattr(keep_awake, "set_thread_execution_state", lambda flags: None)
    monkeypatch.setattr(
        keep_awake,
        "start_caffeinate",
        lambda: SimpleNamespace(terminate=lambda: None),
    )


@pytest.fixture(autouse=True)
def never_open_finder_windows(monkeypatch):
    """
    The app opens a job's output folder in Finder when it finishes. Tests must never do that (it would open a window every time one runs), whichever part of the app starts the job.
    """
    from panelyze import utils
    from panelyze.gui_classes import (
        AppSettingsView,
        InputPreviewRow,
        JobView,
        MangaDexDownloaderView,
        PipelineView,
    )

    for module in (
        utils,
        AppSettingsView,
        InputPreviewRow,
        JobView,
        MangaDexDownloaderView,
        PipelineView,
    ):
        monkeypatch.setattr(module, "open_directory", lambda path: None)


@pytest.fixture(autouse=True)
def sizes_counted_like_finder(monkeypatch):
    """
    The sizes in the tests are written the Mac's way (1 KB = 1000 bytes), on every computer. On Windows the app writes them like File Explorer, which is tested on its own (see "test_a_size_is_written_the_way_file_explorer_shows_it_on_windows").
    """
    from panelyze.gui_classes import ProgressPanel

    monkeypatch.setattr(ProgressPanel, "USE_FILE_EXPLORER_SIZES", False)


@pytest.fixture(autouse=True)
def keep_storage_in_tmp_path(monkeypatch, tmp_path):
    """
    Settings → Storage adds up the size of the app's folders whenever Settings is opened. Tests point it at empty folders in "tmp_path" instead, so they never read (or delete) the real downloads, models or Hugging Face cache.
    """
    from panelyze import janai
    from panelyze import storage
    from panelyze.default_settings import OUTPUT_SUBFOLDERS
    from panelyze import utils
    from panelyze.gui_classes import StorageSection

    panelyze_folder = tmp_path / "Documents" / "Panelyze"
    monkeypatch.setattr(
        storage, "get_panelyze_folder", lambda client_storage: str(panelyze_folder)
    )
    monkeypatch.setattr(
        storage,
        "get_output_directory",
        lambda client_storage, key: str(panelyze_folder / OUTPUT_SUBFOLDERS[key]),
    )
    app_support = tmp_path / "Application Support" / "Panelyze"
    monkeypatch.setattr(
        utils, "DOWNLOADED_WAIFU2X_FOLDER", str(app_support / "waifu2x")
    )
    monkeypatch.setattr(janai, "MODELS_FOLDER", str(app_support / "upscale-models"))

    # No test downloads a model straight out of its zip on GitHub: a test's fake "download_file" gets the whole zip instead (a test can give its own "open_remote_zip").
    def whole_files_only(url):
        raise utils.PartialDownloadNotSupported(url)

    from panelyze import waifu2x

    # waifu2x.py has its own copy of the folder (imported from utils.py), which it deletes before a download.
    monkeypatch.setattr(
        waifu2x, "DOWNLOADED_WAIFU2X_FOLDER", str(app_support / "waifu2x")
    )
    monkeypatch.setattr(janai, "open_remote_zip", whole_files_only)
    monkeypatch.setattr(waifu2x, "open_remote_zip", whole_files_only)
    monkeypatch.setattr(
        storage, "get_hugging_face_cache", lambda: str(tmp_path / "huggingface")
    )
    monkeypatch.setattr(
        storage, "PANELS_MODEL_FILE", str(tmp_path / "panels.safetensors")
    )
    monkeypatch.setattr(
        StorageSection, "LOG_FILE_PATH", str(tmp_path / "Logs" / "panelyze.log")
    )
    monkeypatch.setattr(StorageSection, "LOG_FOLDER", str(tmp_path / "Logs"))
    monkeypatch.setattr(StorageSection, "open_directory", lambda path: None)


@pytest.fixture(autouse=True)
def never_ask_for_the_translators_model_lists(monkeypatch):
    """
    Translate's settings list the models Ollama has installed, or the ones an API key can use. Tests never ask Ollama or the internet for that (tests of "list_models" itself fake the answers).
    """
    from panelyze import translate
    from panelyze.gui_classes import SettingsTranslate, TranslateView

    monkeypatch.setattr(SettingsTranslate, "list_models", lambda engine, api_key="": [])
    # Nor checks a cloud key with its service before a job (tested on its own: see "REAL_CHECK_CLOUD_KEY" in test_translate.py).
    monkeypatch.setattr(
        translate, "check_cloud_key", lambda engine, model, api_key: None
    )
    # Nor asks Ollama what a model can do (tested on its own: see "REAL_GET_OLLAMA_CAPABILITIES"); None is "can't say", so the image is sent.
    monkeypatch.setattr(translate, "get_ollama_capabilities", lambda model: None)
    monkeypatch.setattr(SettingsTranslate, "list_installed_ollama_models", lambda: {})
    # The default Ollama model depends on what's downloaded and the free disk space: none, and plenty.
    monkeypatch.setattr(translate, "list_installed_ollama_models", lambda: {})
    # Translate's own check before a job: Ollama not running, so it never downloads a model in a test.
    monkeypatch.setattr(TranslateView, "list_installed_ollama_models", lambda: None)
    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 100)
    # Never the real Ollama's graphics setting (it restarts Ollama), nor its log (see "ollama_gpu.py", tested on its own).
    monkeypatch.setattr(
        TranslateView, "make_ollama_use_the_graphics_card", lambda report: None
    )
    monkeypatch.setattr(translate, "get_ollama_built_in_graphics", lambda: None)
    # Never starts or installs the real Ollama (tested on its own, in test_ollama_setup.py): a Translate job finds it not running, and it counts as not installed.
    from panelyze import ollama_setup

    monkeypatch.setattr(TranslateView, "make_sure_ollama_runs", lambda **kwargs: False)
    monkeypatch.setattr(ollama_setup, "find_ollama_app", lambda: None)
    monkeypatch.setattr(ollama_setup, "find_ollama_command", lambda: None)

    def never(*args, **kwargs):
        raise AssertionError("a test tried to start or install the real Ollama")

    monkeypatch.setattr(ollama_setup, "open_ollama", never)
    monkeypatch.setattr(ollama_setup, "restart_ollama", never)
    monkeypatch.setattr(ollama_setup, "install_ollama", never)
    monkeypatch.setattr(ollama_setup, "open_ollama_uninstaller", never)


@pytest.fixture(autouse=True)
def wait_for_the_thumbnails():
    """
    The thumbnails under a picked input load in the background. Each test waits for its own, so none is still running in the next test. Each test starts with no small copies kept (see "preview_images").
    """
    from panelyze import utils

    utils.preview_images.clear()
    yield
    from tests.fake_gui import wait_for_thumbnails

    wait_for_thumbnails()
