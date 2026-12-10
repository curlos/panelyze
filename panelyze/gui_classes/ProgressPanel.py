import contextlib
import os
import sys
import threading
import time

import flet as ft

from panelyze.utils import set_text_with_links
from panelyze.gui_classes import Nord

# The "ProgressPanel" that's currently shown, if any. Jobs report to it with "report_progress", so the code that does the work doesn't need to know about the GUI.
current_progress_panel = None

# Shown in yellow while a job that would be faster on the GPU runs on the CPU ("Your GPU (AMD Radeon RX 6700 XT) would make this about 10× faster."), with a link to download the GPU PyTorch; None when the GPU PyTorch wouldn't help (see "GUI.ask_about_gpu_pytorch").
gpu_tip = None
# What the tip's link does: downloads the GPU PyTorch right there, with its progress in Status (set by the GUI).
open_gpu_pytorch_download = None

# How long a folder's name can be in the progress line before it's cut with "…".
GROUP_NAME_LENGTH = 60

PROGRESS_FIELDS = (
    "prefix",
    "chapter",
    "chapters",
    "group_label",
    # The name of the folder (chapter) being worked on, shown instead of "Chapter 2 of 5" ("2 of 5: Vol. 2 Ch. 8 - Boss and The Patience"): it's often not a chapter, and with folders from different places the number alone doesn't say which.
    "group_name",
    "pages_done",
    "pages_total",
    "unit",
    "detail",
    # How much of a download is done, from 0 to 1 (e.g. a model the job needs). While it's set, the bar shows it instead of the job's own progress, which is kept for afterwards.
    "fraction_done",
    # A job made of stages (Images to Video: reading the text, the voice-over, writing the video): their names, and the one it's on (see "get_stages_text").
    "stages",
    "stage",
    # Stages listed before they start (see "show_upcoming_stages"): "○" until their "show_extra_stage" runs, wherever they are in the list.
    "upcoming_stages",
    # Where the AI model of the job runs ("GPU (AMD Radeon RX 6700 XT)", "GPU (Apple M1)", "CPU (AMD Ryzen 5 7600 6-Core Processor)"; see "magi.get_device_name").
    "device",
    # The AI model the job uses, by name ("PLaMo 3 Translate 8B"): shown in color in the status line.
    "model",
    # When a Pipeline started (time.monotonic()), so its total time can be shown next to each step's. It's not cleared between steps.
    "total_started_at",
)

IDLE_TEXT = "Ready. Pick your input, then press the button."
ERROR_TITLE = "Something went wrong"
ERROR_HINT = "Full details are in the Log."
MUTED_COLOR = Nord.TEXT_MUTED

# What the panel is showing. "idle" is before anything runs, then "running", and then "finished", "failed" or "cancelled" (the user stopped it).
IDLE, RUNNING, FINISHED, FAILED, CANCELLED = (
    "idle",
    "running",
    "finished",
    "failed",
    "cancelled",
)


def get_singular(unit):
    # "1 of 1 text box", not "text boxe".
    return unit[: -len("es")] if unit.endswith("xes") else unit.rstrip("s")


def format_duration(seconds):
    """
    How long something took, from the largest unit that's needed down to seconds: "42s", "3m5s", "1h2m3s", "1d2h3m4s".
    """
    seconds = int(seconds)
    parts = []
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        amount, seconds = divmod(seconds, size)
        if amount or parts:
            parts.append(f"{amount}{unit}")
    parts.append(f"{seconds}s")
    return "".join(parts)


# Sizes are shown the way the computer's own file manager shows them. Windows' File Explorer counts 1 KB as 1024 bytes and has its own rounding, so on Windows they're written by Windows itself (see "format_size_like_file_explorer").
USE_FILE_EXPLORER_SIZES = sys.platform == "win32"


def format_size_like_file_explorer(size):
    """
    A number of bytes exactly as File Explorer shows it ("67.1 MB", "5.17 KB", "512 bytes"), written by the Windows function it uses. Windows only.
    """
    import ctypes

    text = ctypes.create_unicode_buffer(64)
    ctypes.windll.shlwapi.StrFormatByteSizeW(  # pyright: ignore[reportAttributeAccessIssue]
        ctypes.c_longlong(int(size)), text, len(text)
    )
    return text.value


def format_size(size):
    """
    A number of bytes the way the file manager shows it: on the Mac like Finder (1 KB = 1000 bytes), "512 B", "5.3 KB", "412 MB", "1.2 GB"; on Windows like File Explorer.
    """
    if USE_FILE_EXPLORER_SIZES:
        return format_size_like_file_explorer(size)
    for unit in ("B", "KB", "MB", "GB"):  # noqa: B007 ("unit" is used after the loop)
        if size < 1000:
            break
        size /= 1000
    else:
        unit = "TB"
    if unit == "B" or size >= 100:
        return f"{size:.0f} {unit}"
    # 3 digits for gigabytes, like Finder ("2.07 GB", not "2.1 GB": a tenth of a GB is 100 MB).
    if unit in ("GB", "TB") and size < 10:
        return f"{size:.2f} {unit}"
    return f"{size:.1f} {unit}"


# The kinds of files the size is split into, in the order they're shown ("85 MB (40 MB video + 38 MB audio + 7 MB other)"), by their file extensions.
SIZE_KINDS = {
    "images": (".png", ".jpg", ".jpeg", ".webp", ".gif"),
    ".cbz files": (".cbz",),
    "video": (".mp4", ".mov", ".webm", ".mkv", ".avi"),
    "audio": (".mp3", ".wav", ".m4a", ".aac"),
}


def get_size_kind(file_name):
    extension = os.path.splitext(file_name)[1].lower()
    return next(
        (kind for kind, extensions in SIZE_KINDS.items() if extension in extensions),
        "other",
    )


def get_folder_size(folder):
    """
    The size of everything in "folder", and how much of it is each kind of file (see "SIZE_KINDS", plus "other"), as (total, {kind: size}).
    """
    total = 0
    size_by_kind = {}
    for directory, _, file_names in os.walk(folder):
        for file_name in file_names:
            try:
                size = os.path.getsize(os.path.join(directory, file_name))
            except OSError:
                # E.g. a temporary file that was just deleted.
                continue
            total += size
            kind = get_size_kind(file_name)
            size_by_kind[kind] = size_by_kind.get(kind, 0) + size
    return total, size_by_kind


def report_output_folder(folder):
    """
    The folder the running job saves into, so the Status view can show how much it has saved so far (see "ProgressPanel.measure_output").
    """
    if current_progress_panel:
        current_progress_panel.watch_output_folder(folder)


def report_cancelling(message):
    """
    Shown as soon as Cancel is clicked (e.g. "Cancelling after the image being upscaled..."), until the job really stops. Also printed, so it's in the Log and the log file.
    """
    print(message)
    if current_progress_panel:
        current_progress_panel.show_cancelling(message)


# Under every download step (and its progress), so a slow first run isn't taken for a slow app.
DOWNLOAD_ONCE_DETAIL = "This is only downloaded once. It's kept on this computer, so later jobs don't download it again."


def get_download_detail(progress):
    """
    A download's progress ("Downloading waifu2x: 12 MB of 54 MB"), with "DOWNLOAD_ONCE_DETAIL" under it.
    """
    return f"{progress}\n{DOWNLOAD_ONCE_DETAIL}"


# Under each step that loads a model into PyTorch, for anyone who wants to know what it's doing.
PYTORCH_LOAD_DETAIL = "PyTorch runs AI models on the GPU or the CPU. This happens once each time the app is opened."


@contextlib.contextmanager
def show_extra_stage(name, detail=None):
    """
    Something the job has to do before it can go on, like downloading or loading a model (e.g. the Magi model before "Finding the text"), shown in the Status view as a stage of its own, just before the stage the job is on. Once it's done, it's ticked and the job goes on with its stage. "detail" is a line under it while it runs, saying what it does; the job's own line comes back afterwards.
    """
    panel = current_progress_panel
    if not (panel and getattr(panel, "shows_extra_stages", True)):
        yield
        return

    stages, stage_after = get_stages_and_stage_after(panel)
    # Shown once, even when it's needed again. It may already be listed as upcoming (see "show_upcoming_stages").
    if name not in stages:
        index = stages.index(stage_after)
        stages = (*stages[:index], name, *stages[index:])
    upcoming_stages = tuple(
        upcoming for upcoming in panel.upcoming_stages if upcoming != name
    )
    # The line under the stage is its own while it runs (e.g. a download's progress), and the job's comes back afterwards.
    previous_detail = panel.detail
    report_progress(
        stages=stages, stage=name, upcoming_stages=upcoming_stages, detail=detail
    )
    try:
        yield
    except BaseException:
        # Not ticked as done (e.g. Core ML failed, and PyTorch is used instead). The error says what happened.
        report_progress(stages=tuple(stage for stage in panel.stages if stage != name))
        raise
    finally:
        report_progress(stage=stage_after, detail=previous_detail)


def show_upcoming_stages(names):
    """
    Stages the job has to do next, listed right away as "○" (e.g. downloading a model, converting it and loading it, when the first of them starts), so the whole list is seen from the start. Each one is ticked off by its own "show_extra_stage". One that's already listed isn't added again.
    """
    panel = current_progress_panel
    if not (panel and getattr(panel, "shows_extra_stages", True)):
        return
    names = [name for name in dict.fromkeys(names) if name not in panel.stages]
    if not names:
        return

    stages, stage_after = get_stages_and_stage_after(panel)
    index = stages.index(stage_after)
    report_progress(
        stages=(*stages[:index], *names, *stages[index:]),
        stage=stage_after,
        upcoming_stages=(*panel.upcoming_stages, *names),
    )


def get_stages_and_stage_after(panel):
    """
    The job's stages, and the one it goes on with after an extra stage. A job without stages (e.g. Upscale) gets one: the job itself (its title).
    """
    stages, stage = tuple(panel.stages), panel.stage
    stage_after = stage if stage in stages else (stages[0] if stages else panel.title)
    return stages or (panel.title,), stage_after


def report_progress(**fields):
    """
    Update the progress panel. Pass only the fields that changed: "chapter" and "chapters" (e.g. 2 of 5, called "Chapter" unless "group_label" says otherwise), "pages_done" and "pages_total" (called "pages" unless "unit" says otherwise, e.g. "images"), "detail" (any extra text) and "prefix" (e.g. "Step 2 of 4" in the Pipeline). Passing "None" clears a field.
    """
    if current_progress_panel:
        current_progress_panel.update_progress(**fields)


class ProgressPanel(ft.Container):
    """
    The "Status" view: a friendly view of how far the current job is (an icon and a title, a short status line and a progress bar), and of any error. It's shown in place of the raw terminal output, which has every detail.
    """

    def __init__(self):
        super().__init__()
        global current_progress_panel
        current_progress_panel = self

        self.prefix = ""
        self.total_started_at: float | None = None
        # When the job that's running (or ran last) started and ended, for its timer.
        self.started_at = None
        self.ended_at = None
        self.stop_watching_output_folder()
        self.clear_progress()
        self.title = IDLE_TEXT
        self.state = IDLE
        # Whether the failure being shown already has its error message (see "show_error").
        self.error_message_shown = False

        self.status_icon = ft.Icon(size=22)
        self.title_text = ft.Text(size=15, expand=True)
        self.timer_text = ft.Text(color=MUTED_COLOR, size=13)
        # On a phone-size window, the timer goes on a line of its own under the title instead (see "set_phone_size"), so the title isn't squeezed into one letter a line.
        self.timer_below_text = ft.Text(color=MUTED_COLOR, size=13, visible=False)
        self.is_phone_size = False
        # A download from Settings → Storage (or the GPU PyTorch's link here) can be cancelled here too, since it may run while another tab is open (see "show_cancel").
        self.cancel = None
        self.cancel_button = ft.TextButton(
            "Cancel",
            style=ft.ButtonStyle(
                color=Nord.TEXT_BRIGHT, shape=Nord.SQUARE, side=Nord.get_focus_border()
            ),
            on_click=self.handle_cancel,
            visible=False,
        )
        # Something to do with what a finished job made, e.g. "Zip the comic files" (see "show_action"). Gone when the next job starts.
        self.action = None
        self.action_button = ft.TextButton(
            style=ft.ButtonStyle(
                color=Nord.ACCENT, shape=Nord.SQUARE, side=Nord.get_focus_border()
            ),
            on_click=lambda e: self.action() if self.action else None,
            visible=False,
        )
        # How far it is, and where the AI model runs: "1 of 1 image · Ran on the Apple M1". Right under the title, with the bar under it.
        self.count_text = ft.Text(color=Nord.TEXT)
        # Anything else under the steps: a download's progress, what a step does, or an error.
        self.status_text = ft.Text(color=Nord.TEXT)
        self.stages_text = ft.Text(color=MUTED_COLOR, size=12, visible=False)
        self.error_hint_text = ft.Text(
            ERROR_HINT, color=MUTED_COLOR, size=12, visible=False
        )
        # Like a warning: a yellow icon and line, so it's noticed without stopping anything.
        self.gpu_tip_text = ft.Text(color=Nord.YELLOW, expand=True)
        self.gpu_tip_row = ft.Row(
            [
                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=Nord.YELLOW, size=18),
                self.gpu_tip_text,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.START,
            visible=False,
        )
        self.progress_bar = ft.ProgressBar(
            color=Nord.BLUE, bgcolor=Nord.SURFACE_HIGH, visible=False
        )

        self.bgcolor = Nord.SURFACE
        # Space under the progress bar too, so it isn't right at the bottom edge (most noticeable on a small window).
        self.padding = ft.padding.only(left=10, right=10, top=10, bottom=12)
        # The most important first: the title, how far it is and the bar, then the steps and anything else. It all scrolls when it doesn't fit (the scroll bar only shows then), and what's cut off is then at the bottom, never the count or the bar.
        self.content = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self.status_icon,
                        self.title_text,
                        self.timer_text,
                        self.cancel_button,
                        self.action_button,
                    ],
                    spacing=10,
                ),
                self.timer_below_text,
                self.count_text,
                self.gpu_tip_row,
                self.progress_bar,
                self.stages_text,
                self.status_text,
                self.error_hint_text,
            ],
            spacing=8,
            scroll=ft.ScrollMode.ALWAYS,
        )
        self.render()

    def clear_progress(self):
        self.chapter = None
        self.chapters = None
        self.group_label = "Chapter"
        self.group_name = None
        self.pages_done = None
        self.pages_total = None
        self.unit = "pages"
        self.detail = None
        self.fraction_done = None
        self.stages = ()
        self.stage = None
        self.upcoming_stages = ()
        self.device = None
        self.model = None

    def start(self, title):
        self.clear_progress()
        self.title = title
        self.state = RUNNING
        self.error_message_shown = False
        self.started_at = time.monotonic()
        self.ended_at = None
        # A job that only downloads a model (Settings → Storage → Download) turns this off: the download is the job itself, not a step of its own.
        self.shows_extra_stages = True
        self.cancel = None
        self.action = None
        self.stop_watching_output_folder()
        self.render()
        threading.Thread(target=self.tick, args=(self.started_at,), daemon=True).start()

    def finish(self, title, success=True, cancelled=False):
        self.title = title
        self.state = CANCELLED if cancelled else (FINISHED if success else FAILED)
        self.detail = None
        self.error_message_shown = False
        # A stage that was listed but never needed (e.g. Core ML failed, so the model was loaded into PyTorch instead) isn't shown as done.
        self.stages = tuple(
            stage for stage in self.stages if stage not in self.upcoming_stages
        )
        self.upcoming_stages = ()
        if self.started_at is not None and self.ended_at is None:
            self.ended_at = time.monotonic()
            self.measure_output()
            print(self.get_timer_text())
        self.render()

    def show_cancel(self, cancel):
        """
        A Cancel button next to the title while the job runs, which calls "cancel" (a download from Settings → Storage).
        """
        self.cancel = cancel
        self.cancel_button.text = "Cancel"
        self.cancel_button.disabled = False
        self.render()

    def show_action(self, label, action):
        """
        A button next to the title of a job that finished, which calls "action" (e.g. "Zip the comic files").
        """
        self.action = action
        self.action_button.text = label
        self.render()

    def handle_cancel(self, e):
        if not self.cancel:
            return
        self.cancel()
        self.cancel_button.text = "Cancelling..."
        self.cancel_button.disabled = True
        self.render()

    def stop_watching_output_folder(self):
        self.output_folder = None
        self.output_size_at_start = (0, {})
        self.bytes_saved = None
        # How much of "bytes_saved" is each kind of file (see "get_folder_size").
        self.bytes_saved_by_kind = {}
        self.output_changed = False

    def watch_output_folder(self, folder):
        self.output_folder = folder
        self.output_size_at_start = get_folder_size(folder)
        self.bytes_saved = 0
        self.bytes_saved_by_kind = {}
        self.render()

    def measure_output_if_changed(self):
        """
        Called by the timer every second: measures again only if the job reported progress since the last time (a page, an image, a panel or a voice line done). It runs on the timer's thread, so the job never waits for a big folder to be measured.
        """
        if self.output_changed:
            self.output_changed = False
            self.measure_output()

    def measure_output(self):
        """
        How much the job has saved so far: how much bigger its output folder is than when it started (files it replaced can make that less than what it wrote).
        """
        if not self.output_folder:
            return
        total, size_by_kind = get_folder_size(self.output_folder)
        self.bytes_saved = max(0, total - self.output_size_at_start[0])
        self.bytes_saved_by_kind = {
            kind: max(0, size - self.output_size_at_start[1].get(kind, 0))
            for kind, size in size_by_kind.items()
        }

    def show_cancelling(self, message):
        if self.state == RUNNING:
            self.title = message
            self.render()

    def tick(self, started_at):
        """
        Keeps the timer counting every second while the job that started at "started_at" runs.
        """
        while self.state == RUNNING and self.started_at == started_at:
            time.sleep(1)
            # It may have ended during the second, and then "Took ..." must stay.
            if self.state != RUNNING or self.started_at != started_at:
                return
            self.measure_output_if_changed()
            self.show_timer()
            try:
                self.timer_text.update()
                self.timer_below_text.update()
            except Exception:
                pass

    def set_phone_size(self, is_phone_size):
        """
        On a phone-size window, the timer goes under the title and each step of the job on a line of its own.
        """
        if is_phone_size != self.is_phone_size:
            self.is_phone_size = is_phone_size
            self.render()

    def show_timer(self):
        timer_text = self.get_timer_text()
        self.timer_text.value = self.timer_below_text.value = timer_text
        self.timer_text.visible = not self.is_phone_size
        self.timer_below_text.visible = self.is_phone_size and bool(timer_text)

    def get_timer_text(self):
        """
        "3m5s · 412 MB" while running (how long, and how much was saved, see "measure_output"; with the Pipeline's total after it, "3m5s · 412 MB · total 10m2s"), and "Took 3m5s · 412 MB" when it's over. Nothing before anything ran.
        """
        if self.started_at is None:
            return ""

        size = ""
        if self.bytes_saved is not None:
            size = f" · {format_size(self.bytes_saved)}"
            # With more than one kind of file, how much each is: "85 MB (40 MB video + 38 MB audio + 7 MB other)". A kind that's under 1% of it (e.g. a small "download.db") would only clutter it.
            parts = [
                f"{format_size(self.bytes_saved_by_kind[kind])} {kind}"
                for kind in [*SIZE_KINDS, "other"]
                if self.bytes_saved_by_kind.get(kind, 0) >= self.bytes_saved / 100
                and self.bytes_saved_by_kind.get(kind, 0) > 0
            ]
            if len(parts) > 1:
                size += f" ({' + '.join(parts)})"
        if self.ended_at is not None:
            return f"Took {format_duration(self.ended_at - self.started_at)}{size}"

        now = time.monotonic()
        text = format_duration(now - self.started_at) + size
        if self.total_started_at is not None:
            text += f" · total {format_duration(now - self.total_started_at)}"
        return text

    def show_error(self, message):
        """
        Show an error (until the next job starts). A job that just failed already has a title saying what failed (e.g. "Download from comix.to failed."), so the message goes under it. Any other error (e.g. a link that isn't valid, before anything ran) gets a title of its own.
        """
        message = message.removeprefix("ERROR:").strip()

        if self.state == RUNNING:
            # The job stops here, so its timer does too.
            self.ended_at = time.monotonic()
        elif not (self.state == FAILED and not self.error_message_shown):
            # An error of its own (e.g. no input picked), so no timer from an earlier job next to it.
            self.started_at = self.ended_at = None

        if not (self.state == FAILED and not self.error_message_shown):
            self.clear_progress()
            self.title = ERROR_TITLE
            self.state = FAILED

        # What was counted on the way ("1 of 1 image") means nothing once it failed.
        self.chapter = self.chapters = self.pages_done = self.pages_total = None
        self.group_name = None
        self.detail = message
        self.error_message_shown = True
        self.render()

    def update_progress(self, **fields):
        for field_name, value in fields.items():
            if field_name in PROGRESS_FIELDS:
                setattr(self, field_name, value)

        self.output_changed = True
        self.render()

    def get_stages_text(self):
        """
        "✓ Reading the text   ● Making the voice-over   ○ Writing the video": the stages done, the one it's on (its progress is the bar), and the ones still to come. All ✓ when the job finished.
        """
        return self.get_stages_separator().join(
            f"{mark} {name}" for mark, name in self.get_marked_stages()
        )

    def get_stages_separator(self):
        # One a line on a phone-size window, where a long list would wrap in the middle of a step's name.
        return "\n" if self.is_phone_size else "   "

    def get_marked_stages(self):
        """
        Each stage with its mark: "✓" done, "●" the one it's on, "○" still to come. None for a single stage (a video without text says nothing the title doesn't).
        """
        if len(self.stages) < 2 or self.state not in (RUNNING, FINISHED):
            return []
        current = (
            list(self.stages).index(self.stage) if self.stage in self.stages else 0
        )
        if self.state == FINISHED:
            current = len(self.stages)
        marks = [
            "○"
            if name in self.upcoming_stages
            else "✓"
            if index < current
            else "●"
            if index == current
            else "○"
            for index, name in enumerate(self.stages)
        ]
        return list(zip(marks, self.stages))

    def get_stages_spans(self):
        """
        The stages in color, so progress is seen at a glance: a green ✓ for each one done, a blue ● for the one it's on (the app's accent, like the running hourglass: the bar's darker blue is too faint for a small dot), and the ones still to come in gray.
        """
        mark_colors = {"✓": Nord.GREEN, "●": Nord.ACCENT, "○": MUTED_COLOR}
        spans = []
        for index, (mark, name) in enumerate(self.get_marked_stages()):
            if index:
                spans.append(ft.TextSpan(self.get_stages_separator()))
            spans.append(ft.TextSpan(mark, style=ft.TextStyle(color=mark_colors[mark])))
            spans.append(
                ft.TextSpan(
                    f" {name}",
                    style=ft.TextStyle(color=MUTED_COLOR if mark == "○" else Nord.TEXT),
                )
            )
        return spans

    def get_device_text(self):
        """
        "Running on the GPU (AMD Radeon RX 6700 XT)" while a job that uses an AI model runs ("Ran on ..." after it). Nothing for the other jobs.
        """
        if not self.device or self.state not in (RUNNING, FINISHED):
            return ""
        return f"{'Running' if self.state == RUNNING else 'Ran'} on the {self.device}"

    def show_count_and_device(self):
        """
        "1 of 1 image · Ran on the GPU (Apple M1)", with the GPU or CPU in color: where the AI model runs is at the end of the count's line, so it takes no line of its own.
        """
        count_text = self.get_count_text()
        device_text = self.get_device_text()
        if device_text:
            device_spans = Nord.get_highlighted_spans(
                f" · {device_text}" if count_text else device_text,
                [self.device],
                Nord.DEVICE,
            )
            for span in device_spans:
                span.style = span.style or ft.TextStyle(color=MUTED_COLOR)
            self.count_text.value = None
            self.count_text.spans = [
                *([ft.TextSpan(count_text)] if count_text else []),
                *device_spans,
            ]
        else:
            self.count_text.value = count_text
            self.count_text.spans = None
        self.count_text.visible = bool(count_text or device_text)

    def show_gpu_tip(self):
        """
        The yellow line while a job runs on the CPU (and after, while it's still shown), when the GPU PyTorch would make it faster: see "gpu_tip".
        """
        self.gpu_tip_row.visible = bool(
            gpu_tip
            and (self.device or "").startswith("CPU")
            and self.state in (RUNNING, FINISHED)
        )
        if not self.gpu_tip_row.visible:
            return
        if self.state == RUNNING:
            # The other tabs (Settings too) can't be opened while a job runs: the link comes once it's done.
            self.gpu_tip_text.spans = [
                ft.TextSpan(
                    f"{gpu_tip} The GPU PyTorch can be downloaded once this is done."
                )
            ]
            return
        self.gpu_tip_text.spans = [
            ft.TextSpan(f"{gpu_tip} "),
            ft.TextSpan(
                "Download the GPU PyTorch",
                style=ft.TextStyle(
                    decoration=ft.TextDecoration.UNDERLINE, weight=ft.FontWeight.BOLD
                ),
                on_click=lambda e: (
                    open_gpu_pytorch_download and open_gpu_pytorch_download()
                ),
            ),
        ]

    def get_count_text(self):
        parts = []

        # Long names are cut, so the line stays one line: at the last space that keeps most of it, so a word isn't cut in half ("…a Very Long…", not "…a Very Long Ti…").
        name = self.group_name
        if name and len(name) > GROUP_NAME_LENGTH:
            name = name[: GROUP_NAME_LENGTH - 1]
            last_space = name.rfind(" ")
            if last_space > GROUP_NAME_LENGTH // 2:
                name = name[:last_space]
            name = name.rstrip(" -·,") + "…"
        # A single folder of images isn't worth calling "chapter 1 of 1".
        if self.chapter and self.chapters and self.chapters > 1:
            # With commas in the thousands: "Chapter 1,139 of 4,637".
            count = f"{self.chapter:,} of {self.chapters:,}"
            parts.append(f"{count}: {name}" if name else f"{self.group_label} {count}")
        elif name:
            parts.append(name)

        if self.pages_total:
            unit = self.unit if self.pages_total != 1 else get_singular(self.unit)
            parts.append(f"{self.pages_done or 0:,} of {self.pages_total:,} {unit}")

        return " · ".join(parts)

    def get_status_text(self):
        """
        The line under the steps: a download's progress, what a step does, or an error.
        """
        return self.detail or ""

    def get_bar_value(self):
        """
        How far along it is from 0 to 1, or None when that isn't known (the bar then just keeps moving).
        """
        if self.state == FINISHED:
            return 1

        if self.fraction_done is not None:
            return self.fraction_done

        if not (self.chapters and self.chapter):
            return None

        chapters_done = self.chapter - 1

        if self.pages_total:
            chapters_done += (self.pages_done or 0) / self.pages_total

        return min(chapters_done / self.chapters, 1)

    def render(self):
        self.cancel_button.visible = bool(self.cancel and self.state == RUNNING)
        self.action_button.visible = bool(self.action and self.state == FINISHED)
        self.title_text.value = (
            f"{self.prefix} · {self.title}" if self.prefix else self.title
        )
        self.title_text.color = MUTED_COLOR if self.state == IDLE else Nord.TEXT
        self.show_count_and_device()
        status_text = self.get_status_text()
        set_text_with_links(self.status_text, status_text)
        # The model's name in color, like the GPU's in the count's line, in the parts that aren't links (which stay clickable).
        if self.model and self.model in status_text:
            spans = self.status_text.spans or [ft.TextSpan(status_text)]
            self.status_text.value = None
            self.status_text.spans = [
                piece
                for span in spans
                for piece in (
                    [span]
                    if span.on_click
                    else Nord.get_highlighted_spans(
                        span.text or "", [self.model], Nord.DEVICE
                    )
                )
            ]
        # No empty line (e.g. before any job, or a step with nothing to explain).
        self.status_text.visible = bool(
            self.status_text.value or self.status_text.spans
        )
        self.stages_text.spans = self.get_stages_spans()
        self.stages_text.visible = bool(self.stages_text.spans)
        self.show_timer()
        self.progress_bar.value = self.get_bar_value()
        self.progress_bar.visible = self.state in (RUNNING, FINISHED)
        self.error_hint_text.visible = self.state == FAILED
        self.show_gpu_tip()

        # An icon for the state. While running it doesn't spin: the terminal's title bar already has a spinning ring (the one that's seen when the terminal is closed or shows the Log), and the timer and the bar show it's working.
        self.status_icon.name, self.status_icon.color = {
            IDLE: (ft.Icons.PLAY_CIRCLE_OUTLINE, MUTED_COLOR),
            RUNNING: (ft.Icons.HOURGLASS_TOP, Nord.ACCENT),
            FINISHED: (ft.Icons.CHECK_CIRCLE, Nord.GREEN),
            FAILED: (ft.Icons.ERROR, Nord.RED_TEXT),
            CANCELLED: (ft.Icons.CANCEL_OUTLINED, MUTED_COLOR),
        }.get(self.state, (ft.Icons.PLAY_CIRCLE_OUTLINE, MUTED_COLOR))

        # Never let a GUI problem break the job that's reporting.
        try:
            if self.page:
                self.update()
        except Exception:
            pass
