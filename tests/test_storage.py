"""
Settings → Storage. Every folder here is a fake one in "tmp_path" (see "keep_storage_in_tmp_path" in conftest.py): the tests never read or delete the real downloads, models or Hugging Face cache.
"""

import os
import time

import pytest

import flet as ft

from panelyze import default_settings
from panelyze.gui_classes.ProgressPanel import get_download_detail
from panelyze import janai
from panelyze import ollama_setup
from panelyze import storage
from panelyze import utils
from panelyze.storage import get_hugging_face_cache as real_get_hugging_face_cache
from panelyze.storage import get_output_directory as real_get_output_directory
from panelyze.storage import get_panelyze_folder as real_get_panelyze_folder
from tests.fake_gui import (
    get_all_box,
    get_boxes,
    FakeClientStorage,
    fake_event,
    get_all_controls,
    get_shown_text,
)


def write_file(path, size=10):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(b"x" * size)


def use_real_saved_folders(monkeypatch):
    # conftest.py puts the saved files in "tmp_path". These tests check where they really are.
    monkeypatch.setattr(storage, "get_output_directory", real_get_output_directory)
    monkeypatch.setattr(storage, "get_panelyze_folder", real_get_panelyze_folder)


def get_row(rows, name):
    return next(row for row in rows if row.name == name)


def test_the_size_counts_files_and_folders_and_a_link_only_once(tmp_path):
    write_file(str(tmp_path / "model" / "blobs" / "abc"), 1000)
    os.makedirs(tmp_path / "model" / "snapshots")
    # Like the Hugging Face cache: a link in "snapshots" to the file in "blobs".
    try:
        os.symlink(
            tmp_path / "model" / "blobs" / "abc",
            tmp_path / "model" / "snapshots" / "abc",
        )
    except OSError:
        pytest.skip(
            "Windows only lets you make shortcuts (symlinks) with Developer Mode on, or as an administrator"
        )
    write_file(str(tmp_path / "file.pth"), 50)

    size = storage.get_size(
        [str(tmp_path / "model"), str(tmp_path / "file.pth"), str(tmp_path / "gone")]
    )

    link_size = os.lstat(tmp_path / "model" / "snapshots" / "abc").st_size
    assert size == 1000 + 50 + link_size


def test_from_source_only_this_worktrees_own_folder_is_shown(tmp_path, monkeypatch):
    use_real_saved_folders(monkeypatch)
    panelyze_folder = tmp_path / "Panelyze"
    this_worktree = panelyze_folder / "33-storage"
    monkeypatch.setattr(default_settings, "DEV_OUTPUT_FOLDER", str(this_worktree))
    write_file(str(panelyze_folder / "other-worktree" / "Downloads" / "page.png"))

    rows = storage.get_saved_files_rows(FakeClientStorage())

    assert [row.name for row in rows] == [
        "Downloads",
        "Translated",
        "Panels",
        "Upscaled Images",
        "Videos",
        "Pipeline",
    ]
    for row in rows:
        assert row.paths == [row.folder_to_open]
        assert row.folder_to_open.startswith(str(this_worktree) + os.sep)
        assert row.can_delete
    assert get_row(rows, "Upscaled Images").paths == [
        str(this_worktree / "Upscaled Images")
    ]


def test_in_the_app_a_folder_picked_in_a_tab_is_shown_but_not_deleted(
    tmp_path, monkeypatch
):
    use_real_saved_folders(monkeypatch)
    client_storage = FakeClientStorage()
    client_storage.set("panelyze_folder", str(tmp_path / "Panelyze"))
    client_storage.set("output_directory_images_to_video", str(tmp_path / "Desktop"))

    rows = storage.get_saved_files_rows(client_storage)

    assert get_row(rows, "Downloads").paths == [
        str(tmp_path / "Panelyze" / "Downloads")
    ]
    assert get_row(rows, "Downloads").can_delete
    assert get_row(rows, "Videos").paths == [str(tmp_path / "Desktop")]
    assert not get_row(rows, "Videos").can_delete


def test_waifu2x_can_only_be_deleted_when_the_app_downloaded_it(monkeypatch):
    # One installed on the computer isn't the app's (and isn't used).
    monkeypatch.setattr(utils.shutil, "which", lambda name: "/opt/waifu2x/waifu2x")
    row = storage.get_waifu2x_row()
    assert row.status == storage.NOT_DOWNLOADED and row.download and not row.can_delete

    # Inside the packaged app.
    monkeypatch.setattr(utils, "is_running_as_packaged_app", lambda: True)
    assert storage.get_waifu2x_row().status == storage.BUILT_IN

    write_file(os.path.join(utils.DOWNLOADED_WAIFU2X_FOLDER, "waifu2x-ncnn-vulkan"))
    row = storage.get_waifu2x_row()
    assert row.status == storage.DOWNLOADED and row.can_delete
    assert row.paths == [utils.DOWNLOADED_WAIFU2X_FOLDER]


def test_deleting_one_upscale_model_leaves_the_others(tmp_path):
    for file_name in janai.MANGA_MODEL_FILES.values():
        write_file(os.path.join(janai.MODELS_FOLDER, file_name))
    write_file(
        os.path.join(
            janai.MODELS_FOLDER,
            "2x_MangaJaNai_1200p_V1_ESRGAN_70k-256.mlpackage",
            "model.bin",
        )
    )
    rows = storage.get_model_rows()
    manga_row = get_row(rows, "MangaJaNai (7 models)")
    color_row = get_row(rows, "IllustrationJaNai")
    assert manga_row.status == storage.DOWNLOADED and len(manga_row.paths) == 8
    assert color_row.status == storage.NOT_DOWNLOADED and not color_row.can_delete

    write_file(os.path.join(janai.MODELS_FOLDER, janai.COLOR_MODEL_FILE))
    write_file(os.path.join(janai.MODELS_FOLDER, "something-else.txt"))
    storage.delete_paths(manga_row)

    assert sorted(os.listdir(janai.MODELS_FOLDER)) == [
        janai.COLOR_MODEL_FILE,
        "something-else.txt",
    ]
    assert (
        get_row(storage.get_model_rows(), "IllustrationJaNai").status
        == storage.DOWNLOADED
    )


def test_deleting_an_upscale_model_also_forgets_it_if_it_s_loaded(monkeypatch):
    color_path = os.path.join(janai.MODELS_FOLDER, janai.COLOR_MODEL_FILE)
    manga_path = os.path.join(janai.MODELS_FOLDER, janai.MANGA_MODEL_FILES[1200])
    write_file(color_path)
    write_file(manga_path)
    monkeypatch.setattr(
        janai,
        "_loaded_upscalers",
        {(color_path, False): "loaded", (manga_path, True): "loaded"},
    )

    storage.delete_paths(get_row(storage.get_model_rows(), "IllustrationJaNai"))

    # So the next upscale downloads and loads it again. The other model stays loaded.
    assert janai._loaded_upscalers == {(manga_path, True): "loaded"}


def test_the_manga_models_download_once_for_all_seven(monkeypatch):
    downloads = []
    monkeypatch.setattr(
        janai, "download_model_file", lambda name, url: downloads.append((name, url))
    )

    storage.download_manga_models()

    assert downloads == [(janai.MANGA_MODEL_FILES[1200], janai.MANGA_MODELS_ZIP_URL)]


def test_deleting_magi_only_deletes_its_own_folders_in_the_hugging_face_cache():
    cache = storage.get_hugging_face_cache()
    # Magi v2 doesn't download ResNet-50 on its own (it comes in Magi's file), so an old one in the cache isn't Magi's.
    other_folders = ["models--someone--other-app", "models--timm--resnet50.a1_in1k"]
    for folder in (*storage.MAGI_CACHE_FOLDERS, *other_folders):
        write_file(os.path.join(cache, folder, "blobs", "abc"))
    # A download that stopped half-way: the folder is there, but not the model file.
    row = storage.get_magi_row()
    assert row.status == storage.NOT_DOWNLOADED and row.can_delete and row.download
    write_file(
        os.path.join(
            cache,
            storage.MAGI_CACHE_FOLDERS[0],
            "snapshots",
            storage.MAGI_MODEL_REVISION,
            "pytorch_model.bin",
        )
    )
    row = storage.get_magi_row()
    assert row.status == storage.DOWNLOADED and row.can_delete

    storage.delete_paths(row)

    assert sorted(os.listdir(cache)) == sorted(other_folders)
    assert storage.get_magi_row().status == storage.NOT_DOWNLOADED


def test_the_magi_link_and_panels_model_are_the_same_as_magis():
    from panelyze import magi

    assert storage.MAGI_PAGE_URL == magi.MAGI_MODEL_PAGE_URL
    assert storage.MAGI_MODEL_REVISION == magi.MAGI_MODEL_REVISION
    assert (
        os.path.join(
            default_settings.CODE_FOLDER, "magi_model", "panels_fp16.safetensors"
        )
        == magi.PANELS_MODEL_FILE
    )


def test_a_download_shows_how_much_is_done(tmp_path, monkeypatch):
    from panelyze.gui_classes import ProgressPanel

    class FakeResponse:
        headers = {"Content-Length": str(3_000_000)}

        def __init__(self):
            self.chunks = [b"x" * 1_500_000, b"x" * 1_500_000]

        def read(self, size):
            return self.chunks.pop(0) if self.chunks else b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    import urllib.request

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *args, **kwargs: FakeResponse()
    )
    reported = []
    monkeypatch.setattr(
        ProgressPanel, "report_progress", lambda **fields: reported.append(fields)
    )

    utils.download_file(
        "https://example.com/a.zip", str(tmp_path / "a.zip"), name="waifu2x"
    )

    assert os.path.getsize(tmp_path / "a.zip") == 3_000_000
    assert reported == [
        {
            "detail": get_download_detail("Downloading waifu2x: 1.5 MB of 3.0 MB"),
            "fraction_done": 0.5,
        },
        {
            "detail": get_download_detail("Downloading waifu2x: 3.0 MB of 3.0 MB"),
            "fraction_done": 1.0,
        },
        {"detail": None, "fraction_done": None},
    ]


def test_a_failed_download_stops_saying_it_is_downloading(tmp_path, monkeypatch):
    from panelyze.gui_classes import ProgressPanel

    class BrokenResponse:
        headers = {"Content-Length": str(3_000_000)}

        def read(self, size):
            raise OSError("Connection reset")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    import urllib.request

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *args, **kwargs: BrokenResponse()
    )
    reported = []
    monkeypatch.setattr(
        ProgressPanel, "report_progress", lambda **fields: reported.append(fields)
    )

    try:
        utils.download_file("https://example.com/a.zip", str(tmp_path / "a.zip"))
    except OSError:
        pass

    assert reported == [{"detail": None, "fraction_done": None}]


def test_a_failed_best_model_download_leaves_no_half_downloaded_zip(monkeypatch):
    def broken_download(url, path, name=None):
        write_file(path, size=1000)
        raise OSError("Connection reset")

    monkeypatch.setattr(janai, "download_file", broken_download)

    try:
        janai.download_model_file(janai.COLOR_MODEL_FILE, janai.COLOR_MODEL_ZIP_URL)
    except OSError:
        pass

    assert os.listdir(janai.MODELS_FOLDER) == []


def open_storage(make_gui):
    gui = make_gui()
    gui.app_bar.change_view("Settings")
    section = gui.AppSettingsView.storage_section
    wait_for_refresh(section)
    return gui, section


def wait_for_refresh(section):
    # The models and sizes are found in the background (slower while the whole test suite runs).
    thread = getattr(section, "sizes_thread", None)
    if thread:
        thread.join(10)
    assert section.sizes is not None, "Storage's refresh didn't finish"
    # Drawn again here, so the test never reads the screen while the background thread is still drawing it.
    section.render()


def test_settings_opens_without_waiting_for_the_models(make_gui, monkeypatch):
    import threading

    # Asking Ollama for its models took 2 s on Windows when it wasn't running.
    found = threading.Event()
    real_get_model_rows = storage.get_model_rows

    def slow_get_model_rows():
        found.wait(10)
        return real_get_model_rows()

    monkeypatch.setattr(storage, "get_model_rows", slow_get_model_rows)
    gui = make_gui()
    gui.app_bar.change_view("Settings")
    section = gui.AppSettingsView.storage_section

    assert section.model_rows == []
    assert any(
        getattr(control, "value", None) == "Calculating..."
        for control in get_all_controls(section.controls[-1])
    )

    found.set()
    wait_for_refresh(section)
    assert get_row(section.model_rows, "IllustrationJaNai")

    # Opened again (or after "Reset All Settings"): the rows and sizes stay until the new ones are found, so the page doesn't get shorter and scroll up.
    found.clear()
    section.refresh()
    assert get_row(section.model_rows, "IllustrationJaNai")
    assert section.sizes is not None
    found.set()
    wait_for_refresh(section)

    # After a delete or download, though, the old rows go at once (a deleted model's Delete button would still work).
    found.clear()
    section.refresh_everywhere()
    assert section.model_rows == [] and section.sizes is None
    found.set()
    wait_for_refresh(section)


def get_buttons(control, text):
    return [
        button
        for button in get_all_controls(control)
        if (
            isinstance(button, (ft.ElevatedButton, ft.TextButton))
            and button.text == text
        )
        # The rows' buttons are only icons, with their name in a tooltip.
        or (
            isinstance(button, ft.IconButton)
            and isinstance(button.tooltip, ft.Tooltip)
            and button.tooltip.message == text
        )
    ]


def click(button):
    """
    Click it, and wait for what it starts in the background (like "Delete everything", which opens its dialog from a thread).
    """
    import threading

    assert button.on_click is not None
    running = set(threading.enumerate())
    button.on_click(fake_event())
    for thread in set(threading.enumerate()) - running:
        thread.join(timeout=10)


def test_settings_shows_each_folders_size(make_gui):
    write_file(
        os.path.join(storage.get_panelyze_folder(None), "Downloads", "page.png"), 2000
    )
    write_file(os.path.join(janai.MODELS_FOLDER, janai.COLOR_MODEL_FILE), 5000)

    gui, section = open_storage(make_gui)

    texts = [
        control.value or "".join(span.text or "" for span in control.spans or [])
        for control in get_all_controls(section)
        if isinstance(control, ft.Text)
    ]
    # The Download folder's size, and the total's after "All saved files".
    assert "All saved files" in texts and texts.count("2.0 KB") == 2
    assert "Downloaded · 5.0 KB" in texts
    assert "Not downloaded · 236 MB" in texts
    assert any(
        "From https://github.com/the-database/MangaJaNai/releases" in text
        for text in texts
    )
    assert section.log_size_text.value == "Current log: 0 B · all logs: 0 B"


def test_delete_asks_first_and_only_deletes_that_folder(make_gui):
    downloads = os.path.join(storage.get_panelyze_folder(None), "Downloads")
    videos = os.path.join(storage.get_panelyze_folder(None), "Videos")
    write_file(os.path.join(downloads, "page.png"))
    write_file(os.path.join(videos, "video.mp4"))
    gui, section = open_storage(make_gui)

    # The first Delete in the "Saved files" group (after the free space line): the Downloads folder's.
    click(get_buttons(section.controls[1], "Delete")[0])
    dialog = gui.page.dialog
    assert dialog.open and "can't be undone" in get_shown_text(dialog.content)
    assert os.path.exists(downloads)

    click(get_buttons(dialog, "Delete")[0])

    assert not dialog.open
    assert not os.path.exists(downloads) and os.path.exists(videos)


def test_a_deleted_model_is_said_to_come_back(make_gui):
    write_file(os.path.join(janai.MODELS_FOLDER, janai.COLOR_MODEL_FILE))
    gui, section = open_storage(make_gui)
    row = get_row(section.model_rows, "IllustrationJaNai")

    section.confirm_delete(row)

    assert "downloaded again the next time it's needed" in get_shown_text(
        gui.page.dialog.content
    )


def test_nothing_can_be_deleted_or_downloaded_while_a_job_runs(make_gui):
    downloads = os.path.join(storage.get_panelyze_folder(None), "Downloads")
    write_file(os.path.join(downloads, "page.png"))
    gui, section = open_storage(make_gui)
    gui.try_to_start_job("Upscale")
    errors = []
    gui.terminal_output.update_terminal_with_error_message = errors.append

    section.render()
    buttons = get_buttons(section, "Delete") + get_buttons(section, "Download")
    assert buttons and all(button.disabled for button in buttons)

    # A dialog opened just before the job started.
    section.delete([section.saved_files_rows[0]], ft.AlertDialog())
    assert os.path.exists(downloads) and gui.running_job_name == "Upscale"


def test_no_job_can_start_while_something_is_being_deleted(make_gui, monkeypatch):
    gui, section = open_storage(make_gui)
    job_was_running = []
    monkeypatch.setattr(
        storage, "delete_paths", lambda row: job_was_running.append(gui.is_job_running)
    )

    section.delete([section.saved_files_rows[0]], ft.AlertDialog())

    assert job_was_running == [True]
    assert not gui.is_job_running


def test_download_runs_as_a_job_and_shows_its_error(make_gui):
    gui, section = open_storage(make_gui)
    row = get_row(section.model_rows, "IllustrationJaNai")
    job_was_running = []
    errors = []
    gui.terminal_output.update_terminal_with_error_message = errors.append

    def fake_download():
        job_was_running.append(gui.is_job_running)
        raise OSError("No internet")

    row.download = fake_download
    section.download(row)

    assert job_was_running == [True]
    assert not gui.is_job_running
    assert errors == ["ERROR: No internet"]

    # Only one job at a time.
    gui.try_to_start_job("Upscale")
    job_was_running.clear()
    section.download(row)
    assert job_was_running == []


def test_a_download_by_another_library_shows_how_much_is_done(tmp_path, monkeypatch):
    from panelyze.gui_classes import ProgressPanel

    reported = []
    monkeypatch.setattr(
        ProgressPanel, "report_progress", lambda **fields: reported.append(fields)
    )
    folder = tmp_path / "models--ragavsachdeva--magiv2"

    with utils.report_folder_download("the Magi model", folder, 2000, interval=0.01):
        write_file(str(folder / "blobs" / "model.incomplete"), size=1000)
        # Plenty of checks (every 0.01 s), even on a busy computer.
        time.sleep(1)

    assert {
        "detail": get_download_detail("Downloading the Magi model: 1.0 KB of 2.0 KB"),
        "fraction_done": 0.5,
    } in reported
    assert reported[-1] == {"detail": None, "fraction_done": None}


def test_nothing_is_said_when_the_model_was_already_downloaded(tmp_path, monkeypatch):
    from panelyze.gui_classes import ProgressPanel

    reported = []
    monkeypatch.setattr(
        ProgressPanel, "report_progress", lambda **fields: reported.append(fields)
    )
    write_file(str(tmp_path / "blobs" / "model"), size=1000)

    with utils.report_folder_download("the Magi model", tmp_path, 2000, interval=0.01):
        time.sleep(0.1)

    assert reported == [{"detail": None, "fraction_done": None}]


def test_the_emotion_model_is_listed_and_only_its_own_folder_is_deleted():
    from panelyze import EmotionAnalyzer
    from panelyze.EmotionAnalyzer import EMOTION_CACHE_FOLDER

    cache = storage.get_hugging_face_cache()
    row = storage.get_emotion_row()
    assert row.status == storage.NOT_DOWNLOADED and row.download and not row.paths

    write_file(os.path.join(cache, EMOTION_CACHE_FOLDER, "blobs", "abc"))
    write_file(os.path.join(cache, "models--someone--other-app", "blobs", "abc"))
    # Stopped half-way: deletable, and can be downloaded again.
    row = storage.get_emotion_row()
    assert row.status == storage.NOT_DOWNLOADED and row.can_delete
    write_file(
        os.path.join(
            cache,
            EMOTION_CACHE_FOLDER,
            "snapshots",
            EmotionAnalyzer.EMOTION_MODEL_REVISION,
            "pytorch_model.bin",
        )
    )
    row = storage.get_emotion_row()
    assert row.status == storage.DOWNLOADED and row.can_delete

    storage.delete_paths(row)

    assert os.listdir(cache) == ["models--someone--other-app"]


def test_translates_reading_models_are_listed_and_only_their_own_folders_are_deleted():
    from panelyze import translate

    cache = storage.get_hugging_face_cache()
    rows = {
        row.name: row for row in storage.get_model_rows() if row.group == "Translate"
    }
    assert list(rows) == ["Hayai OCR", "LaMa"]
    assert rows["Hayai OCR"].download_size == translate.HAYAI_DOWNLOAD_BYTES
    assert rows["LaMa"].url == "https://huggingface.co/dreMaz/AnimeMangaInpainting"
    assert all(
        row.status == storage.NOT_DOWNLOADED and row.download and not row.paths
        for row in rows.values()
    )

    write_file(os.path.join(cache, "models--someone--other-app", "blobs", "abc"))
    write_file(
        os.path.join(
            cache,
            "models--dreMaz--AnimeMangaInpainting",
            "snapshots",
            translate.LAMA_REVISION,
            translate.LAMA_FILE,
        )
    )
    (hayai, lama) = storage.get_reading_model_rows()
    assert hayai.status == storage.NOT_DOWNLOADED and not hayai.can_delete
    assert lama.status == storage.DOWNLOADED and lama.can_delete

    storage.delete_paths(lama)

    assert os.listdir(cache) == ["models--someone--other-app"]


def test_a_reading_model_is_downloaded_as_a_step_only_the_first_time(monkeypatch):
    import contextlib

    from panelyze import translate
    from panelyze.gui_classes import ProgressPanel

    stages = []

    @contextlib.contextmanager
    def show_extra_stage(name, detail=None):
        stages.append(name)
        yield

    monkeypatch.setattr(ProgressPanel, "show_extra_stage", show_extra_stage)
    cache = storage.get_hugging_face_cache()
    lama_file = os.path.join(
        cache,
        "models--dreMaz--AnimeMangaInpainting",
        "snapshots",
        translate.LAMA_REVISION,
        translate.LAMA_FILE,
    )

    asked_for = []

    def fake_download(model, file, revision):
        # Like Hugging Face's own: pinned to a commit, a file that's there is only looked up, never downloaded again.
        asked_for.append(file)
        write_file(lama_file)
        return lama_file

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fake_download)

    assert translate.download_lama() == lama_file
    assert stages == ["Downloading LaMa (one time only)"]
    # Already there: no step (the file is only looked up).
    assert translate.download_lama() == lama_file
    assert stages == ["Downloading LaMa (one time only)"]
    assert translate.get_missing_reading_models_size() == translate.HAYAI_DOWNLOAD_BYTES

    # Not enough room: said before anything is downloaded.
    monkeypatch.setattr(utils, "get_free_space", lambda folder: 1000)
    asked_for.clear()
    with pytest.raises(utils.NotEnoughSpace, match="for Hayai OCR: it needs 635 MB"):
        translate.download_hayai()
    assert asked_for == []

    # With room, Hayai asks only for its model file (its repo also has a 47 MB file the app doesn't use).
    monkeypatch.setattr(utils, "get_free_space", lambda folder: 10**12)
    translate.download_hayai()
    assert asked_for == ["model.safetensors"]
    assert stages[-1] == "Downloading Hayai OCR (one time only)"


def test_storage_says_how_much_space_is_free_on_each_disk(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        storage.shutil,
        "disk_usage",
        lambda path: SimpleNamespace(free=50_400_000_000, total=494_000_000_000),
    )

    # Folders that don't exist yet count for the disk they'd be on: here, all the same one.
    disks = storage.get_disks(
        [str(tmp_path / "Panelyze" / "Videos"), *storage.get_model_folders()]
    )

    assert [(free, total) for _, free, total in disks] == [
        (50_400_000_000, 494_000_000_000)
    ]


def test_delete_all_asks_first_and_only_deletes_the_tools_own_folders(make_gui):
    panelyze_folder = storage.get_panelyze_folder(None)
    downloads = os.path.join(panelyze_folder, "Downloads")
    videos = os.path.join(panelyze_folder, "Videos")
    # Something else in the Panelyze folder, which isn't a tool's folder.
    notes = os.path.join(panelyze_folder, "My notes")
    for folder in (downloads, videos, notes):
        write_file(os.path.join(folder, "file"))
    gui, section = open_storage(make_gui)

    click(get_buttons(section, "Delete all saved files")[0])
    dialog = gui.page.dialog
    message = get_shown_text(dialog.content)
    assert "Downloads" in message and "Videos" in message
    assert "My notes" not in message and "can't be undone" in message
    assert os.path.exists(downloads)

    click(get_buttons(dialog, "Delete")[0])

    assert not os.path.exists(downloads) and not os.path.exists(videos)
    assert os.path.exists(notes)


def test_the_hugging_face_cache_is_found_with_the_pinned_huggingface_hub():
    # The other tests use a fake cache in "tmp_path" (see conftest.py). This one runs the real function, which only reads where the cache is: huggingface-hub 0.17.3 (pinned until spec 01 moved to 0.36.2) has no "HF_HUB_CACHE", so using only that crashed Settings → Storage and the Magi and emotion downloads.
    cache = real_get_hugging_face_cache()

    assert isinstance(cache, str) and cache


def get_texts(section):
    return " | ".join(
        control.value or "".join(span.text or "" for span in control.spans or [])
        for control in get_all_controls(section)
        if isinstance(control, ft.Text)
    )


def use_ollama_models(monkeypatch, installed):
    """
    What Ollama says it has (None: not running). Every Ollama call is faked: no test reaches the real Ollama or its models.
    """
    from panelyze import translate

    monkeypatch.setattr(translate, "list_installed_ollama_models", lambda: installed)


def test_every_suggested_ollama_model_is_listed_with_the_other_downloaded_ones(
    monkeypatch,
):
    from panelyze import translate

    use_ollama_models(monkeypatch, {translate.PLAMO_8B: 5.3, "llama3:8b": 4.7})
    rows = [
        row for row in storage.get_model_rows() if row.group == storage.OLLAMA_GROUP
    ]

    # Ollama itself, all the suggested ones, downloaded or not, then the other downloaded one.
    assert [row.name for row in rows] == ["Ollama"] + [
        info["name"] for info in translate.OLLAMA_MODELS.values()
    ] + ["llama3:8b"]
    plamo = get_row(rows, "PLaMo 3 Translate 8B")
    assert plamo.status == storage.DOWNLOADED and plamo.size == 5_300_000_000
    assert plamo.can_delete and plamo.delete and not plamo.download
    assert not plamo.paths, "never deleted as files: Ollama uninstalls it"
    assert plamo.url == "https://huggingface.co/pfnet/plamo-3-translate-8b-GGUF"
    gemma = get_row(rows, "TranslateGemma 12B")
    assert gemma.status == storage.NOT_DOWNLOADED and gemma.download
    assert gemma.download_size == 8_100_000_000 and gemma.size is None
    assert gemma.url == "https://ollama.com/library/translategemma"
    assert gemma.heading == "For 16 GB RAM or more"
    other = get_row(rows, "llama3:8b")
    assert other.status == storage.DOWNLOADED and other.delete and not other.download
    # No link: it came from somewhere outside Panelyze.
    assert (
        other.url == ""
        and "not one of Panelyze's suggested models" in other.description
    )


@pytest.mark.parametrize(
    "app, command, platform, status, button",
    [
        # Installed but closed: started.
        ("ollama app.exe", None, "win32", "Not running", "Start Ollama"),
        # Not installed: installed (its download's size said).
        (None, None, "win32", "Not installed · ", "Install Ollama"),
        # A system without Ollama's installers (Linux): only said.
        (None, None, "linux", "Not running", None),
        # Only its command (e.g. Homebrew's), which Panelyze can't start: the user starts it.
        (None, "/opt/homebrew/bin/ollama", "darwin", "ollama serve", None),
    ],
)
def test_storage_starts_or_installs_ollama_when_it_isnt_running(
    make_gui, monkeypatch, app, command, platform, status, button
):
    from panelyze import ollama_setup

    use_ollama_models(monkeypatch, None)
    monkeypatch.setattr(ollama_setup, "find_ollama_app", lambda: app)
    monkeypatch.setattr(ollama_setup, "find_ollama_command", lambda: command)
    monkeypatch.setattr(ollama_setup.sys, "platform", platform)
    started = []
    monkeypatch.setattr(
        storage,
        "start_or_install_ollama",
        lambda: started.append(True) or True,
    )
    gui, section = open_storage(make_gui)
    row = get_row(section.model_rows, "Ollama")
    text = get_texts(section)

    assert row.status == storage.NOT_RUNNING and not row.can_delete
    assert status in text and "https://ollama.com" in text
    for name in ("Start Ollama", "Install Ollama"):
        assert bool(get_buttons(section, name)) is (name == button)
    if button:
        section.download(row)
        assert started == [True]
        assert "Ollama is running." in get_texts(gui.terminal_output.progress_panel)


def test_an_ollama_model_too_big_for_this_computer_says_why_it_cant_be_downloaded(
    make_gui, monkeypatch
):
    from panelyze import translate

    use_ollama_models(monkeypatch, {})
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 8)
    gui, section = open_storage(make_gui)

    assert "Too big for this computer's RAM · 19.5 GB" in get_texts(section)
    assert "Not downloaded · 1.80 GB" in get_texts(section)


def test_ollama_models_show_their_sizes_and_total(make_gui, monkeypatch):
    from panelyze import translate

    use_ollama_models(monkeypatch, {translate.PLAMO_8B: 5.3, "llama3:8b": 4.7})
    # Enough RAM for every model, whatever the computer running the tests has (GitHub's Macs have 7 GB, which would show the 16 GB models as too big).
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 64)
    gui, section = open_storage(make_gui)
    text = get_texts(section)

    assert "Downloaded · 5.30 GB" in text and "Not downloaded · 8.10 GB" in text
    assert storage.OLLAMA_GROUP in text and "10.0 GB in all" in text
    # Under a heading for each RAM size, once each and in order, as in Translate's "Manage Ollama models", then the other downloaded ones.
    headings = [
        "For 8 GB RAM or more",
        "For 16 GB RAM or more",
        "For 32 GB RAM or more",
        "Other downloaded models",
    ]
    assert [text.count(heading) for heading in headings] == [1, 1, 1, 1]
    assert sorted(headings, key=text.index) == headings
    # Their folder's disk is in the free space line.
    assert storage.OLLAMA_MODELS_FOLDER in storage.get_model_folders()


def test_uninstalling_an_ollama_model_asks_first_and_goes_through_ollama(
    make_gui, monkeypatch
):
    from panelyze import translate

    use_ollama_models(monkeypatch, {translate.PLAMO_8B: 5.3})
    removed = []
    monkeypatch.setattr(translate, "delete_ollama_model", removed.append)
    gui, section = open_storage(make_gui)
    row = get_row(section.model_rows, "PLaMo 3 Translate 8B")

    click(get_buttons(section, "Uninstall")[0])
    dialog = gui.page.dialog
    assert (
        dialog.open
        and "This removes PLaMo 3 Translate 8B (5.30 GB) from Ollama"
        in (get_shown_text(dialog.content))
    )
    assert "with its Download button" in get_shown_text(dialog.content)
    assert removed == []

    # Ollama now has it no more.
    use_ollama_models(monkeypatch, {})
    click(get_buttons(dialog, "Uninstall")[0])

    assert removed == [translate.PLAMO_8B] and row.delete
    assert not gui.is_job_running
    wait_for_refresh(section)
    assert get_row(section.model_rows, "PLaMo 3 Translate 8B").status == (
        storage.NOT_DOWNLOADED
    )


def test_uninstalling_another_ollama_model_says_panelyze_cant_download_it_again(
    make_gui, monkeypatch
):
    use_ollama_models(monkeypatch, {"llama3:8b": 4.7})
    gui, section = open_storage(make_gui)

    click(get_buttons(section, "Uninstall")[0])

    text = get_shown_text(gui.page.dialog.content)
    assert "This removes llama3:8b (4.70 GB) from Ollama" in text
    assert "Panelyze can't download it again" in text
    assert "Download button" not in text


def test_an_ollama_model_downloads_with_progress_and_can_be_cancelled(
    make_gui, monkeypatch
):
    from panelyze import translate

    use_ollama_models(monkeypatch, {})
    gui, section = open_storage(make_gui)
    seen = {}

    def fake_download(model, report, is_cancelled):
        report(2.0, 8.1)
        panel = gui.terminal_output.progress_panel
        seen["progress"] = (panel.pages_done, panel.pages_total, panel.unit)
        seen["model"] = model
        # Its row has a Cancel button while it downloads, even after Storage is refreshed (e.g. Settings opened again), which makes new rows.
        section.refresh()
        wait_for_refresh(section)
        click(get_buttons(section, "Cancel the download")[0])
        return not is_cancelled()

    monkeypatch.setattr(translate, "download_ollama_model", fake_download)
    section.download(get_row(section.model_rows, "TranslateGemma 12B"))

    assert seen == {
        "progress": (2.0, 8.1, "GB"),
        "model": "translategemma:12b",
    }
    assert "cancelled" in gui.terminal_output.progress_panel.title
    assert not get_buttons(section, "Cancel the download")
    assert not gui.is_job_running
    wait_for_refresh(section)

    # Not cancelled: done.
    monkeypatch.setattr(
        translate, "download_ollama_model", lambda model, report, is_cancelled: True
    )
    section.download(get_row(section.model_rows, "TranslateGemma 12B"))
    assert gui.terminal_output.progress_panel.title == "Downloaded TranslateGemma 12B."


# Kept before conftest.py swaps it for one that refuses, in every test.
REAL_OPEN_OLLAMA_UNINSTALLER = ollama_setup.open_ollama_uninstaller


def test_ollama_itself_is_counted_in_its_groups_total(make_gui, monkeypatch, tmp_path):
    from panelyze import ollama_setup
    from panelyze import translate

    # A 500-byte model and a 100-byte Ollama.
    use_ollama_models(monkeypatch, {translate.PLAMO_8B: 5e-7})
    (tmp_path / "ollama app.exe").write_bytes(b"x" * 100)
    monkeypatch.setattr(
        ollama_setup, "find_ollama_app", lambda: str(tmp_path / "ollama app.exe")
    )
    gui, section = open_storage(make_gui)

    assert "600 B in all" in get_texts(section)


def test_ollama_itself_can_be_uninstalled_with_its_own_uninstaller(
    make_gui, monkeypatch, tmp_path
):
    from panelyze import ollama_setup
    from panelyze import translate

    use_ollama_models(monkeypatch, {translate.PLAMO_8B: 5.3})
    (tmp_path / "ollama app.exe").write_bytes(b"x" * 100)
    (tmp_path / "unins000.exe").write_bytes(b"")
    monkeypatch.setattr(
        ollama_setup, "find_ollama_app", lambda: str(tmp_path / "ollama app.exe")
    )
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    # The real one, with only its program faked.
    monkeypatch.setattr(
        ollama_setup, "open_ollama_uninstaller", REAL_OPEN_OLLAMA_UNINSTALLER
    )
    opened = []
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", opened.append)
    refreshed = []
    monkeypatch.setattr(
        storage_section_class(),
        "refresh_when_ollama_is_gone",
        lambda self: refreshed.append(True),
    )
    gui, section = open_storage(make_gui)
    row = get_row(section.model_rows, "Ollama")
    assert row.status == storage.RUNNING and row.can_delete
    assert "Installed · 100 B" in get_texts(section)

    click(get_buttons(section, "Uninstall")[0])
    dialog = gui.page.dialog
    # It says the uninstaller asks about the models, and how much they take.
    assert "Uninstall Ollama?" in get_texts(dialog)
    assert "5.30 GB" in get_shown_text(dialog.content)
    click(get_buttons(dialog, "Uninstall")[0])

    assert opened == [[str(tmp_path / "unins000.exe")]] and refreshed == [True]


@pytest.mark.parametrize(
    "platform, app, can_delete, said",
    [
        # Windows without Ollama's uninstaller next to it (installed some other way).
        ("win32", "ollama app.exe", False, ""),
        # A Mac: moved to the Trash by hand.
        ("darwin", "Ollama.app", False, "move Ollama.app to the Trash"),
        # Running, but its files aren't found (another computer, a service).
        ("win32", None, False, ""),
    ],
)
def test_ollama_without_its_uninstaller_has_no_uninstall_button(
    make_gui, monkeypatch, tmp_path, platform, app, can_delete, said
):
    from panelyze import ollama_setup
    from panelyze import translate

    use_ollama_models(monkeypatch, {translate.PLAMO_8B: 5.3})
    monkeypatch.setattr(ollama_setup.sys, "platform", platform)
    if app:
        (tmp_path / app).write_bytes(b"")
    monkeypatch.setattr(
        ollama_setup, "find_ollama_app", lambda: app and str(tmp_path / app)
    )
    gui, section = open_storage(make_gui)
    row = get_row(section.model_rows, "Ollama")

    assert row.can_delete is can_delete and said in row.description
    assert ("Installed · " if app else "Running") in get_texts(section)


def test_storage_refreshes_once_ollamas_uninstaller_has_removed_it(
    make_gui, monkeypatch
):
    from panelyze import ollama_setup

    gui, section = open_storage(make_gui)
    still_installed = iter([True, False])
    monkeypatch.setattr(
        ollama_setup, "is_ollama_installed", lambda: next(still_installed)
    )
    refreshed = []
    monkeypatch.setattr(section, "refresh", lambda: refreshed.append(True))
    monkeypatch.setattr(section, "refresh_translate_settings", lambda: None)

    section.refresh_when_ollama_is_gone(seconds=5, every=0.01)
    deadline = time.monotonic() + 5
    while not refreshed and time.monotonic() < deadline:
        time.sleep(0.01)
    assert refreshed == [True]


def storage_section_class():
    from panelyze.gui_classes.StorageSection import StorageSection

    return StorageSection


def use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch):
    """
    Settings → Storage's models: one of each kind "Delete everything" has to tell apart.
    """
    magi = tmp_path / "magi"
    write_file(str(magi / "model.bin"), size=1000)
    uninstalled = []
    rows = [
        storage.StorageRow(
            name="Magi (panels only)", status=storage.BUILT_IN, group="Panels"
        ),
        storage.StorageRow(
            name="Magi (full model)",
            status=storage.DOWNLOADED,
            paths=[str(magi)],
            can_delete=True,
            group="Panels",
        ),
        # Ollama itself, a model Panelyze suggests, and one downloaded outside Panelyze.
        storage.StorageRow(
            name="Ollama",
            status=storage.RUNNING,
            can_delete=True,
            delete=lambda: uninstalled.append("Ollama"),
            group=storage.OLLAMA_GROUP,
        ),
        storage.StorageRow(
            name="TranslateGemma 12B",
            status=storage.DOWNLOADED,
            download_size=8_100_000_000,
            size=8_100_000_000,
            can_delete=True,
            delete=lambda: uninstalled.append("TranslateGemma 12B"),
            group=storage.OLLAMA_GROUP,
        ),
        storage.StorageRow(
            name="llama3",
            status=storage.DOWNLOADED,
            size=4_700_000_000,
            can_delete=True,
            delete=lambda: uninstalled.append("llama3"),
            group=storage.OLLAMA_GROUP,
        ),
    ]
    if with_gpu_pytorch:
        rows.insert(
            0,
            storage.StorageRow(
                name="GPU PyTorch",
                status=storage.DOWNLOADED,
                download=storage.download_gpu_pytorch,
                size=3_900_000_000,
                can_delete=True,
                group="GPU",
            ),
        )
    monkeypatch.setattr(storage, "get_model_rows", lambda: rows)

    # Download everything's list: all of them but the built-in one and the model from outside Panelyze, each for its Storage heading.
    def get_everything_rows(with_downloaded=False):
        everything = [
            row
            for row in rows
            if row.status != storage.BUILT_IN and row.name != "llama3"
        ]
        for row in everything:
            row.used_for = row.group
        return everything, True

    monkeypatch.setattr(storage, "get_everything_rows", get_everything_rows)
    deleted = []
    monkeypatch.setattr(storage, "delete_paths", lambda row: deleted.append(row.name))
    # Not waiting for Ollama's (pretend) uninstaller to finish.
    from panelyze.gui_classes.StorageSection import StorageSection

    monkeypatch.setattr(
        StorageSection, "refresh_when_ollama_is_gone", lambda self: None
    )
    return deleted, uninstalled


def test_delete_everything_deletes_every_model_panelyze_downloaded(
    make_gui, monkeypatch, tmp_path
):
    deleted, uninstalled = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=True)
    gui, section = open_storage(make_gui)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))

    click(get_buttons(section, "Delete everything")[0])
    dialog = gui.page.dialog
    table, note = dialog.content.controls
    # Panelyze's own models, the GPU PyTorch included, then Ollama itself (after its models, which are uninstalled through it), all ticked, each with its Storage heading, and the total. Not a model from outside Panelyze, or the built-in one.
    lines = [line.content.controls[1].controls for line in table.controls[1:]]
    assert [(name.value, group.value) for name, group in lines] == [
        ("GPU PyTorch", "GPU"),
        ("Magi (full model)", "Panels"),
        ("TranslateGemma 12B", storage.OLLAMA_GROUP),
        ("Ollama", storage.OLLAMA_GROUP),
    ]
    assert all(box.value for box in get_boxes(table))
    assert note.value.startswith("All together: 12.0 GB.")
    # The GPU PyTorch goes as Panelyze restarts by itself at the end. Ollama has its own uninstaller.
    assert "restarts by itself" in note.value
    assert "Ollama's own uninstaller" in note.value
    assert not deleted and not uninstalled

    click(get_buttons(dialog, "Delete everything (12.0 GB)")[0])
    assert deleted == ["GPU PyTorch", "Magi (full model)"]
    # No restart here: the pretend delete didn't leave the GPU PyTorch's marker (see the next test).
    assert uninstalled == ["TranslateGemma 12B", "Ollama"] and not restarted
    assert gui.terminal_output.progress_panel is not None and not gui.is_job_running


def test_escape_closes_delete_everything_without_deleting(
    make_gui, monkeypatch, tmp_path
):
    from types import SimpleNamespace

    deleted, uninstalled = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=True)
    gui, section = open_storage(make_gui)
    click(get_buttons(section, "Delete everything")[0])
    dialog = gui.page.dialog
    assert dialog.open

    # Escape presses its first button, Cancel.
    gui.handle_keyboard_shortcut(
        SimpleNamespace(key="Escape", ctrl=False, meta=False, alt=False, shift=False)
    )
    assert not dialog.open and not deleted and not uninstalled


def test_delete_everything_restarts_for_the_gpu_pytorch(
    make_gui, monkeypatch, tmp_path
):
    from panelyze import gpu_detection

    deleted, _ = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=True)
    # As if the delete wrote the GPU PyTorch's "delete it at the next start" marker.
    marker = tmp_path / "remove-gpu-pytorch"
    marker.touch()
    monkeypatch.setattr(gpu_detection, "get_remove_marker", lambda: str(marker))
    gui, section = open_storage(make_gui)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))

    click(get_buttons(section, "Delete everything")[0])
    click(get_buttons(gui.page.dialog, "Delete everything (12.0 GB)")[0])
    assert deleted == ["GPU PyTorch", "Magi (full model)"] and restarted == [True]


def test_delete_everything_carries_on_past_one_that_fails(
    make_gui, monkeypatch, tmp_path
):
    from panelyze import gpu_detection

    deleted, _ = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=True)
    marker = tmp_path / "remove-gpu-pytorch"
    marker.touch()
    monkeypatch.setattr(gpu_detection, "get_remove_marker", lambda: str(marker))
    gui, section = open_storage(make_gui)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))
    errors = []
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )

    def in_use():
        raise RuntimeError("model in use")

    get_row(section.model_rows, "TranslateGemma 12B").delete = in_use
    click(get_buttons(section, "Delete everything")[0])
    click(get_buttons(gui.page.dialog, "Delete everything (12.0 GB)")[0])

    # The others are still deleted, the error names the one that failed, and there's no restart, so it can be read.
    assert deleted == ["GPU PyTorch", "Magi (full model)"]
    assert errors == ["ERROR: Couldn't uninstall TranslateGemma 12B (model in use)."]
    assert not restarted and not gui.is_job_running


def test_delete_everything_without_the_gpu_pytorch_needs_no_restart(
    make_gui, monkeypatch, tmp_path
):
    deleted, _ = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=False)
    gui, section = open_storage(make_gui)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))
    click(get_buttons(section, "Delete everything")[0])
    dialog = gui.page.dialog
    assert "restarts" not in dialog.content.controls[1].value
    click(get_buttons(dialog, "Delete everything (8.10 GB)")[0])
    assert deleted == ["Magi (full model)"] and not restarted


def test_delete_everything_deletes_only_the_ticked_ones(
    make_gui, monkeypatch, tmp_path
):
    deleted, uninstalled = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=True)
    gui, section = open_storage(make_gui)
    click(get_buttons(section, "Delete everything")[0])
    dialog = gui.page.dialog
    table, note = dialog.content.controls
    delete = dialog.actions[1]

    # Unticking the GPU PyTorch: no restart, the count and the total.
    get_boxes(table)[0].on_change(None)
    assert "restarts" not in note.value
    assert delete.text == "Delete 3 of 4 (8.10 GB)"
    # The header's box: all ticked again (with the restart), then none (nothing to delete).
    get_all_box(table).on_change(None)
    assert "restarts by itself" in note.value
    assert delete.text == "Delete everything (12.0 GB)"
    get_all_box(table).on_change(None)
    assert delete.disabled and delete.text == "Nothing ticked"

    # Only TranslateGemma: Status names it.
    jobs = []
    start_job = gui.try_to_start_job
    monkeypatch.setattr(
        gui, "try_to_start_job", lambda name: jobs.append(name) or start_job(name)
    )
    get_boxes(table)[2].on_change(None)
    click(delete)
    assert deleted == [] and uninstalled == ["TranslateGemma 12B"]
    assert jobs == ["Delete TranslateGemma 12B"]


def test_delete_everything_is_off_with_nothing_to_delete_or_during_a_job(
    make_gui, monkeypatch, tmp_path
):
    use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=False)
    gui, section = open_storage(make_gui)
    (button,) = get_buttons(section, "Delete everything")
    assert not button.disabled

    gui.try_to_start_job("Upscale")
    section.render()
    (button,) = get_buttons(section, "Delete everything")
    assert button.disabled
    gui.set_job_running(False)

    # Only the built-in model: nothing for it to delete. (Ollama itself can be deleted, with its own uninstaller.)
    rows_left = [row for row in section.model_rows if row.name == "Magi (panels only)"]
    monkeypatch.setattr(storage, "get_model_rows", lambda: rows_left)
    section.refresh()
    wait_for_refresh(section)
    deadline = time.monotonic() + 10
    while len(section.model_rows) != 1 and time.monotonic() < deadline:
        time.sleep(0.02)
    section.render()
    (button,) = get_buttons(section, "Delete everything")
    assert button.disabled


def test_delete_and_restart_restarts_even_if_translates_list_fails_to_redraw(
    make_gui, monkeypatch, tmp_path
):
    from panelyze import gpu_detection

    # Seen in the built app (2026-12-07): Flet sometimes fails to redraw Translate's Ollama models after a delete or download, and Panelyze said "Restarting" but didn't.
    use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=True)
    marker = tmp_path / "remove-gpu-pytorch"
    marker.touch()
    monkeypatch.setattr(gpu_detection, "get_remove_marker", lambda: str(marker))
    gui, section = open_storage(make_gui)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))
    settings = (
        gui.TranslateView.pick_input_output_directories_container.settings_container
    )
    monkeypatch.setattr(settings, "get_engine", lambda: "ollama")

    def fails():
        raise AssertionError

    monkeypatch.setattr(settings, "fill_model_dropdown", fails)

    section.delete(
        [get_row(section.model_rows, "GPU PyTorch")], ft.AlertDialog(), restart=True
    )
    assert restarted == [True] and not gui.is_job_running


def test_the_gpu_pytorch_download_restarts_even_if_storage_fails_to_redraw(
    make_gui, monkeypatch
):
    gui, section = open_storage(make_gui)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))
    monkeypatch.setattr(storage, "download_gpu_pytorch", lambda: True)

    def fails():
        raise AssertionError

    monkeypatch.setattr(section, "refresh", fails)

    section.download_rows(
        [storage.StorageRow(name="GPU PyTorch", download=storage.download_gpu_pytorch)]
    )
    assert restarted == [True] and not gui.is_job_running


def test_delete_everything_shows_whats_not_downloaded_too(
    make_gui, monkeypatch, tmp_path
):
    deleted, _ = use_model_rows(monkeypatch, tmp_path, with_gpu_pytorch=False)
    # LaMa, one of Download everything's models, isn't downloaded.
    storage.get_model_rows().append(
        storage.StorageRow(
            name="LaMa",
            status=storage.NOT_DOWNLOADED,
            download=lambda: True,
            group="Translate",
        )
    )
    # And an Ollama model Storage doesn't list (Ollama isn't there to ask), only in Download everything's list.
    get_everything_rows = storage.get_everything_rows

    def with_an_ollama_model(with_downloaded=False):
        everything, any_downloaded = get_everything_rows(with_downloaded)
        plamo = storage.StorageRow(
            name="PLaMo 3 Translate 8B",
            status=storage.NOT_DOWNLOADED,
            download=lambda: True,
            used_for="Translate",
        )
        return [*everything, plamo], any_downloaded

    monkeypatch.setattr(storage, "get_everything_rows", with_an_ollama_model)
    gui, section = open_storage(make_gui)
    click(get_buttons(section, "Delete everything")[0])
    dialog = gui.page.dialog
    table = dialog.content.controls[0]
    names = [line.content.controls[1].controls[0].value for line in table.controls[1:]]
    lama = names.index("LaMa")
    # Shown with a box that's off and unticked, and left out of the count, the total and the delete.
    box = get_boxes(table)[lama]
    assert box.disabled and not box.value
    name_and_group = table.controls[1 + lama].content.controls[1].controls
    assert name_and_group[1].value == "Translate · Not downloaded"
    plamo = table.controls[1 + names.index("PLaMo 3 Translate 8B")].content.controls[1]
    assert plamo.controls[1].value == "Translate · Not downloaded"
    get_all_box(table).on_change(None)
    get_all_box(table).on_change(None)
    assert not box.value
    click(get_buttons(dialog, "Delete everything (8.10 GB)")[0])
    assert deleted == ["Magi (full model)"]
