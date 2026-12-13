from typing import Any

import os
import shutil
import time
import flet as ft
from panelyze.gui_classes import Nord
from panelyze.gui_classes.AppBar import TAB_ICONS
from panelyze.gui_classes.InputPreviewRow import InputPreviewRow
from panelyze.gui_classes.ReadingDirectionSetting import READING_DIRECTIONS
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
from panelyze.default_settings import (
    DEFAULT_SETTINGS,
    get_upscale_model,
    video_reads_the_text,
    can_pick_output_folders,
    get_output_directory,
)
from panelyze.gui_classes.JobView import (
    get_comic_files_folder_to_open,
    get_comic_files_text,
)
from panelyze.gui_classes.MangaDexDownloaderView import (
    check_chapter_range_fits_link,
    get_chapter_folders,
    get_comic_files_of,
    get_downloader,
    save_downloads_as_comic_files,
)
from panelyze.download_pages_from_url import get_min_image_side
from panelyze.gui_classes.PickInputAndOutputDirectories import (
    COMIC_FILES_HELP_TEXT,
    save_input_to_temporary_folder,
)
from panelyze.gui_classes.ProgressPanel import (
    format_duration,
    report_output_folder,
    report_progress,
)
from panelyze.gui_classes.TranslateView import get_translate_settings
from panelyze.gui_classes.SettingsMangaDexDownloader import (
    LINK_LABEL,
    hide_comix_when_it_has_a_problem,
)
from panelyze.translate import (
    AUTOMATIC_CHOICES,
    ENGINES,
    TARGET_LANGUAGES,
    get_automatic_models_text,
    get_model_name,
    get_usage_text,
)
from panelyze.utils import (
    pluralize,
    get_naming_folder,
    skips_chapters_kept_as_comic_files,
    CANCEL_TEXT,
    SMOOTHING_LEVELS,
    SHARPNESS_LEVELS,
    get_error_text,
    COMIC_FILE_EXTENSIONS,
    IMAGE_EXTENSIONS,
    DownloadCancelled,
    COMIC_FILES_FOLDER_NAME,
    delete_images_kept_in_comic_file,
    extract_comic_file,
    get_chapter_folder_of_comic_file,
    get_comic_files_folder,
    reset_cancel_button,
    set_cancel_click,
    add_line_to_terminal_output_list_view,
    get_image_folders,
    get_last_directory,
    is_comic_file,
    is_image_file,
    natural_sort_key,
    open_directory,
    is_same_or_inside,
    open_picker,
    paths_overlap,
)


class StepFailed(RuntimeError):
    """
    A step's tab stopped with an error it already showed.
    """


# The steps always run in this order, so a later step can never come before an earlier one. Any combination of one or more steps can be picked.
PIPELINE_STEPS = [
    "Download",
    "Translate",
    "Pages to Panels",
    "Upscale Images",
    "Images to Video",
]

# The steps that can use PyTorch, by their job in "gpu_detection.JOB_BENCHMARKS" (for the question about the GPU PyTorch). Download never does.
PIPELINE_GPU_JOBS = {
    "Translate": "translate",
    "Pages to Panels": "panels",
    "Upscale Images": "upscale",
    "Images to Video": "video",
}

# Each step saves to its own numbered folder inside the picked output directory, e.g. "<output>/3-panels".
PIPELINE_STEP_FOLDER_NAMES = {
    "Download": "1-downloads",
    "Translate": "2-translated",
    "Pages to Panels": "3-panels",
    "Upscale Images": "4-upscaled-images",
    "Images to Video": "5-videos",
}


# The steps that make images (and comic files, if picked in Settings). Only the last of them in a run makes the comic files, from its images: they're the ones to read.
IMAGE_STEPS = ("Translate", "Pages to Panels", "Upscale Images")
# The tab that does each step (an attribute of the app's GUI).
STEP_VIEW_NAMES = {
    "Translate": "TranslateView",
    "Pages to Panels": "MagiPanelByPanelView",
    "Upscale Images": "UpscaleImagesView",
    "Images to Video": "ImagesToVideoView",
}

# The steps whose folders are kept between runs (every step), so a run that stopped (Stop, a crash, the computer turned off) carries on where it was when it's run again: these tabs skip the chapters they already did with the same settings (the same pages, by name and size, see their info files), and the downloaders skip what's already downloaded (MangaDex's own "download.db", the app's "download-info.json" for the others). Chapters or series an earlier run left in a folder aren't worked on again (see "get_downloaded_input" and "get_run_chapter_names").
RESUMABLE_STEPS = (
    "Download",
    "Translate",
    "Pages to Panels",
    "Upscale Images",
    "Images to Video",
)

# What the last step of the pipeline makes, for the "Final result" part of the review.
FINAL_RESULT_DESCRIPTIONS = {
    "Download": "The downloaded chapters",
    "Translate": "The translated pages",
    "Pages to Panels": "The panels",
    "Upscale Images": "The upscaled images",
    "Images to Video": "The videos",
}

LABEL_COLOR = Nord.TEAL
DETAIL_COLOR = Nord.TEXT
MUTED_COLOR = Nord.TEXT_MUTED
PATH_COLOR = Nord.PATH


def get_section(label, controls):
    """
    A part of the review: a small label in capitals and then what belongs under it.
    """
    return ft.Column(
        controls=[
            ft.Text(
                label.upper(), size=12, weight=ft.FontWeight.BOLD, color=LABEL_COLOR
            ),
            *controls,
        ],
        spacing=6,
    )


def get_run_chapter_names(step_input_directory):
    """
    The folders at the top of the first step's input (after a download, it's what "get_downloaded_input" gives instead), in number order: what this run works on. The later steps only do these, not the chapters an earlier run left in their folders (they're kept between runs, see "RESUMABLE_STEPS"), which could be redone with today's settings.

    Empty (every folder is done, as before) when the input is a single chapter: images right in it and no folders. A series' cover next to its chapters isn't worked on (see "construct_directory_structure"), so the chapters are still this run's.
    """
    names = os.listdir(step_input_directory)
    folders = sorted(
        (
            name
            for name in names
            # Hidden folders are never worked on, nor folders without images (e.g. an "extras" folder in a chapter), see "construct_directory_structure".
            if not name.startswith(".")
            and os.path.isdir(os.path.join(step_input_directory, name))
            and folder_has_images(os.path.join(step_input_directory, name))
        ),
        key=natural_sort_key,
    )
    if not folders and any(is_image_file(name) for name in names):
        return []
    return folders


def get_downloaded_input(step_output_directory, summary):
    """
    What the steps after Download work on: the folder to read from, and this run's chapters in it (as for "get_run_chapter_names"), from what the downloader says the link asked for (downloaded now or already there, "DownloadSummary.folders"). "1-downloads" is kept between runs, so it can also hold other chapters or series from earlier runs, which aren't this run's.
    - One series: its folder, and the link's chapters in it (not an older ch. 48).
    - Several series (a MangaDex list): the downloads folder, and those series (a step names a chapter after the folder it's in, so the next steps can only be given whole series; they skip the chapters they already did).
    - Only a folder with images right in it (a web page, an Internet Archive item, one chapter): that folder.
    - A folder without them (nothing the link asked for is there): (None, None), so the Pipeline stops ("no images saved").
    - Nothing at all (a downloader that doesn't say): the downloads folder, as before.
    """
    chapters = [
        folder
        for folder in getattr(summary, "folders", None) or ()
        if os.path.isdir(folder) and is_same_or_inside(folder, step_output_directory)
    ]
    # Grouped by volume: a chapter's series is the folder above its volume's ("Shachou/Vol. 1/Vol. 1 Ch. 3"), so the next steps name their folders after the series.
    chapters = [(get_naming_folder(folder), folder) for folder in chapters]
    series_folders = {series for series, _ in chapters}
    if len(series_folders) == 1:
        series_folder = series_folders.pop()
        names = {os.path.relpath(folder, series_folder) for _, folder in chapters}
        return series_folder, sorted(names, key=natural_sort_key)
    if series_folders:
        input_directory = os.path.commonpath(sorted(series_folders))
        names = {os.path.relpath(folder, input_directory) for folder in series_folders}
        return input_directory, sorted(names, key=natural_sort_key)
    folder = getattr(summary, "folder", None)
    if folder is not None:
        if (
            os.path.isdir(folder)
            and is_same_or_inside(folder, step_output_directory)
            and any(is_image_file(name) for name in os.listdir(folder))
        ):
            return folder, None
        return None, None
    return get_next_step_input_directory("Download", None, step_output_directory), None


def get_step_output_directory(pipeline_output_directory, step):
    return os.path.join(pipeline_output_directory, PIPELINE_STEP_FOLDER_NAMES[step])


def get_next_step_input_directory(step, step_input_directory, step_output_directory):
    """
    Where a step saved its images, which is the folder the next step reads from.
    """
    if step == "Download":
        # The downloaders save to "<output>/<series>/<chapter>/..." (a web page or an Internet Archive item to "<output>/<title>/..."). The next steps start from that one folder, so their folders are named after it ("3-panels/One Piece"), not after "1-downloads". Several series (a MangaDex list) keep the whole folder.
        series_folders = [
            os.path.join(step_output_directory, name)
            for name in os.listdir(step_output_directory)
            if os.path.isdir(os.path.join(step_output_directory, name))
            and name != COMIC_FILES_FOLDER_NAME
        ]
        return series_folders[0] if len(series_folders) == 1 else step_output_directory

    # Translate, Pages to Panels (whose panels are never grouped by page in a Pipeline) and Upscale Images.
    return os.path.join(step_output_directory, get_last_directory(step_input_directory))


def storage_keeps_only_comic_files(storage):
    return bool(storage.get("save_as_cbz") and storage.get("keep_only_comic_files"))


def folder_has_images(directory):
    return any(
        is_image_file(file_name)
        for _, _, file_names in os.walk(directory)
        for file_name in file_names
    )


def get_final_step_folder(step, step_input_directory, step_output_directory):
    """
    The folder opened when the pipeline finishes, next to the pipeline folder: the chapter's own folder when the last step made just one (so it doesn't have to be clicked through to), or else the last step's folder. "step_input_directory" is where the last step saved its images (see "get_next_step_input_directory").
    """
    if step == "Images to Video":
        return step_output_directory

    image_folders = list(get_image_folders(step_input_directory))
    return image_folders[0][0] if len(image_folders) == 1 else step_output_directory


def video_will_use_text_read_by_panel_by_panel(storage, selected_steps):
    """
    When the Pipeline makes panels and then a video that needs the text, Pages to Panels reads it from the pages (much faster than Images to Video reading every panel). Highlighting text boxes needs where the text is on each panel, so it still reads the panels.
    """
    get = storage.get
    return (
        "Pages to Panels" in selected_steps
        and "Images to Video" in selected_steps
        and bool(get("use_text_to_speech_azure") or get("use_reading_speed_wpm"))
        and not get("highlight_text_boxes_in_images")
    )


def get_reading_direction_review(storage, selected_steps):
    """
    The Reading Direction, and for "Automatic", where it will come from.
    """
    reading_direction = storage.get("reading_direction") or "auto"
    if reading_direction != "auto":
        return f"reading direction {READING_DIRECTIONS.get(reading_direction, reading_direction)}"
    if "Download" in selected_steps:
        return "reading direction Automatic (from MangaDex or Comix)"
    return "reading direction Automatic (from the images, unless the folder was downloaded from MangaDex or Comix)"


def get_download_review(storage, url):
    """
    The Download step's settings. Only the ones the link's site uses: MangaDex uses all of them, comix.to only the chapters, a web page only "Only keep bigger images", the Internet Archive none. Before a link is entered, the MangaDex ones are shown, marked as such.
    """
    get = storage.get
    try:
        source = get_downloader(url)[0] if (url or "").strip() else None
    except ValueError:
        source = None

    details = []
    if source in (None, "MangaDex"):
        language = get("language") or {}
        details.append(
            f"language {language.get('name', 'English')}"
            + (" (MangaDex only)" if source is None else "")
        )
    if source in (None, "MangaDex", "Comix") and get("use_start_and_end_chapters"):
        details.append(
            f"chapters {get('start_chapter') or 'first'} to {get('end_chapter') or 'last'}"
        )
    if source in (None, "MangaDex"):
        if get("use_start_and_end_volumes"):
            details.append(
                f"volumes {get('start_volume') or 'first'} to {get('end_volume') or 'last'}"
            )
        if get("use_start_and_end_pages"):
            details.append(
                f"pages {get('start_page') or 'first'} to {get('end_page') or 'last'}"
            )
        if get("upload_choice") == "first":
            details.append("first upload of each chapter")
        elif get("upload_choice") == "group" and (get("preferred_group") or "").strip():
            details.append("the preferred group's uploads")
    if source == "the web page" and get_min_image_side(storage):
        details.append(
            f"only images at least {get_min_image_side(storage)}px on the shorter side"
        )
    if source:
        details.insert(0, f"from {source}")
    return ", ".join(details)


def get_settings_review(storage, selected_steps, url=""):
    """
    A short summary of the settings (from each step's own tab) that the pipeline will use, as (step, details) pairs. "url" is the Download step's link.
    """
    get = storage.get
    review = []

    if "Download" in selected_steps:
        review.append(("Download", get_download_review(storage, url)))

    if "Translate" in selected_steps:
        settings = get_translate_settings(storage)
        model = get_model_name(settings["model"])
        # Automatic says which models it picks.
        if settings["model"] in AUTOMATIC_CHOICES:
            model += f", using {get_automatic_models_text(settings['model'], settings['target_language'])}"
        details = f"Into {TARGET_LANGUAGES[settings['target_language']]}, {ENGINES[settings['engine']]}: {model}"
        review.append(("Translate", details))

    if "Pages to Panels" in selected_steps:
        details = f"Magi AI Model, {get_reading_direction_review(storage, selected_steps)}, panels saved together (not grouped by page)"
        if get("show_full_characters"):
            details += ", shows full characters"
        if get("hide_repeated_text"):
            details += ", hides repeated text"
        if get("bubbles_with_speaker"):
            details += ", keeps bubbles with their speaker"
        if get("skip_side_text"):
            details += ", skips text outside panels"
        if get("split_tall_panels"):
            details += ", splits very tall panels"
        if video_will_use_text_read_by_panel_by_panel(storage, selected_steps):
            details += ", also reads the text for the video"
        review.append(("Pages to Panels", details))

    if "Upscale Images" in selected_steps:
        sharpness = int(get("sharpness") or DEFAULT_SETTINGS["sharpness"])
        upscale_model = get_upscale_model(storage)
        details = f"{SHARPNESS_LEVELS.get(sharpness, f'{sharpness}px')} sharpness"
        # "Best" has no smoothing setting.
        if upscale_model != "best":
            details += f", {SMOOTHING_LEVELS.get(int(get('noise_level') or 0), 'light').lower()} smoothing"
        details += f", {'best' if upscale_model == 'best' else 'standard'} model"
        review.append(("Upscale Images", details))

    if "Images to Video" in selected_steps:
        if get("use_text_to_speech_azure"):
            timing = f"Text-to-Speech ({get('tts_engine') or 'edge'}, {get('azure_voice_name')})"
        elif get("use_image_displayed_duration"):
            timing = f"{get('image_displayed_duration')}s per image"
        else:
            timing = f"reading speed {get('reading_speed_wpm')} WPM"

        details = f"{get('video_aspect_ratio') or '16:9'}, {get('video_height')}p, {get('video_extension')}, {timing}"
        if get("highlight_text_boxes_in_images"):
            details += ", highlight text boxes"
        review.append(("Images to Video", details))

    return review


class PipelineView(ft.Container):
    """
    Runs several steps in a row (e.g. Download -> Pages to Panels -> Images to Video). Each step uses the settings saved in its own tab and reads the folder the step before it saved to.
    """

    def __init__(self, parent_gui):
        super().__init__()
        self.parent_gui = parent_gui
        # The image steps of the run (see "run_pipeline"), said in the comic files they make.
        self.comic_file_steps = None
        # The step that makes the comic files to read (see "run_pipeline").
        self.comic_file_step = "Download"
        # The chapters whose images were taken back out of their comic files for Images to Video: (folder, comic file), see "unpack_kept_chapters".
        self.unpacked_chapters = []
        # Use "self.parent_gui.page", not "self.page": Flet sets "self.page" to None when this view is not on screen.
        self.bgcolor = Nord.BACKGROUND
        self.expand = True
        self.padding = 20

        self.input_directory = ""
        # Set for each run (see "video_will_use_text_read_by_panel_by_panel").
        self.read_text_for_video = False
        # Set when individual images were picked instead of a folder.
        self.input_image_paths = []
        # Set when comic files (.cbz, .pdf, ...) were picked instead of a folder.
        self.input_comic_paths = []
        # Starts as the default folder. Picking a different one is remembered.
        self.output_directory = get_output_directory(
            self.parent_gui.page.client_storage, "output_directory_pipeline"
        )

        self.step_checkboxes = {
            step: WrappingCheckbox(
                label=step, on_change=self.handle_steps_change, icon=TAB_ICONS[step]
            )
            for step in PIPELINE_STEPS
        }

        self.mangadex_url_text_field = ft.TextField(
            border_radius=0,
            label=LINK_LABEL,
            border_color=Nord.BLUE,
            visible=False,
            # The Download settings shown depend on the link's site.
            on_change=self.handle_url_change,
        )
        hide_comix_when_it_has_a_problem(self.mangadex_url_text_field)

        self.input_directory_picker = ft.FilePicker(
            on_result=lambda e: self.handle_directory_picked(e, "input")
        )
        self.output_directory_picker = ft.FilePicker(
            on_result=lambda e: self.handle_directory_picked(e, "output")
        )
        self.input_images_picker = ft.FilePicker(on_result=self.handle_images_picked)
        self.input_comic_files_picker = ft.FilePicker(
            on_result=self.handle_comic_files_picked
        )
        self.parent_gui.page.overlay.append(self.input_images_picker)
        self.parent_gui.page.overlay.append(self.input_comic_files_picker)
        self.parent_gui.page.overlay.append(self.input_directory_picker)
        self.parent_gui.page.overlay.append(self.output_directory_picker)

        self.input_directory_text = ft.Text(
            "No input directory picked", color=Nord.TEXT
        )

        self.output_directory_text = ft.Text(self.output_directory, color=Nord.PATH)

        self.input_directory_row = ft.Row(
            wrap=True,
            controls=[
                ft.ElevatedButton(
                    "Pick Input Folder",
                    style=Nord.button_style("secondary"),
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=lambda e: open_picker(self.input_directory_picker),
                ),
                ft.ElevatedButton(
                    "Pick Input Image(s)",
                    style=Nord.button_style("secondary"),
                    icon=ft.Icons.IMAGE,
                    on_click=lambda e: open_picker(
                        self.input_images_picker, IMAGE_EXTENSIONS
                    ),
                ),
                ft.ElevatedButton(
                    "Pick Comic File(s)",
                    style=Nord.button_style("secondary"),
                    icon=ft.Icons.MENU_BOOK,
                    on_click=lambda e: open_picker(
                        self.input_comic_files_picker, COMIC_FILE_EXTENSIONS
                    ),
                ),
                self.input_directory_text,
            ],
        )
        # Small thumbnails of the picked input's first pages, like in the tabs. They're on the page itself here, not in a box, so the tiles are lighter than it.
        self.input_preview = InputPreviewRow(tile_color=Nord.SURFACE)
        # Links are downloaded with the Download step instead.
        self.input_column = ft.Column(
            controls=[
                self.input_directory_row,
                ft.Text(COMIC_FILES_HELP_TEXT, color=Nord.TEXT_MUTED, size=12),
                self.input_preview,
            ],
            spacing=6,
        )

        # Filled in by "refresh_review".
        self.review_column = ft.Column(spacing=14)

        self.run_button = ft.FilledTonalButton(
            style=Nord.button_style("primary"),
            text="Run Pipeline",
            on_click=self.handle_run_pipeline,
        )

        # Where the results are saved.
        self.output_row = ft.Row(
            wrap=True,
            controls=[
                # Running from source, everything goes to the repo's own folder (see "can_pick_output_folders").
                ft.ElevatedButton(
                    "Change Output Folder",
                    style=Nord.button_style("secondary"),
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=lambda e: open_picker(self.output_directory_picker),
                    visible=can_pick_output_folders(),
                ),
                ft.IconButton(
                    ft.Icons.RESTART_ALT,
                    icon_color=Nord.TEXT,
                    style=Nord.icon_button_style(),
                    tooltip=Nord.tooltip("Use the default output folder"),
                    on_click=lambda e: self.set_output_directory(""),
                    visible=can_pick_output_folders(),
                ),
                self.output_directory_text,
            ],
        )

        self.content = ft.Column(
            controls=[
                ft.Text("Pipeline", size=24, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Pick the steps to run. They always run in this order, and each step uses the settings saved in its own tab.",
                    color=Nord.TEXT,
                ),
                ft.Column(controls=list(self.step_checkboxes.values()), spacing=0),
                self.mangadex_url_text_field,
                self.input_column,
                self.output_row,
                ft.Text("Review", size=18, weight=ft.FontWeight.BOLD),
                self.review_column,
            ],
            spacing=15,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        # Shown next to Run while the Pipeline runs. Each step sets what it stops (see "run_step").
        self.cancel_button = ft.FilledTonalButton(
            style=Nord.button_style("danger"), text=CANCEL_TEXT, visible=False
        )
        # Set when Cancel is clicked, so no step after the current one starts.
        self.cancelled = False
        # How far a run is: each selected step and whether it's done, running, waiting, failed or cancelled (see "show_step_statuses").
        self.step_status_column = ft.Column(spacing=4, visible=False)
        # The Run button stays under the part that scrolls, so it's always on screen.
        self.content = ft.Column(
            controls=[
                self.content,
                ft.Row(controls=[self.run_button, self.cancel_button]),
                self.step_status_column,
            ],
            spacing=15,
        )

        self.refresh_review()

    def get_selected_steps(self):
        return [step for step in PIPELINE_STEPS if self.step_checkboxes[step].value]

    def refresh_review(self):
        """
        Called whenever this view is shown, since settings may have changed in the other tabs. It shows the steps, the settings each of them will use, and where the final result will be saved.
        """
        selected_steps = self.get_selected_steps()

        if not selected_steps:
            self.review_column.controls = [
                ft.Text("Pick at least one step.", color=MUTED_COLOR)
            ]
            return

        self.review_column.controls = [
            get_section("Steps", [self.get_steps_flow(selected_steps)]),
            get_section(
                "Settings each step will use",
                [
                    *self.get_settings_rows(selected_steps),
                    ft.Text(
                        "Change them in each step's own tab.",
                        size=12,
                        color=MUTED_COLOR,
                    ),
                ],
            ),
            get_section("Final result", [self.get_final_result_card(selected_steps)]),
        ]

    def get_steps_flow(self, selected_steps):
        # A numbered list, one step on each line (the numbers show the order).
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(
                            f"{step_number}.",
                            weight=ft.FontWeight.BOLD,
                            color=Nord.TEXT,
                        ),
                        ft.Icon(TAB_ICONS[step], size=18, color=Nord.TEXT),
                        ft.Text(step, weight=ft.FontWeight.BOLD, color=Nord.TEXT),
                    ],
                    spacing=6,
                )
                for step_number, step in enumerate(selected_steps, start=1)
            ],
            spacing=4,
        )

    def get_settings_rows(self, selected_steps):
        return [
            ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(TAB_ICONS[step], size=18, color=Nord.TEXT),
                            ft.Text(
                                step,
                                weight=ft.FontWeight.BOLD,
                                color=Nord.TEXT,
                                expand=True,
                            ),
                        ],
                        spacing=6,
                        width=230,
                    ),
                    ft.Text(details, color=DETAIL_COLOR, expand=True),
                ],
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
            for step, details in get_settings_review(
                self.parent_gui.page.client_storage,
                selected_steps,
                self.mangadex_url_text_field.value or "",
            )
        ]

    def get_final_result_card(self, selected_steps):
        last_step = selected_steps[-1]

        return ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        f"{FINAL_RESULT_DESCRIPTIONS[last_step]} will be saved in:",
                        color=Nord.TEXT,
                    ),
                    ft.Text(
                        get_step_output_directory(self.output_directory, last_step),
                        color=PATH_COLOR,
                        selectable=True,
                    ),
                    ft.Text(
                        f"Each step's results are also kept in numbered folders (1-…, 2-…) inside {self.output_directory}",
                        size=12,
                        color=MUTED_COLOR,
                    ),
                ],
                spacing=4,
            ),
            border=ft.border.all(1, Nord.BLUE),
            padding=10,
        )

    def handle_steps_change(self, e):
        # The Download step is where the images come from, so it replaces the input directory.
        uses_mangadex = bool(self.step_checkboxes["Download"].value)
        self.mangadex_url_text_field.visible = uses_mangadex
        self.input_column.visible = not uses_mangadex

        self.refresh_review()
        self.update()

    def handle_url_change(self, e):
        self.refresh_review()
        self.update()

    def handle_directory_picked(self, e, input_or_output):
        # The user cancelled the dialog.
        if not e.path:
            return

        if input_or_output == "input":
            self.clear_input()
            self.input_directory = e.path
            self.input_directory_text.value = e.path
            self.input_directory_text.color = PATH_COLOR
            self.input_preview.show(self.input_directory)
        else:
            self.set_output_directory(e.path)
            return

        self.refresh_review()
        self.update()

    def set_output_directory(self, output_directory):
        # An empty one means the default folder.
        storage = self.parent_gui.page.client_storage
        storage.set("output_directory_pipeline", output_directory)
        self.output_directory = get_output_directory(
            storage, "output_directory_pipeline"
        )
        self.output_directory_text.value = self.output_directory

        self.refresh_review()
        self.update()

    def handle_images_picked(self, e):
        # The user cancelled the dialog.
        if not e.files:
            return

        self.clear_input()
        self.input_image_paths = [file.path for file in e.files]
        self.input_directory = os.path.dirname(self.input_image_paths[0])
        self.input_directory_text.value = (
            f"{len(self.input_image_paths)} image(s) from {self.input_directory}"
        )
        self.input_directory_text.color = PATH_COLOR
        self.input_preview.show(
            self.input_directory, image_paths=self.input_image_paths
        )

        self.refresh_review()
        self.update()

    def handle_comic_files_picked(self, e):
        # The user cancelled the dialog.
        if not e.files:
            return

        # The Mac file picker can let other files through, so check again.
        comic_paths = [file.path for file in e.files if is_comic_file(file.path)]
        if not comic_paths:
            self.parent_gui.terminal_output.update_terminal_with_error_message(
                f"ERROR: Please pick comic files ({', '.join(COMIC_FILE_EXTENSIONS)})."
            )
            return

        self.clear_input()
        self.input_comic_paths = comic_paths
        self.input_directory = os.path.dirname(comic_paths[0])
        self.input_directory_text.value = (
            f"{len(comic_paths)} comic file(s) from {self.input_directory}"
        )
        self.input_directory_text.color = PATH_COLOR
        self.input_preview.show(self.input_directory, comic_paths=comic_paths)

        self.refresh_review()
        self.update()

    def clear_input(self):
        # Only one input is used at a time, so picking one clears the others.
        self.input_directory = ""
        self.input_image_paths = []
        self.input_comic_paths = []

    def get_error_before_running(self, selected_steps):
        if not selected_steps:
            return "ERROR: Pick at least one step."
        if not self.output_directory:
            return "ERROR: Please pick an output directory."
        if "Download" in selected_steps:
            if not self.mangadex_url_text_field.value:
                return "ERROR: The URL to download must not be empty."
            try:
                get_downloader(self.mangadex_url_text_field.value)
                check_chapter_range_fits_link(
                    self.mangadex_url_text_field.value,
                    self.parent_gui.page.client_storage,
                )
            except ValueError as error:
                return f"ERROR: {error}"
        elif not self.input_directory or not os.path.isdir(self.input_directory):
            return "ERROR: Please pick an input directory."
        elif not (self.input_image_paths or self.input_comic_paths):
            # An input inside a step's numbered folder could be deleted: some steps clear theirs before they run, and the others delete a chapter's old images before doing it again. (Picked images and comic files are copied to a temporary folder first.)
            for step in selected_steps:
                step_folder = get_step_output_directory(self.output_directory, step)
                if is_same_or_inside(self.input_directory, step_folder):
                    return f'ERROR: The input is inside "{os.path.basename(step_folder)}", a folder the Pipeline saves to in the "{step}" step. Please move it out, or pick a different output directory.'

        return None

    def set_locked(self, locked):
        """
        While the Pipeline runs, nothing here can be changed: the steps, the link, the input, the output folder and the Run button. What's on screen then says what it's working on.
        """
        for control in (
            *self.step_checkboxes.values(),
            self.mangadex_url_text_field,
            self.input_column,
            self.output_row,
            self.run_button,
        ):
            control.disabled = locked
        # The button styles don't change for a disabled button, so it's faded like the other tabs.
        self.run_button.opacity = 0.5 if locked else 1

        # E.g. the page has closed.
        try:
            self.update()
        except Exception:
            pass

    def handle_run_pipeline(self, e):
        # Flet runs click handlers in separate threads, so without this a double-click would start two runs.
        if self.run_button.disabled:
            return

        terminal_output = self.parent_gui.terminal_output
        selected_steps = self.get_selected_steps()

        error = self.get_error_before_running(selected_steps)
        if error:
            terminal_output.update_terminal_with_error_message(error)
            return

        # Any step but Download uses PyTorch (Upscale only with "Best"): it first asks about downloading the GPU's, on a PC where it would help; "Use the CPU" clicks Run again.
        storage = self.parent_gui.page.client_storage
        uses_pytorch = {
            "Translate": True,
            "Pages to Panels": True,
            "Upscale Images": get_upscale_model(storage) == "best",
            "Images to Video": video_reads_the_text(storage),
        }
        gpu_jobs = [
            PIPELINE_GPU_JOBS[step]
            for step in selected_steps
            if uses_pytorch.get(step, False)
        ]
        if self.parent_gui.ask_about_gpu_pytorch(
            gpu_jobs,
            lambda: self.handle_run_pipeline(e),
            with_download="Download" in selected_steps,
        ):
            return

        # Only one job can run at a time.
        if not self.parent_gui.try_to_start_job("Pipeline"):
            return

        input_directory = self.input_directory
        temporary_input_folder = None

        # Everything after the job is started is in the "try", so whatever fails, "finally" ends the job and the app is never left locked.
        try:
            # The steps use the settings of the other tabs, which can't be opened while it runs (see "set_job_running").
            self.set_locked(True)
            self.cancelled = False
            reset_cancel_button(self.cancel_button)
            # Until the first step sets what it stops (e.g. while picked comic files are opened).
            set_cancel_click(self.cancel_button, self.cancel)
            self.show_cancel_button(True)
            # The last run's list isn't about this one (it's shown again when the first step starts).
            self.step_status_column.visible = False

            # Picked comic files or picked images are saved into their own temporary folder, so they're processed exactly like a picked folder.
            if "Download" not in selected_steps:
                temporary_input_folder = save_input_to_temporary_folder(
                    self.input_comic_paths, self.input_image_paths
                )
            if temporary_input_folder:
                input_directory = temporary_input_folder

            self.run_pipeline(selected_steps, input_directory)
        except Exception as error:
            terminal_output.update_terminal_with_error_message(
                f"ERROR: Pipeline stopped: {get_error_text(error)}"
            )
        finally:
            # First, so nothing below can leave the app locked.
            self.parent_gui.set_job_running(False)
            # Only ever delete the temporary folder made just above.
            if temporary_input_folder:
                shutil.rmtree(
                    os.path.dirname(temporary_input_folder), ignore_errors=True
                )

            report_progress(prefix="", total_started_at=None)
            reset_cancel_button(self.cancel_button)
            self.show_cancel_button(False)
            self.set_locked(False)

    def show_cancel_button(self, visible):
        self.cancel_button.visible = visible
        # This tab might not be on screen.
        try:
            self.cancel_button.update()
        except Exception:
            pass

    def cancel(self):
        # Until a step sets what Cancel stops, it only stops the steps that haven't started.
        self.cancelled = True

    def run_pipeline(self, selected_steps, input_directory):
        terminal_output = self.parent_gui.terminal_output
        step_input_directory = input_directory
        self.read_text_for_video = video_will_use_text_read_by_panel_by_panel(
            self.parent_gui.page.client_storage, selected_steps
        )

        pipeline_started_at = time.monotonic()
        report_progress(total_started_at=pipeline_started_at)
        step_durations = []
        # Each step's status under the Run button: "waiting", "running", "done" (with how long it took), "failed" or "cancelled".
        step_statuses = {step: ("waiting", "") for step in selected_steps}
        self.show_step_statuses(step_statuses)

        # Set by the loop below (there's always at least one step).
        step = step_output_directory = None
        # (step, input folder, output folder) of each step that finished, to find a chapter's images in every step (see "delete_images_kept_in_comic_files").
        finished_steps = []
        # The chapters of this run (see "get_run_chapter_names"), from the first step that reads images.
        run_chapter_names = None
        # Set when the download found every chapter already kept as a comic file, so no later step ran.
        every_chapter_kept = False
        # What the Download step's downloader returned (see "get_downloaded_input").
        self.download_summary = None
        # The comic files the Download step made (when no later step makes them), named in the finished line.
        self.download_comic_files = []
        # The step that makes the comic files to read: the last image step, or the Download step when there's none.
        comic_file_step = self.comic_file_step = next(
            (s for s in reversed(selected_steps) if s in IMAGE_STEPS), "Download"
        )
        # A comic file an earlier run kept only counts when it was made with the same steps (see "is_kept_comic_file").
        self.comic_file_steps = [s for s in selected_steps if s in IMAGE_STEPS]
        self.unpacked_chapters = []
        # Images to Video after the Download step needs the downloaded images, so "Keep only the comic files" can't delete them then.
        self.download_is_last_step = selected_steps[-1] == "Download"
        for step_number, step in enumerate(selected_steps, start=1):
            if self.cancelled:
                self.show_pipeline_cancelled(step_statuses, step)
                return
            # Only the video is left to make, from the comic files.
            if every_chapter_kept and step != "Images to Video":
                continue
            step_started_at = time.monotonic()
            step_statuses[step] = ("running", "")
            self.show_step_statuses(step_statuses)
            self.show_progress_message(
                f"Pipeline: Step {step_number}/{len(selected_steps)}: {step}"
            )
            # Without the stages of the step before (e.g. Pages to Panels'), which a model download in this step would be added to.
            report_progress(
                prefix=f"Step {step_number} of {len(selected_steps)}",
                stages=(),
                stage=None,
                upcoming_stages=(),
            )
            step_output_directory = get_step_output_directory(
                self.output_directory, step
            )
            try:
                # Clear this step's folder from any previous pipeline run, unless the step can carry on where it was (see "RESUMABLE_STEPS": a chapter that isn't kept is cleared before it's done again, so old images are never used). Otherwise, if this step fails without raising an error (e.g. waifu2x not installed), the next step would use the old images. Never delete a folder that holds this step's input images.
                if (
                    step not in RESUMABLE_STEPS
                    and os.path.exists(step_output_directory)
                    and not (
                        step_input_directory
                        and paths_overlap(step_output_directory, step_input_directory)
                    )
                ):
                    shutil.rmtree(step_output_directory)
                os.makedirs(step_output_directory, exist_ok=True)

                if step != "Download" and run_chapter_names is None:
                    run_chapter_names = get_run_chapter_names(step_input_directory)
                only_folders = [
                    os.path.join(step_input_directory, name)
                    for name in run_chapter_names or ()
                ]
                if step == "Images to Video":
                    self.unpacked_chapters = self.unpack_kept_chapters()
                    # Not twice when its whole series is already there (a MangaDex list).
                    only_folders += [
                        folder
                        for folder, _ in self.unpacked_chapters
                        if not any(is_same_or_inside(folder, f) for f in only_folders)
                    ]
                self.run_step(
                    step,
                    step_input_directory,
                    step_output_directory,
                    makes_comic_files=step == comic_file_step,
                    only_folders=only_folders,
                )
                finished_steps.append(
                    (step, step_input_directory, step_output_directory)
                )
                step_time = format_duration(time.monotonic() - step_started_at)
                step_durations.append(f"{step} {step_time}")
            except Exception as error:
                self.delete_unpacked_chapters()
                if self.cancelled or isinstance(error, DownloadCancelled):
                    self.show_pipeline_cancelled(step_statuses, step)
                    return
                step_statuses[step] = ("failed", "")
                self.show_step_statuses(step_statuses)
                message = (
                    f'ERROR: Pipeline stopped. "{step}" failed: {get_error_text(error)}'
                )
                if isinstance(error, StepFailed):
                    # The Status view keeps the step's own error (e.g. "waifu2x was not found"), which says what to fix.
                    add_line_to_terminal_output_list_view(
                        terminal_output.terminal_output_list_view,
                        message,
                        color=Nord.RED_TEXT,
                    )
                else:
                    terminal_output.update_terminal_with_error_message(message)
                return

            step_statuses[step] = ("done", step_time + self.get_kept_note(step))
            self.show_step_statuses(step_statuses)

            if step == "Images to Video":
                break

            # Every chapter the link asked for is only kept as its comic file ("Keep only the comic files"): already done, so the next steps have nothing to do, except a video, made from the comic files' images.
            if (
                step == "Download"
                and getattr(self.download_summary, "kept_comic_files", None)
                and not getattr(self.download_summary, "folders", None)
            ):
                for later_step in selected_steps[step_number:]:
                    if later_step != "Images to Video":
                        step_statuses[later_step] = ("done", "already done (kept)")
                self.show_step_statuses(step_statuses)
                every_chapter_kept = True
                if "Images to Video" not in selected_steps:
                    break
                step_input_directory = get_step_output_directory(
                    self.output_directory, comic_file_step
                )
                run_chapter_names = []
                continue

            # A step can finish without saving anything (e.g. a MangaDex download that found no pages), so check before running the next step.
            if step == "Download":
                step_input_directory, run_chapter_names = get_downloaded_input(
                    step_output_directory, self.download_summary
                )
            else:
                step_input_directory = get_next_step_input_directory(
                    step, step_input_directory, step_output_directory
                )
            if not step_input_directory or not folder_has_images(step_input_directory):
                step_statuses[step] = ("failed", "no images saved")
                self.show_step_statuses(step_statuses)
                terminal_output.update_terminal_with_error_message(
                    f'ERROR: Pipeline stopped. "{step}" didn\'t save any images to {step_input_directory}'
                )
                return

        if storage_keeps_only_comic_files(self.parent_gui.page.client_storage):
            self.delete_images_kept_in_comic_files(finished_steps)
            self.delete_unpacked_chapters()

        total_time = format_duration(time.monotonic() - pipeline_started_at)
        if comic_file_step == "Download":
            comic_files = self.download_comic_files
        elif every_chapter_kept:
            # The step didn't run this time (it still has its last run's).
            comic_files = []
        else:
            comic_files = getattr(
                getattr(self.parent_gui, STEP_VIEW_NAMES[comic_file_step], None),
                "run_comic_files",
                [],
            )
        # The chapters only kept as comic files, which weren't downloaded or run again, are this run's too.
        comic_files = comic_files + [
            comic_file
            for comic_file in getattr(self.download_summary, "kept_comic_files", ())
            if comic_file not in comic_files
        ]
        self.show_progress_message(
            f"Time: {' · '.join(step_durations)} · total {total_time}"
        )
        self.show_progress_message(
            f"Pipeline finished in {total_time}! Everything was saved to {self.output_directory}{get_comic_files_text(comic_files, self.output_directory)}"
        )
        open_directory(self.output_directory)
        # Opened last, so it's the window in front: the videos, or the last step's images, or the comic files when only they are kept.
        open_directory(
            (
                step != "Images to Video"
                and storage_keeps_only_comic_files(self.parent_gui.page.client_storage)
                and get_comic_files_folder_to_open(comic_files)
            )
            or get_final_step_folder(step, step_input_directory, step_output_directory)
        )

    def delete_images_kept_in_comic_files(self, finished_steps):
        """
        With "Keep only the comic files", once the whole Pipeline finished: every chapter in the step folders that has its comic file (this run's, and an earlier run's still there, since the setting is about the whole folder) in the last image step loses its images in every step (downloaded pages, translated pages, panels, upscaled images), so only the comic files are left. A chapter that failed in any step keeps them (even with a comic file left from an earlier run). Running the Pipeline again doesn't do them again: their comic files tell the download they're done (MangaDex and comix.to, see "get_kept_comic_file"), so they aren't downloaded, and the next steps only get chapters with images. Never the images picked as the input: the first step's input only when the Pipeline downloaded it.
        """
        image_steps = [entry for entry in finished_steps if entry[0] in IMAGE_STEPS]
        if not image_steps:
            return
        last_step, last_input_directory, last_output_directory = image_steps[-1]
        # Also a chapter whose video failed: its panels are needed to try it again.
        failed_chapters = {
            name
            for step, _, _ in finished_steps
            if step in STEP_VIEW_NAMES
            for name in getattr(
                self.parent_gui, STEP_VIEW_NAMES[step]
            ).get_unfinished_chapters()
        }
        # This run's folder (e.g. "4-upscaled-images/One Piece"): the comic files in its Comic Files folder ("4-upscaled-images/Comic Files/One Piece"), and its own one next to that (made from images right in it: a single chapter).
        run_folder = get_next_step_input_directory(
            last_step, last_input_directory, last_output_directory
        ).rstrip(os.sep)
        comic_files_folder = get_comic_files_folder(run_folder, last_output_directory)
        if not comic_files_folder:
            return
        comic_files = [
            path
            for path in [f"{comic_files_folder}.cbz"]
            + [
                os.path.join(directory, name)
                for directory, _, names in os.walk(comic_files_folder)
                for name in names
                if name.lower().endswith(".cbz")
            ]
            if os.path.isfile(path)
            and os.path.basename(path)[: -len(".cbz")] not in failed_chapters
        ]
        downloaded = finished_steps[0][0] == "Download"
        for comic_file in comic_files:
            # The chapter it was made from: the same path in the last step's folder as in its Comic Files folder.
            chapter_folder = get_chapter_folder_of_comic_file(
                comic_file, last_output_directory
            )
            # From the last step back to the downloaded pages: each step saved a chapter at the same path inside its folder as the chapter it read (see "get_relative_output_path").
            for _, step_input_directory, step_output_directory in reversed(image_steps):
                delete_images_kept_in_comic_file(chapter_folder, comic_file)
                chapter_folder = os.path.join(
                    os.path.dirname(os.path.normpath(step_input_directory)),
                    os.path.relpath(chapter_folder, step_output_directory),
                )
            if downloaded and is_same_or_inside(chapter_folder, self.output_directory):
                delete_images_kept_in_comic_file(chapter_folder, comic_file)
        if comic_files:
            self.show_progress_message(
                f"Kept only the comic files: deleted the images of {len(comic_files):,} chapters."
            )

    def show_pipeline_cancelled(self, step_statuses, step):
        """
        After Stop: "step" was stopped (or never started), and so were the ones after it. The folders of the steps that finished are kept.
        """
        step_statuses[step] = ("cancelled", "")
        self.show_step_statuses(step_statuses)
        message = f'Pipeline stopped at "{step}". The steps that finished are kept in {self.output_directory}: run it again to carry on.'
        # Shown as cancelled, like a tab's own Cancel, not as an error.
        add_line_to_terminal_output_list_view(
            self.parent_gui.terminal_output.terminal_output_list_view,
            message,
            color=Nord.YELLOW,
        )
        self.parent_gui.terminal_output.hide_loading_text(
            message, success=False, cancelled=True
        )

    def get_kept_note(self, step):
        """
        After a step's time in the list under the Run button: how many of its chapters were already done (and kept), and whether their comic files were made now (e.g. run again with comic files turned on). "" when none were kept.
        """
        view = getattr(self.parent_gui, STEP_VIEW_NAMES.get(step, ""), None)
        kept = len(getattr(view, "kept_chapters", None) or ())
        if not kept:
            return ""
        made = getattr(view, "kept_chapters_with_new_comic_files", 0)
        return f" · {kept:,} already done (kept)" + (
            ", comic files made now" if made else ""
        )

    def show_step_statuses(self, step_statuses):
        """
        The list under the Run button: each selected step, with ✓ and its time when done, an hourglass while it runs, an empty circle while it waits, and ✗ if it failed.
        """
        icons = {
            "waiting": (ft.Icons.RADIO_BUTTON_UNCHECKED, Nord.TEXT_MUTED),
            "running": (ft.Icons.HOURGLASS_TOP, Nord.ACCENT),
            "done": (ft.Icons.CHECK_CIRCLE, Nord.GREEN),
            "failed": (ft.Icons.CANCEL, Nord.RED),
            "cancelled": (ft.Icons.DO_NOT_DISTURB_ON, Nord.YELLOW),
        }
        rows = []
        for step, (status, note) in step_statuses.items():
            icon, color = icons[status]
            rows.append(
                ft.Row(
                    controls=[
                        ft.Icon(icon, size=16, color=color),
                        ft.Text(
                            step,
                            color=Nord.TEXT if status != "waiting" else Nord.TEXT_MUTED,
                        ),
                        *(
                            [ft.Text(note, size=12, color=Nord.TEXT_MUTED)]
                            if note
                            else []
                        ),
                    ],
                    spacing=8,
                )
            )
        self.step_status_column.controls = rows
        self.step_status_column.visible = True
        # This tab might not be on screen.
        try:
            self.step_status_column.update()
        except Exception:
            pass

    def show_progress_message(self, message):
        add_line_to_terminal_output_list_view(
            self.parent_gui.terminal_output.terminal_output_list_view,
            message,
            color=Nord.GREEN,
        )

    def get_kept_chapter_options(self, source) -> dict[str, Any]:
        """
        What the Download step tells a MangaDex or Comix download about chapters only kept as comic files ("Keep only the comic files"): they count as done when the step that makes this run's comic files has one, made with the same steps (see "is_kept_comic_file"). A video is then made from the comic files' images (see "unpack_kept_chapters").
        """
        if source not in (
            "MangaDex",
            "Comix",
        ) or not skips_chapters_kept_as_comic_files(
            self.parent_gui.page.client_storage
        ):
            return {}
        return {
            "comic_files_output_folder": get_step_output_directory(
                self.output_directory, self.comic_file_step
            ),
            "comic_file_steps": self.comic_file_steps,
        }

    def unpack_kept_chapters(self):
        """
        For Images to Video: the images of this run's chapters that are only kept as comic files go back where the last image step saved them, as they were (see "extract_comic_file"), instead of downloading and making them again. They're deleted again when the Pipeline finishes. Returns each one's (folder, comic file).
        """
        kept_comic_files = getattr(self.download_summary, "kept_comic_files", None)
        if not kept_comic_files:
            return []
        self.show_progress_message(
            f"Using the images in {pluralize(len(kept_comic_files), 'comic file')} for the video."
        )
        unpacked_chapters = []
        for comic_file in kept_comic_files:
            if self.cancelled:
                raise DownloadCancelled()
            folder = get_chapter_folder_of_comic_file(
                comic_file,
                get_step_output_directory(self.output_directory, self.comic_file_step),
            )
            # What a stopped run left there.
            delete_images_kept_in_comic_file(folder, comic_file)
            os.makedirs(folder, exist_ok=True)
            extract_comic_file(comic_file, folder)
            unpacked_chapters.append((folder, comic_file))
        return unpacked_chapters

    def delete_unpacked_chapters(self):
        """
        With "Keep only the comic files": the images taken back out of the comic files for the video go again (also when the video failed or was stopped), so only the comic files are left, as before.
        """
        if storage_keeps_only_comic_files(self.parent_gui.page.client_storage):
            for folder, comic_file in self.unpacked_chapters:
                delete_images_kept_in_comic_file(folder, comic_file)
        self.unpacked_chapters = []

    def run_step(
        self,
        step,
        step_input_directory,
        step_output_directory,
        makes_comic_files=True,
        only_folders=(),
    ):
        if step == "Download":
            terminal_output = self.parent_gui.terminal_output
            # A link pasted with a space before or after it is the same link.
            url = (self.mangadex_url_text_field.value or "").strip()
            # From MangaDex, comix.to, the Internet Archive or any web page (see "get_downloader").
            source, download = get_downloader(url)
            terminal_output.show_loading_text(f"Downloading from {source}...")
            # The downloader sets what Cancel stops once it has started (like in the Download tab).
            set_cancel_click(
                self.cancel_button, self.cancel, "Stopping the download..."
            )
            try:
                report_output_folder(step_output_directory)
                summary = self.download_summary = download(
                    url,
                    step_output_directory,
                    terminal_output.terminal_output_list_view,
                    self.parent_gui.page.client_storage,
                    self.cancel_button,
                    **self.get_kept_chapter_options(source),
                )
            except DownloadCancelled as cancelled:
                terminal_output.hide_loading_text(
                    str(cancelled) or f"Download from {source} stopped.",
                    success=False,
                    cancelled=True,
                )
                raise
            except Exception:
                terminal_output.hide_loading_text(
                    f"Download from {source} failed.", success=False
                )
                raise
            report_progress(
                chapter=None,
                chapters=None,
                group_name=None,
                pages_done=None,
                pages_total=None,
                detail=None,
            )
            result = summary or f"Download from {source} ended."
            # No later step makes the comic files (only Download is picked, or then Images to Video): this step does, as the Download tab would.
            storage = self.parent_gui.page.client_storage
            downloaded_folder = getattr(summary, "folder", None)
            # Not when it's the whole downloads folder (a MangaDex list of several series), as in the Download tab.
            if (
                makes_comic_files
                and storage.get("save_as_cbz")
                and downloaded_folder
                and os.path.isdir(downloaded_folder)
                and not os.path.samefile(downloaded_folder, step_output_directory)
            ):
                try:
                    # Found first: with "Keep only the comic files", their images are deleted once they're saved.
                    chapter_folders = get_chapter_folders(downloaded_folder)
                    made = save_downloads_as_comic_files(
                        downloaded_folder,
                        storage.get("save_as_cbz"),
                        keep_only_comic_files=self.download_is_last_step
                        and storage_keeps_only_comic_files(storage),
                        output_folder=step_output_directory,
                    )
                    # This run's chapters (new or already there), when the downloader says: not older ones left in the series folder.
                    self.download_comic_files = get_comic_files_of(
                        getattr(summary, "folders", None) or chapter_folders,
                        step_output_directory,
                    )
                    # E.g. downloaded with comic files off, then run again with them on.
                    if made and result.startswith(
                        ("Nothing new", "Already downloaded")
                    ):
                        result += f" · {pluralize(made, 'comic file')} made now"
                except Exception as error:
                    # The download itself worked, so the step still did (as in the Download tab).
                    print(f"Couldn't save the comic files: {error}")
            terminal_output.hide_loading_text(result)
            return

        # The other steps run exactly like they do in their own tabs.
        step_view = getattr(self.parent_gui, STEP_VIEW_NAMES[step])
        # Only the last image step makes comic files (the ones to read), and no step deletes its images: the next steps need them, and they're deleted when the whole Pipeline finished (see "delete_images_kept_in_comic_files").
        step_view.skip_comic_file = not makes_comic_files
        step_view.keep_images = True
        step_view.comic_file_steps = self.comic_file_steps
        if step == "Pages to Panels":
            step_view.ignore_group_by_page = True
            step_view.read_text_for_video = self.read_text_for_video

        # A Cancel clicked in that tab after its own last job ended mustn't stop the Pipeline.
        step_view.cancel_event.clear()

        def stop_step():
            self.cancelled = True
            step_view.cancel_event.set()
            # E.g. waifu2x is stopped right away.
            step_view.cancel_job()

        # Like the step's own Cancel: e.g. "Cancelling after the chapter being split into panels...".
        set_cancel_click(self.cancel_button, stop_step, step_view.get_cancel_message)
        try:
            finished = step_view.start_job(
                step_input_directory, step_output_directory, only_folders
            )
        finally:
            step_view.skip_comic_file = False
            step_view.keep_images = False
            step_view.comic_file_steps = None
            if step == "Pages to Panels":
                step_view.ignore_group_by_page = False
                step_view.read_text_for_video = False

        if not finished:
            raise StepFailed("see the error above")
        # Pages kept untranslated would otherwise go on to the next steps unnoticed, and so would a cloud translator's tokens and cost (the step's own finished line is replaced at once).
        if step == "Translate" and (step_view.skipped_pages or get_usage_text()):
            add_line_to_terminal_output_list_view(
                self.parent_gui.terminal_output.terminal_output_list_view,
                step_view.get_finished_text(1),
                color=Nord.YELLOW if step_view.skipped_pages else "white",
            )
