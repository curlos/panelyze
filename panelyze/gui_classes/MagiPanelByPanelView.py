import json
import os
from typing import Any

import flet as ft
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
from panelyze.gui_classes.JobView import JobView
from panelyze.gui_classes.ProgressPanel import report_progress
from panelyze.gui_classes import Nord
from panelyze.gui_classes.ReadingDirectionSetting import get_reading_direction_dropdown
from panelyze.utils import (
    PANELS_INFO_FILE_NAME,
    get_named_image_folders,
    get_last_directory,
    get_panels_folder,
    get_relative_output_path,
    is_image_file,
    pluralize,
    read_saved_reading_direction,
)


class MagiPanelByPanelView(JobView):
    gpu_job = "panels"
    passes_series_info = True
    submit_text = "Split into Panels"
    loading_text = "Splitting into panels..."
    finished_text = "Splitting into panels finished!"
    failed_text = "Splitting into panels failed."
    cancel_message = "Stopping after the chapter being split into panels..."
    open_output_directory_when_finished = True
    next_view_names = ("UpscaleImagesView", "ImagesToVideoView")
    do_again_setting = "split_panels_again"
    kept_text = "Already split into panels (kept)"
    kept_words = "already split"

    def __init__(self, parent_gui):
        storage = parent_gui.page.client_storage
        # The Pipeline's next steps need all of the panels together, so it turns this off for its Pages to Panels step.
        self.ignore_group_by_page = False
        # The Pipeline turns this on when it will also make a video, so the text is read from the pages here.
        self.read_text_for_video = False
        super().__init__(
            parent_gui,
            settings_container=ft.Container(
                content=ft.Column(
                    controls=[
                        # Room inside the scrolling column for the dropdown's label, which sits above its border: the column cuts off what's above its top edge (the other tabs put their padding inside it, see "SettingsBase.get_full_content").
                        ft.Container(height=0),
                        get_reading_direction_dropdown(
                            parent_gui.page
                        ).with_description(),
                        WrappingCheckbox(
                            label="Group panels by page (one folder for each page)",
                            value=storage.get("group_panels_by_page"),
                            on_change=lambda e: storage.set(
                                "group_panels_by_page", e.data == "true"
                            ),
                            help_key="group_panels_by_page",
                        ),
                        WrappingCheckbox(
                            label="Show full characters (can include parts of nearby panels)",
                            value=storage.get("show_full_characters"),
                            on_change=lambda e: storage.set(
                                "show_full_characters", e.data == "true"
                            ),
                            help_key="show_full_characters",
                        ),
                        WrappingCheckbox(
                            label="Hide repeated text (blank out lines already shown in another panel)",
                            value=storage.get("hide_repeated_text"),
                            on_change=lambda e: storage.set(
                                "hide_repeated_text", e.data == "true"
                            ),
                            help_key="hide_repeated_text",
                        ),
                        WrappingCheckbox(
                            label="Keep speech bubbles with their speaker (the panel grows to hold the bubble)",
                            value=storage.get("bubbles_with_speaker"),
                            on_change=lambda e: storage.set(
                                "bubbles_with_speaker", e.data == "true"
                            ),
                            help_key="bubbles_with_speaker",
                        ),
                        WrappingCheckbox(
                            label="Skip text outside panels, except titles (for series with notes in the margins)",
                            value=storage.get("skip_side_text"),
                            on_change=lambda e: storage.set(
                                "skip_side_text", e.data == "true"
                            ),
                            help_key="skip_side_text",
                        ),
                        WrappingCheckbox(
                            label="Split very tall panels for phones (never through text)",
                            value=storage.get("split_tall_panels"),
                            on_change=lambda e: storage.set(
                                "split_tall_panels", e.data == "true"
                            ),
                            help_key="split_tall_panels",
                        ),
                        WrappingCheckbox(
                            label="Split into panels again even if already split",
                            value=storage.get("split_panels_again"),
                            on_change=lambda e: storage.set(
                                "split_panels_again", e.data == "true"
                            ),
                            help_key="split_panels_again",
                        ),
                        # Panels ignores the comic file's "one image at a time" marking (see "get_comic_info").
                        ft.Text(
                            'Reading the panels\' comic files in the Panels app? Set "Presets > Configure Reader > Number of Pages" to "1". On "2" or "Automatic", it shows two narrow panels side by side when there\'s room (e.g. a phone held sideways), which can show them in the wrong order.',
                            size=12,
                            color=Nord.TEXT_MUTED,
                        ),
                    ],
                    # Like the other tabs' settings: on a short window, what doesn't fit can be scrolled to.
                    expand=True,
                    scroll=ft.ScrollMode.ALWAYS,
                ),
                width=350,
                padding=ft.padding.only(left=10, right=10),
            ),
            output_setting_key="output_directory_panel_by_panel",
        )
        directories = self.pick_input_output_directories_container
        directories.get_extra_input_summary = self.get_already_split_summary
        # The settings that change the panels change which chapters are already split.
        for setting in directories.settings_container.content.controls:
            # A dropdown shown with its description (see "with_description") is the first in its column, or the first in that column's first row when it has a "?" next to it.
            control: Any = setting
            if isinstance(setting, ft.Column):
                first = setting.controls[0]
                if isinstance(first, ft.Row):
                    first = first.controls[0]
                if isinstance(first, ft.Dropdown):
                    control = first
            if isinstance(control, WrappingCheckbox):
                # Its box and its label each call the same handler.
                control.on_checkbox_change = control.checkbox.on_change = refresh_after(
                    control.on_checkbox_change, directories.refresh_input_summary
                )
            elif getattr(control, "on_change", None):
                control.on_change = refresh_after(
                    control.on_change, directories.refresh_input_summary
                )

    def get_already_split_summary(
        self, input_directory, output_directory, only_folders=()
    ):
        """
        What will really be split, for the line under the picked folder: "only 1 new chapter to split" when the others are already split (and kept, see "process_image_folder"). "" when none are.
        """
        storage = self.parent_gui.page.client_storage
        if (
            storage.get("split_panels_again")
            or not output_directory
            or not os.path.isdir(input_directory)
        ):
            return ""
        group_by_page = bool(storage.get("group_panels_by_page"))
        try:
            image_folders = get_named_image_folders(input_directory, only_folders)
            kept = sum(
                1
                for image_folder, images, naming_folder in image_folders
                if read_panels_info(
                    get_panels_folder(
                        output_directory,
                        get_relative_output_path(image_folder, naming_folder),
                        group_by_page,
                    )
                )
                == get_panels_info(
                    image_folder,
                    images,
                    storage,
                    group_by_page,
                    self.read_text_for_video,
                )
            )
        except OSError:
            # E.g. a page was deleted meanwhile. It's only a hint, so it's left out.
            return ""
        if not kept:
            return ""
        if kept == len(image_folders):
            return "already split, nothing new to split"
        return f"only {pluralize(len(image_folders) - kept, 'new chapter')} to split"

    def get_output_folder(self, output_directory, relative_path):
        # As "process_image_folder": the Pipeline never groups by page.
        group_by_page = bool(
            self.parent_gui.page.client_storage.get("group_panels_by_page")
            and not self.ignore_group_by_page
        )
        return get_panels_folder(output_directory, relative_path, group_by_page)

    def get_next_tab_input_directory(self, input_directory, output_directory):
        # Panels grouped by page have a folder for each page, which is not what the next tab expects.
        if self.parent_gui.page.client_storage.get("group_panels_by_page"):
            return None

        return get_panels_folder(output_directory, get_last_directory(input_directory))

    def process_image_folder(
        self, image_folder, images, input_directory, output_directory
    ):
        # Imported here so that torch and transformers only load when Magi is actually used, not when the app starts.
        from panelyze.magi import get_magi

        storage = self.parent_gui.page.client_storage
        group_by_page = bool(
            storage.get("group_panels_by_page") and not self.ignore_group_by_page
        )
        panels_folder = get_panels_folder(
            output_directory,
            get_relative_output_path(image_folder, input_directory),
            group_by_page,
        )
        panels_info = get_panels_info(
            image_folder, images, storage, group_by_page, self.read_text_for_video
        )
        is_already_split = (
            not storage.get("split_panels_again")
            and read_panels_info(panels_folder) == panels_info
        )
        if is_already_split:
            print(f"{self.kept_text}: {panels_folder}")
            self.kept_chapters.append(os.path.basename(image_folder))
            report_progress(detail=self.kept_text)
        else:
            magi = get_magi()
            magi.show_full_characters = bool(storage.get("show_full_characters"))
            magi.skip_side_text = bool(storage.get("skip_side_text"))
            magi.hide_repeated_text = bool(storage.get("hide_repeated_text"))
            magi.bubbles_with_speaker = bool(storage.get("bubbles_with_speaker"))
            magi.split_tall_panels = bool(storage.get("split_tall_panels"))
            magi.get_panels_for_chapter(
                image_folder,
                output_directory,
                selected_input_directory=input_directory,
                reading_direction=storage.get("reading_direction"),
                group_by_page=group_by_page,
                read_text=self.read_text_for_video,
            )
            # A chapter where nothing was saved is still tried again next time ("read_panels_info" needs panels).
            if os.path.isdir(panels_folder):
                with open(
                    os.path.join(panels_folder, PANELS_INFO_FILE_NAME),
                    "w",
                    encoding="utf-8",
                ) as file:
                    json.dump(panels_info, file)

        reading_direction = storage.get("reading_direction")
        if reading_direction in (None, "", "auto"):
            # On "Automatic", Magi uses the direction saved next to the panels, or manga order if there isn't one.
            reading_direction = read_saved_reading_direction(panels_folder) or "rtl"
        self.save_comic_file(
            panels_folder,
            reading_direction=reading_direction,
            one_image_at_a_time=True,
        )


def get_panels_info(image_folder, images, storage, group_by_page, read_text):
    """
    What a chapter's panels are made from: its pages (names and sizes) and every setting that changes the panels. Saved next to the panels ("panels-info.json"), so the next run can tell they're still up to date. Not when the pages changed: imported comic files and picked images are copied to a new temporary folder on every run.
    """
    return {
        "pages": [
            [image["name"], os.path.getsize(os.path.join(image_folder, image["name"]))]
            for image in images
        ],
        "reading_direction": storage.get("reading_direction"),
        # On "Automatic", the direction a download saved next to the pages decides the order.
        "saved_reading_direction": read_saved_reading_direction(image_folder),
        "show_full_characters": bool(storage.get("show_full_characters")),
        "skip_side_text": bool(storage.get("skip_side_text")),
        "hide_repeated_text": bool(storage.get("hide_repeated_text")),
        "bubbles_with_speaker": bool(storage.get("bubbles_with_speaker")),
        "split_tall_panels": bool(storage.get("split_tall_panels")),
        "group_by_page": group_by_page,
        "read_text": bool(read_text),
    }


def read_panels_info(panels_folder):
    """
    The "panels-info.json" of a chapter's panels, or None if it's missing, unreadable, or its panels are gone.
    """
    if not os.path.isdir(panels_folder) or not any(
        (name.startswith("panel_") and is_image_file(name)) or name.startswith("page_")
        for name in os.listdir(panels_folder)
    ):
        return None
    try:
        with open(
            os.path.join(panels_folder, PANELS_INFO_FILE_NAME), encoding="utf-8"
        ) as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def refresh_after(on_change, refresh):
    """
    "on_change", then "refresh" (the settings are saved first).
    """

    def handle_change(e):
        on_change(e)
        refresh()

    return handle_change
