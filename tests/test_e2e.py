"""
End-to-end tests: the real tools (Magi, waifu2x, edge-tts, MangaDex, MoviePy) driven through the app's own Submit buttons, on a fake page with no window.

Slow (a few minutes) and some need the internet, so they only run with: pytest -m e2e
"""

import os
import shutil
import socket
from typing import cast

import pytest
from PIL import Image

from tests.fake_gui import fake_event, get_shown_text
from panelyze import utils
from panelyze.utils import get_waifu2x_path

pytestmark = pytest.mark.e2e

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Where the test chapter is saved after the first download, so later runs don't download it again. It only ever holds the Dragon Ball chapter, and it's in ".gitignore".
TEST_CHAPTER_CACHE_DIR = os.path.join(
    REPO_DIR, "test-chapter-cache", "dragon-ball-ch-93"
)
TEST_CHAPTER_PAGE_COUNT = 3
# The chapter every test download uses: Dragon Ball, chapter 93. Only its first 3 pages are downloaded. The downloader numbers the files from 00, so "00" is the cover (page 1), "01" is page 2 and "02" is page 3.
MANGADEX_CHAPTER_URL = os.environ.get(
    "PANELYZE_TEST_MANGADEX_URL",
    "https://mangadex.org/chapter/ac33cc50-a1b2-49b0-a388-0d0ee4ebce18/14",
)


def has_internet():
    try:
        socket.create_connection(("api.mangadex.org", 443), timeout=5).close()
        return True
    except OSError:
        return False


needs_internet = pytest.mark.skipif(not has_internet(), reason="No internet connection")
# Downloaded by the app before (a waifu2x installed on the computer isn't used).
WAIFU2X_NOT_DOWNLOADED = (
    "waifu2x isn't downloaded yet (upscale once, or Settings → Storage → Download)"
)
needs_waifu2x = pytest.mark.skipif(
    not get_waifu2x_path(), reason=WAIFU2X_NOT_DOWNLOADED
)
# The real waifu2x folder, found before the tests start.
REAL_WAIFU2X_FOLDER = utils.DOWNLOADED_WAIFU2X_FOLDER


@pytest.fixture(autouse=True)
def use_the_real_waifu2x(monkeypatch):
    """
    Every other test points at an empty waifu2x folder (see "conftest.py"), so none can delete or download the real one. These tests run the real waifu2x, so they use its real folder (none of them downloads or deletes it: they're skipped when it isn't downloaded).
    """
    from panelyze import waifu2x

    monkeypatch.setattr(utils, "DOWNLOADED_WAIFU2X_FOLDER", REAL_WAIFU2X_FOLDER)
    monkeypatch.setattr(waifu2x, "DOWNLOADED_WAIFU2X_FOLDER", REAL_WAIFU2X_FOLDER)


@pytest.fixture
def gui(make_gui, monkeypatch):
    # Don't open Finder windows during tests.
    from panelyze.gui_classes import JobView, PipelineView

    for module in (JobView, PipelineView):
        monkeypatch.setattr(module, "open_directory", lambda path: None)

    return make_gui()


def run_submit(view, input_directory, output_directory):
    directories = view.pick_input_output_directories_container
    directories.input_directory = str(input_directory)
    directories.output_directory = str(output_directory)
    directories.handle_submit(fake_event())


def image_paths(directory):
    return sorted(
        os.path.join(folder, file_name)
        for folder, _, file_names in os.walk(directory)
        for file_name in file_names
        if file_name.endswith((".png", ".jpg", ".jpeg", ".webp"))
    )


def image_files(directory):
    return sorted(
        file_name
        for _, _, file_names in os.walk(directory)
        for file_name in file_names
        if file_name.endswith((".png", ".jpg", ".jpeg", ".webp"))
    )


def download_test_chapter(output_directory):
    """
    Download the first 3 pages of the test chapter: the cover and 2 story pages with panels and text.
    """
    from panelyze.default_settings import DEFAULT_SETTINGS
    from panelyze.download_from_mangadex import download_from_mangadex
    from tests.fake_gui import FakeClientStorage

    storage = FakeClientStorage()
    storage.values.update(DEFAULT_SETTINGS)
    storage.set("use_start_and_end_pages", True)
    storage.set("start_page", "1")
    storage.set("end_page", "3")

    download_from_mangadex(MANGADEX_CHAPTER_URL, str(output_directory), None, storage)


@pytest.fixture(scope="session")
def test_chapter():
    """
    The folder with the test chapter's pages (Dragon Ball, chapter 93). It's downloaded the first time and reused after that.
    """
    if len(image_files(TEST_CHAPTER_CACHE_DIR)) != TEST_CHAPTER_PAGE_COUNT:
        if not has_internet():
            pytest.skip(
                "The test chapter isn't saved yet and there's no internet connection"
            )

        # Start over so a download that stopped halfway can't leave a partial chapter behind.
        shutil.rmtree(TEST_CHAPTER_CACHE_DIR, ignore_errors=True)
        download_test_chapter(TEST_CHAPTER_CACHE_DIR)

    pages = image_files(TEST_CHAPTER_CACHE_DIR)
    assert len(pages) == TEST_CHAPTER_PAGE_COUNT, (
        f"Couldn't download the test chapter: {pages}"
    )
    return TEST_CHAPTER_CACHE_DIR


def test_panel_by_panel_splits_real_pages(gui, tmp_path, test_chapter):
    run_submit(gui.MagiPanelByPanelView, test_chapter, tmp_path / "out")

    # The cover has no panels, but pages 2 and 3 are story pages.
    assert image_files(tmp_path / "out")


# A Japanese chapter for Translate (Dragon Tofu, chapter 24, which also has an English version to compare with).
JAPANESE_CHAPTER_URL = (
    "https://mangadex.org/chapter/a87c5bcd-2bea-46eb-84d8-a7cc167fa881"
)


def get_installed_ollama_model():
    """
    A translation model that's already downloaded in Ollama (the default one if possible), or None if Ollama isn't running.
    """
    import requests

    from panelyze import translate

    try:
        installed = [
            entry["name"]
            for entry in requests.get(
                f"{translate.OLLAMA_URL}/api/tags", timeout=5
            ).json()["models"]
        ]
    except Exception:
        return None
    from panelyze.translate import OLLAMA_MODELS, get_default_model

    return next(
        (
            model
            for model in [get_default_model("ollama"), *OLLAMA_MODELS]
            if model in installed
        ),
        None,
    )


@needs_internet
def test_translate_letters_real_japanese_pages_and_panel_by_panel_runs_on_them(
    gui, tmp_path
):
    import json
    from panelyze.default_settings import DEFAULT_SETTINGS
    from panelyze.download_from_mangadex import download_from_mangadex
    from tests.fake_gui import FakeClientStorage

    model = get_installed_ollama_model()
    if not model:
        pytest.skip("Ollama isn't running, or has no translation model downloaded")

    # Pages 2 to 4: story pages with speech bubbles.
    storage = FakeClientStorage()
    storage.values.update(DEFAULT_SETTINGS)
    storage.values.update(use_start_and_end_pages=True, start_page="2", end_page="4")
    download_from_mangadex(JAPANESE_CHAPTER_URL, str(tmp_path / "raw"), None, storage)
    gui.page.client_storage.set("translate_models", {"ollama": model})

    run_submit(gui.TranslateView, tmp_path / "raw", tmp_path / "translated")

    translations = [
        os.path.join(folder, "translation.json")
        for folder, _, file_names in os.walk(tmp_path / "translated")
        if "translation.json" in file_names
    ]
    assert len(translations) == 1
    pages = json.load(open(translations[0], encoding="utf-8"))["pages"]
    assert len(pages) == 3
    assert any(line["text"] for page in pages for line in page["lines"])
    assert len(image_files(tmp_path / "translated")) == 3

    # No Japanese is left where a line was translated: reading those boxes again finds only the lettered translation.
    import re
    from panelyze.translate import read_japanese

    chapter_folder = os.path.dirname(translations[0])
    translated_pages = [
        Image.open(os.path.join(chapter_folder, page["file"])).convert("RGB")
        for page in pages
    ]
    translated_boxes = [
        [tuple(line["box"]) for line in page["lines"] if line["text"]] for page in pages
    ]
    read_again = " ".join(
        text
        for page_texts in read_japanese(translated_pages, translated_boxes)
        for text in page_texts
    )
    assert not re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", read_again), read_again

    run_submit(gui.MagiPanelByPanelView, tmp_path / "translated", tmp_path / "panels")
    assert image_files(tmp_path / "panels")


@needs_waifu2x
def test_upscale_doubles_a_real_page(gui, tmp_path, test_chapter):
    chapter = tmp_path / "Test Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    shutil.copy(image_paths(test_chapter)[0], chapter / "page.png")
    original_width, original_height = Image.open(chapter / "page.png").size
    # A sharpness of exactly twice the page's longest side: upscaled 2x. The real levels (4K, ...) have their own test.
    gui.page.client_storage.set("sharpness", 2 * max(original_width, original_height))

    run_submit(gui.UpscaleImagesView, tmp_path / "Test Manga", tmp_path / "out")

    output_image = tmp_path / "out" / "Test Manga" / "Ch 1" / "page.webp"
    assert Image.open(output_image).size == (original_width * 2, original_height * 2)
    # Saved small (lossy WebP), not waifu2x's lossless WebP.
    with open(output_image, "rb") as file:
        assert file.read(16)[12:16] == b"VP8 "


@needs_waifu2x
def test_upscale_to_4k_sharpness(gui, tmp_path):
    chapter = tmp_path / "Test Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.new("RGB", (1000, 600), "white").save(chapter / "wide.png")
    Image.new("RGB", (4000, 2000), "white").save(chapter / "already_4k.png")
    gui.page.client_storage.set("sharpness", 3840)

    run_submit(gui.UpscaleImagesView, tmp_path / "Test Manga", tmp_path / "out")

    output = tmp_path / "out" / "Test Manga" / "Ch 1"
    # 1000px x 4 = 4000px, shrunk to 3840px. Saved as WebP.
    assert Image.open(output / "wide.webp").size == (3840, 2304)
    # Already sharper than 4K: denoised only, not upscaled.
    assert Image.open(output / "already_4k.webp").size == (4000, 2000)


@needs_internet
def test_text_to_speech_makes_real_audio(tmp_path):
    from panelyze.TextToSpeech import TextToSpeech
    from panelyze.VideoCreatorFromImages import get_audio_duration

    output_file = str(tmp_path / "speech.mp3")
    TextToSpeech({}).generate_audio(["Hello there.", "This is a test."], output_file)

    assert get_audio_duration(output_file) > 1


def test_images_to_video_makes_a_real_video(gui, tmp_path):
    from moviepy import VideoFileClip

    chapter = tmp_path / "Test Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.new("RGB", (400, 600), "white").save(chapter / "panel_1.png")
    Image.new("RGB", (900, 300), "gray").save(chapter / "panel_2.png")
    storage = gui.page.client_storage
    storage.set("use_reading_speed_wpm", False)
    storage.set("use_image_displayed_duration", True)
    # A fixed time per panel, so no voice (on by default).
    storage.set("use_text_to_speech_azure", False)
    storage.set("image_displayed_duration", "1")
    storage.set("use_minimum_image_duration", False)
    storage.set("video_height", "360")
    storage.set("video_aspect_ratio", "9:16")

    run_submit(gui.ImagesToVideoView, tmp_path / "Test Manga", tmp_path / "out")

    video = VideoFileClip(str(tmp_path / "out" / "Test Manga" / "Ch 1.mp4"))
    assert tuple(video.size) == (360, 640)
    assert video.duration == pytest.approx(2, abs=0.2)
    video.close()


@needs_internet
def test_images_to_video_reads_and_voices_real_pages(
    gui, tmp_path, test_chapter, capsys
):
    """
    The slow, full version: Magi reads the text on the real pages, edge-tts says it out loud, and the video is as long as the voice-over needs.
    """
    from moviepy import VideoFileClip

    storage = gui.page.client_storage
    storage.set("use_text_to_speech_azure", True)
    storage.set("tts_engine", "edge")
    storage.set("video_height", "360")
    # Kept to check them (deleted after the video by default).
    storage.set("clean_up_tts_audio_files_folder", False)

    run_submit(gui.ImagesToVideoView, test_chapter, tmp_path / "out")

    audio_files = [
        file_name
        for _, _, file_names in os.walk(tmp_path / "out")
        for file_name in file_names
        if file_name.endswith(".mp3")
    ]
    videos = [
        os.path.join(folder, file_name)
        for folder, _, file_names in os.walk(tmp_path / "out")
        for file_name in file_names
        if file_name.endswith(".mp4")
    ]
    assert audio_files, "Magi found no text to say out loud on the test pages"
    assert len(videos) == 1
    video = VideoFileClip(videos[0])
    assert video.duration > 2
    video.close()

    # What Magi found was saved (as JSON, from the real results), so making the video again doesn't read the text again.
    saved_magi_data = [
        os.path.join(folder, file_name)
        for folder, _, file_names in os.walk(tmp_path / "out")
        for file_name in file_names
        if file_name == "magi-data.json"
    ]
    assert len(saved_magi_data) == 1
    capsys.readouterr()
    run_submit(gui.ImagesToVideoView, test_chapter, tmp_path / "out")
    assert "get_essential_text_list_in_images" not in capsys.readouterr().out


@needs_internet
def test_mangadex_downloads_real_pages(tmp_path):
    download_test_chapter(tmp_path / "download")

    assert len(image_files(tmp_path / "download")) == TEST_CHAPTER_PAGE_COUNT
    # Each manga has its own folder, and the chapter folder has the chapter's title.
    page = os.path.relpath(image_paths(tmp_path / "download")[0], tmp_path / "download")
    assert os.path.dirname(page) == os.path.join(
        "Dragon Ball (Official Colored)", "Vol. 8 Ch. 93 - Goku's Charge"
    )


@needs_internet
def test_mangadex_downloads_a_range_of_chapters(tmp_path):
    from panelyze.default_settings import DEFAULT_SETTINGS
    from panelyze.download_from_mangadex import (
        VOLUME_COVER_NAME,
        download_from_mangadex,
    )
    from tests.fake_gui import FakeClientStorage

    storage = FakeClientStorage()
    storage.values.update(DEFAULT_SETTINGS)
    # Dragon Ball (Official Colored), chapters 1 and 2, only their first 2 pages each.
    storage.values.update(
        use_start_and_end_chapters=True,
        start_chapter="1",
        end_chapter="2",
        use_start_and_end_pages=True,
        start_page="1",
        end_page="2",
    )

    download_from_mangadex(
        "https://mangadex.org/title/af0527c1-8734-4498-b128-7090340bc10d",
        str(tmp_path / "download"),
        None,
        storage,
    )

    series = tmp_path / "download" / "Dragon Ball (Official Colored)"
    # A whole-series download also saves the series' cover next to the chapters.
    assert (series / "cover.jpg").exists()
    chapter_pages = [
        path for path in image_paths(series) if os.path.dirname(path) != str(series)
    ]
    assert sorted(
        {
            os.path.basename(os.path.dirname(path)).split(" - ")[0]
            for path in chapter_pages
        }
    ) == ["Vol. 1 Ch. 1", "Vol. 1 Ch. 2"]
    # The first 2 pages of each, and the volume's cover at the front of its first chapter (spec 60).
    covers = [path for path in chapter_pages if VOLUME_COVER_NAME in path]
    assert [
        os.path.basename(os.path.dirname(path)).split(" - ")[0] for path in covers
    ] == ["Vol. 1 Ch. 1"]
    assert len(chapter_pages) == 5


@needs_waifu2x
def test_a_real_fast_upscale(gui, tmp_path):
    # The noise level is set too (it reaching waifu2x's "-n" is checked in test_upscale.py).
    chapter = tmp_path / "Test Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.effect_noise((300, 200), 40).convert("RGB").save(chapter / "panel_1.png")
    storage = gui.page.client_storage
    storage.set("upscale_model", "fast")
    # Twice the panel's longest side: upscaled 2x.
    storage.set("sharpness", 600)
    storage.set("noise_level", 2)

    run_submit(gui.UpscaleImagesView, tmp_path / "Test Manga", tmp_path / "out")

    assert Image.open(
        tmp_path / "out" / "Test Manga" / "Ch 1" / "panel_1.webp"
    ).size == (600, 400)


def test_a_real_best_upscale_of_a_color_panel(gui, tmp_path):
    # Uses the GPU, and downloads the color model (IllustrationJaNai) the first time ("Best" doesn't use waifu2x at 2x).
    from panelyze.janai import COLOR_MODEL_FILE, MODELS_FOLDER

    if (
        not os.path.exists(os.path.join(MODELS_FOLDER, COLOR_MODEL_FILE))
        and not has_internet()
    ):
        pytest.skip(
            "The color model isn't downloaded yet and there's no internet connection"
        )
    chapter = tmp_path / "Test Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    panel = Image.new("RGB", (160, 120), "white")
    panel.paste((220, 40, 40), (20, 20, 80, 100))
    panel.paste((40, 90, 220), (90, 30, 150, 90))
    panel.save(chapter / "panel_1.png")
    storage = gui.page.client_storage
    storage.set("upscale_model", "best")
    # Twice the panel's longest side: upscaled 2x.
    storage.set("sharpness", 320)

    run_submit(gui.UpscaleImagesView, tmp_path / "Test Manga", tmp_path / "out")

    upscaled = Image.open(tmp_path / "out" / "Test Manga" / "Ch 1" / "panel_1.webp")
    assert upscaled.size == (320, 240)
    # Still in color (a black and white panel would go to MangaJaNai instead).
    red, green, blue = cast(tuple, upscaled.convert("RGB").getpixel((100, 120)))
    assert red > 150 and green < 100 and blue < 100


@needs_internet
def test_the_pipeline_downloads_from_comix_to_and_splits_the_panels(gui, tmp_path):
    from panelyze.download_from_comix import find_browser

    try:
        find_browser()
    except RuntimeError:
        pytest.skip("Google Chrome, Chromium or Microsoft Edge isn't installed")

    pipeline = gui.PipelineView
    for step, checkbox in pipeline.step_checkboxes.items():
        checkbox.value = step in ("Download", "Pages to Panels")
    # Slam Dunk ch. 1, the VIZ Media upload: 35 pages (about a minute to download).
    pipeline.mangadex_url_text_field.value = (
        "https://comix.to/title/w25zn-slam-dunk/9071380-chapter-1"
    )
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())

    terminal_lines = [
        get_shown_text(control)
        for control in gui.terminal_output.terminal_output_list_view.controls
    ]
    assert any("Pipeline finished" in line for line in terminal_lines), terminal_lines[
        -5:
    ]
    assert len(image_files(tmp_path / "out" / "1-downloads")) == 35
    assert image_files(tmp_path / "out" / "3-panels")


@needs_internet
def test_pipeline_runs_every_step_on_a_real_page(gui, tmp_path):
    if not get_waifu2x_path():
        pytest.skip(WAIFU2X_NOT_DOWNLOADED)

    storage = gui.page.client_storage
    storage.set("use_start_and_end_pages", True)
    storage.set("start_page", "1")
    storage.set("end_page", "3")
    # 1080p, a low one, to keep the test quick.
    storage.set("sharpness", 1920)
    storage.set("use_reading_speed_wpm", False)
    storage.set("use_image_displayed_duration", True)
    # A fixed time per panel, so no voice (on by default).
    storage.set("use_text_to_speech_azure", False)
    storage.set("image_displayed_duration", "1")
    storage.set("use_minimum_image_duration", False)
    storage.set("video_height", "360")

    pipeline = gui.PipelineView
    # Every step but Translate: the chapter is in English already, and Translate has its own end-to-end test (it needs Ollama).
    for name, step in pipeline.step_checkboxes.items():
        step.value = name != "Translate"
    pipeline.mangadex_url_text_field.value = MANGADEX_CHAPTER_URL
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())

    terminal_lines = [
        get_shown_text(control)
        for control in gui.terminal_output.terminal_output_list_view.controls
    ]
    assert any("Pipeline finished" in line for line in terminal_lines), terminal_lines[
        -5:
    ]
    # The cover has no panels, but pages 2 and 3 are story pages.
    assert image_files(tmp_path / "out" / "3-panels")
    assert image_files(tmp_path / "out" / "4-upscaled-images")
    videos = [
        file_name
        for _, _, file_names in os.walk(tmp_path / "out" / "5-videos")
        for file_name in file_names
        if file_name.endswith(".mp4")
    ]
    assert videos


@needs_internet
def test_azure_reads_each_line_in_the_style_of_its_emotion(tmp_path):
    """
    Needs a real Azure key in the AZURE_SUBSCRIPTION_KEY and AZURE_REGION environment variables. Also downloads the emotion model (about 330 MB) the first time.
    """
    subscription_key = os.getenv("AZURE_SUBSCRIPTION_KEY")
    region = os.getenv("AZURE_REGION")
    if not (subscription_key and region):
        pytest.skip("No AZURE_SUBSCRIPTION_KEY and AZURE_REGION environment variables")

    from panelyze.EmotionAnalyzer import get_emotion_analyzer
    from panelyze.TextToSpeech import TextToSpeech
    from panelyze.VideoCreatorFromImages import get_audio_duration

    # Aria has many styles. The emotion model should pick different ones for these lines.
    tts = TextToSpeech(
        {
            "tts_engine": "azure",
            "azure_voice_name": "en-US-AriaNeural",
            "azure_voice_style": "auto",
            "azure_subscription_key": subscription_key,
            "azure_region": region,
        }
    )
    analyzer = get_emotion_analyzer()
    happy_emotion, _ = analyzer.get_emotion("I'm so happy to see you!")
    angry_emotion, _ = analyzer.get_emotion("Get out of my sight right now!")
    assert happy_emotion == "joy"
    assert angry_emotion == "anger"

    output_file = str(tmp_path / "styled.mp3")
    tts.generate_audio(
        ["I'm so happy to see you!", "Get out of my sight right now!"], output_file
    )

    assert get_audio_duration(output_file) > 2
