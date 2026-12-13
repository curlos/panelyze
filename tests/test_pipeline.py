import shutil
import threading
import os
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest

from panelyze.utils import get_panels_folder
from PIL import Image

import panelyze.gui_classes.PipelineView as pipeline_module
from panelyze.gui_classes.PipelineView import (
    PipelineView,
    get_settings_review,
    get_step_output_directory,
)
from panelyze.utils import get_relative_output_path


def save_image(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (10, 10)).save(path)


def copy_images(input_directory, output_directory, get_output_chapter_directory):
    """
    Copies every image like the real steps do: the output keeps the path relative to the input folder's parent.
    """
    for directory, _, file_names in os.walk(input_directory):
        for file_name in file_names:
            relative_path = get_relative_output_path(directory, input_directory)
            save_image(
                os.path.join(
                    get_output_chapter_directory(output_directory, relative_path),
                    file_name,
                )
            )


class FakeStepView:
    def __init__(self, name, ran_steps, get_output_chapter_directory=None):
        self.name = name
        self.ran_steps = ran_steps
        self.get_output_chapter_directory = get_output_chapter_directory
        self.cancel_event = threading.Event()
        # Translate's pages kept as they were (see "TranslateView.get_finished_text").
        self.skipped_pages = []
        # The chapters that failed and were skipped (see "JobView.start_job").
        self.failed_chapters = []

    def get_unfinished_chapters(self):
        return self.failed_chapters

    def get_finished_text(self, chapter_count):
        return f"{len(self.skipped_pages)} pages couldn't be translated"

    def get_cancel_message(self):
        return "Stopping..."

    def cancel_job(self):
        pass

    def start_job(self, input_directory, output_directory, only_folders=()):
        self.ran_steps.append((self.name, input_directory))
        self.only_folders = list(only_folders)

        if self.get_output_chapter_directory:
            copy_images(
                input_directory, output_directory, self.get_output_chapter_directory
            )
        return True


def make_pipeline_view(tmp_path, monkeypatch, ran_steps, upscale_saves_images=True):
    monkeypatch.setattr(pipeline_module, "open_directory", lambda path: None)

    error_messages = []
    parent_gui = SimpleNamespace(
        page=SimpleNamespace(client_storage={}),
        terminal_output=SimpleNamespace(
            terminal_output_list_view=None,
            update_terminal_with_error_message=error_messages.append,
        ),
        MagiPanelByPanelView=FakeStepView(
            "Pages to Panels",
            ran_steps,
            # Where the real Pages to Panels saves (never grouped by page in a Pipeline).
            lambda output, relative: get_panels_folder(output, relative),
        ),
        UpscaleImagesView=FakeStepView(
            "Upscale Images",
            ran_steps,
            (lambda output, relative: os.path.join(output, relative))
            if upscale_saves_images
            else None,
        ),
        ImagesToVideoView=FakeStepView("Images to Video", ran_steps),
        TranslateView=FakeStepView(
            "Translate",
            ran_steps,
            lambda output, relative: os.path.join(output, relative),
        ),
    )

    # Skip the Flet GUI setup. Only the pipeline logic is tested here.
    view = PipelineView.__new__(PipelineView)
    view.parent_gui = parent_gui
    view.input_directory = str(tmp_path / "One Piece")
    view.output_directory = str(tmp_path / "output")
    # The list of steps and their status under the Run button.
    view.step_status_column = ft.Column()
    view.cancel_button = ft.FilledTonalButton()
    view.cancelled = False
    save_image(str(tmp_path / "One Piece" / "Ch 1" / "page_1.png"))

    return view, error_messages


def get_step_statuses(view):
    # Each row is an icon, the step's name, and its time when it's done.
    return [
        (row.controls[1].value, row.controls[0].name)
        for row in view.step_status_column.controls
    ]


def test_later_steps_only_do_the_chapters_of_this_run(tmp_path, monkeypatch):
    ran_steps = []
    view, error_messages = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    # Left in the panels folder by an earlier run (the folders are kept between runs, to carry on), e.g. with another Sharpness.
    output = tmp_path / "output"
    save_image(str(output / "3-panels" / "One Piece" / "Ch 0" / "panel_1.png"))
    for chapter in ("Ch 2", "Ch 10"):
        save_image(str(tmp_path / "One Piece" / chapter / "page_1.png"))

    view.run_pipeline(["Pages to Panels", "Upscale Images"], view.input_directory)

    # Every step gets the chapters this run was given, in number order, and Upscale not Ch 0.
    chapters = ["Ch 1", "Ch 2", "Ch 10"]
    assert view.parent_gui.MagiPanelByPanelView.only_folders == [
        str(tmp_path / "One Piece" / chapter) for chapter in chapters
    ]
    assert view.parent_gui.UpscaleImagesView.only_folders == [
        str(output / "3-panels" / "One Piece" / chapter) for chapter in chapters
    ]
    assert error_messages == []


def test_the_chapters_of_a_run_skip_hidden_folders_and_a_series_cover(tmp_path):
    series = tmp_path / "One Piece"
    save_image(str(series / "Ch 1" / "page_1.png"))
    save_image(str(series / ".thumbnails" / "page_1.png"))
    assert pipeline_module.get_run_chapter_names(str(series)) == ["Ch 1"]

    # A series' cover next to its chapters isn't worked on (spec 60): the chapters are still the run's.
    save_image(str(series / "cover.png"))
    assert pipeline_module.get_run_chapter_names(str(series)) == ["Ch 1"]

    # A single chapter (images, no folders): every image is done, as before.
    assert pipeline_module.get_run_chapter_names(str(series / "Ch 1")) == []

    # A chapter with an empty folder in it (no images): still every image, not that folder.
    (series / "Ch 1" / "extras").mkdir()
    assert pipeline_module.get_run_chapter_names(str(series / "Ch 1")) == []


def test_a_series_cover_is_not_an_item_but_a_single_chapter_is(tmp_path):
    from panelyze.utils import get_image_folders

    series = tmp_path / "Shachou"
    save_image(str(series / "cover.jpg"))
    save_image(str(series / "Vol. 1 Ch. 3" / "00.png"))
    save_image(str(series / "Vol. 1 Ch. 4" / "00.png"))
    # A folder with nothing in it doesn't make the cover a chapter's neighbour.
    (series / "empty").mkdir()

    folders = [folder for folder, _ in get_image_folders(str(series))]
    assert folders == [str(series / "Vol. 1 Ch. 3"), str(series / "Vol. 1 Ch. 4")]

    # Only images and an empty folder: the images are the item.
    alone = tmp_path / "Alone"
    save_image(str(alone / "01.jpg"))
    (alone / "empty").mkdir()
    assert [folder for folder, _ in get_image_folders(str(alone))] == [str(alone)]

    # Only a series cover (its chapters were kept only as comic files): nothing to do.
    only_cover = tmp_path / "Only cover"
    save_image(str(only_cover / "cover.jpg"))
    assert list(get_image_folders(str(only_cover))) == []


def test_each_step_reads_the_folder_the_step_before_it_saved_to(tmp_path, monkeypatch):
    ran_steps = []
    view, error_messages = make_pipeline_view(tmp_path, monkeypatch, ran_steps)

    view.run_pipeline(
        ["Pages to Panels", "Upscale Images", "Images to Video"], view.input_directory
    )

    output = tmp_path / "output"
    assert ran_steps == [
        ("Pages to Panels", str(tmp_path / "One Piece")),
        (
            "Upscale Images",
            str(output / "3-panels" / "One Piece"),
        ),
        ("Images to Video", str(output / "4-upscaled-images" / "One Piece")),
    ]
    assert (output / "4-upscaled-images" / "One Piece" / "Ch 1" / "page_1.png").exists()
    assert error_messages == []
    # Every step is ticked under the Run button, with its time.
    assert get_step_statuses(view) == [
        (step, "check_circle")
        for step in ("Pages to Panels", "Upscale Images", "Images to Video")
    ]
    # Each row is a Row (an icon, the step's name, its time), typed only as a Control.
    assert all(
        cast(Any, row).controls[2].value.endswith("s")
        for row in view.step_status_column.controls
    )


def test_pages_translate_kept_as_they_were_are_said_in_a_yellow_line(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, error_messages = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    lines = []
    monkeypatch.setattr(
        pipeline_module,
        "add_line_to_terminal_output_list_view",
        lambda list_view, message, color=None: lines.append((message, color)),
    )
    view.parent_gui.TranslateView.skipped_pages = ["Ch 1/page_1.png"]

    view.run_pipeline(["Translate", "Pages to Panels"], view.input_directory)

    assert ("1 pages couldn't be translated", pipeline_module.Nord.YELLOW) in lines
    assert [step for step, _ in ran_steps] == ["Translate", "Pages to Panels"]


def test_pipeline_stops_when_a_step_saves_nothing(tmp_path, monkeypatch):
    ran_steps = []
    view, error_messages = make_pipeline_view(
        tmp_path, monkeypatch, ran_steps, upscale_saves_images=False
    )

    view.run_pipeline(["Upscale Images", "Images to Video"], view.input_directory)

    assert [step for step, _ in ran_steps] == ["Upscale Images"]
    assert "didn't save any images" in error_messages[-1]
    assert get_step_statuses(view) == [
        ("Upscale Images", "cancel"),
        ("Images to Video", "radio_button_unchecked"),
    ]
    first_row = cast(Any, view.step_status_column.controls[0])
    assert first_row.controls[2].value == "no images saved"


def test_pipeline_stops_when_a_step_fails(tmp_path, monkeypatch):
    ran_steps = []
    view, error_messages = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    view.parent_gui.MagiPanelByPanelView.start_job = (
        lambda input_directory, output_directory, only_folders=(): False
    )
    raw_output = SimpleNamespace(controls=[], update=lambda: None)
    view.parent_gui.terminal_output.terminal_output_list_view = raw_output

    view.run_pipeline(["Pages to Panels", "Upscale Images"], view.input_directory)

    assert ran_steps == []
    # The step's tab already showed its error in the Status view, so this only goes in the Log.
    assert error_messages == []
    assert 'Pipeline stopped. "Pages to Panels" failed' in raw_output.controls[-1].value
    # Under the Run button: the step that failed, and the one that never ran.
    assert get_step_statuses(view) == [
        ("Pages to Panels", "cancel"),
        ("Upscale Images", "radio_button_unchecked"),
    ]


def run_pipeline_and_get_opened_folders(tmp_path, monkeypatch, steps, chapters):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    for chapter in chapters:
        save_image(str(tmp_path / "One Piece" / chapter / "page_1.png"))

    opened_folders = []
    monkeypatch.setattr(pipeline_module, "open_directory", opened_folders.append)
    view.run_pipeline(steps, view.input_directory)
    return opened_folders


def test_one_chapter_opens_the_pipeline_folder_and_the_chapter_folder(
    tmp_path, monkeypatch
):
    opened_folders = run_pipeline_and_get_opened_folders(
        tmp_path, monkeypatch, ["Pages to Panels"], []
    )

    output = tmp_path / "output"
    assert opened_folders == [
        str(output),
        str(output / "3-panels" / "One Piece" / "Ch 1"),
    ]


def test_several_chapters_open_the_pipeline_folder_and_the_last_step_folder(
    tmp_path, monkeypatch
):
    opened_folders = run_pipeline_and_get_opened_folders(
        tmp_path, monkeypatch, ["Pages to Panels", "Upscale Images"], ["Ch 2"]
    )

    output = tmp_path / "output"
    assert opened_folders == [str(output), str(output / "4-upscaled-images")]


def test_a_video_opens_the_pipeline_folder_and_the_video_folder(tmp_path, monkeypatch):
    opened_folders = run_pipeline_and_get_opened_folders(
        tmp_path, monkeypatch, ["Pages to Panels", "Images to Video"], []
    )

    output = tmp_path / "output"
    assert opened_folders == [str(output), str(output / "5-videos")]


def test_step_output_folders_are_numbered_in_order():
    assert get_step_output_directory("/out", "Pages to Panels") == os.path.join(
        "/out", "3-panels"
    )


def test_settings_review_only_lists_the_selected_steps():
    storage = {
        "video_aspect_ratio": "9:16",
        "video_height": 1080,
        "video_extension": "mp4",
        "use_text_to_speech_azure": True,
        "tts_engine": "edge",
        "azure_voice_name": "en-US-AriaNeural",
    }

    review = get_settings_review(storage, ["Images to Video"])

    assert review == [
        ("Images to Video", "9:16, 1080p, mp4, Text-to-Speech (edge, en-US-AriaNeural)")
    ]


@pytest.mark.parametrize(
    "url, expected",
    [
        # MangaDex uses every Download setting.
        (
            "https://mangadex.org/title/x",
            "from MangaDex, language French, chapters 1 to 3, pages 2 to last, first upload of each chapter",
        ),
        # comix.to only uses the chapters.
        ("https://comix.to/title/w25zn-slam-dunk", "from Comix, chapters 1 to 3"),
        ("https://archive.org/details/x", "from the Internet Archive"),
        # A web page only uses "Only keep bigger images".
        (
            "https://example.com/chapter-1",
            "from the web page, only images at least 600px on the shorter side",
        ),
        # No link yet (or not a link): the MangaDex settings, marked as such.
        (
            "",
            "language French (MangaDex only), chapters 1 to 3, pages 2 to last, first upload of each chapter",
        ),
        (
            "not a link",
            "language French (MangaDex only), chapters 1 to 3, pages 2 to last, first upload of each chapter",
        ),
    ],
)
def test_settings_review_only_lists_the_download_settings_the_links_site_uses(
    url, expected
):
    storage = {
        "language": {"name": "French"},
        "use_start_and_end_chapters": True,
        "start_chapter": 1,
        "end_chapter": 3,
        "use_start_and_end_pages": True,
        "start_page": 2,
        "upload_choice": "first",
        "use_web_page_min_size": True,
        "web_page_min_size": "600",
    }

    assert dict(get_settings_review(storage, ["Download"], url))["Download"] == expected


def test_the_settings_review_changes_as_the_link_is_typed(make_gui):
    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.refresh_review()
    assert any("(MangaDex only)" in text for text in get_review_texts(gui))

    assert pipeline.mangadex_url_text_field.on_change == pipeline.handle_url_change
    pipeline.mangadex_url_text_field.value = "https://comix.to/title/w25zn-slam-dunk"
    pipeline.handle_url_change(None)

    texts = get_review_texts(gui)
    assert any(text.startswith("from Comix") for text in texts)
    assert not any("language" in text for text in texts)


@pytest.mark.parametrize(
    "sharpness, shown", [(3840, "4K"), ("7680", "8K"), (None, "1080p")]
)
def test_the_settings_review_shows_the_sharpness(sharpness, shown):
    # The dropdown saves it as text; a missing one is the default.
    storage = {"sharpness": sharpness, "noise_level": 0, "upscale_model": "best"}

    details = dict(get_settings_review(storage, ["Upscale Images"]))["Upscale Images"]

    assert details == f"{shown} sharpness, best model"


def test_the_settings_review_shows_the_smoothing_only_for_standard():
    storage = {"sharpness": 2560, "noise_level": "2", "upscale_model": "fast"}

    details = dict(get_settings_review(storage, ["Upscale Images"]))["Upscale Images"]

    assert details == "1440p sharpness, strong smoothing, standard model"


def test_ticking_download_shows_the_link_box_instead_of_the_input_folder(make_gui):
    from tests.fake_gui import fake_event

    pipeline = make_gui().PipelineView
    assert (
        pipeline.input_column.visible and not pipeline.mangadex_url_text_field.visible
    )

    pipeline.step_checkboxes["Download"].value = True
    pipeline.handle_steps_change(fake_event())
    assert (
        pipeline.mangadex_url_text_field.visible and not pipeline.input_column.visible
    )

    pipeline.step_checkboxes["Download"].value = False
    pipeline.handle_steps_change(fake_event())
    assert (
        pipeline.input_column.visible and not pipeline.mangadex_url_text_field.visible
    )


def test_settings_review_says_where_the_reading_direction_comes_from():
    def panel_by_panel_review(storage, steps):
        return dict(get_settings_review(storage, steps))["Pages to Panels"]

    assert "Automatic (from MangaDex or Comix)" in panel_by_panel_review(
        {}, ["Download", "Pages to Panels"]
    )
    assert "Automatic (from the images" in panel_by_panel_review(
        {"reading_direction": "auto"}, ["Pages to Panels"]
    )
    assert "Left to right (Comics)" in panel_by_panel_review(
        {"reading_direction": "ltr"}, ["Download", "Pages to Panels"]
    )


def get_review_texts(gui):
    from tests.fake_gui import get_all_controls
    import flet as ft

    return [
        control.value or ""
        for control in get_all_controls(gui.PipelineView.review_column)
        if isinstance(control, ft.Text)
    ]


def test_the_review_has_labelled_sections_for_the_steps_the_settings_and_the_final_result(
    make_gui,
):
    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Pages to Panels"].value = True
    pipeline.step_checkboxes["Upscale Images"].value = True

    pipeline.refresh_review()
    texts = get_review_texts(gui)

    assert texts[:1] == ["STEPS"]
    # Each step is shown as its number, then its icon, then its name.
    assert texts[1:5] == ["1.", "Pages to Panels", "2.", "Upscale Images"]
    assert "SETTINGS EACH STEP WILL USE" in texts
    assert "Pages to Panels" in texts and "Upscale Images" in texts
    assert "FINAL RESULT" in texts
    assert "The upscaled images will be saved in:" in texts
    assert os.path.join(pipeline.output_directory, "4-upscaled-images") in texts


def test_the_final_result_follows_the_last_step_picked(make_gui):
    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Images to Video"].value = True

    pipeline.refresh_review()

    assert "The videos will be saved in:" in get_review_texts(gui)


def test_the_review_asks_for_a_step_when_none_is_picked(make_gui):
    gui = make_gui()

    gui.PipelineView.refresh_review()

    assert get_review_texts(gui) == ["Pick at least one step."]


def test_panel_by_panel_reads_the_text_only_when_the_video_will_use_it(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    panel_by_panel = view.parent_gui.MagiPanelByPanelView
    read_text_when_run = []
    run_panel_by_panel = panel_by_panel.start_job
    panel_by_panel.start_job = lambda *args: (
        read_text_when_run.append(panel_by_panel.read_text_for_video)
        or run_panel_by_panel(*args)
    )
    storage = view.parent_gui.page.client_storage
    steps = ["Pages to Panels", "Images to Video"]

    storage.update(use_text_to_speech_azure=True)
    view.run_pipeline(steps, view.input_directory)
    # Highlighting needs where the text is on each panel, so the video reads the panels itself.
    storage.update(highlight_text_boxes_in_images=True)
    view.run_pipeline(steps, view.input_directory)
    # A fixed time per image doesn't use the text at all.
    storage.update(use_text_to_speech_azure=False, highlight_text_boxes_in_images=False)
    view.run_pipeline(steps, view.input_directory)

    assert read_text_when_run == [True, False, False]
    # It's only on for the Pipeline's own step.
    assert panel_by_panel.read_text_for_video is False


def test_the_review_says_when_panel_by_panel_reads_the_text():
    storage = {"use_reading_speed_wpm": True}

    review = dict(get_settings_review(storage, ["Pages to Panels", "Images to Video"]))

    assert review["Pages to Panels"].endswith(", also reads the text for the video")


def test_the_review_lists_the_spec_64_settings_that_are_on():
    on = {"hide_repeated_text": True, "bubbles_with_speaker": True}

    review = dict(get_settings_review(on, ["Pages to Panels"]))
    off = dict(get_settings_review({}, ["Pages to Panels"]))

    assert "hides repeated text" in review["Pages to Panels"]
    assert "keeps bubbles with their speaker" in review["Pages to Panels"]
    assert "hides repeated text" not in off["Pages to Panels"]


def test_upscaling_keeps_the_text_panel_by_panel_read_with_the_images(
    make_gui, tmp_path, monkeypatch
):
    import panelyze.gui_classes.UpscaleImagesView as upscale_module

    gui = make_gui()

    def fake_waifu2x(input_image, output_image, image_format, **kwargs):
        # "Upscales" a whole folder by saving its images as they are, in the output format.
        for file_name in os.listdir(input_image):
            with Image.open(os.path.join(input_image, file_name)) as image:
                image.save(
                    os.path.join(
                        output_image, f"{os.path.splitext(file_name)[0]}.{image_format}"
                    )
                )

    monkeypatch.setattr(upscale_module, "upscale_with_waifu2x", fake_waifu2x)
    monkeypatch.setattr(
        upscale_module,
        "ProcessManager",
        lambda: SimpleNamespace(process=SimpleNamespace(returncode=0)),
    )
    chapter = tmp_path / "panels" / "Ch 1"
    save_image(str(chapter / "panel_1.png"))
    (chapter / "panel-text.json").write_text('[["Hello."]]')
    (chapter / "reading-direction.txt").write_text("ltr")
    upscaled_chapter = tmp_path / "upscaled" / "panels" / "Ch 1"

    def upscale():
        gui.UpscaleImagesView.process_image_folder(
            str(chapter),
            [{"name": "panel_1.png"}],
            str(tmp_path / "panels"),
            str(tmp_path / "upscaled"),
        )

    upscale()
    assert (upscaled_chapter / "panel_1.webp").exists()
    assert (upscaled_chapter / "panel-text.json").read_text() == '[["Hello."]]'
    assert (upscaled_chapter / "reading-direction.txt").read_text() == "ltr"

    # Panels made later without the text: the old text must not be used for them.
    (chapter / "panel-text.json").unlink()
    (chapter / "reading-direction.txt").unlink()
    upscale()
    assert not (upscaled_chapter / "panel-text.json").exists()
    assert not (upscaled_chapter / "reading-direction.txt").exists()


def run_panel_by_panel_on_picked_input(gui, tmp_path, monkeypatch):
    """
    Runs only Pages to Panels (faked) and returns the chapter folders and pages it was given.
    """
    from tests.fake_gui import fake_event

    given_pages = []
    given_folders = []

    def fake_start_job(input_directory, output_directory, only_folders=()):
        given_folders.append(input_directory)
        for directory, _, file_names in os.walk(input_directory):
            for file_name in sorted(file_names):
                given_pages.append(
                    os.path.relpath(os.path.join(directory, file_name), input_directory)
                )
        save_image(os.path.join(output_directory, "x", "1.png"))
        return True

    pipeline = gui.PipelineView
    monkeypatch.setattr(gui.MagiPanelByPanelView, "start_job", fake_start_job)
    pipeline.step_checkboxes["Pages to Panels"].value = True
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())
    # The temporary folder is deleted afterwards.
    assert given_folders and not os.path.exists(given_folders[0])
    return given_pages


def test_picked_comic_files_flow_into_panel_by_panel(make_gui, tmp_path, monkeypatch):
    import zipfile
    from tests.fake_gui import fake_event

    gui = make_gui()
    cbz_path = tmp_path / "Invincible 001.cbz"
    with zipfile.ZipFile(cbz_path, "w") as cbz:
        cbz.writestr("2.png", b"2")
        cbz.writestr("1.png", b"1")
    gui.PipelineView.handle_comic_files_picked(
        fake_event(
            files=[
                SimpleNamespace(path=str(cbz_path)),
                SimpleNamespace(path=str(tmp_path / "notes.txt")),
            ]
        )
    )

    assert gui.PipelineView.input_comic_paths == [str(cbz_path)]
    assert run_panel_by_panel_on_picked_input(gui, tmp_path, monkeypatch) == [
        "001.png",
        "002.png",
    ]


def test_picking_one_input_clears_the_others(make_gui, tmp_path):
    from tests.fake_gui import fake_event

    gui = make_gui()
    pipeline = gui.PipelineView

    pipeline.handle_comic_files_picked(
        fake_event(files=[SimpleNamespace(path=str(tmp_path / "a.cbz"))])
    )
    pipeline.handle_images_picked(
        fake_event(files=[SimpleNamespace(path=str(tmp_path / "1.png"))])
    )
    assert pipeline.input_comic_paths == []

    pipeline.handle_directory_picked(fake_event(path=str(tmp_path)), "input")
    assert pipeline.input_image_paths == [] and pipeline.input_directory == str(
        tmp_path
    )


@pytest.mark.parametrize(
    "url, expected_downloader",
    [
        ("https://comix.to/title/w25zn-slam-dunk", "Comix"),
        ("https://mangadex.org/chapter/abc", "MangaDex"),
    ],
)
def test_the_download_step_uses_the_site_the_link_is_from(
    make_gui, tmp_path, monkeypatch, url, expected_downloader
):
    from tests.fake_gui import fake_event

    used = []

    def fake_downloader(name):
        def download(
            url,
            output_directory,
            terminal_output_list_view,
            storage,
            cancel_button=None,
            comic_files_output_folder=None,
        ):
            used.append((name, url))
            save_image(
                os.path.join(output_directory, "Slam Dunk", "Chapter_1", "001.png")
            )

        return download

    from panelyze.gui_classes import MangaDexDownloaderView

    monkeypatch.setattr(
        MangaDexDownloaderView, "download_from_comix", fake_downloader("Comix")
    )
    monkeypatch.setattr(
        MangaDexDownloaderView, "download_from_mangadex", fake_downloader("MangaDex")
    )
    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.mangadex_url_text_field.value = url
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())

    assert used == [(expected_downloader, url)]
    assert (
        tmp_path / "out" / "1-downloads" / "Slam Dunk" / "Chapter_1" / "001.png"
    ).exists()


def test_the_pipeline_refuses_download_text_that_is_not_a_link(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event

    gui = make_gui()
    errors = []
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.mangadex_url_text_field.value = "slam dunk"
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())

    assert errors == [
        "ERROR: Not a web link (it should start with https://): slam dunk"
    ]
    assert not (tmp_path / "out").exists()


def test_after_a_download_the_next_steps_start_from_the_series_folder(tmp_path):
    from panelyze.gui_classes.PipelineView import get_next_step_input_directory

    downloads = tmp_path / "1-downloads"
    (downloads / "Shachou to Sake to Hoshi" / "Ch 8").mkdir(parents=True)
    # So the next steps save to "3-panels/Shachou to Sake to Hoshi", not "3-panels/1-downloads/Shachou to Sake to Hoshi".
    assert get_next_step_input_directory("Download", "", str(downloads)) == str(
        downloads / "Shachou to Sake to Hoshi"
    )
    # Its comic files (from an earlier run) aren't a second series.
    (downloads / "Comic Files" / "Shachou to Sake to Hoshi").mkdir(parents=True)
    assert get_next_step_input_directory("Download", "", str(downloads)) == str(
        downloads / "Shachou to Sake to Hoshi"
    )

    # A MangaDex list of several series: the whole folder.
    (downloads / "Bleach").mkdir()
    assert get_next_step_input_directory("Download", "", str(downloads)) == str(
        downloads
    )


def test_cancel_stops_the_step_that_is_running_and_the_steps_after_it(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event

    gui = make_gui()
    pipeline = gui.PipelineView
    for step in ("Pages to Panels", "Upscale Images"):
        pipeline.step_checkboxes[step].value = True
    for chapter in ("Ch 1", "Ch 2"):
        save_image(str(tmp_path / "One Piece" / chapter / "page_1.png"))
    pipeline.input_directory = str(tmp_path / "One Piece")
    pipeline.output_directory = str(tmp_path / "out")
    split = []
    seen = []

    def split_and_click_cancel(image_folder, *args):
        split.append(os.path.basename(image_folder))
        seen.append((pipeline.cancel_button.visible, pipeline.cancel_button.disabled))
        pipeline.cancel_button.on_click(fake_event())
        seen.append((pipeline.cancel_button.text, pipeline.cancel_button.disabled))

    monkeypatch.setattr(
        gui.MagiPanelByPanelView, "process_image_folder", split_and_click_cancel
    )
    monkeypatch.setattr(
        gui.UpscaleImagesView,
        "start_job",
        lambda *args: pytest.fail("Upscale shouldn't start"),
    )

    pipeline.handle_run_pipeline(fake_event())

    # Shown and clickable while it runs, "Stopping..." once clicked, and the chapter after the current one isn't split.
    assert seen == [(True, False), ("Stopping...", True)]
    assert split == ["Ch 1"]
    assert get_step_statuses(pipeline) == [
        ("Pages to Panels", "do_not_disturb_on"),
        ("Upscale Images", "radio_button_unchecked"),
    ]
    # Shown as cancelled (with its timer), not as an error.
    panel = gui.terminal_output.progress_panel
    assert panel.title.startswith('Pipeline stopped at "Pages to Panels"')
    assert panel.state == "cancelled" and panel.ended_at is not None
    # Hidden and ready for the next run.
    assert not pipeline.cancel_button.visible and gui.is_job_running is False


def test_cancel_stops_the_download_step(make_gui, tmp_path, monkeypatch):
    from panelyze.gui_classes import MangaDexDownloaderView
    from tests.fake_gui import fake_event
    from panelyze.utils import DownloadCancelled, get_cancel_event

    def download_until_cancelled(
        url, output_directory, terminal_output_list_view, storage, cancel_button=None
    ):
        # Like the real downloaders: Cancel now sets their own flag.
        cancel_event = get_cancel_event(cancel_button)
        assert cancel_button is not None
        cancel_button.on_click(fake_event())
        assert cancel_event.is_set()
        raise DownloadCancelled("Download cancelled")

    monkeypatch.setattr(
        MangaDexDownloaderView, "download_from_mangadex", download_until_cancelled
    )
    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.step_checkboxes["Pages to Panels"].value = True
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/chapter/abc"
    pipeline.output_directory = str(tmp_path / "out")
    monkeypatch.setattr(
        gui.MagiPanelByPanelView,
        "start_job",
        lambda *args: pytest.fail("Pages to Panels shouldn't start"),
    )

    pipeline.handle_run_pipeline(fake_event())

    assert get_step_statuses(pipeline) == [
        ("Download", "do_not_disturb_on"),
        ("Pages to Panels", "radio_button_unchecked"),
    ]
    assert gui.terminal_output.progress_panel.state == "cancelled"
    assert not pipeline.cancel_button.visible and pipeline.cancel_button.text == "Stop"


def test_a_step_that_finishes_after_cancel_still_stops_the_next_one(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event

    gui = make_gui()
    pipeline = gui.PipelineView
    for step in ("Pages to Panels", "Upscale Images"):
        pipeline.step_checkboxes[step].value = True
    save_image(str(tmp_path / "One Piece" / "Ch 1" / "page_1.png"))
    pipeline.input_directory = str(tmp_path / "One Piece")
    pipeline.output_directory = str(tmp_path / "out")

    def split_and_click_cancel(image_folder, images, input_directory, output_directory):
        # Cancel on the last chapter: the chapter still finishes.
        pipeline.cancel_button.on_click(fake_event())
        save_image(os.path.join(output_directory, "One Piece", "Ch 1", "panel_1.png"))

    monkeypatch.setattr(
        gui.MagiPanelByPanelView, "process_image_folder", split_and_click_cancel
    )
    monkeypatch.setattr(
        gui.UpscaleImagesView,
        "start_job",
        lambda *args: pytest.fail("Upscale shouldn't start"),
    )

    pipeline.handle_run_pipeline(fake_event())

    assert get_step_statuses(pipeline) == [
        ("Pages to Panels", "check_circle"),
        ("Upscale Images", "do_not_disturb_on"),
    ]


def test_the_pipeline_refuses_an_input_inside_a_step_folder_it_would_clear(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event

    gui = make_gui()
    errors = []
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )
    pipeline = gui.PipelineView
    # Upscaled panels from an earlier run, picked as the input of a new run whose Upscale step saves to "4-upscaled-images" (and deletes old images there).
    picked = (
        tmp_path / "out" / get_step_output_directory("", "Upscale Images") / "One Piece"
    )
    picked.mkdir(parents=True)
    (picked / "panel_1.png").write_bytes(b"hours of upscaling")
    for step in ("Pages to Panels", "Upscale Images"):
        pipeline.step_checkboxes[step].value = True
    pipeline.input_directory = str(picked)
    pipeline.output_directory = str(tmp_path / "out")
    ran = []
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *args: ran.append(args))

    pipeline.handle_run_pipeline(fake_event())

    assert ran == []
    assert len(errors) == 1 and "the Pipeline saves to" in errors[0]
    assert (picked / "panel_1.png").read_bytes() == b"hours of upscaling"
    assert gui.is_job_running is False


def test_when_a_step_fails_the_status_keeps_its_own_error(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event

    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Upscale Images"].value = True
    save_image(str(tmp_path / "One Piece" / "Ch 1" / "panel_1.png"))
    pipeline.input_directory = str(tmp_path / "One Piece")
    pipeline.output_directory = str(tmp_path / "out")

    def fail_like_upscale(*args):
        # What the Upscale tab shows when waifu2x is missing.
        gui.terminal_output.update_terminal_with_error_message(
            'ERROR: "waifu2x-ncnn-vulkan" was not found.'
        )
        return False

    monkeypatch.setattr(gui.UpscaleImagesView, "start_job", fail_like_upscale)

    pipeline.handle_run_pipeline(fake_event())

    panel = gui.terminal_output.progress_panel
    assert (
        panel.state == "failed"
        and panel.detail == '"waifu2x-ncnn-vulkan" was not found.'
    )
    terminal_lines = gui.terminal_output.terminal_output_list_view.controls
    assert 'Pipeline stopped. "Upscale Images" failed' in terminal_lines[-1].value


def test_picked_comic_files_inside_a_step_folder_are_fine_since_they_are_copied_first(
    make_gui, tmp_path
):
    gui = make_gui()
    pipeline = gui.PipelineView
    step_folder = tmp_path / "out" / get_step_output_directory("", "Upscale Images")
    step_folder.mkdir(parents=True)
    (step_folder / "Ch 1.cbz").write_bytes(b"comic")
    for step in ("Upscale Images", "Images to Video"):
        pipeline.step_checkboxes[step].value = True
    pipeline.input_comic_paths = [str(step_folder / "Ch 1.cbz")]
    pipeline.input_directory = str(step_folder)
    pipeline.output_directory = str(tmp_path / "out")

    assert pipeline.get_error_before_running(pipeline.get_selected_steps()) is None


@pytest.mark.parametrize(
    "url, refused",
    [
        ("https://mangadex.org/chapter/a87c5bcd-2bea-46eb-84d8-a7cc167fa881/14", True),
        ("https://comix.to/title/w25zn-slam-dunk/2256865-chapter-274", True),
        ("https://www.mangadex.org/chapter/abc", True),
        ("https://mangadex.org/title/7991e715-40ae-4c3e-b0e0-aa8bee90ece7", False),
        ("https://comix.to/title/w25zn-slam-dunk", False),
    ],
)
def test_a_one_chapter_link_with_a_chapter_range_is_refused(url, refused):
    from panelyze.gui_classes.MangaDexDownloaderView import (
        check_chapter_range_fits_link,
    )

    with_range = {
        "use_start_and_end_chapters": True,
        "start_chapter": "3",
        "end_chapter": "4",
    }
    if refused:
        with pytest.raises(ValueError, match='"chapters 3 to 4"'):
            check_chapter_range_fits_link(url, with_range)
    else:
        check_chapter_range_fits_link(url, with_range)
    if refused:
        # Only one end filled in is a range too.
        with pytest.raises(ValueError, match='"chapters 3 to last"'):
            check_chapter_range_fits_link(url, {**with_range, "end_chapter": ""})
    # Without a range (unticked, or ticked but empty), any link is fine.
    check_chapter_range_fits_link(
        url, {**with_range, "use_start_and_end_chapters": False}
    )
    check_chapter_range_fits_link(
        url, {**with_range, "start_chapter": "", "end_chapter": ""}
    )


def test_the_pipeline_refuses_a_one_chapter_link_with_a_chapter_range(
    make_gui, tmp_path
):
    gui = make_gui()
    pipeline = gui.PipelineView
    storage = gui.page.client_storage
    storage.set("use_start_and_end_chapters", True)
    storage.set("start_chapter", "3")
    storage.set("end_chapter", "4")
    pipeline.output_directory = str(tmp_path)
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/chapter/abc/14"
    assert "one chapter" in pipeline.get_error_before_running(["Download"])


def test_after_a_download_only_the_chapters_the_link_asked_for_are_worked_on(
    tmp_path,
):
    from panelyze.utils import DownloadSummary

    downloads = tmp_path / "1-downloads"
    # Left by earlier runs ("1-downloads" is kept): another chapter, and another series.
    for chapter in ("Shachou/Ch 48", "Shachou/Ch 3", "Shachou/Ch 4", "Slam Dunk/Ch 1"):
        save_image(str(downloads / chapter / "001.png"))
    shachou = str(downloads / "Shachou")

    # Ch. 3 downloaded now, ch. 4 already there: both are this run's, not ch. 48.
    summary = DownloadSummary(
        "Downloaded",
        shachou,
        [os.path.join(shachou, "Ch 4"), os.path.join(shachou, "Ch 3")],
    )
    assert pipeline_module.get_downloaded_input(str(downloads), summary) == (
        shachou,
        ["Ch 3", "Ch 4"],
    )

    # Several series (a MangaDex list): those series, from the downloads folder (a step names a chapter after its series folder, so the next steps get whole series; not another series left there).
    save_image(str(downloads / "Yotsuba" / "Ch 1" / "001.png"))
    summary = DownloadSummary(
        "Downloaded",
        str(downloads),
        [os.path.join(shachou, "Ch 3"), str(downloads / "Slam Dunk" / "Ch 1")],
    )
    assert pipeline_module.get_downloaded_input(str(downloads), summary) == (
        str(downloads),
        ["Shachou", "Slam Dunk"],
    )

    # Only a folder with images right in it (a web page, an Internet Archive item): that folder, all of it.
    summary = DownloadSummary("Downloaded", str(downloads / "Slam Dunk" / "Ch 1"))
    assert pipeline_module.get_downloaded_input(str(downloads), summary) == (
        str(downloads / "Slam Dunk" / "Ch 1"),
        None,
    )

    # A series folder but none of the link's chapters (nothing it asked for is there): nothing, so the Pipeline stops instead of doing ch. 48.
    summary = DownloadSummary("Nothing new to download", shachou)
    assert pipeline_module.get_downloaded_input(str(downloads), summary) == (
        None,
        None,
    )


def test_the_download_step_keeps_what_earlier_runs_downloaded(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event
    from panelyze.gui_classes import MangaDexDownloaderView

    def download(
        url, output_directory, terminal_output_list_view, storage, cancel_button=None
    ):
        save_image(os.path.join(output_directory, "Shachou", "Ch 3", "001.png"))

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    earlier = tmp_path / "out" / "1-downloads" / "Shachou" / "Ch 48" / "001.png"
    save_image(str(earlier))
    gui = make_gui()
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/title/abc"
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())

    # Kept, so the downloader can skip it the next time it's asked for.
    assert earlier.exists()


def test_a_download_only_pipeline_makes_the_comic_files_in_comic_files(
    make_gui, tmp_path, monkeypatch
):
    from tests.fake_gui import fake_event
    from panelyze.gui_classes import MangaDexDownloaderView
    from panelyze.utils import DownloadSummary

    series = tmp_path / "out" / "1-downloads" / "Shachou"
    # Downloaded in an earlier run with comic files off: nothing new now.
    for chapter in ("Ch 3", "Ch 4"):
        save_image(str(series / chapter / "001.png"))

    def download(
        url, output_directory, terminal_output_list_view, storage, cancel_button=None
    ):
        return DownloadSummary(
            "Nothing new to download",
            str(series),
            [str(series / "Ch 3"), str(series / "Ch 4")],
        )

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/title/abc"
    pipeline.output_directory = str(tmp_path / "out")

    pipeline.handle_run_pipeline(fake_event())

    comic_files = tmp_path / "out" / "1-downloads" / "Comic Files" / "Shachou"
    assert (comic_files / "Ch 3.cbz").exists() and (comic_files / "Ch 4.cbz").exists()
    assert not (series / "Ch 3.cbz").exists()


@pytest.mark.parametrize("download_is_last_step", [True, False])
def test_keep_only_comic_files_keeps_the_downloads_a_later_step_needs(
    make_gui, tmp_path, monkeypatch, download_is_last_step
):
    from panelyze.gui_classes import MangaDexDownloaderView
    from panelyze.utils import DownloadSummary

    series = tmp_path / "out" / "1-downloads" / "Shachou"
    for chapter in ("Ch 3", "Ch 4"):
        save_image(str(series / chapter / "001.png"))

    def download(
        url,
        output_directory,
        terminal_output_list_view,
        storage,
        cancel_button=None,
        comic_files_output_folder=None,
        comic_file_steps=None,
    ):
        return DownloadSummary("Downloaded Shachou", str(series))

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", True)
    pipeline = gui.PipelineView
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/title/abc"
    # Download alone, or Download then Images to Video (which needs the images).
    pipeline.download_is_last_step = download_is_last_step
    pipeline.download_comic_files = []

    pipeline.run_step(
        "Download", None, str(tmp_path / "out" / "1-downloads"), makes_comic_files=True
    )

    comic_files = tmp_path / "out" / "1-downloads" / "Comic Files" / "Shachou"
    assert (comic_files / "Ch 3.cbz").exists()
    assert (series / "Ch 3" / "001.png").exists() != download_is_last_step


def test_the_download_step_makes_no_comic_files_for_the_whole_downloads_folder(
    make_gui, tmp_path, monkeypatch
):
    from panelyze.gui_classes import MangaDexDownloaderView
    from panelyze.utils import DownloadSummary

    downloads = tmp_path / "out" / "1-downloads"
    # A MangaDex list: two series, so the download's folder is the downloads folder.
    for series in ("Shachou", "Slam Dunk"):
        save_image(str(downloads / series / "Ch 1" / "001.png"))

    def download(
        url, output_directory, terminal_output_list_view, storage, cancel_button=None
    ):
        return DownloadSummary("Downloaded 2 series", str(downloads))

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    pipeline = gui.PipelineView
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/list/abc"
    pipeline.download_is_last_step = True
    pipeline.download_comic_files = []

    pipeline.run_step("Download", None, str(downloads), makes_comic_files=True)

    assert list(downloads.rglob("*.cbz")) == []
    assert pipeline.download_comic_files == []


def test_the_download_step_lists_only_this_run_s_comic_files(
    make_gui, tmp_path, monkeypatch
):
    from panelyze.gui_classes import MangaDexDownloaderView
    from panelyze.utils import DownloadSummary

    series = tmp_path / "out" / "1-downloads" / "Shachou"
    # Ch 1 from an earlier run, Ch 2 now.
    for chapter in ("Ch 1", "Ch 2"):
        save_image(str(series / chapter / "001.png"))

    def download(
        url, output_directory, terminal_output_list_view, storage, cancel_button=None
    ):
        return DownloadSummary("Downloaded", str(series), [str(series / "Ch 2")])

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    pipeline = gui.PipelineView
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/title/abc"
    pipeline.download_is_last_step = True
    pipeline.download_comic_files = []

    pipeline.run_step(
        "Download", None, str(tmp_path / "out" / "1-downloads"), makes_comic_files=True
    )

    assert pipeline.download_comic_files == [
        str(tmp_path / "out" / "1-downloads" / "Comic Files" / "Shachou" / "Ch 2.cbz")
    ]


def test_the_step_list_says_how_many_chapters_were_already_done(make_gui):
    gui = make_gui()
    upscale = gui.UpscaleImagesView
    upscale.kept_chapters = ["Ch 1", "Ch 2"]

    assert gui.PipelineView.get_kept_note("Upscale Images") == (
        " · 2 already done (kept)"
    )
    upscale.kept_chapters_with_new_comic_files = 2
    assert gui.PipelineView.get_kept_note("Upscale Images") == (
        " · 2 already done (kept), comic files made now"
    )
    # Nothing to say for a step that kept nothing, or the Download step.
    assert gui.PipelineView.get_kept_note("Pages to Panels") == ""
    assert gui.PipelineView.get_kept_note("Download") == ""


def test_a_pipeline_whose_chapters_are_all_kept_as_comic_files_does_nothing_again(
    make_gui, tmp_path, monkeypatch
):
    from panelyze.gui_classes import MangaDexDownloaderView
    from panelyze.utils import with_kept_comic_files
    from tests.fake_gui import fake_event

    output = tmp_path / "out"
    series = output / "1-downloads" / "Shachou"
    series.mkdir(parents=True)
    comic_file = output / "3-panels" / "Comic Files" / "Shachou" / "Ch 3.cbz"
    comic_file.parent.mkdir(parents=True)
    comic_file.write_bytes(b"cbz")
    asked_for = []

    def download(
        url,
        output_directory,
        terminal_output_list_view,
        storage,
        cancel_button=None,
        comic_files_output_folder=None,
        comic_file_steps=None,
    ):
        # The downloader is told where the comic files it should look for are: the last image step's.
        asked_for.append(comic_files_output_folder)
        return with_kept_comic_files(None, [str(comic_file)], str(series))

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", True)
    pipeline = gui.PipelineView
    pipeline.step_checkboxes["Download"].value = True
    pipeline.step_checkboxes["Pages to Panels"].value = True
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/title/abc"
    pipeline.output_directory = str(output)
    monkeypatch.setattr(
        gui.MagiPanelByPanelView,
        "start_job",
        lambda *args: pytest.fail("Pages to Panels has nothing to do"),
    )
    messages = []
    monkeypatch.setattr(pipeline, "show_progress_message", messages.append)

    pipeline.handle_run_pipeline(fake_event())

    assert asked_for == [str(output / "3-panels")]
    assert get_step_statuses(pipeline) == [
        ("Download", "check_circle"),
        ("Pages to Panels", "check_circle"),
    ]
    [finished] = [m for m in messages if m.startswith("Pipeline finished")]
    # The kept chapter's comic file is this run's.
    assert "1 comic file in 3-panels" in finished.replace(os.sep, "/")


def run_video_pipeline_with_a_kept_chapter(
    make_gui, tmp_path, monkeypatch, new=(), video_fails=False
):
    """
    Download, Pages to Panels and Images to Video with "Keep only the comic files", where Ch 3 is only kept as a comic file and "new" are downloaded now. Returns (the pipeline, [each step that ran, its chapters with their files]).
    """
    from panelyze.gui_classes import MangaDexDownloaderView
    from panelyze.utils import (
        DownloadSummary,
        save_folder_as_cbz,
        with_kept_comic_files,
    )
    from tests.fake_gui import fake_event

    output = tmp_path / "out"
    series = output / "1-downloads" / "Shachou"
    panels = output / "3-panels" / "Shachou"
    comic_file = output / "3-panels" / "Comic Files" / "Shachou" / "Ch 3.cbz"
    (panels / "Ch 3").mkdir(parents=True)
    (panels / "Ch 3" / "panel_1.png").write_bytes(b"kept panel")
    (panels / "Ch 3" / "panel-text.json").write_text("[[]]")
    save_folder_as_cbz(
        str(panels / "Ch 3"), comic_file=str(comic_file), steps=["Pages to Panels"]
    )
    shutil.rmtree(panels / "Ch 3")
    series.mkdir(parents=True)

    def download(*args, comic_files_output_folder=None, comic_file_steps=None):
        assert comic_files_output_folder == str(output / "3-panels")
        assert comic_file_steps == ["Pages to Panels"]
        for name in new:
            (series / name).mkdir()
            (series / name / "001.png").write_bytes(b"page")
        folders = [str(series / name) for name in new]
        summary = DownloadSummary("Downloaded", str(series), folders) if new else None
        return with_kept_comic_files(summary, [str(comic_file)], str(series))

    monkeypatch.setattr(MangaDexDownloaderView, "download_from_mangadex", download)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", True)
    ran = []

    def start_job(step):
        def start(input_directory, output_directory, only_folders=()):
            assert os.path.isdir(input_directory)
            ran.append(
                (
                    step,
                    {
                        os.path.basename(folder): sorted(os.listdir(folder))
                        for folder in only_folders
                    },
                )
            )
            if step == "Pages to Panels":
                for folder in only_folders:
                    chapter = panels / os.path.basename(folder)
                    chapter.mkdir(parents=True)
                    (chapter / "panel_1.png").write_bytes(b"new panel")
            return not (video_fails and step == "Images to Video")

        return start

    for view, step in (
        (gui.MagiPanelByPanelView, "Pages to Panels"),
        (gui.ImagesToVideoView, "Images to Video"),
    ):
        monkeypatch.setattr(view, "start_job", start_job(step))
    pipeline = gui.PipelineView
    for step in ("Download", "Pages to Panels", "Images to Video"):
        pipeline.step_checkboxes[step].value = True
    pipeline.mangadex_url_text_field.value = "https://mangadex.org/title/abc"
    pipeline.output_directory = str(output)

    pipeline.handle_run_pipeline(fake_event())

    assert [status for _, status in get_step_statuses(pipeline)] == [
        "check_circle",
        "check_circle",
        "cancel" if video_fails else "check_circle",
    ]
    # Only its comic file is left again.
    assert comic_file.is_file() and not (panels / "Ch 3").exists()
    return ran


def test_a_video_is_made_from_the_comic_files_of_kept_chapters(
    make_gui, tmp_path, monkeypatch
):
    assert run_video_pipeline_with_a_kept_chapter(make_gui, tmp_path, monkeypatch) == [
        ("Images to Video", {"Ch 3": ["panel-text.json", "panel_1.png"]})
    ]


def test_a_video_run_makes_only_the_new_chapters_panels(
    make_gui, tmp_path, monkeypatch
):
    ran = run_video_pipeline_with_a_kept_chapter(
        make_gui, tmp_path, monkeypatch, new=["Ch 4"]
    )

    assert ran == [
        ("Pages to Panels", {"Ch 4": ["001.png"]}),
        (
            "Images to Video",
            {"Ch 4": ["panel_1.png"], "Ch 3": ["panel-text.json", "panel_1.png"]},
        ),
    ]


def test_a_failed_video_leaves_only_the_comic_file_too(make_gui, tmp_path, monkeypatch):
    run_video_pipeline_with_a_kept_chapter(
        make_gui, tmp_path, monkeypatch, video_fails=True
    )


def test_other_sites_are_not_told_about_kept_chapters(make_gui):
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", True)
    gui.PipelineView.output_directory = "out"

    assert gui.PipelineView.get_kept_chapter_options("the web page") == {}
    assert gui.PipelineView.get_kept_chapter_options("Comix") != {}


def test_the_steps_after_a_download_grouped_by_volume_get_the_series(tmp_path):
    from panelyze.utils import DownloadSummary

    downloads = tmp_path / "1-downloads"
    shachou = downloads / "Shachou"
    for chapter in ("Vol. 1/Vol. 1 Ch. 7.5", "Vol. 2/Vol. 2 Ch. 8"):
        save_image(str(shachou / chapter / "001.png"))

    for chapters in (
        ["Vol. 1/Vol. 1 Ch. 7.5"],
        ["Vol. 1/Vol. 1 Ch. 7.5", "Vol. 2/Vol. 2 Ch. 8"],
    ):
        summary = DownloadSummary(
            "Downloaded",
            str(shachou),
            [os.path.join(shachou, chapter) for chapter in chapters],
        )
        # The series, so the next steps' folders are named after it ("3-panels/Shachou/Vol. 1/..."), even with one volume.
        assert pipeline_module.get_downloaded_input(str(downloads), summary) == (
            str(shachou),
            [os.path.normpath(chapter) for chapter in chapters],
        )
