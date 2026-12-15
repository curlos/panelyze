import os
import threading
import flet as ft
from panelyze.gui_classes import GpuPytorchQuestion, Nord
from panelyze.gui_classes.AppBar import TAB_NAMES
from panelyze.gui_classes.DropdownTextOptions import DropdownTextOptions
from panelyze import default_settings
from panelyze.default_settings import (
    APP_VERSION,
    PANELYZE_FOLDER,
    get_panelyze_folder_inside,
)
from panelyze.gui_classes.AppOutput import LOG_FILE_PATH, LOG_FOLDER
from panelyze.gui_classes.StorageSection import StorageSection
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
from panelyze.utils import open_directory, open_picker

# "No" is saved as "" (no comic file), but a dropdown choice with an empty key shows nothing in the box, so it's "no" there.
CBZ_DESCRIPTIONS = {
    "no": "",
    "small": "For phones and tablets. Smaller for big PNG pages (about 3x), not much for pages that are already small",
    "full": "The images as they are. For upscaled chapters you want to zoom into (4K, 8K): Small shrinks them to tablet size",
}
REPO_URL = "https://github.com/curlos/panelyze"
GUIDE_URL = f"{REPO_URL}/blob/main/docs/GUIDE.md"
# The README's License part: the app's license and the AI models' own licenses.
LICENSE_URL = f"{REPO_URL}#license"
# Straight to a new issue (with the "Something went wrong" template).
ISSUES_URL = "https://github.com/curlos/panelyze/issues/new/choose"
RESET_MESSAGE = "All settings in every tab are back to their defaults."
# How long "All settings ... are back to their defaults." stays next to (or above) the button.
RESET_MESSAGE_SECONDS = 3


def get_device_sentence():
    """
    Where the AI models run, as a sentence ("The AI models run on the AMD Radeon RX 6700 XT. ..."; see "magi.get_device_choice"), and the names of the devices in it. Magi is imported only here, since that loads PyTorch (slow).
    """
    from panelyze.magi import get_device_choice

    _, sentence, device_names = get_device_choice()
    return sentence, device_names


def get_help_text(text):
    return ft.Text(text, color=Nord.TEXT)


def get_section(title, controls, title_button=None):
    """
    One group of settings, in a box of its own with a title, so the settings page reads as separate parts. "title_button" (e.g. Storage's Refresh) goes right after the title.
    """
    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(
                            title,
                            size=16,
                            weight=ft.FontWeight.BOLD,
                            color=Nord.TEXT_BRIGHT,
                        ),
                        *([title_button] if title_button else []),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                *controls,
            ],
            spacing=12,
        ),
        # The page's own color, so the dropdowns inside look like the ones in the other tabs. (Without a color, Flutter paints a dropdown's hover over the grey line under it too.)
        bgcolor=Nord.BACKGROUND,
        border=ft.border.all(1, Nord.SURFACE_HIGH),
        padding=16,
    )


class AppSettingsView(ft.Container):
    """
    App-wide settings (opened with the gear icon in the app bar). Each tab's own settings stay in that tab.
    """

    def __init__(self, parent_gui):
        super().__init__()
        self.parent_gui = parent_gui
        self.padding = 20
        # Takes the space above the terminal, so the page below can scroll when it doesn't all fit.
        self.expand = True

        dev_output_folder = default_settings.DEV_OUTPUT_FOLDER
        self.panelyze_folder_text = ft.Text(
            dev_output_folder
            or self.parent_gui.page.client_storage.get("panelyze_folder"),
            color=Nord.PATH,
            selectable=True,
        )
        self.pick_panelyze_folder_dialog = ft.FilePicker(
            on_result=self.pick_panelyze_folder_result
        )
        self.parent_gui.page.overlay.append(self.pick_panelyze_folder_dialog)

        self.start_tab_dropdown = DropdownTextOptions(
            label="Tab to open when Panelyze starts",
            options=[ft.dropdown.Option(tab_name) for tab_name in TAB_NAMES],
            value=self.parent_gui.get_start_tab(),
            on_change=lambda e: self.parent_gui.page.client_storage.set(
                "start_tab", e.data
            ),
        )
        start_tab_section = get_section("Starting up", [self.start_tab_dropdown])
        folder_section = get_section(
            "Where everything is saved",
            [
                get_help_text(
                    "Everything Panelyze makes is saved in this folder, with a folder inside it for each tool. A tab can still save somewhere else if you pick a folder there."
                ),
                self.panelyze_folder_text,
                ft.Text(
                    "Running from source (development), so everything is saved in this repo's own folder (this can't be changed here).",
                    size=12,
                    color=Nord.TEXT_MUTED,
                    visible=bool(dev_output_folder),
                ),
                ft.Row(
                    # Changing the folder does nothing when running from source (see "get_dev_output_folder").
                    visible=not dev_output_folder,
                    wrap=True,
                    controls=[
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="Change Folder",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda e: open_picker(
                                self.pick_panelyze_folder_dialog
                            ),
                        ),
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="Use Default Folder",
                            icon=ft.Icons.RESTART_ALT,
                            on_click=lambda e: self.ask_to_change_panelyze_folder(
                                PANELYZE_FOLDER
                            ),
                        ),
                    ],
                ),
            ],
        )
        # Filled in each time this page is opened (see "get_view_element" in gui.py).
        self.storage_section = StorageSection(self.parent_gui)
        storage_section = get_section(
            "Storage",
            [
                get_help_text(
                    "What Panelyze keeps on this computer, and how much space it takes. A deleted Panelyze model is downloaded again the next time it's needed."
                ),
                # In a row and expanded, so it's as wide as its box (its models' boxes stretch to its width).
                ft.Row(controls=[self.storage_section]),
            ],
            title_button=self.storage_section.refresh_button,
        )
        self.cbz_dropdown = DropdownTextOptions(
            label="Also save each chapter as a .cbz file",
            options=[
                ft.dropdown.Option(key="no", text="No"),
                ft.dropdown.Option(key="small", text="Small"),
                ft.dropdown.Option(key="full", text="Full quality"),
            ],
            value=self.parent_gui.page.client_storage.get("save_as_cbz") or "no",
            on_change=self.handle_cbz_change,
            descriptions=CBZ_DESCRIPTIONS,
            help_key="save_as_cbz",
        )
        # Only with comic files: what to keep when they're made.
        self.keep_only_comic_files_checkbox = WrappingCheckbox(
            label="Keep only the .cbz files (delete the images once they're in a .cbz)",
            help_key="keep_only_comic_files",
            value=bool(
                self.parent_gui.page.client_storage.get("keep_only_comic_files")
            ),
            on_change=lambda e: self.parent_gui.page.client_storage.set(
                "keep_only_comic_files", e.data == "true"
            ),
        )
        self.keep_only_comic_files_checkbox.visible = self.cbz_dropdown.value != "no"
        comic_file_section = get_section(
            ".cbz files",
            [
                get_help_text(
                    ".cbz files are made for downloaded chapters (the Download tab), translated pages (Translate), panels (Pages to Panels) and upscaled images (Upscale). A Pipeline makes them only in its last of those steps. Open them in a comic reader app like Panels (iPhone and iPad) or Mihon (Android)."
                ),
                self.cbz_dropdown.with_description(),
                self.keep_only_comic_files_checkbox,
            ],
        )
        # Filled in the first time this page is opened (see "show_device").
        self.device_text = ft.Text(
            "Checking...", color=Nord.TEXT_BRIGHT, selectable=True
        )
        self.device_check_started = False
        device_section = get_section(
            "GPU",
            [
                get_help_text(
                    'The AI models (Magi, and the "Best" upscaler) run on your computer\'s GPU when they can, which is much faster than the CPU. With more than one GPU, Panelyze uses the most powerful one they can run on.'
                ),
                self.device_text,
                ft.Text(
                    '"Standard" upscales use waifu2x, which picks a GPU itself.',
                    size=12,
                    color=Nord.TEXT_MUTED,
                ),
            ],
        )
        log_file_section = get_section(
            "Log file",
            [
                get_help_text(
                    "Everything shown in Activity's Log is also saved to a log file. The current log has everything since you opened Panelyze. The logs folder also keeps the last 9 times you used it (panelyze.1.log is the last time), e.g. to see why the app crashed."
                ),
                ft.Row(
                    wrap=True,
                    controls=[
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="Open Current Log",
                            icon=ft.Icons.DESCRIPTION,
                            on_click=lambda e: self.open_log_file(),
                        ),
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="Open Logs Folder",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda e: self.open_log_file(LOG_FOLDER),
                        ),
                        self.storage_section.log_size_text,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                # Reporting is a separate step (doing something with a log), so it gets some space above it.
                ft.Container(
                    padding=ft.padding.only(top=12),
                    content=get_help_text(
                        "Something went wrong? Report it on Panelyze's GitHub: say what you did and what happened, and attach a log. Reports are public, so check the log first for anything you don't want others to see (it has your folder paths and chapter links)."
                    ),
                ),
                ft.Row(
                    controls=[
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="Report a Problem",
                            icon=ft.Icons.BUG_REPORT,
                            # Opens the page in the browser.
                            url=ISSUES_URL,
                        ),
                    ]
                ),
            ],
        )
        about_section = get_section(
            "About",
            [
                ft.Text(
                    f"Panelyze {APP_VERSION}",
                    weight=ft.FontWeight.BOLD,
                    color=Nord.TEXT_BRIGHT,
                ),
                # The same words as the README's first lines, shorter.
                ft.Text(
                    "Turn any manga into phone-sized panels.",
                    color=Nord.TEXT_BRIGHT,
                ),
                get_help_text(
                    "Download a chapter, translate it, split it into panels, make them sharp and turn them into a video, all in one click with the Pipeline. Works with manga, comics, 4-koma and webtoons, and runs on your computer."
                ),
                # The GPL asks an app with a window to show its copyright, that there's no warranty, and its license.
                get_help_text(
                    "Free and open source under the GNU GPL v3, with no warranty. © 2026 Carlos Martinez. The AI models that find the panels and do the Best upscale are for non-commercial use only. New versions are on GitHub."
                ),
                ft.Row(
                    wrap=True,
                    controls=[
                        # Each opens the page in the browser.
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="View on GitHub",
                            icon=ft.Icons.OPEN_IN_NEW,
                            url=REPO_URL,
                        ),
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="Guide",
                            icon=ft.Icons.MENU_BOOK,
                            url=GUIDE_URL,
                        ),
                        ft.ElevatedButton(
                            style=Nord.button_style("secondary"),
                            text="License",
                            icon=ft.Icons.GAVEL,
                            url=LICENSE_URL,
                        ),
                    ],
                ),
            ],
        )
        # Shown for a few seconds after a reset: next to the button, or above it in a narrow window (where next to it doesn't fit, and under it is out of view, since Reset is the last part of the page).
        self.reset_message_beside = ft.Text(
            RESET_MESSAGE, color=Nord.GREEN, visible=False
        )
        self.reset_message_above = ft.Text(
            RESET_MESSAGE, color=Nord.GREEN, visible=False
        )
        self.hide_reset_message_timer = None
        reset_section = get_section(
            "Reset",
            [
                get_help_text(
                    "Set every setting in every tab back to its default value. Your API keys (Translate and Azure) are kept."
                ),
                self.reset_message_above,
                ft.Row(
                    # Only if the window is made narrow while the message is shown: it moves under the button instead of being cut off.
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.ElevatedButton(
                            style=Nord.button_style("danger"),
                            text="Reset All Settings",
                            icon=ft.Icons.RESTART_ALT,
                            on_click=lambda e: self.confirm_reset_settings(),
                        ),
                        self.reset_message_beside,
                    ],
                ),
            ],
        )

        self.content = ft.Column(
            controls=[
                ft.Text("Settings", size=24, weight=ft.FontWeight.BOLD),
                start_tab_section,
                folder_section,
                comic_file_section,
                device_section,
                log_file_section,
                # Near the end: it's much longer than the others, which are seen first.
                storage_section,
                about_section,
                # Last, since it can't be undone.
                reset_section,
            ],
            spacing=16,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        # The scrollbar is always shown, so it's clear there's more below when the window is short. It's drawn over the right edge of what scrolls, so the settings leave room for it on the right.
        self.content = ft.Column(
            controls=[
                ft.Container(content=self.content, padding=ft.padding.only(right=20))
            ],
            scroll=ft.ScrollMode.ALWAYS,
        )

    def handle_cbz_change(self, e):
        self.parent_gui.page.client_storage.set(
            "save_as_cbz", "" if e.data == "no" else e.data
        )
        self.keep_only_comic_files_checkbox.visible = e.data != "no"
        # This page might not be on screen.
        try:
            self.keep_only_comic_files_checkbox.update()
        except Exception:
            pass

    def show_reset_settings(self):
        """
        After "Reset All Settings": shows this page's settings as they are now (the other tabs are made again instead, but this page is kept so it doesn't scroll back to the top), then the message next to the button (above it in a narrow window) for a few seconds.
        """
        storage = self.parent_gui.page.client_storage
        self.start_tab_dropdown.value = self.parent_gui.get_start_tab()
        self.cbz_dropdown.value = storage.get("save_as_cbz") or "no"
        self.keep_only_comic_files_checkbox.value = bool(
            storage.get("keep_only_comic_files")
        )
        self.keep_only_comic_files_checkbox.visible = self.cbz_dropdown.value != "no"
        self.cbz_dropdown.helper_text = CBZ_DESCRIPTIONS.get(
            self.cbz_dropdown.value, ""
        )
        self.panelyze_folder_text.value = (
            default_settings.DEV_OUTPUT_FOLDER or storage.get("panelyze_folder")
        )
        # Asked about the GPU PyTorch again, as for a new user (its box in Storage's GPU PyTorch row is ticked again).
        storage.remove(GpuPytorchQuestion.USE_CPU_KEY)
        self.storage_section.render()

        # Narrow is the same width at which the other tabs move their settings under the preview (wide enough for the message next to the button).
        is_narrow = self.parent_gui.is_narrow
        self.reset_message_above.visible = is_narrow
        self.reset_message_beside.visible = not is_narrow
        # Clicking again starts the few seconds over.
        if self.hide_reset_message_timer:
            self.hide_reset_message_timer.cancel()
        self.hide_reset_message_timer = threading.Timer(
            RESET_MESSAGE_SECONDS, self.hide_reset_message
        )
        self.hide_reset_message_timer.daemon = True
        self.hide_reset_message_timer.start()

    def show_device(self):
        """
        Finds where the AI models run, the first time this page is opened (so when Panelyze starts only if Settings is the start tab). It loads PyTorch and tries each GPU (a few seconds), so it's done in the background. Trying a GPU takes some of its memory until Panelyze closes, as a job using the AI models would.
        """
        if self.device_check_started:
            return
        self.device_check_started = True
        threading.Thread(target=self.check_device, daemon=True).start()

    def check_device(self):
        try:
            sentence, device_names = get_device_sentence()
            self.device_text.value = None
            self.device_text.spans = Nord.get_highlighted_spans(
                sentence, device_names, Nord.DEVICE
            )
        except Exception as error:
            self.device_text.value = f"Couldn't check the GPU ({error})."
        if self.device_text.page:
            self.device_text.update()

    def hide_reset_message(self):
        for message in [self.reset_message_above, self.reset_message_beside]:
            message.visible = False
            if message.page:
                message.update()

    def pick_panelyze_folder_result(self, e):
        # The user cancelled the dialog.
        if not e.path:
            return

        self.ask_to_change_panelyze_folder(get_panelyze_folder_inside(e.path))

    def ask_to_change_panelyze_folder(self, new_folder):
        """
        Change the Panelyze folder, but first say that the files already saved stay where they are (they aren't moved), if there are any.
        """
        # The folder can't change during a job: this shows the same message as before, without asking first.
        if self.parent_gui.is_job_running:
            self.parent_gui.change_panelyze_folder(new_folder)
            return

        page = self.parent_gui.page
        current_folder = page.client_storage.get("panelyze_folder") or PANELYZE_FOLDER
        # Hidden files (like the ".DS_Store" Finder adds when a folder is opened) don't count. A folder that can't be read (e.g. macOS didn't allow it) is asked about, to be safe.
        try:
            with os.scandir(current_folder) as entries:
                has_files = any(not entry.name.startswith(".") for entry in entries)
        except OSError:
            has_files = os.path.exists(current_folder)
        if (
            os.path.normpath(new_folder) == os.path.normpath(current_folder)
            or not has_files
        ):
            self.parent_gui.change_panelyze_folder(new_folder)
            return

        def change(e):
            page.close(dialog)
            self.parent_gui.change_panelyze_folder(new_folder)

        bold = ft.TextStyle(weight=ft.FontWeight.BOLD)
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Change the folder?", size=18, weight=ft.FontWeight.BOLD),
            content=ft.Text(
                spans=[
                    ft.TextSpan("New files will be saved in "),
                    ft.TextSpan(new_folder, bold),
                    ft.TextSpan(". The files saved so far stay in "),
                    ft.TextSpan(current_folder, bold),
                    ft.TextSpan(". They aren't moved."),
                ]
            ),
            actions=[
                ft.TextButton(
                    "Cancel",
                    on_click=lambda e: page.close(dialog),
                    style=ft.ButtonStyle(
                        color=Nord.TEXT_BRIGHT,
                        shape=Nord.SQUARE,
                        side=Nord.get_focus_border(),
                    ),
                ),
                ft.ElevatedButton(
                    style=Nord.button_style("primary"),
                    text="Change Folder",
                    on_click=change,
                ),
            ],
        )
        page.open(dialog)

    def confirm_reset_settings(self):
        """
        Ask before "Reset All Settings": it can't be undone, so one misclick doesn't lose every setting.
        """
        page = self.parent_gui.page

        def reset(e):
            page.close(dialog)
            self.parent_gui.reset_settings_to_default()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Reset all settings?", size=18, weight=ft.FontWeight.BOLD),
            content=ft.Text(
                "Every setting in every tab goes back to its default value. This can't be undone. Your API keys are kept."
            ),
            actions=[
                ft.TextButton(
                    "Cancel",
                    on_click=lambda e: page.close(dialog),
                    style=ft.ButtonStyle(
                        color=Nord.TEXT_BRIGHT,
                        shape=Nord.SQUARE,
                        side=Nord.get_focus_border(),
                    ),
                ),
                ft.ElevatedButton(
                    style=Nord.button_style("danger"),
                    text="Reset All Settings",
                    on_click=reset,
                ),
            ],
        )
        page.open(dialog)

    def open_log_file(self, path=None):
        # The log file, or the folder with every kept log in it.
        path = path or LOG_FILE_PATH
        if not os.path.exists(path):
            self.parent_gui.terminal_output.update_terminal_with_error_message(
                f"ERROR: There's no log file yet ({path})."
            )
            return

        open_directory(path)
