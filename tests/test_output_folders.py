import os
import platform
import shutil
from types import SimpleNamespace

import flet as ft
import pytest

from panelyze.default_settings import OUTPUT_SUBFOLDERS, PANELYZE_FOLDER
from tests.fake_gui import fake_event, wait_for_thumbnails
from tests.fake_pages import TINY_IMAGE

OUTPUT_SETTINGS = {
    "MangaDexDownloaderView": "output_directory_mangadex",
    "MagiPanelByPanelView": "output_directory_panel_by_panel",
    "UpscaleImagesView": "output_directory_upscale_images",
    "ImagesToVideoView": "output_directory_images_to_video",
    "PipelineView": "output_directory_pipeline",
}


def get_directories(gui, view_name):
    return getattr(gui, view_name).pick_input_output_directories_container


def default_folder(output_setting_key, panelyze_folder=PANELYZE_FOLDER):
    return os.path.join(panelyze_folder, OUTPUT_SUBFOLDERS[output_setting_key])


def test_every_tool_has_its_own_default_output_folder_in_documents():
    folders = [default_folder(key) for key in OUTPUT_SETTINGS.values()]

    assert len(set(folders)) == len(folders)
    assert all(os.path.dirname(folder) == PANELYZE_FOLDER for folder in folders)
    assert PANELYZE_FOLDER == os.path.join(
        os.path.expanduser("~"), "Documents", "Panelyze"
    )


def test_the_job_tabs_start_with_their_default_output_folder(make_gui):
    gui = make_gui()

    for view_name in ["MagiPanelByPanelView", "UpscaleImagesView", "ImagesToVideoView"]:
        directories = get_directories(gui, view_name)
        expected_folder = default_folder(OUTPUT_SETTINGS[view_name])

        assert directories.output_directory == expected_folder
        assert directories.output_directory_row_text.value == expected_folder
        assert directories.selected_output_directory_row.visible
        # Nothing is saved as picked until the user picks a folder.
        assert gui.page.client_storage.get(OUTPUT_SETTINGS[view_name]) == ""

    assert gui.PipelineView.output_directory == default_folder(
        "output_directory_pipeline"
    )


@pytest.mark.parametrize(
    "view_name", ["MagiPanelByPanelView", "UpscaleImagesView", "ImagesToVideoView"]
)
def test_the_clear_button_empties_the_input_and_goes_back_to_the_default_output_folder(
    make_gui, tmp_path, view_name
):
    gui = make_gui()
    directories = get_directories(gui, view_name)
    chapter = tmp_path / "Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    (chapter / "1.png").write_bytes(b"")
    directories.pick_input_files_result(fake_event(path=str(tmp_path / "Manga")))
    directories.pick_output_files_result(fake_event(path=str(tmp_path / "out")))

    directories.handle_clear_all_directories(fake_event())

    assert not directories.input_directory
    assert (
        directories.pick_input_directory_column.visible
        and not directories.selected_input_directory_row.visible
    )
    assert directories.output_directory == default_folder(OUTPUT_SETTINGS[view_name])


def test_a_picked_output_folder_is_remembered_and_can_go_back_to_the_default(
    make_gui, tmp_path
):
    gui = make_gui()
    directories = get_directories(gui, "UpscaleImagesView")

    directories.pick_output_files_result(fake_event(path=str(tmp_path)))

    assert directories.output_directory == str(tmp_path)
    assert gui.page.client_storage.get("output_directory_upscale_images") == str(
        tmp_path
    )
    # A new window (the app opened again) uses it.
    assert get_directories(
        make_gui_again(gui), "UpscaleImagesView"
    ).output_directory == str(tmp_path)

    directories.handle_clear_output_directory(fake_event())

    assert directories.output_directory == default_folder(
        "output_directory_upscale_images"
    )
    assert gui.page.client_storage.get("output_directory_upscale_images") == ""


def make_gui_again(gui):
    import gui as gui_module

    return gui_module.GUI(gui.page)


def test_reset_all_settings_goes_back_to_the_default_output_folders(make_gui, tmp_path):
    gui = make_gui()
    get_directories(gui, "ImagesToVideoView").pick_output_files_result(
        fake_event(path=str(tmp_path))
    )
    gui.change_panelyze_folder(str(tmp_path / "Panelyze"))

    gui.reset_settings_to_default()

    assert get_directories(gui, "ImagesToVideoView").output_directory == default_folder(
        "output_directory_images_to_video"
    )
    assert gui.page.client_storage.get("panelyze_folder") == PANELYZE_FOLDER


def test_the_pipeline_remembers_its_output_folder(make_gui, tmp_path):
    gui = make_gui()

    gui.PipelineView.handle_directory_picked(fake_event(path=str(tmp_path)), "output")

    assert gui.PipelineView.output_directory == str(tmp_path)
    assert gui.page.client_storage.get("output_directory_pipeline") == str(tmp_path)

    gui.PipelineView.set_output_directory("")
    assert gui.PipelineView.output_directory == default_folder(
        "output_directory_pipeline"
    )
    assert gui.page.client_storage.get("output_directory_pipeline") == ""


def test_changing_the_panelyze_folder_moves_every_tool_that_has_no_folder_of_its_own(
    make_gui, tmp_path
):
    gui = make_gui()
    get_directories(gui, "UpscaleImagesView").pick_output_files_result(
        fake_event(path=str(tmp_path / "mine"))
    )
    new_folder = str(tmp_path / "Panelyze")

    gui.change_panelyze_folder(new_folder)

    assert get_directories(
        gui, "MagiPanelByPanelView"
    ).output_directory == default_folder("output_directory_panel_by_panel", new_folder)
    assert gui.PipelineView.output_directory == default_folder(
        "output_directory_pipeline", new_folder
    )
    assert gui.MangaDexDownloaderView.output_directory_text.value == default_folder(
        "output_directory_mangadex", new_folder
    )
    # A tab with its own folder keeps it.
    assert get_directories(gui, "UpscaleImagesView").output_directory == str(
        tmp_path / "mine"
    )
    # The Settings page shows the new folder.
    assert gui.AppSettingsView.panelyze_folder_text.value == new_folder


def test_picking_a_folder_in_settings_makes_a_panelyze_folder_inside_it(
    make_gui, tmp_path
):
    gui = make_gui()
    settings = gui.AppSettingsView
    # An empty current folder, so no "files stay where they are" question is asked.
    gui.page.client_storage.set("panelyze_folder", str(tmp_path / "empty"))

    settings.pick_panelyze_folder_result(fake_event(path=str(tmp_path / "Downloads")))
    assert gui.page.client_storage.get("panelyze_folder") == str(
        tmp_path / "Downloads" / "Panelyze"
    )

    # Already called "Panelyze", so no second one is added.
    settings.pick_panelyze_folder_result(fake_event(path=str(tmp_path / "Panelyze")))
    assert gui.page.client_storage.get("panelyze_folder") == str(tmp_path / "Panelyze")

    # Cancelled.
    gui.AppSettingsView.pick_panelyze_folder_result(fake_event(path=None))
    assert gui.page.client_storage.get("panelyze_folder") == str(tmp_path / "Panelyze")


def test_the_settings_page_scrolls_when_it_does_not_fit(make_gui):
    settings = make_gui().AppSettingsView

    assert settings.expand
    assert settings.content.scroll == ft.ScrollMode.ALWAYS


def test_the_panelyze_folder_cannot_change_while_a_job_runs(make_gui, tmp_path):
    gui = make_gui()
    gui.is_job_running = True

    gui.change_panelyze_folder(str(tmp_path))

    assert gui.page.client_storage.get("panelyze_folder") == PANELYZE_FOLDER


def test_the_mangadex_tab_remembers_its_output_folder(make_gui, tmp_path):
    gui = make_gui()
    view = gui.MangaDexDownloaderView

    view.pick_output_directory_result(fake_event(path=str(tmp_path)))

    assert view.output_directory_text.value == str(tmp_path)
    assert gui.page.client_storage.get("output_directory_mangadex") == str(tmp_path)


def finish_job(gui, view_name, input_directory, output_directory):
    view = getattr(gui, view_name)
    view.start_job = lambda *arguments: True
    view.open_output_directory_when_finished = False
    view.handle_submit(str(input_directory), str(output_directory))


def test_panel_by_panel_fills_in_the_upscale_tab_input(make_gui, tmp_path):
    gui = make_gui()
    results = tmp_path / "out" / "One Piece"
    results.mkdir(parents=True)

    finish_job(gui, "MagiPanelByPanelView", tmp_path / "One Piece", tmp_path / "out")

    upscale_directories = get_directories(gui, "UpscaleImagesView")
    assert upscale_directories.input_directory == str(results)
    assert upscale_directories.input_was_filled_in_by_app
    assert upscale_directories.input_directory_row_text.value == "One Piece"


def test_upscale_fills_in_the_video_tab_input(make_gui, tmp_path):
    gui = make_gui()
    results = tmp_path / "out" / "One Piece"
    results.mkdir(parents=True)

    finish_job(
        gui, "UpscaleImagesView", tmp_path / "panels" / "One Piece", tmp_path / "out"
    )

    assert get_directories(gui, "ImagesToVideoView").input_directory == str(results)


def test_grouped_by_page_panels_are_not_passed_on(make_gui, tmp_path):
    gui = make_gui()
    gui.page.client_storage.set("group_panels_by_page", True)
    (tmp_path / "out" / "One Piece").mkdir(parents=True)

    # The downloaded pages filled in earlier would now be stale there (full pages, not panels), so they're cleared; a folder the user picked stays.
    get_directories(gui, "UpscaleImagesView").set_input_directory(
        str(tmp_path / "One Piece"), filled_in_by_app=True
    )
    get_directories(gui, "ImagesToVideoView").pick_input_files_result(
        fake_event(path=str(tmp_path / "mine"))
    )
    finish_job(gui, "MagiPanelByPanelView", tmp_path / "One Piece", tmp_path / "out")

    assert get_directories(gui, "UpscaleImagesView").input_directory == ""
    assert get_directories(gui, "ImagesToVideoView").input_directory == str(
        tmp_path / "mine"
    )


def test_a_folder_the_user_picked_is_not_replaced_but_one_filled_in_by_the_app_is(
    make_gui, tmp_path
):
    gui = make_gui()
    upscale_directories = get_directories(gui, "UpscaleImagesView")
    for series in ["One Piece", "Naruto"]:
        (tmp_path / "out" / series).mkdir(parents=True)

    upscale_directories.pick_input_files_result(fake_event(path=str(tmp_path / "mine")))
    finish_job(gui, "MagiPanelByPanelView", tmp_path / "One Piece", tmp_path / "out")
    assert upscale_directories.input_directory == str(tmp_path / "mine")

    upscale_directories.handle_clear_input_directory(fake_event())
    finish_job(gui, "MagiPanelByPanelView", tmp_path / "One Piece", tmp_path / "out")
    assert upscale_directories.input_was_filled_in_by_app
    finish_job(gui, "MagiPanelByPanelView", tmp_path / "Naruto", tmp_path / "out")
    assert upscale_directories.input_directory.endswith("Naruto")


def test_a_download_fills_in_every_later_tab_input_but_not_a_folder_the_user_picked(
    make_gui, tmp_path
):
    gui = make_gui()
    (tmp_path / "Old Manga").mkdir()
    newest = tmp_path / "New Manga"
    newest.mkdir()
    os.utime(tmp_path / "Old Manga", (1, 1))
    get_directories(gui, "UpscaleImagesView").pick_input_files_result(
        fake_event(path=str(tmp_path / "mine"))
    )
    refreshed = []
    get_directories(gui, "UpscaleImagesView").refresh_input_summary = (
        lambda *args, **kwargs: refreshed.append("Upscale")
    )

    gui.MangaDexDownloaderView.fill_in_later_tabs_input(str(tmp_path))
    # The folder the user picked is kept, but its summary is refreshed (it may have new chapters now).
    assert refreshed == ["Upscale"]

    for view_name in ("TranslateView", "MagiPanelByPanelView", "ImagesToVideoView"):
        directories = get_directories(gui, view_name)
        assert directories.input_directory == str(newest), view_name
        assert directories.input_was_filled_in_by_app
    assert get_directories(gui, "UpscaleImagesView").input_directory == str(
        tmp_path / "mine"
    )


def test_translate_fills_in_every_later_tab_input(make_gui, tmp_path):
    gui = make_gui()
    results = tmp_path / "out" / "One Piece"
    results.mkdir(parents=True)

    finish_job(gui, "TranslateView", tmp_path / "One Piece", tmp_path / "out")

    for view_name in ("MagiPanelByPanelView", "UpscaleImagesView", "ImagesToVideoView"):
        assert get_directories(gui, view_name).input_directory == str(results), (
            view_name
        )


def test_panel_by_panel_fills_in_upscale_and_video_but_never_an_earlier_tab(
    make_gui, tmp_path
):
    gui = make_gui()
    (tmp_path / "out" / "One Piece").mkdir(parents=True)

    finish_job(gui, "MagiPanelByPanelView", tmp_path / "One Piece", tmp_path / "out")

    assert (
        get_directories(gui, "ImagesToVideoView").input_directory
        == get_directories(gui, "UpscaleImagesView").input_directory
        != ""
    )
    # Nobody translates panels after splitting them.
    assert get_directories(gui, "TranslateView").input_directory == ""


def test_running_from_source_saves_everything_in_the_repos_own_folder(
    tmp_path, monkeypatch
):
    from panelyze import default_settings

    worktree = tmp_path / "17-second-downloader"
    worktree.mkdir()
    (worktree / ".git").write_text(
        "gitdir: /repos/panelyze-main/.git/worktrees/17-second-downloader"
    )
    main_repo = tmp_path / "panelyze-main"
    (main_repo / ".git").mkdir(parents=True)

    worktree_folder = default_settings.get_dev_output_folder(str(worktree))
    assert worktree_folder is not None and worktree_folder == os.path.join(
        PANELYZE_FOLDER, "17-second-downloader"
    )
    assert default_settings.get_dev_output_folder(str(main_repo)) == os.path.join(
        PANELYZE_FOLDER, "panelyze-main"
    )
    # The packaged app (no ".git") keeps the normal folders.
    assert default_settings.get_dev_output_folder(str(tmp_path)) is None

    monkeypatch.setattr(default_settings, "DEV_OUTPUT_FOLDER", worktree_folder)
    # Even with folders saved in the (shared) settings: the Panelyze folder, or one picked for a tool (e.g. in the packaged app).
    storage = {
        "panelyze_folder": PANELYZE_FOLDER,
        "output_directory_pipeline": str(tmp_path / "picked"),
    }
    assert default_settings.get_output_directory(
        storage, "output_directory_pipeline"
    ) == os.path.join(worktree_folder, "Pipeline")
    assert not default_settings.can_pick_output_folders()


def test_output_folders_can_not_be_picked_when_running_from_source(
    make_gui, monkeypatch
):
    from panelyze import default_settings

    def is_output_folder_button(control):
        return (
            getattr(getattr(control, "tooltip", None), "message", None)
            in (
                "Pick a different output folder",
                "Use the default output folder",
            )
            or getattr(control, "text", None) == "Change Output Folder"
        )

    def get_shown_output_folder_buttons(gui):
        """
        The output folder buttons that are on screen: neither hidden themselves nor inside something hidden.
        """
        views = [
            gui.PipelineView,
            gui.MangaDexDownloaderView,
            gui.MagiPanelByPanelView,
            gui.UpscaleImagesView,
            gui.ImagesToVideoView,
        ]
        shown = []

        def walk(control):
            if control.visible is False:
                return
            if is_output_folder_button(control):
                shown.append(control)
            for child in control._get_children():
                walk(child)

        for view in views:
            walk(view)
        return shown

    # The packaged app: in all 5 tabs (Pipeline, Downloader and 3 tabs with 2 buttons each).
    assert len(get_shown_output_folder_buttons(make_gui())) == 10

    monkeypatch.setattr(
        default_settings, "DEV_OUTPUT_FOLDER", "/Documents/Panelyze/panelyze-main"
    )
    assert get_shown_output_folder_buttons(make_gui()) == []


def test_each_tab_opens_the_folder_with_what_it_made(make_gui, tmp_path):
    gui = make_gui()
    out = tmp_path / "out"
    (out / "One Piece").mkdir(parents=True)
    (out / "One Piece (grouped by page)").mkdir()

    # Upscale and Images to Video: "<output>/<series>", like the input.
    for view in (gui.UpscaleImagesView, gui.ImagesToVideoView):
        assert view.get_folder_to_open(
            str(tmp_path / "Manga" / "One Piece"), str(out)
        ) == str(out / "One Piece")
        # Nothing made there: the whole output folder.
        assert view.get_folder_to_open(
            str(tmp_path / "Manga" / "Bleach"), str(out)
        ) == str(out)

    panel_by_panel = gui.MagiPanelByPanelView
    assert panel_by_panel.get_folder_to_open(
        str(tmp_path / "Manga" / "One Piece"), str(out)
    ) == str(out / "One Piece")
    gui.page.client_storage.set("group_panels_by_page", True)
    assert panel_by_panel.get_folder_to_open(
        str(tmp_path / "Manga" / "One Piece"), str(out)
    ) == str(out / "One Piece (grouped by page)")
    assert gui.UpscaleImagesView.open_output_directory_when_finished

    # One chapter's video is "<output>/Ch 1.mp4", next to a "Ch 1" folder with only its transcript and audio.
    chapter = tmp_path / "Manga" / "Ch 1"
    chapter.mkdir(parents=True)
    (chapter / "panel_1.png").write_bytes(b"")
    (out / "Ch 1").mkdir()
    assert gui.ImagesToVideoView.get_folder_to_open(str(chapter), str(out)) == str(out)


def test_changing_the_folder_says_the_files_saved_so_far_stay_in_the_old_one(
    make_gui, tmp_path
):
    gui = make_gui()
    settings = gui.AppSettingsView
    old_folder = tmp_path / "Old" / "Panelyze"
    (old_folder / "Downloads").mkdir(parents=True)
    gui.page.client_storage.set("panelyze_folder", str(old_folder))

    settings.pick_panelyze_folder_result(fake_event(path=str(tmp_path / "New")))

    # Nothing changes until it's confirmed, and the message names both folders.
    dialog = gui.page.dialog
    assert dialog.open
    message = "".join(span.text for span in dialog.content.spans)
    assert str(tmp_path / "New" / "Panelyze") in message
    assert f"stay in {old_folder}. They aren't moved." in message
    assert gui.page.client_storage.get("panelyze_folder") == str(old_folder)

    # Cancel keeps the old folder.
    cancel, change = dialog.actions
    cancel.on_click(None)
    assert not dialog.open
    assert gui.page.client_storage.get("panelyze_folder") == str(old_folder)

    # "Change Folder" changes it, and the old files are left alone.
    settings.pick_panelyze_folder_result(fake_event(path=str(tmp_path / "New")))
    gui.page.dialog.actions[1].on_click(None)
    assert gui.page.client_storage.get("panelyze_folder") == str(
        tmp_path / "New" / "Panelyze"
    )
    assert (old_folder / "Downloads").is_dir()


def test_use_default_folder_also_asks_when_the_current_folder_has_files(
    make_gui, tmp_path
):
    gui = make_gui()
    old_folder = tmp_path / "Panelyze"
    (old_folder / "Videos").mkdir(parents=True)
    gui.page.client_storage.set("panelyze_folder", str(old_folder))

    gui.AppSettingsView.ask_to_change_panelyze_folder(PANELYZE_FOLDER)

    assert gui.page.dialog.open
    assert gui.page.client_storage.get("panelyze_folder") == str(old_folder)


def test_a_folder_with_only_hidden_files_counts_as_empty(make_gui, tmp_path):
    gui = make_gui()
    old_folder = tmp_path / "Panelyze"
    old_folder.mkdir()
    # Finder adds this when the folder is just opened.
    (old_folder / ".DS_Store").write_bytes(b"")
    gui.page.client_storage.set("panelyze_folder", str(old_folder))

    gui.AppSettingsView.ask_to_change_panelyze_folder(str(tmp_path / "New"))

    assert gui.page.dialog is None
    assert gui.page.client_storage.get("panelyze_folder") == str(tmp_path / "New")


def test_a_folder_that_cannot_be_read_is_asked_about(make_gui, tmp_path, monkeypatch):
    gui = make_gui()
    old_folder = tmp_path / "Panelyze"
    old_folder.mkdir()
    gui.page.client_storage.set("panelyze_folder", str(old_folder))

    def refuse(path):
        raise PermissionError(path)

    # Like macOS not allowing the app into Documents or an external drive.
    monkeypatch.setattr(os, "scandir", refuse)
    gui.AppSettingsView.ask_to_change_panelyze_folder(str(tmp_path / "New"))

    assert gui.page.dialog.open
    assert gui.page.client_storage.get("panelyze_folder") == str(old_folder)


def test_no_question_is_asked_while_a_job_runs(make_gui, tmp_path):
    gui = make_gui()
    old_folder = tmp_path / "Panelyze"
    (old_folder / "Videos").mkdir(parents=True)
    gui.page.client_storage.set("panelyze_folder", str(old_folder))
    gui.is_job_running = True

    gui.AppSettingsView.ask_to_change_panelyze_folder(str(tmp_path / "New"))

    # The usual "can't change the folder while a job is running" message instead.
    assert gui.page.dialog is None
    assert gui.page.client_storage.get("panelyze_folder") == str(old_folder)


@pytest.mark.parametrize(
    "view_name",
    ["TranslateView", "MagiPanelByPanelView", "UpscaleImagesView", "ImagesToVideoView"],
)
def test_the_input_can_be_opened_in_finder_or_file_explorer(
    make_gui, tmp_path, monkeypatch, view_name
):
    from panelyze.gui_classes import PickInputAndOutputDirectories

    gui = make_gui()
    directories = get_directories(gui, view_name)
    # Never really opened in a test.
    opened, errors = [], []
    monkeypatch.setattr(PickInputAndOutputDirectories, "open_directory", opened.append)
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )
    open_button = next(
        control
        # The row with the input's name and buttons, above its thumbnails.
        for control in directories.selected_input_directory_row.content.controls[
            0
        ].controls
        if getattr(control, "on_click", None) == directories.handle_open_input_directory
    )
    assert open_button.tooltip.message == {
        "Darwin": "Open in Finder",
        "Windows": "Open in File Explorer",
    }.get(platform.system(), "Open the folder")

    folder = tmp_path / "One Piece"
    folder.mkdir()
    directories.set_input_directory(str(folder))
    open_button.on_click(None)
    assert opened == [str(folder)] and errors == []

    # Moved or deleted since: said in the Status, nothing opened.
    folder.rmdir()
    open_button.on_click(None)
    assert opened == [str(folder)] and "may have been moved or deleted" in errors[0]

    # Picked images: the folder they're in.
    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    (chapter / "page_1.png").write_bytes(b"image")
    directories.pick_input_images_result(
        fake_event(files=[SimpleNamespace(path=str(chapter / "page_1.png"))])
    )
    open_button.on_click(None)
    assert opened[-1] == str(chapter)


def make_chapters(series, *names):
    for name in names:
        (series / name).mkdir(parents=True)
        for number in range(1, 4):
            (series / name / f"{number}.jpg").write_bytes(TINY_IMAGE)
    return [str(series / name) for name in names]


def test_a_download_fills_in_only_the_chapters_just_downloaded(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    make_chapters(series, *(f"Ch {number}" for number in range(1, 51)))
    downloaded = make_chapters(series, "Ch 61", "Ch 62", "Ch 63", "Ch 64")
    get_directories(gui, "UpscaleImagesView").pick_input_files_result(
        fake_event(path=str(tmp_path / "mine"))
    )

    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), downloaded
    )

    for view_name in ("TranslateView", "MagiPanelByPanelView", "ImagesToVideoView"):
        directories = get_directories(gui, view_name)
        assert directories.input_directory == str(series), view_name
        assert directories.input_folders == downloaded
        assert (
            directories.input_directory_row_text.value
            == "Shachou: Ch 61, Ch 62, Ch 63 and 1 more"
        )
        assert directories.input_summary_text.value == "4 folders · 12 images"
    # A folder the user picked is never replaced.
    assert get_directories(gui, "UpscaleImagesView").input_directory == str(
        tmp_path / "mine"
    )


def test_one_chapter_downloaded_fills_in_just_that_chapter(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    make_chapters(series, "Ch 1", "Ch 2")
    [chapter] = make_chapters(series, "Ch 62")

    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), chapter, [chapter]
    )

    directories = get_directories(gui, "UpscaleImagesView")
    assert (directories.input_directory, directories.input_folders) == (
        str(series),
        [chapter],
    )
    assert directories.input_directory_row_text.value == "Shachou: Ch 62"
    assert directories.input_summary_text.value == "3 images"


def test_a_whole_new_series_downloaded_fills_in_the_series(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    chapters = make_chapters(series, "Ch 1", "Ch 2")

    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), chapters
    )

    directories = get_directories(gui, "TranslateView")
    assert (directories.input_directory, directories.input_folders) == (
        str(series),
        [],
    )
    assert directories.input_directory_row_text.value == "Shachou"


def test_a_job_on_downloaded_chapters_runs_on_just_those_named_after_the_series(
    make_gui, tmp_path
):
    from panelyze.utils import get_relative_output_path

    gui = make_gui()
    series = tmp_path / "Shachou"
    make_chapters(series, "Ch 1", "Ch 2")
    downloaded = make_chapters(series, "Ch 61", "Ch 62")
    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), downloaded
    )
    view = gui.MagiPanelByPanelView
    view.open_output_directory_when_finished = False
    output_paths = []

    def split(image_folder, images, input_directory, output_directory):
        relative_path = get_relative_output_path(image_folder, input_directory)
        output_paths.append(relative_path)
        os.makedirs(os.path.join(output_directory, relative_path))

    view.process_image_folder = split
    directories = view.pick_input_output_directories_container
    directories.output_directory = str(tmp_path / "Panels")
    directories.handle_submit(fake_event())

    assert output_paths == [
        os.path.join("Shachou", "Ch 61"),
        os.path.join("Shachou", "Ch 62"),
    ]
    # Upscale gets the panels of just those chapters (its input was filled in by the download, so it's replaced).
    upscale_directories = get_directories(gui, "UpscaleImagesView")
    assert upscale_directories.input_directory == str(tmp_path / "Panels" / "Shachou")
    assert upscale_directories.input_folders == [
        str(tmp_path / "Panels" / "Shachou" / "Ch 61"),
        str(tmp_path / "Panels" / "Shachou" / "Ch 62"),
    ]


def test_folders_added_one_by_one_run_as_picked_named_after_their_series(
    make_gui, tmp_path
):
    gui = make_gui()
    series = tmp_path / "Shachou"
    ch_1, ch_2, ch_5, ch_9 = make_chapters(series, "Ch 1", "Ch 2", "Ch 5", "Ch 9")
    view = gui.UpscaleImagesView
    view.open_output_directory_when_finished = False
    directories = view.pick_input_output_directories_container
    directories.output_directory = str(tmp_path / "out")
    directories.pick_input_files_result(fake_event(path=ch_1))
    assert directories.add_input_folder_button.visible

    directories.pick_another_input_folder_result(fake_event(path=ch_5))
    directories.pick_another_input_folder_result(fake_event(path=ch_9))
    # Already there, or inside one that is: not added twice.
    directories.pick_another_input_folder_result(fake_event(path=ch_5))

    assert directories.input_directory == str(series)
    assert directories.input_folders == [ch_1, ch_5, ch_9]
    assert not directories.input_was_filled_in_by_app
    assert directories.input_directory_row_text.value == "Shachou: Ch 1, Ch 5, Ch 9"
    assert directories.input_summary_text.value == "3 folders · 9 images"

    output_paths = []
    view.process_image_folder = lambda image_folder, images, input_directory, _: (
        output_paths.append(
            os.path.relpath(image_folder, os.path.dirname(input_directory))
        )
    )
    directories.handle_submit(fake_event())
    assert output_paths == [
        os.path.join("Shachou", name) for name in ("Ch 1", "Ch 5", "Ch 9")
    ]

    # The folder they're all in takes their place.
    directories.pick_another_input_folder_result(fake_event(path=str(series)))
    assert (directories.input_directory, directories.input_folders) == (
        str(series),
        [],
    )

    # Images replace them, and can't have folders added.
    directories.pick_another_input_folder_result(fake_event(path=ch_2))
    directories.pick_input_images_result(
        SimpleNamespace(files=[SimpleNamespace(path=os.path.join(ch_1, "1.jpg"))])
    )
    assert directories.input_folders == []
    assert not directories.add_input_folder_button.visible

    directories.handle_clear_input_directory(fake_event())
    assert directories.input_folders == [] and directories.input_directory == ""


def test_an_output_folder_next_to_added_folders_is_fine_but_not_inside_one(tmp_path):
    from panelyze.utils import get_input_and_output_error

    home = tmp_path / "home"
    chapters = make_chapters(home / "Manga" / "Shachou", "Ch 1") + make_chapters(
        home / "Desktop", "Scans"
    )
    (home / "Documents" / "Panelyze").mkdir(parents=True)

    # The output folder is inside the folder they're both in, but not in either of them.
    assert (
        get_input_and_output_error(
            str(home), str(home / "Documents" / "Panelyze"), chapters
        )
        is None
    )
    assert get_input_and_output_error(
        str(home), str(home / "Desktop" / "Scans" / "out"), chapters
    )


def test_a_chapter_deleted_after_it_was_filled_in_is_left_out(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    make_chapters(series, "Ch 1")
    ch_61, ch_62 = make_chapters(series, "Ch 61", "Ch 62")
    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), [ch_61, ch_62]
    )
    view = gui.UpscaleImagesView
    view.open_output_directory_when_finished = False
    directories = view.pick_input_output_directories_container
    directories.output_directory = str(tmp_path / "out")
    worked_on = []
    view.process_image_folder = lambda image_folder, *_: worked_on.append(image_folder)

    wait_for_thumbnails()
    shutil.rmtree(ch_62)
    directories.handle_submit(fake_event())

    assert worked_on == [ch_61]
    assert directories.input_summary_text.value == "3 images"
    # The job ended normally: Clear is back.
    assert directories.clear_button.visible


def test_nothing_made_from_the_chapters_clears_a_next_tab_the_app_filled_in(
    make_gui, tmp_path
):
    gui = make_gui()
    series = tmp_path / "Shachou"
    make_chapters(series, "Ch 1")
    [ch_62] = make_chapters(series, "Ch 62")
    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), [ch_62]
    )
    # Panels of other chapters are there, but none of ch. 62.
    (tmp_path / "out" / "Shachou" / "Ch 1").mkdir(parents=True)

    gui.MagiPanelByPanelView.fill_in_next_tab_input(
        str(series), str(tmp_path / "out"), [ch_62]
    )

    assert get_directories(gui, "UpscaleImagesView").input_directory == ""


def test_a_first_download_of_a_series_with_a_cover_fills_in_the_series(
    make_gui, tmp_path
):
    gui = make_gui()
    series = tmp_path / "Shachou"
    chapters = make_chapters(series, "Ch 1", "Ch 2")
    (series / "cover.jpg").write_bytes(b"cover")

    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), chapters
    )

    assert get_directories(gui, "TranslateView").input_folders == []


def test_folders_on_different_drives_can_t_be_added_together(
    make_gui, tmp_path, monkeypatch
):
    gui = make_gui()
    directories = get_directories(gui, "UpscaleImagesView")
    [chapter] = make_chapters(tmp_path / "Shachou", "Ch 1")
    errors = []
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )
    directories.pick_input_files_result(fake_event(path=chapter))

    def different_drives(paths):
        raise ValueError("Paths don't have the same drive")

    monkeypatch.setattr(os.path, "commonpath", different_drives)
    directories.pick_another_input_folder_result(fake_event(path="D:\\Manga\\Ch 2"))

    assert "different drives" in errors[0]
    assert (directories.input_directory, directories.input_folders) == (chapter, [])


def test_folders_from_different_places_are_named_without_the_folder_they_share():
    from panelyze.gui_classes.PickInputAndOutputDirectories import (
        get_input_folders_label,
    )

    # Chapters of one series: the series first.
    assert (
        get_input_folders_label("/Manga/Shachou", ["/Manga/Shachou/Ch 1"])
        == "Shachou: Ch 1"
    )
    # From different places: "Documents: ..." would only be in the way.
    assert (
        get_input_folders_label(
            "/Documents", ["/Documents/Manga/Shachou/Ch 8", "/Documents/PG Tallgeese"]
        )
        == "Ch 8, PG Tallgeese"
    )
    # Not even a shared folder's name (the top of a drive): still just their names.
    assert get_input_folders_label("/", ["/a/Ch 1", "/b/Ch 5"]) == "Ch 1, Ch 5"


def test_one_of_several_folders_can_be_taken_out(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    ch_61, ch_62, ch_63 = make_chapters(series, "Ch 61", "Ch 62", "Ch 63")
    make_chapters(series, "Ch 1")
    gui.MangaDexDownloaderView.fill_in_later_tabs_input(
        str(tmp_path), str(series), [ch_61, ch_62, ch_63]
    )
    directories = get_directories(gui, "UpscaleImagesView")
    button = directories.show_input_folders_button
    assert button.visible and button.text == "Show all 3 folders"
    assert not directories.input_folders_list.visible

    button.on_click(fake_event())
    assert directories.input_folders_list.visible
    rows = directories.input_folders_list.controls
    # Each with the folder it's in, and its full path when hovered.
    assert [
        [text.value for text in row.controls[1].content.controls] for row in rows
    ] == [["Ch 61", "in Shachou"], ["Ch 62", "in Shachou"], ["Ch 63", "in Shachou"]]
    assert rows[0].controls[1].tooltip.message == ch_61

    # Taking out the first one: the list stays open, and everything follows.
    rows[0].controls[-1].on_click(fake_event())
    assert directories.input_folders == [ch_62, ch_63]
    assert directories.input_directory_row_text.value == "Shachou: Ch 62, Ch 63"
    assert directories.input_summary_text.value == "2 folders · 6 images"
    assert directories.input_folders_list.visible
    assert button.text == "Hide folders"
    # Changed by the user: a download doesn't replace it now.
    assert not directories.input_was_filled_in_by_app

    # The last one left keeps its series in the output name.
    directories.input_folders_list.controls[1].controls[-1].on_click(fake_event())
    assert (directories.input_directory, directories.input_folders) == (
        str(series),
        [ch_62],
    )
    assert directories.input_directory_row_text.value == "Shachou: Ch 62"
    assert not button.visible and not directories.input_folders_list.visible


def test_fifty_folders_keep_a_short_name_and_a_list_that_scrolls(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    chapters = make_chapters(series, *(f"Ch {number}" for number in range(1, 51)))
    make_chapters(series, "Ch 99")
    directories = get_directories(gui, "TranslateView")

    directories.set_input_directory(str(series), only_folders=chapters)

    assert (
        directories.input_directory_row_text.value
        == "Shachou: Ch 1, Ch 2, Ch 3 and 47 more"
    )
    assert directories.show_input_folders_button.text == "Show all 50 folders"
    # The rows are only made when the list is opened.
    assert directories.input_folders_list.controls == []
    directories.show_input_folders_button.on_click(fake_event())
    # The first 10 (a row each, so thousands wouldn't slow the app), without a scrollbar of their own (the tab scrolls), then how many more.
    assert len(directories.input_folders_list.controls) == 10
    assert directories.input_folders_list.scroll is None
    assert directories.input_folders_more_text.visible
    assert directories.input_folders_more_text.value == "and 40 more folders"


def test_the_more_folders_card_opens_the_folder_or_the_list_of_folders(
    make_gui, tmp_path, monkeypatch
):
    from panelyze.gui_classes import InputPreviewRow
    from tests.test_gui import get_preview

    gui = make_gui()
    opened = []
    monkeypatch.setattr(InputPreviewRow, "open_directory", opened.append)
    series = tmp_path / "Shachou"
    ch_1, ch_2, ch_3 = make_chapters(series, "Ch 1", "Ch 2", "Ch 3")
    directories = get_directories(gui, "MagiPanelByPanelView")
    row = directories.input_preview

    # One folder: its chapters are in it.
    directories.set_input_directory(str(series))
    assert get_preview(row)[2][-1] == "+2 folders"
    row.tiles_row.controls[-1].on_click(fake_event())
    assert opened == [str(series)]

    # Several picked one by one: they can be anywhere, so the list opens.
    directories.set_input_directory(str(series), only_folders=[ch_1, ch_3])
    assert get_preview(row)[2][-1] == "+1 folder"
    row.tiles_row.controls[-1].on_click(fake_event())
    assert opened == [str(series)]
    assert directories.input_folders_list.visible
    assert len(directories.input_folders_list.controls) == 2


@pytest.mark.parametrize(
    ("folder_names", "opened"),
    [
        # One chapter: that chapter's results.
        (["Shachou/Ch 134"], "Shachou/Ch 134"),
        # Several of one series: the series'.
        (["Shachou/Ch 1", "Shachou/Ch 2"], "Shachou"),
        # From different places: the whole output folder.
        (["Shachou/Ch 1", "Other/Ch 1"], ""),
    ],
)
def test_the_folder_opened_after_a_job_is_the_one_with_what_it_made(
    make_gui, tmp_path, folder_names, opened
):
    gui = make_gui()
    out = tmp_path / "Panels"
    # Each one's results are "<the folder it's in>/<its name>" (see "get_named_image_folders").
    for name in folder_names:
        (out / name).mkdir(parents=True)
    only_folders = [str(tmp_path / "Manga" / name) for name in folder_names]

    folder = gui.MagiPanelByPanelView.get_folder_to_open(
        str(tmp_path / "Manga"), str(out), only_folders
    )

    expected = out / opened if opened else out
    assert folder == str(expected).rstrip(os.sep)


def test_each_folder_in_the_list_can_be_opened(make_gui, tmp_path, monkeypatch):
    from panelyze.gui_classes import PickInputAndOutputDirectories

    gui = make_gui()
    opened = []
    monkeypatch.setattr(PickInputAndOutputDirectories, "open_directory", opened.append)
    series = tmp_path / "Shachou"
    chapters = make_chapters(series, "Ch 1", "Ch 2")
    directories = get_directories(gui, "TranslateView")
    directories.set_input_directory(str(series), only_folders=chapters)
    directories.show_input_folders_button.on_click(fake_event())

    directories.input_folders_list.controls[1].controls[2].on_click(fake_event())

    assert opened == [chapters[1]]
    # Only 2: nothing more to say.
    assert not directories.input_folders_more_text.visible


def test_a_job_skips_images_that_can_t_be_read_and_says_so(make_gui, tmp_path):
    from PIL import Image

    gui = make_gui()
    chapter = tmp_path / "Photos" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(chapter / "1.png")
    # An iPhone photo named .png, and an empty file: certain to fail in every tab.
    (chapter / "2.png").write_bytes(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00")
    (chapter / "3.jpg").write_bytes(b"")
    # A folder with nothing that can be read is skipped too.
    (tmp_path / "Photos" / "Only HEIC").mkdir()
    (tmp_path / "Photos" / "Only HEIC" / "4.png").write_bytes(b"")
    view = gui.UpscaleImagesView
    view.open_output_directory_when_finished = False
    worked_on = []
    view.process_image_folder = lambda image_folder, images, *_: worked_on.append(
        (os.path.basename(image_folder), [image["name"] for image in images])
    )
    finished = []
    gui.terminal_output.hide_loading_text = lambda text, **kwargs: finished.append(text)
    directories = view.pick_input_output_directories_container
    directories.set_input_directory(str(tmp_path / "Photos"))
    directories.output_directory = str(tmp_path / "out")

    directories.handle_submit(fake_event())

    assert worked_on == [("Ch 1", ["1.png"])]
    assert finished[-1].endswith(
        "Skipped 3 images that can't be read (2.png, 3.jpg, 4.png)."
    )


def test_listing_a_folder_s_images_leaves_out_the_ones_that_can_t_be_read(tmp_path):
    from PIL import Image
    from panelyze.utils import list_images

    Image.new("RGB", (8, 8)).save(tmp_path / "1.png")
    (tmp_path / "2.png").write_bytes(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00")

    # What Pages to Panels and Images to Video read, so they skip it too.
    assert list_images(str(tmp_path)) == [str(tmp_path / "1.png")]


def test_folders_added_in_any_order_are_listed_and_run_in_number_order(
    make_gui, tmp_path
):
    gui = make_gui()
    series = tmp_path / "Dragon Ball"
    ch_6, ch_134, ch_501, ch_502 = make_chapters(
        series, "Vol. 1 Ch. 6", "Vol. 11 Ch. 134", "Vol. 41 Ch. 501", "Vol. 41 Ch. 502"
    )
    directories = get_directories(gui, "UpscaleImagesView")

    directories.pick_input_files_result(fake_event(path=ch_134))
    for folder in (ch_6, ch_502, ch_501):
        directories.pick_another_input_folder_result(fake_event(path=folder))

    assert directories.input_folders == [ch_6, ch_134, ch_501, ch_502]
    assert directories.input_directory_row_text.value == (
        "Dragon Ball: Vol. 1 Ch. 6, Vol. 11 Ch. 134, Vol. 41 Ch. 501 and 1 more"
    )


def test_several_folders_picked_at_once_are_used_like_added_ones(make_gui, tmp_path):
    gui = make_gui()
    series = tmp_path / "Shachou"
    ch_27, ch_28, ch_29, ch_40 = make_chapters(
        series, "Ch 27", "Ch 28", "Ch 29", "Ch 40"
    )
    directories = get_directories(gui, "TranslateView")

    # What the Mac's folder picker gives when several are picked (see "open_picker").
    directories.pick_input_files_result(
        SimpleNamespace(path=ch_29, paths=[ch_29, ch_27, ch_28])
    )
    assert (directories.input_directory, directories.input_folders) == (
        str(series),
        [ch_27, ch_28, ch_29],
    )
    assert directories.add_input_folder_button.text == "Add more folders"

    # And several more added at once.
    directories.pick_another_input_folder_result(
        SimpleNamespace(path=ch_40, paths=[ch_40])
    )
    assert directories.input_folders == [ch_27, ch_28, ch_29, ch_40]

    # Just one picked: a plain folder, as before.
    directories.pick_input_files_result(SimpleNamespace(path=ch_27, paths=[ch_27]))
    assert (directories.input_directory, directories.input_folders) == (ch_27, [])


def test_folders_from_far_apart_are_each_named_from_the_folder_they_re_in(
    make_gui, tmp_path
):
    from panelyze.utils import get_relative_output_path

    gui = make_gui()
    documents = tmp_path / "Documents"
    [chapter] = make_chapters(
        documents / "Panelyze" / "spec" / "Downloads" / "Shachou", "Vol. 2 Ch. 8"
    )
    [models] = make_chapters(documents, "PG Tallgeese")
    view = gui.MagiPanelByPanelView
    view.open_output_directory_when_finished = False
    output_paths = []

    def split(image_folder, images, input_directory, output_directory):
        relative_path = get_relative_output_path(image_folder, input_directory)
        output_paths.append(relative_path)
        os.makedirs(os.path.join(output_directory, relative_path))

    view.process_image_folder = split
    directories = view.pick_input_output_directories_container
    directories.pick_input_files_result(
        SimpleNamespace(path=chapter, paths=[chapter, models])
    )
    directories.output_directory = str(tmp_path / "Panels")
    directories.handle_submit(fake_event())

    # Not "Documents/Panelyze/spec/Downloads/Shachou/Vol. 2 Ch. 8": like a downloaded chapter.
    assert sorted(output_paths) == [
        os.path.join("Documents", "PG Tallgeese"),
        os.path.join("Shachou", "Vol. 2 Ch. 8"),
    ]
    # Upscale gets just those results, from the folder they share (the output folder).
    upscale = get_directories(gui, "UpscaleImagesView")
    assert upscale.input_directory == str(tmp_path / "Panels")
    assert sorted(upscale.input_folders) == [
        str(tmp_path / "Panels" / "Documents" / "PG Tallgeese"),
        str(tmp_path / "Panels" / "Shachou" / "Vol. 2 Ch. 8"),
    ]
    assert upscale.input_directory_row_text.value == "PG Tallgeese, Vol. 2 Ch. 8"
