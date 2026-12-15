import multiprocessing
import subprocess
import os
import threading
import sys

# In the packaged app, PyInstaller points matplotlib at a new, empty folder every time the app opens, so it rebuilt its font cache (about 12 seconds) every time the app was opened. A folder that stays keeps the cache (matplotlib itself is only loaded when text boxes are drawn, see DrawBoxCoords.py). It's set before anything imports matplotlib.
if getattr(sys, "frozen", False):
    from panelyze.default_settings import MATPLOTLIB_CACHE_FOLDER

    os.environ["MPLCONFIGDIR"] = MATPLOTLIB_CACHE_FOLDER
    # The Windows app shows a splash ("Starting...", see build_windows_app.ps1) until its window shows. The copies of itself it starts (pip, the MangaDex downloader, PyTorch's helpers) have no window, so they don't show it.
    os.environ["PYINSTALLER_SUPPRESS_SPLASH_SCREEN"] = "1"

# From source (on Windows and the Mac), the splash the Windows app shows (see "source_splash.py"), stopped by "close_splash".
source_splash = None

# Only one Panelyze window at a time (see single_instance.py): opening it again brings the open one to the front and closes. Checked first, before anything that could get in the open one's way (like deleting the GPU PyTorch below).
if __name__ == "__main__" and len(sys.argv) == 1:
    from panelyze import single_instance

    if not single_instance.claim():
        try:
            import pyi_splash  # pyright: ignore[reportMissingModuleSource]

            pyi_splash.close()
        except Exception:
            pass
        sys.exit(0)
    if not getattr(sys, "frozen", False):
        source_splash = subprocess.Popen(
            [
                sys.executable,
                os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "panelyze",
                    "source_splash.py",
                ),
            ]
        )

# On Windows, the GPU PyTorch once "Use my GPU" has downloaded it (see gpu_detection.py), instead of the CPU one the app (or the venv) comes with: in the packaged app and from source alike. Set before anything imports torch.
from panelyze.gpu_detection import use_gpu_pytorch_if_installed

# Only the app's window (started with no arguments) deletes it after Settings → Storage's Delete; the processes it starts may still use it, and so may a test or script that imports gui.py.
use_gpu_pytorch_if_installed(clean_up=__name__ == "__main__" and len(sys.argv) == 1)

if getattr(sys, "frozen", False):
    # "Use my GPU" downloads with the app's own copy of pip (a packaged app has no separate Python to run it with).
    if len(sys.argv) > 1 and sys.argv[1] == "--run-pip":
        from pip._internal.cli.main import main as run_pip

        sys.exit(run_pip(sys.argv[2:]))

    # pip itself runs "python <script>.py ..." to build a package that comes as source (AMD's "rocm"), and here "python" is the app. Running the script, as Python would, keeps a second window from opening.
    if (
        len(sys.argv) > 1
        and sys.argv[1].endswith(".py")
        and os.path.isfile(sys.argv[1])
    ):
        from panelyze.gpu_detection import run_python_script

        run_python_script(sys.argv[1:])
        sys.exit(0)

# In the packaged app, Python libraries (e.g. torch) sometimes start helper processes by running the app itself with special arguments. This makes the app recognize those and act as the helper, instead of opening another window.
multiprocessing.freeze_support()

# The packaged app starts a second copy of itself with "--run-mangadex" to run the MangaDex Downloader (a packaged app has no separate Python to run it with). That copy only runs the downloader, never the window.
if len(sys.argv) > 1 and sys.argv[1] == "--run-mangadex":
    from panelyze.run_mangadex import run_mangadex

    run_mangadex(sys.argv[2:])
    sys.exit(0)

# Checks that everything the app needs works, with no window (see "self_test.py").
if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
    from panelyze.self_test import run_self_test

    # No window to wait for: the splash ("Starting...") would stay up the whole test.
    try:
        import pyi_splash  # pyright: ignore[reportMissingModuleSource]

        pyi_splash.close()
    except Exception:
        pass

    sys.exit(run_self_test())

import flet as ft
from panelyze.gui_classes.AppBar import (
    AppBar,
    SHORTCUT_KEYS,
    TAB_LIST_KEYS,
    TAB_NAMES,
    WindowButtons,
)
from panelyze.gui_classes import Nord
from panelyze.gui_classes.MangaDexDownloaderView import MangaDexDownloaderView
from panelyze.gui_classes.TerminalOutput import TerminalOutput
from panelyze.gui_classes.MagiPanelByPanelView import MagiPanelByPanelView
from panelyze.gui_classes.UpscaleImagesView import UpscaleImagesView
from panelyze.gui_classes.TranslateView import TranslateView
from panelyze.gui_classes.ImagesToVideoView import ImagesToVideoView
from panelyze.gui_classes.AppSettingsView import AppSettingsView
from panelyze.gui_classes.PipelineView import PipelineView
from panelyze.default_settings import APP_VERSION, DEFAULT_SETTINGS
from panelyze import update_check
from panelyze.gui_classes.NewVersionBar import make_new_version_bar
from panelyze.api_keys import save_typed_api_keys
from panelyze.gui_classes.AppOutput import show_all_output_in_app
from panelyze.keep_awake import start_keeping_awake, stop_keeping_awake
from panelyze.utils import (
    add_line_to_terminal_output_list_view,
    get_all_mangadex_languages,
    get_mac_window_app_folder,
    is_running_as_packaged_app,
    NO_CONSOLE_WINDOW,
)


# The first time, the window opens at the default size (VS Code's for a new window), centered; after that at the size it was last left at (see "save_window_size"), so a window that was made full screen opens about full screen again. Never bigger than the screen. It can't be made smaller than the minimum size (about a phone's width), because the views don't fit in less space.
DEFAULT_WINDOW_WIDTH = 1200
DEFAULT_WINDOW_HEIGHT = 800
# The setting the window's last size is saved in: {"width": ..., "height": ...}. Not in DEFAULT_SETTINGS: it's the window's, not a choice.
WINDOW_SIZE_SETTING = "window_size"
# How long the window has to stay the same size before it's saved, so a drag doesn't save at every step.
SAVE_WINDOW_SIZE_AFTER_SECONDS = 1.0
MIN_WINDOW_WIDTH = 360
MIN_WINDOW_HEIGHT = 600
# When the window is narrower than this, each tab's settings go under it instead of on its right, and the tabs at the top only show their icons.
NARROW_WINDOW_WIDTH = 760
# When the window is narrower than this (about a phone's width), the Status view puts the timer under the title and each step of the job on a line of its own.
PHONE_WINDOW_WIDTH = 560
# Everything (the tabs at the top, the tab's content and the terminal) is no wider than this (a bit wider than Bootstrap's largest container, 1320, and narrower than Tailwind's, 1536). A wider window only gets more margin on its sides, so on an ultra-wide screen the margins keep growing. A narrower window is filled completely.
MAX_CONTENT_WIDTH = 1400

# Tabs' old names (saved as the start tab before they were renamed) and their new names.
OLD_TAB_NAMES = {
    "MangaDex Downloader": "Download",
    "Panel-By-Panel": "Pages to Panels",
    "Images To Video": "Images to Video",
}


def get_content_width(window_width):
    return min(window_width, MAX_CONTENT_WIDTH)


def get_windowless_python():
    """
    From source on Windows, "pythonw.exe" next to "python.exe": the same Python without a console window of its own.
    """
    folder, name = os.path.split(sys.executable)
    windowless = os.path.join(folder, name.replace("python", "pythonw"))
    return (
        windowless
        if sys.platform == "win32"
        and name.lower() == "python.exe"
        and os.path.exists(windowless)
        else sys.executable
    )


def close_splash():
    """
    Closes the Windows app's splash ("Starting...", see build_windows_app.ps1), or the one from source ("source_splash.py"), once the window shows.
    """
    if source_splash:
        source_splash.terminate()
    try:
        import pyi_splash  # pyright: ignore[reportMissingModuleSource]

        pyi_splash.close()
    except Exception:
        pass


def get_restart_command(process_id):
    """
    The PowerShell command that waits for this Panelyze (process "process_id") to close, then starts it again the same way, in the same folder. Windows only: it's only used for the GPU PyTorch, a Windows download.
    """
    program = (
        [sys.executable]
        if getattr(sys, "frozen", False)
        else [get_windowless_python(), os.path.abspath(sys.argv[0])]
    )
    folder = os.getcwd()

    def quoted(text):
        return "'" + text.replace("'", "''") + "'"

    # Start-Process joins its arguments with spaces without quoting them, so a path with a space needs its own double quotes (a Windows path can't hold one).
    arguments = ", ".join(quoted(f'"{argument}"') for argument in program[1:])
    script = (
        f"Wait-Process -Id {process_id} -Timeout 120 -ErrorAction SilentlyContinue; "
        f"Start-Process -FilePath {quoted(program[0])} -WorkingDirectory {quoted(folder)}"
        + (f" -ArgumentList {arguments}" if arguments else "")
    )
    return ["powershell", "-NoProfile", "-Command", script]


def get_screen_free_area():
    """
    The size of the screen's free area (without the taskbar), on Windows, or None. It's in the same scaled pixels as the window's size (Panelyze's Python isn't DPI-aware, so Windows gives it scaled ones). A Mac's smallest screen (1440 x 900) fits the default size, and macOS keeps windows on screen by itself.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        # SPI_GETWORKAREA
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0):
            return rect.right - rect.left, rect.bottom - rect.top
    except Exception:
        pass
    return None


def get_window_size(saved_size, free_area):
    """
    The size to open the window at: the one it was last left at ("saved_size", see "save_window_size"), or the default the first time, made to fit "free_area" (the screen's, or None when it isn't known), and never smaller than the minimum.
    """
    width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
    if isinstance(saved_size, dict):
        try:
            width, height = int(saved_size["width"]), int(saved_size["height"])
        except (KeyError, TypeError, ValueError):
            pass
    if free_area:
        width, height = min(width, free_area[0]), min(height, free_area[1])
    return max(width, MIN_WINDOW_WIDTH), max(height, MIN_WINDOW_HEIGHT)


class GUI:
    def __init__(self, page: ft.Page):
        self.page = page
        # After "flet run -r" restarts the app, "page.width" is a stale 800 until the window is resized, but the window's own width is right. In a browser, there's no window.
        self.window_width = page.width if page.web else page.window.width or page.width
        self.set_window_size()

        self.page.theme_mode = ft.ThemeMode.DARK
        # The app's own font (Flet finds it in the "assets" folder), used by the theme.
        self.page.fonts = {Nord.APP_FONT: Nord.APP_FONT_FILE}
        self.page.theme = self.page.dark_theme = Nord.get_theme()
        self.page.padding = 0

        self.page.title = "Panelyze"
        # The tabs go up in the title bar, like in Safari or Edge: on a Mac next to the red, yellow and green buttons, on Windows with Panelyze's own minimize, maximize and close buttons on the right (Windows' own go away with its title bar).
        platform = getattr(page, "platform", None)
        self.is_windows = platform == ft.PagePlatform.WINDOWS and not page.web
        self.tabs_in_title_bar = not page.web and (
            platform == ft.PagePlatform.MACOS or self.is_windows
        )
        self.page.window.title_bar_hidden = self.tabs_in_title_bar
        if self.is_windows:
            # The window and taskbar show Panelyze's icon, not Flet's.
            self.page.window.icon = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "assets",
                "panelyze-icon.ico",
            )
        self.page.bgcolor = Nord.BACKGROUND
        if sys.platform == "win32":
            # On Windows the window starts hidden (see "ft.app" below) and only shows once Windows' own title bar is gone, so it doesn't flash for a moment.
            self.page.update()
            self.page.window.visible = True
            self.page.update()
        # The window is up: the splash goes (on Windows only once it shows, just above).
        close_splash()
        self.page.on_resized = self.handle_resized
        self.page.on_keyboard_event = self.handle_keyboard_shortcut
        # Panelyze opened again: this window comes to the front instead (see single_instance.py).
        from panelyze import single_instance

        single_instance.on_show = self.bring_to_front

        # Keys saved in plain text in the settings file by earlier test builds are deleted (typed again, they go to the system's password store).
        for old_key_setting in ("translate_api_keys", "azure_subscription_key"):
            self.page.client_storage.remove(old_key_setting)
        self.set_client_storage_default_values()
        self.all_mangadex_languages = get_all_mangadex_languages()

        self.current_view = self.get_start_tab()
        self.is_job_running = False
        # Flet runs click handlers in separate threads, so two clicks could both find no job running (see "try_to_start_job").
        self.job_lock = threading.Lock()
        self.running_job_name = ""
        self.is_narrow = self.get_is_narrow()
        # The tab in the app bar that's focused with the keyboard (None when the focus is somewhere else).
        self.focused_tab = None
        self.app_bar_slot = None
        self.title_bar = None
        self.view_slot = None
        # The bar saying a newer version is out, above the tab's content (filled by "show_new_version_bar"). It stays when switching tabs.
        self.new_version_slot = ft.Container(visible=False)
        # Holds everything on the page, at "get_content_width" (see "update_content_width").
        self.content_container = None
        self.terminal_output = TerminalOutput(self.page)
        # The yellow line's "Download the GPU PyTorch" link in Status (see "ask_about_gpu_pytorch").
        from panelyze.gui_classes import ProgressPanel

        ProgressPanel.open_gpu_pytorch_download = self.download_gpu_pytorch
        # From here on, everything printed (including errors and progress bars) also shows up in the app's terminal and the log file. This matters most when the app wasn't opened from a terminal.
        show_all_output_in_app(self.terminal_output.terminal_output_list_view)
        self.create_views()

        self.render_page_based_on_current_view()
        self.start_checking_for_new_version()

    def get_version_to_check(self):
        """
        The version to compare with GitHub's newest release, or None for no check: only the packaged app checks (from source, every worktree would show the bar). PANELYZE_PRETEND_VERSION (e.g. "0.0.9") checks from source too, as if it were that version, to see the bar.
        """
        pretend_version = os.environ.get("PANELYZE_PRETEND_VERSION")
        if pretend_version:
            return pretend_version
        return APP_VERSION if is_running_as_packaged_app() else None

    def start_checking_for_new_version(self):
        current_version = self.get_version_to_check()
        if current_version:
            # In the background: GitHub may take a few seconds, or not answer at all.
            threading.Thread(
                target=self.check_for_new_version,
                args=(current_version,),
                daemon=True,
            ).start()

    def check_for_new_version(self, current_version):
        newer = update_check.get_newer_version(current_version)
        if newer:
            self.show_new_version_bar(*newer, current_version)

    def show_new_version_bar(self, new_version, release_url, current_version):
        self.new_version_slot.content = make_new_version_bar(
            new_version, current_version, release_url, self.hide_new_version_bar
        )
        self.new_version_slot.visible = True
        try:
            self.page.update()
        except Exception:
            # The window was closed while GitHub answered.
            pass

    def hide_new_version_bar(self):
        self.new_version_slot.visible = False
        self.page.update()

    def ask_about_gpu_pytorch(self, jobs, continue_job, with_download=False):
        """
        Before a job that uses PyTorch ("jobs": keys of "gpu_detection.JOB_BENCHMARKS"), on a Windows PC with a supported AMD or NVIDIA card but without its PyTorch: ask whether to download it first or use the CPU, with how much faster the job would be (spec 32). Returns True when it asked (the job starts only if "Use the CPU" is clicked, through "continue_job"), False when the job can go on now.
        Asked once: after "Use the CPU", Status shows a yellow line instead while such a job runs on the CPU, and Settings → Storage can always download it. Not asked where the GPU wouldn't make much difference.
        """
        from panelyze import storage
        from panelyze.gpu_detection import get_this_pcs_build
        from panelyze.gui_classes import GpuPytorchQuestion, ProgressPanel
        from panelyze.gui_classes.ProgressPanel import format_size

        rows = storage.get_gpu_pytorch_rows()
        build = get_this_pcs_build()
        if (
            not jobs
            or not build
            or not rows
            or rows[0].status != storage.NOT_DOWNLOADED
            or not rows[0].download
        ):
            ProgressPanel.gpu_tip = None
            return False
        row = rows[0]
        speedups = GpuPytorchQuestion.get_speedups(jobs, build["gpu_name"])
        if not GpuPytorchQuestion.is_worth_asking(speedups):
            ProgressPanel.gpu_tip = None
            return False
        ProgressPanel.gpu_tip = GpuPytorchQuestion.get_cpu_tip(
            speedups, build["gpu_name"]
        )
        if self.page.client_storage.get(GpuPytorchQuestion.USE_CPU_KEY):
            return False

        def use_cpu(e):
            self.page.close(dialog)
            self.page.client_storage.set(GpuPytorchQuestion.USE_CPU_KEY, True)
            continue_job()
            # The box in Settings → Storage's GPU PyTorch row follows (unticked: not asked again), redrawn once the job is done (it runs in this click).
            try:
                self.AppSettingsView.storage_section.render()
            except Exception:
                pass

        def download(e):
            self.page.close(dialog)
            self.download_gpu_pytorch(row)

        def close(e):
            self.page.close(dialog)

        dialog = GpuPytorchQuestion.make_question_dialog(
            speedups,
            build["gpu_name"],
            format_size(row.download_size),
            use_cpu,
            download,
            close,
            with_download,
        )
        self.page.open(dialog)
        return True

    def download_gpu_pytorch(self, row=None):
        """
        Downloads the GPU PyTorch from the question before a job, or the yellow line in Status, without leaving the tab: its progress and Cancel show in Status. Panelyze restarts by itself once it's downloaded (see "StorageSection.download_rows").
        """
        from panelyze import storage

        if row is None:
            rows = storage.get_gpu_pytorch_rows()
            if not rows or not rows[0].download:
                return
            row = rows[0]
        self.AppSettingsView.storage_section.download(row)

    def bring_to_front(self):
        """
        Shows this window in front of the others, also when it's minimized (Panelyze was opened again, see single_instance.py).
        """
        self.page.window.minimized = False
        self.page.update()
        self.page.window.to_front()

    def restart(self):
        """
        Start Panelyze again the way it was started ("Panelyze.exe", or "python gui.py" from source), once this one has closed: the new one deletes or loads the GPU PyTorch, which this one may still be using.
        """
        command = get_restart_command(os.getpid())
        # Without "flet run"'s settings (FLET_...), which would start it as a server without a window: it starts as "python gui.py" does.
        environment = {
            key: value
            for key, value in os.environ.items()
            # The new one shows the splash again, as when it's clicked.
            if not key.startswith("FLET_")
            and key != "PYINSTALLER_SUPPRESS_SPLASH_SCREEN"
        }
        # PyInstaller's own switch for a restart: otherwise the new one counts as this one's child (no splash, and this one's temporary settings).
        environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        subprocess.Popen(command, creationflags=NO_CONSOLE_WINDOW, env=environment)
        self.page.window.close()

    def set_window_size(self):
        window = self.page.window
        self.save_window_size_timer = None
        window.width, window.height = get_window_size(
            self.page.client_storage.get(WINDOW_SIZE_SETTING), get_screen_free_area()
        )
        window.min_width = MIN_WINDOW_WIDTH
        window.min_height = MIN_WINDOW_HEIGHT
        # The position isn't kept: a screen that's no longer plugged in could leave the window off screen.
        center = getattr(window, "center", None)
        if callable(center) and not self.page.web:
            center()

    def save_window_size_soon(self):
        """
        Saves the window's size once it stays the same for a moment (see "save_window_size").
        """
        if self.page.web:
            return
        if self.save_window_size_timer:
            self.save_window_size_timer.cancel()
        self.save_window_size_timer = threading.Timer(
            SAVE_WINDOW_SIZE_AFTER_SECONDS, self.save_window_size
        )
        self.save_window_size_timer.daemon = True
        self.save_window_size_timer.start()

    def save_window_size(self):
        """
        The window's size, to open at next time (see "get_window_size"). Maximized or full screen, that's the screen's size, so it opens about that big again. Not a minimized window's.
        """
        window = self.page.window
        width = window.width or self.page.width
        height = window.height or self.page.height
        if (
            not width
            or not height
            or width < MIN_WINDOW_WIDTH
            or height < MIN_WINDOW_HEIGHT
        ):
            return
        size = {"width": int(width), "height": int(height)}
        try:
            if self.page.client_storage.get(WINDOW_SIZE_SETTING) != size:
                self.page.client_storage.set(WINDOW_SIZE_SETTING, size)
        except Exception:
            # E.g. the window closed meanwhile.
            pass

    def create_views(self, keep_settings_view=False):
        self.MangaDexDownloaderView = MangaDexDownloaderView(self)
        self.TranslateView = TranslateView(self)
        self.MagiPanelByPanelView = MagiPanelByPanelView(self)
        self.UpscaleImagesView = UpscaleImagesView(self)
        self.ImagesToVideoView = ImagesToVideoView(self)
        self.PipelineView = PipelineView(self)
        # Kept when resetting from the Settings page, so it stays scrolled where it was.
        if not keep_settings_view:
            self.AppSettingsView = AppSettingsView(self)
        self.set_views_narrow()

    def get_start_tab(self):
        # The tab picked in Settings. The default tab if it isn't one of the tabs (e.g. a tab that no longer exists).
        start_tab = self.page.client_storage.get("start_tab")
        # Tabs' old names, saved before they were renamed.
        start_tab = OLD_TAB_NAMES.get(start_tab or "", start_tab)
        return start_tab if start_tab in TAB_NAMES else DEFAULT_SETTINGS["start_tab"]

    def get_is_narrow(self):
        return (self.window_width or DEFAULT_WINDOW_WIDTH) < NARROW_WINDOW_WIDTH

    def set_views_narrow(self):
        # The tabs with settings on their right. (Pipeline and Settings are one column, so they already fit.)
        for view in [
            self.MangaDexDownloaderView,
            self.TranslateView,
            self.MagiPanelByPanelView,
            self.UpscaleImagesView,
            self.ImagesToVideoView,
        ]:
            view.set_narrow(self.is_narrow)

    def update_content_width(self):
        if not (self.content_container and self.app_bar_slot):
            return

        window_width = self.window_width or DEFAULT_WINDOW_WIDTH
        content_width = get_content_width(window_width)
        if self.content_container.width != content_width:
            self.content_container.width = content_width
            self.app_bar_slot.width = content_width
            self.content_container.update()
            self.app_bar_slot.update()

        # The terminal's text lines up with the content.
        self.terminal_output.set_side_margin(self.get_side_margin())
        self.terminal_output.progress_panel.set_phone_size(
            window_width < PHONE_WINDOW_WIDTH
        )

        if self.tabs_in_title_bar:
            self.app_bar.set_room_for_title_bar_buttons()
            self.app_bar.update()

    def get_side_margin(self):
        """
        The empty space on each side of the content, on a window wider than "MAX_CONTENT_WIDTH".
        """
        window_width = self.window_width or DEFAULT_WINDOW_WIDTH
        return (window_width - get_content_width(window_width)) / 2

    def try_to_start_job(self, job_name):
        """
        Start "job_name" if no other job is running (only one runs at a time), and say so if one is. Checked and claimed in one go, so a double-click (or a click and Enter) can't start two. Returns whether it started.
        """
        with self.job_lock:
            if self.is_job_running:
                already_running = True
            else:
                already_running = False
                self.is_job_running = True
        if already_running:
            # Only in the Log: the Status view keeps showing the job that's running (an error there would mark it as failed).
            add_line_to_terminal_output_list_view(
                self.terminal_output.terminal_output_list_view,
                "ERROR: Another job is still running. Please wait for it to finish.",
                color=Nord.RED_TEXT,
            )
            return False
        self.set_job_running(True, job_name)
        # A key typed in the settings whose field was never left (e.g. Enter in the tab bar right after) is kept after a restart too.
        save_typed_api_keys()
        return True

    def set_job_running(self, running, job_name=""):
        """
        Only one job runs at a time. While one runs, the other tabs are faded and can't be opened (with a hint saying which job they're waiting for), so nothing can start another job or change a setting the job is using.
        """
        self.is_job_running = running
        self.running_job_name = job_name
        # A long job (e.g. a whole series overnight) would pause when the computer goes to sleep.
        if running:
            start_keeping_awake()
        else:
            stop_keeping_awake()
        # The new tabs aren't focused (the old ones are gone without telling).
        self.focused_tab = None
        # A new app bar, with the other tabs faded or back to normal.
        self.app_bar = AppBar(self)
        assert self.app_bar_slot, "A job started before the app bar was shown."
        self.app_bar_slot.content = self.app_bar
        try:
            self.app_bar_slot.update()
        except Exception:
            # E.g. the page has closed.
            pass

    def handle_resized(self, e):
        self.window_width = self.page.width
        self.save_window_size_soon()
        self.update_content_width()

        is_narrow = self.get_is_narrow()
        if is_narrow == self.is_narrow:
            return

        self.is_narrow = is_narrow
        # A tab with its settings on the side is taken off the page first. Narrow or not moves its controls into a new row or column, and Flet 0.25 loses track of controls moved in a single update: they still show, but say they aren't on the page, so the next job's first button update failed and the app stayed locked as if a job were running. (Pipeline and Settings don't move anything, so they stay, scrolled where they were.)
        if self.view_slot and self.current_view not in ("Pipeline", "Settings"):
            self.view_slot.content = None
            self.page.update()
        self.set_views_narrow()
        # Re-rendering also builds a new app bar, with or without the tab names.
        self.render_page_based_on_current_view()
        self.page.update()

    def handle_keyboard_shortcut(self, e):
        if e.key == "Escape":
            self.close_dialog_on_escape()
            return

        # While a tab is focused, the arrow keys (and Home and End) open the tabs around it.
        if (
            self.focused_tab
            and e.key in TAB_LIST_KEYS
            and not (e.ctrl or e.meta or e.alt or e.shift)
        ):
            self.app_bar.move_to_tab(e.key)
            return

        # Ctrl or ⌘ + a tab's key (see "SHORTCUT_KEYS") opens that tab.
        if not (e.ctrl or e.meta):
            return

        for view_name, key in SHORTCUT_KEYS.items():
            if e.key == key:
                self.app_bar.change_view(view_name)
                return

    def close_dialog_on_escape(self):
        """
        Escape closes the dialog on top. Flet closes the ones that aren't modal by itself; a modal one is closed as its X would (or its first button: Cancel, Not now, ...), so a job waiting for its answer gets one.
        """
        # Flet 0.28 keeps the open dialogs in this private list (no public one). "test_flet_still_keeps_open_dialogs_where_escape_looks" fails if a Flet upgrade renames it.
        offstage = getattr(self.page, "_Page__offstage", None)
        dialogs = [
            control
            for control in (offstage.controls if offstage else [])
            if isinstance(control, ft.AlertDialog) and control.open and control.modal
        ]
        if not dialogs:
            return
        dialog = dialogs[-1]
        title_buttons = getattr(dialog.title, "controls", None) or []
        close = next(
            (button for button in title_buttons if isinstance(button, ft.IconButton)),
            None,
        )
        button = close or (dialog.actions[0] if dialog.actions else None)
        on_click = getattr(button, "on_click", None)
        if button and on_click and not button.disabled:
            on_click(None)

    def reset_settings_to_default(self):
        """
        Set every setting back to its default value. The views read their settings when they're created, so they're re-created afterwards to show the default values.
        """
        # Re-creating the views while a job is running would break that job.
        if self.is_job_running:
            self.terminal_output.update_terminal_with_error_message(
                "ERROR: Can't reset settings while a job is running. Please wait for it to finish."
            )
            return

        # The API keys aren't settings (they're in the system's password store), so a reset keeps them: a key often can't be seen again on the site that made it. The Azure region isn't in DEFAULT_SETTINGS, so it's kept too.
        for setting_key in DEFAULT_SETTINGS:
            self.page.client_storage.remove(setting_key)

        self.set_client_storage_default_values()

        self.create_views(keep_settings_view=True)
        self.AppSettingsView.show_reset_settings()

        self.render_page_based_on_current_view()
        self.page.update()

    def change_panelyze_folder(self, panelyze_folder):
        """
        Save everything in "panelyze_folder" from now on (except for tools that have their own output folder picked). The views read their output folder when they're created, so they're re-created afterwards to show the new folders.
        """
        # Re-creating the views while a job is running would break that job.
        if self.is_job_running:
            self.terminal_output.update_terminal_with_error_message(
                "ERROR: Can't change the folder while a job is running. Please wait for it to finish."
            )
            return

        self.page.client_storage.set("panelyze_folder", panelyze_folder)

        self.create_views()

        self.render_page_based_on_current_view()
        self.page.update()

    def render_page_based_on_current_view(self):
        self.app_bar = AppBar(self)
        self.view_element = self.get_view_element()

        # The terminal is added to the page only once and stays on it when switching tabs. Taking it off the page would reset its scroll position. After the first time, only the app bar and the tab's content are swapped.
        if self.app_bar_slot and self.view_slot:
            self.app_bar_slot.content = self.app_bar
            self.view_slot.content = self.view_element
            return

        content_width = get_content_width(self.window_width or DEFAULT_WINDOW_WIDTH)
        self.app_bar_slot = ft.Container(content=self.app_bar, width=content_width)
        self.view_slot = ft.Container(content=self.view_element, expand=True)

        # The tab bar's color spans the whole window, like a title bar, and its tabs line up with the content under it.
        self.title_bar = ft.Container(
            content=ft.Row(
                controls=[self.app_bar_slot], alignment=ft.MainAxisAlignment.CENTER
            ),
            bgcolor=Nord.SURFACE,
        )
        if self.tabs_in_title_bar:
            # Dragging it moves the window. Double-clicking it doesn't zoom the window: listening for a double-click would make every click on a tab wait about 0.3 seconds, to see if a second click comes. Flet 0.28's WindowDragArea always listens for one, so this is its drag part alone.
            self.title_bar = ft.GestureDetector(
                content=self.title_bar,
                on_pan_start=lambda e: self.page.window.start_dragging(),
            )
        if self.is_windows:
            # At the window's right edge, past the centered content.
            self.title_bar = ft.Stack(
                controls=[
                    self.title_bar,
                    ft.Container(
                        content=WindowButtons(self.page), right=0, top=0, bottom=0
                    ),
                ]
            )

        self.content_container = ft.Container(
            content=ft.Column(
                controls=[self.new_version_slot, self.view_slot],
                spacing=0,
                # Both as wide as the content.
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            width=content_width,
        )
        # The content is centered between the tab bar and the terminal, which span the whole window.
        self.page.add(
            ft.Column(
                controls=[
                    self.title_bar,
                    ft.Row(
                        controls=[self.content_container],
                        alignment=ft.MainAxisAlignment.CENTER,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                        expand=True,
                    ),
                    self.terminal_output,
                ],
                spacing=self.page.spacing,
                expand=True,
            )
        )
        self.update_content_width()

    def get_view_element(self):
        if self.current_view == "Pipeline":
            # Settings may have changed in the other tabs since the review was last shown.
            self.PipelineView.refresh_review()
        if self.current_view == "Settings":
            self.AppSettingsView.show_device()
            # Jobs may have saved or downloaded files since it was last shown.
            self.AppSettingsView.storage_section.refresh()

        return {
            "Download": self.MangaDexDownloaderView,
            "Translate": self.TranslateView,
            "Pages to Panels": self.MagiPanelByPanelView,
            "Upscale Images": self.UpscaleImagesView,
            "Images to Video": self.ImagesToVideoView,
            "Pipeline": self.PipelineView,
            "Settings": self.AppSettingsView,
        }[self.current_view]

    def get_client_storage_default_values(self):
        return dict(DEFAULT_SETTINGS)

    def set_client_storage_default_values(self):
        client_storage_default_values = self.get_client_storage_default_values()

        for setting_key, setting_value in client_storage_default_values.items():
            val = self.page.client_storage.get(setting_key)
            # False and 0 are saved choices, so only a missing value gets the default.
            if not val and val != False:  # noqa: E712
                self.page.client_storage.set(setting_key, setting_value)


# Only open the window when this file is run directly (not when the tests import it).
if __name__ == "__main__":
    if is_running_as_packaged_app() and sys.platform == "darwin":
        os.environ["FLET_VIEW_PATH"] = get_mac_window_app_folder()
    # The bundled fonts (and other assets) are found next to this file, also inside the packaged app (Flet would look next to the program otherwise).
    ft.app(
        target=GUI,
        # Hidden at first on Windows: GUI shows it once its own title bar is in place.
        view=ft.AppView.FLET_APP_HIDDEN
        if sys.platform == "win32"
        else ft.AppView.FLET_APP,
        assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"),
    )
    # The window has closed: Panelyze can be opened again, even while a job started here still finishes.
    from panelyze import single_instance

    single_instance.release()
