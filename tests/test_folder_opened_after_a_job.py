"""
Which folder opens in Finder when a tab's job is done, for every tab and every kind of input. The jobs are faked: each only makes its results where the real tab saves them, so nothing is translated, split, upscaled or made into a video.
"""

import os

import pytest

from tests.fake_gui import fake_event
from panelyze.utils import get_panels_folder, get_relative_output_path

TABS = [
    "TranslateView",
    "MagiPanelByPanelView",
    "UpscaleImagesView",
    "ImagesToVideoView",
]


def make_results(view_name, output_directory, relative_path, group_by_page=False):
    """
    What the tab saves for one folder of images: a folder of translated pages, panels or upscaled images, or a video with a folder next to it (its transcript and audio).
    """
    if view_name == "MagiPanelByPanelView":
        os.makedirs(get_panels_folder(output_directory, relative_path, group_by_page))
        return
    folder = os.path.join(output_directory, relative_path)
    os.makedirs(folder)
    if view_name == "ImagesToVideoView":
        open(f"{folder}.mp4", "wb").close()


def make_chapter(folder):
    from PIL import Image

    os.makedirs(folder)
    # A real image: one that can't be read is skipped (see "JobView.start_job").
    Image.new("RGB", (8, 8)).save(os.path.join(folder, "1.jpg"))
    return str(folder)


@pytest.fixture
def run_job(make_gui, tmp_path, monkeypatch):
    """
    Runs a tab's job on an input, as if Submit was clicked, and returns the folder that would open.
    """
    from panelyze.gui_classes import JobView

    def run(view_name, input_directory, only_folders=(), makes_results=True):
        gui = make_gui()
        group_by_page = bool(gui.page.client_storage.get("group_panels_by_page"))
        view = getattr(gui, view_name)
        output_directory = str(tmp_path / "out")
        os.makedirs(output_directory, exist_ok=True)

        def fake_job(image_folder, images, input_directory, output_directory):
            if makes_results:
                make_results(
                    view_name,
                    output_directory,
                    get_relative_output_path(image_folder, input_directory),
                    group_by_page,
                )

        # What the real one sets up and the finished message reads (Translate's pages it couldn't translate, Pages to Panels' chapters already split).
        def before_job():
            view.skipped_pages = []
            view.kept_chapters = []

        view.before_job = before_job
        view.process_image_folder = fake_job
        opened = []
        monkeypatch.setattr(JobView, "open_directory", opened.append)
        directories = view.pick_input_output_directories_container
        directories.set_input_directory(input_directory, only_folders=only_folders)
        directories.output_directory = output_directory
        directories.handle_submit(fake_event())

        assert len(opened) == 1, "the job didn't finish"
        return os.path.relpath(opened[0], output_directory)

    return run


@pytest.fixture
def manga(tmp_path):
    """
    Two series in a Manga folder, and a folder of scans somewhere else.
    """
    manga = tmp_path / "Manga"
    return {
        "manga": str(manga),
        "dragon ball": str(manga / "Dragon Ball"),
        "ch 93": make_chapter(manga / "Dragon Ball" / "Vol. 8 Ch. 93"),
        "ch 134": make_chapter(manga / "Dragon Ball" / "Vol. 11 Ch. 134"),
        "shachou ch 1": make_chapter(manga / "Shachou" / "Ch 1"),
        "scans": make_chapter(tmp_path / "Desktop" / "Scans"),
        "root": str(tmp_path),
    }


@pytest.mark.parametrize("view_name", TABS)
def test_a_whole_series_opens_the_series_results(run_job, manga, view_name):
    assert run_job(view_name, manga["dragon ball"]) == "Dragon Ball"


@pytest.mark.parametrize("view_name", TABS)
def test_a_folder_of_several_series_opens_its_results(run_job, manga, view_name):
    assert run_job(view_name, manga["manga"]) == "Manga"


@pytest.mark.parametrize("view_name", TABS)
def test_one_chapter_picked_on_its_own_opens_its_results(run_job, manga, view_name):
    opened = run_job(view_name, manga["ch 134"])

    # A video is a file, "out/Vol. 11 Ch. 134.mp4", so the folder it's in opens.
    assert opened == ("." if view_name == "ImagesToVideoView" else "Vol. 11 Ch. 134")


@pytest.mark.parametrize("view_name", TABS)
def test_one_chapter_of_a_series_opens_that_chapter_s_results(
    run_job, manga, view_name
):
    opened = run_job(view_name, manga["dragon ball"], only_folders=[manga["ch 134"]])

    assert opened == (
        "Dragon Ball"
        if view_name == "ImagesToVideoView"
        else os.path.join("Dragon Ball", "Vol. 11 Ch. 134")
    )


@pytest.mark.parametrize("view_name", TABS)
def test_several_chapters_of_one_series_open_the_series_results(
    run_job, manga, view_name
):
    opened = run_job(
        view_name, manga["dragon ball"], only_folders=[manga["ch 93"], manga["ch 134"]]
    )

    assert opened == "Dragon Ball"


@pytest.mark.parametrize("view_name", TABS)
def test_chapters_of_different_series_open_the_whole_output_folder(
    run_job, manga, view_name
):
    opened = run_job(
        view_name, manga["manga"], only_folders=[manga["ch 93"], manga["shachou ch 1"]]
    )

    assert opened == "."


@pytest.mark.parametrize("view_name", TABS)
def test_folders_from_different_places_open_the_whole_output_folder(
    run_job, manga, view_name
):
    opened = run_job(
        view_name, manga["root"], only_folders=[manga["ch 93"], manga["scans"]]
    )

    assert opened == "."


@pytest.mark.parametrize("view_name", TABS)
def test_a_job_that_made_nothing_opens_the_whole_output_folder(
    run_job, manga, view_name
):
    opened = run_job(
        view_name,
        manga["dragon ball"],
        only_folders=[manga["ch 134"]],
        makes_results=False,
    )

    assert opened == "."


def test_panels_grouped_by_page_open_their_own_folder(run_job, manga, make_gui):
    from tests import fake_gui

    real_client_storage = fake_gui.FakeClientStorage

    class GroupedByPage(real_client_storage):
        def __init__(self):
            super().__init__()
            self.values["group_panels_by_page"] = True

    fake_gui.FakeClientStorage = GroupedByPage
    try:
        opened = run_job(
            "MagiPanelByPanelView", manga["dragon ball"], only_folders=[manga["ch 134"]]
        )
    finally:
        fake_gui.FakeClientStorage = real_client_storage

    assert opened == os.path.join("Dragon Ball (grouped by page)", "Vol. 11 Ch. 134")
