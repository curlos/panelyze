import os
import threading
import time
import traceback

import flet as ft

from panelyze import gpu_detection
from panelyze import storage
from panelyze.gui_classes import Nord
from panelyze.gui_classes.AppOutput import (
    LOG_FILE_PATH,
    LOG_FOLDER,
    write_to_log_file_only,
)
from panelyze.gui_classes.ProgressPanel import format_size
from panelyze.utils import get_error_text, open_directory, set_text_with_links

CALCULATING_TEXT = "Calculating..."
# How wide a saved files row's name is, so the sizes after it (and the total's) line up.
NAME_WIDTH = 130


def get_disk_row(name, free_size, total_size):
    """
    A disk's name, a bar of how full it is, and how much is free, e.g. "This computer [■■■■■■■■□] 50.4 GB free of 494 GB". Like File Explorer and macOS's Storage settings: the bar is what's used, and it's red when less than 10% is free.
    """
    used_share = 1 - free_size / total_size if total_size else 0
    return ft.Row(
        controls=[
            ft.Text(name, color=Nord.TEXT, width=NAME_WIDTH),
            ft.ProgressBar(
                value=used_share,
                width=200,
                bar_height=8,
                color=Nord.RED if used_share > 0.9 else Nord.ACCENT,
                bgcolor=Nord.SURFACE_HIGH,
                border_radius=4,
            ),
            # What's free is what matters for downloading, so it stands out.
            ft.Text(
                spans=[
                    ft.TextSpan(
                        f"{format_size(free_size)} free", ft.TextStyle(color=Nord.TEXT)
                    ),
                    ft.TextSpan(
                        f" of {format_size(total_size)}",
                        ft.TextStyle(color=Nord.TEXT_MUTED),
                    ),
                ]
            ),
        ],
        wrap=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def get_group(heading, rows, spacing=0, heading_spacing=4):
    """
    A heading and its list, close together (the space between the groups is the section's own). "heading_spacing" is the space under the heading: a bit more when the list is of boxes.
    """
    return ft.Column(
        controls=[
            # More space above a heading than under it, so each heading and its list read as one group.
            ft.Container(
                content=get_subheading(heading), padding=ft.padding.only(top=16)
            ),
            # Stretched, so the models' boxes are all as wide as the section, not just their text.
            ft.Column(
                controls=rows,
                spacing=spacing,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
        ],
        spacing=heading_spacing,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


# How tall a row's compact icon button is (see "get_icon_button").
BUTTON_HEIGHT = 32


def get_subheading(text):
    # Teal like the terminal's title, so it stands out from the rows' white names.
    # A bit bigger than the models' names (15), like the section's title ("Storage", 16).
    return ft.Text(text, size=16, weight=ft.FontWeight.BOLD, color=Nord.TEAL)


# The colors of the rows' small buttons, so they don't outweigh the text they're next to. Delete is red, but not a big red block.
SMALL_BUTTON_COLORS = {
    "primary": Nord.ACCENT,
    "secondary": Nord.TEXT,
    "danger": Nord.RED_TEXT,
}


def get_icon_button(name, icon, on_click, kind="secondary", disabled=False):
    """
    A row's Open, Download or Delete button: only its icon, so it doesn't draw attention (they aren't clicked often), with its name in a tooltip.
    """
    return ft.IconButton(
        icon=icon,
        icon_size=18,
        icon_color=SMALL_BUTTON_COLORS[kind],
        tooltip=Nord.tooltip(name),
        on_click=on_click,
        disabled=disabled,
        opacity=0.5 if disabled else 1,
        style=Nord.icon_button_style(),
        # Compact, so a row is only about as tall as its text (an icon button keeps 40 px around it otherwise, which spread the rows apart).
        visual_density=ft.VisualDensity.COMPACT,
        padding=4,
    )


def get_button(text, icon, on_click, kind="secondary", disabled=False):
    return ft.ElevatedButton(
        style=Nord.button_style(kind),
        text=text,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        # The button styles don't change for a disabled button, so it's faded instead.
        opacity=0.5 if disabled else 1,
    )


def get_ticked_table(rows, get_cells, on_change, link=None, get_locked=None):
    """
    "Download everything" and "Delete everything"'s list: a box per row, all ticked at first, and a box at the top to tick all or none. Each row is its name with what it's for under it (so it fits a narrow window too), and its size on the right. "get_cells(row)" gives those three, "on_change" gets the ticked rows after each click, and "link(i, ticked)" can tick or untick others along with row i (Ollama and its models). A row "get_locked" gives True or False for has a box that's off, ticked or not (Download: there already; Delete: not downloaded), and is never among the ticked rows. Returns the list and a function that gives the ticked rows.
    """
    locked = {
        i: get_locked(row)
        for i, row in enumerate(rows)
        if get_locked and get_locked(row) is not None
    }
    done = set(locked)
    can_tick = set(range(len(rows))) - done
    ticked = set(can_tick)

    def get_ticked():
        return [row for i, row in enumerate(rows) if i in ticked]

    def show_ticked():
        for i, box in enumerate(boxes):
            box.value = locked[i] if i in locked else i in ticked
        all_box.value = ticked == can_tick
        on_change(get_ticked())

    def toggle(i):
        ticked.symmetric_difference_update({i})
        if link:
            link(i, ticked)
        ticked.difference_update(done)
        show_ticked()

    def toggle_all(e):
        # All of them, or none when they're all ticked already.
        all_ticked = ticked == can_tick
        ticked.clear()
        if not all_ticked:
            ticked.update(can_tick)
        show_ticked()

    def get_line(box, name, used_for, size):
        return ft.Container(
            # Room on the right for the dialog's scrollbar, which always shows.
            padding=ft.padding.only(top=4, bottom=4, right=14),
            border=ft.border.only(bottom=ft.BorderSide(1, Nord.SURFACE)),
            content=ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    box,
                    ft.Column(spacing=0, expand=True, controls=[name, used_for]),
                    # Wide enough for "1.92 GB" on one line.
                    ft.Container(size, width=80, alignment=ft.alignment.center_right),
                ],
            ),
        )

    boxes = [
        ft.Checkbox(
            value=locked.get(i, True),
            disabled=i in done,
            on_change=lambda e, i=i: toggle(i),
        )
        for i in range(len(rows))
    ]
    all_box = ft.Checkbox(value=True, disabled=not can_tick, on_change=toggle_all)
    muted = Nord.TEXT_MUTED
    table = ft.Column(
        spacing=0,
        controls=[
            get_line(
                all_box,
                ft.Text("All", color=muted),
                ft.Container(),
                ft.Text("Size", color=muted),
            ),
            *[get_line(box, *get_cells(row)) for box, row in zip(boxes, rows)],
        ],
    )
    return table, get_ticked


def get_ticked_button_text(verb, picked, rows, size):
    if not rows:
        return "Everything is downloaded"
    if not picked:
        return "Nothing ticked"
    if len(picked) == len(rows):
        return f"{verb} everything ({size})"
    return f"{verb} {len(picked)} of {len(rows)} ({size})"


class StorageSection(ft.Column):
    """
    Settings → Storage: everywhere Panelyze keeps files on this computer (what the tabs saved, and the models it downloaded), how much space each takes, and buttons to open, delete or download them. The sizes are worked out in the background ("refresh"), since a few GB of files take a second or more to add up.
    """

    def __init__(self, parent_gui):
        super().__init__(
            spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, expand=True
        )
        self.parent_gui = parent_gui
        # The sizes by path, once they're worked out (None while they're being worked out).
        self.sizes = None
        # Counts the refreshes, so the sizes of an older one that finished late aren't shown.
        self.refresh_count = 0
        # The thread working out the sizes (see "refresh").
        self.sizes_thread = None
        self.saved_files_rows = []
        self.model_rows = []
        # The model being downloaded, whose row shows a Cancel button (Ollama's models).
        self.downloading_row = None
        # Shown next to the section's title (see "AppSettingsView").
        self.refresh_button = get_icon_button(
            "Measure the sizes again (e.g. after deleting files yourself)",
            ft.Icons.REFRESH,
            lambda e: self.refresh(),
        )
        # Shown next to the log file buttons (see "AppSettingsView").
        self.log_size_text = ft.Text(CALCULATING_TEXT, color=Nord.TEXT_MUTED)

    def refresh(self):
        """
        Find what's there now, then work out the sizes in the background. Done each time Settings is opened, since jobs keep saving files.
        """
        self.refresh_count += 1
        self.saved_files_rows = storage.get_saved_files_rows(
            self.parent_gui.page.client_storage
        )
        # The models are found in the background too: asking Ollama which ones it has can take a while (about 0.5 s when it isn't running). Until then the last rows and sizes stay ("Calculating..." the first time): taking them away made the page shorter for a moment, which moved its scroll up (e.g. after "Reset All Settings").
        self.render()
        # Kept, so the tests can wait for it.
        self.sizes_thread = threading.Thread(
            target=self.find_sizes, args=[self.refresh_count], daemon=True
        )
        self.sizes_thread.start()

    def find_sizes(self, refresh_count):
        try:
            model_rows = storage.get_model_rows()
        except Exception:
            # Logged, so the sizes are still shown instead of "Calculating..." for good.
            write_to_log_file_only(traceback.format_exc())
            model_rows = []
        sizes = {}
        for row in self.saved_files_rows + model_rows:
            # Ollama says how big its models are; the others are added up from their files.
            sizes[row.name] = (
                row.size if row.size is not None else storage.get_size(row.paths)
            )
        sizes["log file"] = storage.get_size([LOG_FILE_PATH])
        sizes["logs folder"] = storage.get_size([LOG_FOLDER])
        sizes["disks"] = storage.get_disks(
            [row.folder_to_open for row in self.saved_files_rows]
            + storage.get_model_folders()
        )
        # A newer refresh started while these were worked out.
        if refresh_count != self.refresh_count:
            return
        self.model_rows = model_rows
        self.sizes = sizes
        self.render()

    def get_size_text(self, row):
        # A new row's size isn't known until the sizes are worked out again.
        if self.sizes is None or row.name not in self.sizes:
            return CALCULATING_TEXT
        return format_size(self.sizes[row.name])

    def render(self):
        # Nothing can be deleted or downloaded while a job runs (it could be using the files).
        is_locked = self.parent_gui.is_job_running
        panelyze_folder = storage.get_panelyze_folder(
            self.parent_gui.page.client_storage
        )
        self.controls = [
            # How much space is left, to see what can still be downloaded.
            *(
                [ft.Text(CALCULATING_TEXT, color=Nord.TEXT_MUTED)]
                if self.sizes is None
                else [get_disk_row(*disk) for disk in self.sizes["disks"]]
            ),
            get_group(
                "Saved files",
                [
                    *[
                        self.get_saved_files_row(row, is_locked)
                        for row in self.saved_files_rows
                    ],
                    # Its size lines up with the folders' sizes above it. A little apart from them, as their total.
                    ft.Container(
                        padding=ft.padding.only(top=6),
                        content=ft.Row(
                            # In a narrow window, its buttons go onto the next line instead of past the edge.
                            wrap=True,
                            controls=[
                                ft.Text(
                                    "All saved files",
                                    weight=ft.FontWeight.BOLD,
                                    color=Nord.TEXT,
                                    width=NAME_WIDTH,
                                ),
                                ft.Text(
                                    self.get_total_text(),
                                    weight=ft.FontWeight.BOLD,
                                    color=Nord.TEXT,
                                    width=80,
                                ),
                                # The whole Panelyze folder (every tool's folder is in it).
                                get_icon_button(
                                    "Open the Panelyze folder",
                                    ft.Icons.FOLDER_OPEN,
                                    lambda e: open_directory(panelyze_folder),
                                    disabled=not os.path.isdir(panelyze_folder),
                                ),
                                get_icon_button(
                                    "Delete all saved files",
                                    ft.Icons.DELETE,
                                    lambda e: self.confirm_delete_all(),
                                    kind="danger",
                                    disabled=is_locked
                                    or not self.get_deletable_saved_files_rows(),
                                ),
                            ],
                        ),
                    ),
                ],
            ),
            get_group(
                "Downloaded models",
                [
                    # Everything the tabs need in one go, instead of a wait at each tab; and all of it gone in one go.
                    ft.Row(
                        # In a narrow window, Delete everything goes under Download everything instead of past the edge.
                        wrap=True,
                        controls=[
                            get_button(
                                "Download everything",
                                ft.Icons.DOWNLOAD,
                                lambda e: threading.Thread(
                                    target=self.ask_to_download_everything,
                                    daemon=True,
                                ).start(),
                                disabled=is_locked,
                            ),
                            get_button(
                                "Delete everything",
                                ft.Icons.DELETE,
                                lambda e: threading.Thread(
                                    target=self.confirm_delete_all_models,
                                    daemon=True,
                                ).start(),
                                kind="danger",
                                disabled=is_locked
                                or not self.get_deletable_model_rows(),
                            ),
                        ],
                    ),
                    *self.get_model_rows_by_group(is_locked),
                ],
                spacing=12,
                heading_spacing=10,
            ),
        ]
        if self.sizes is None:
            self.log_size_text.value = CALCULATING_TEXT
        else:
            self.log_size_text.value = f"Current log: {format_size(self.sizes['log file'])} · all logs: {format_size(self.sizes['logs folder'])}"
        if self.page:
            self.update()
            self.log_size_text.update()

    def get_model_rows_by_group(self, is_locked):
        """
        The models of each kind ("Upscaling", ...) in a box of their own, with the kind as its heading.
        """
        if not self.model_rows:
            return [ft.Text(CALCULATING_TEXT, color=Nord.TEXT_MUTED)]
        groups = {}
        for index, row in enumerate(self.model_rows):
            # Ollama's models are under a small heading for each RAM size, as in Translate's "Manage Ollama models": a line above it and light blue, so the sizes don't run together.
            if row.heading and (
                index == 0 or self.model_rows[index - 1].heading != row.heading
            ):
                groups.setdefault(row.group, []).append(
                    ft.Column(
                        controls=[
                            ft.Divider(
                                height=1,
                                thickness=1,
                                color=ft.Colors.with_opacity(0.3, Nord.TEXT_MUTED),
                            ),
                            ft.Text(
                                row.heading,
                                color=Nord.ACCENT,
                                size=14,
                                weight=ft.FontWeight.BOLD,
                            ),
                        ],
                        spacing=12,
                    )
                )
            groups.setdefault(row.group, []).append(self.get_model_row(row, is_locked))
        # Ollama's models can add up to tens of GB, so their group says how much they take together.
        totals = {}
        for row in self.model_rows:
            # Ollama itself counts too (its size is added up from its files).
            size = (
                (self.sizes or {}).get(row.name, 0)
                if row.status == storage.RUNNING
                else row.size
            )
            if size:
                totals[row.group] = totals.get(row.group, 0) + size
        # Each kind in a box of its own, a shade lighter than the section, with its heading in teal, so the kinds don't run together.
        return [
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                get_subheading(group),
                                *(
                                    [
                                        ft.Text(
                                            f"{format_size(totals[group])} in all",
                                            color=Nord.TEXT_MUTED,
                                        )
                                    ]
                                    if group in totals
                                    else []
                                ),
                            ],
                            wrap=True,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Column(controls=model_rows, spacing=16),
                    ],
                    spacing=10,
                ),
                bgcolor=Nord.SURFACE,
                border_radius=6,
                padding=14,
            )
            for group, model_rows in groups.items()
        ]

    def get_total_text(self):
        if self.sizes is None:
            return CALCULATING_TEXT
        return format_size(
            sum(self.sizes.get(row.name, 0) for row in self.saved_files_rows)
        )

    def get_saved_files_row(self, row, is_locked):
        controls = [
            ft.Text(row.name, color=Nord.TEXT, width=NAME_WIDTH),
            ft.Text(self.get_size_text(row), color=Nord.TEXT, width=80),
            get_icon_button(
                "Open folder",
                ft.Icons.FOLDER_OPEN,
                lambda e: open_directory(row.folder_to_open),
                # Nothing has been saved there yet.
                disabled=not os.path.isdir(row.folder_to_open),
            ),
        ]
        if row.can_delete:
            controls.append(
                get_icon_button(
                    "Delete",
                    ft.Icons.DELETE,
                    lambda e: self.confirm_delete(row),
                    kind="danger",
                    disabled=is_locked or not os.path.isdir(row.folder_to_open),
                )
            )
        else:
            controls.append(
                ft.Text(
                    "A folder picked in its tab, so it isn't deleted here",
                    size=12,
                    color=Nord.TEXT_MUTED,
                )
            )
        return ft.Row(
            controls=controls,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def get_status_text(self, row):
        if row.status == storage.RUNNING:
            # An Ollama Panelyze can't find the files of (installed some other way, or on another computer): no size.
            return f"Installed · {self.get_size_text(row)}" if row.paths else "Running"
        if row.status == storage.DOWNLOADED:
            return f"Downloaded · {self.get_size_text(row)}"
        if row.status == storage.BUILT_IN:
            return "Built in"
        if row.status == storage.TO_BE_DELETED:
            return "Deleted the next time Panelyze starts"
        if row.status == storage.NOT_RUNNING:
            # Ollama: installed but closed, or not installed (with its download's size).
            return (
                f"Not installed · {format_size(row.download_size)}"
                if row.download_size
                else "Not running"
            )
        if not row.download:
            # The panels-only Magi model, when running from source before it's made.
            return "Made from the full Magi model the first time it's needed"
        # What it takes on disk once downloaded (the same number Storage shows then).
        if row.too_big:
            # Why its Download is off, as in "Manage Ollama models".
            return f"Too big for this computer's RAM · {format_size(row.download_size)}"
        return f"Not downloaded · {format_size(row.download_size)}"

    @staticmethod
    def get_download_text(row):
        # Ollama itself: started, or installed when it isn't.
        if row.status == storage.NOT_RUNNING:
            return "Install Ollama" if row.download_size else "Start Ollama"
        return "Download"

    def get_model_row(self, row, is_locked):
        # Dimmer than the name: it's there to read when wanted, not to compete with it.
        description_text = ft.Text(color=Nord.TEXT_MUTED, size=12)
        set_text_with_links(
            description_text,
            f"{row.description} From {row.url}" if row.url else row.description,
        )
        # In the same order as the saved files' buttons: Open, then Delete.
        buttons = []
        if row.folder_to_open:
            buttons.append(
                get_icon_button(
                    "Open folder",
                    ft.Icons.FOLDER_OPEN,
                    lambda e: open_directory(row.folder_to_open),
                )
            )
        # By name: a refresh while it downloads makes new rows.
        if (
            self.downloading_row
            and row.name == self.downloading_row.name
            and row.cancel
        ):
            # Ollama's models are several GB: their download can be stopped (what's done is kept).
            buttons.append(
                get_icon_button(
                    "Cancel the download",
                    ft.Icons.CLOSE,
                    lambda e: row.cancel and row.cancel(),
                    kind="danger",
                )
            )
        elif row.download and row.status in (
            storage.NOT_DOWNLOADED,
            storage.NOT_RUNNING,
        ):
            buttons.append(
                get_icon_button(
                    self.get_download_text(row),
                    ft.Icons.DOWNLOAD,
                    lambda e: self.download(row),
                    kind="primary",
                    disabled=is_locked or row.too_big,
                )
            )
        if row.can_delete:
            buttons.append(
                get_icon_button(
                    # An Ollama model is uninstalled through Ollama.
                    "Uninstall" if row.delete else "Delete",
                    ft.Icons.DELETE,
                    lambda e: self.confirm_delete(row),
                    kind="danger",
                    disabled=is_locked,
                )
            )
        # Each model's name, buttons and description, as one group.
        return ft.Container(
            content=ft.Column(
                spacing=2,
                controls=[
                    # The buttons go next to the name and status (or under them on a narrow window).
                    ft.Row(
                        wrap=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            # Bold, so each model stands out from its description.
                            ft.Text(
                                row.name,
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=Nord.TEXT_BRIGHT,
                            ),
                            ft.Text(
                                self.get_status_text(row),
                                color=Nord.GREEN
                                if row.status in (storage.DOWNLOADED, storage.RUNNING)
                                else Nord.TEXT_MUTED,
                            ),
                            # A model without buttons (built in) keeps the same height as one with them, so the models stay evenly spaced.
                            *(buttons or [ft.Container(width=0, height=BUTTON_HEIGHT)]),
                        ],
                    ),
                    description_text,
                    *self.get_gpu_question_setting(row),
                ],
            ),
        )

    def get_gpu_question_setting(self, row):
        """
        Under the GPU PyTorch's description while it isn't downloaded: whether Panelyze asks before a job that would be faster with it ("GUI.ask_about_gpu_pytorch"). "Use the CPU" there unticks it; ticking it asks again.
        """
        if (
            row.download is not storage.download_gpu_pytorch
            or row.status != storage.NOT_DOWNLOADED
        ):
            return []
        from panelyze.gui_classes.GpuPytorchQuestion import USE_CPU_KEY
        from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox

        client_storage = self.parent_gui.page.client_storage
        return [
            WrappingCheckbox(
                label="Before a job, ask whether to download it",
                value=not client_storage.get(USE_CPU_KEY),
                on_change=lambda e: client_storage.set(USE_CPU_KEY, e.data != "true"),
                label_style=ft.TextStyle(size=13, color=Nord.TEXT),
            )
        ]

    def get_delete_message(self, row):
        """
        What Delete deletes, as text spans: what it is in bold, its size in gray.
        """
        bold = ft.TextStyle(weight=ft.FontWeight.BOLD, color=Nord.TEXT_BRIGHT)
        gray = ft.TextStyle(color=Nord.TEXT_MUTED)
        size = ft.TextSpan(f" ({self.get_size_text(row)})", gray)
        if row.status == storage.RUNNING:
            # Its uninstaller only removes the models in their usual folder, not one set with OLLAMA_MODELS.
            models_size = (
                0
                if os.environ.get("OLLAMA_MODELS")
                else sum(
                    other.size or 0
                    for other in self.model_rows
                    if other.group == storage.OLLAMA_GROUP
                )
            )
            return [
                ft.TextSpan("This opens "),
                ft.TextSpan("Ollama", bold),
                ft.TextSpan(
                    "'s own uninstaller. It asks whether to also remove the models downloaded with it"
                ),
                *(
                    [ft.TextSpan(f" ({format_size(models_size)})", gray)]
                    if models_size
                    else []
                ),
                ft.TextSpan(
                    ": that's ticked unless you untick it. Without Ollama, the free translators can't run (Translate installs it again when it's needed)."
                ),
            ]
        if row.delete:
            return [
                ft.TextSpan("This removes "),
                ft.TextSpan(row.name, bold),
                size,
                ft.TextSpan(
                    " from Ollama. Using it again means downloading it again (with its Download button, or the first time Translate needs it)."
                    # Only Panelyze's suggested models have a download size (and a Download button).
                    if row.download_size
                    else " from Ollama. It isn't one of Panelyze's models, so Panelyze can't download it again: get it again where you got it (e.g. with ollama pull)."
                ),
            ]
        if row in self.model_rows:
            return [
                ft.TextSpan("This deletes "),
                ft.TextSpan(row.name, bold),
                size,
                ft.TextSpan(
                    " from this computer. It's downloaded again the next time it's needed (or with its Download button)."
                ),
            ]
        return [
            ft.TextSpan("This deletes everything in "),
            ft.TextSpan(row.folder_to_open, bold),
            size,
            ft.TextSpan(". This can't be undone."),
        ]

    def confirm_delete(self, row):
        if row.download is storage.download_gpu_pytorch:
            self.confirm_delete_gpu_pytorch(row)
            return
        self.ask_to_delete(
            [row],
            "Uninstall Ollama?"
            if row.status == storage.RUNNING
            else "Uninstall this model?"
            if row.delete
            else "Delete this model?"
            if row in self.model_rows
            else "Delete these files?",
            self.get_delete_message(row),
            "Uninstall" if row.delete else "Delete",
        )

    def ask_to_download_everything(self, rows=None):
        """
        What "Download everything" downloads (see "storage.get_everything_rows"), each ticked to start with, how big the ticked ones are, and "Download everything" or Cancel. Only from Settings → Storage's button: never asked when the app opens.
        """
        page = self.parent_gui.page
        # The ones there already too, shown as done.
        if rows is None:
            rows, _ = storage.get_everything_rows(with_downloaded=True)
        to_download = [row for row in rows if storage.is_to_download(row)]
        muted = Nord.TEXT_MUTED
        # Ollama's models download through Ollama, so they need its row (when it's listed: Ollama to install or start).
        from panelyze.translate import OLLAMA_MODELS

        model_names = {model["name"] for model in OLLAMA_MODELS.values()}
        ollama = next((i for i, row in enumerate(rows) if row.name == "Ollama"), None)
        models = (
            {i for i, row in enumerate(rows) if row.name in model_names}
            if ollama is not None
            else set()
        )

        def link(i, ticked):
            if i == ollama and i not in ticked:
                ticked.difference_update(models)
            elif ollama is not None and i in models and i in ticked:
                ticked.add(ollama)

        def get_note(picked):
            restarts = any(
                row.download is storage.download_gpu_pytorch for row in picked
            )
            return (
                f"All together: {format_size(sum(row.download_size for row in picked))}. Its progress and Cancel are in Status; what's downloaded is kept if it stops."
                + (
                    " Panelyze restarts by itself at the end, to use your GPU."
                    if restarts
                    else ""
                )
                + " You can also do this later in Settings → Storage."
            )

        def get_button_text(picked):
            size = format_size(sum(row.download_size for row in picked))
            return get_ticked_button_text("Download", picked, to_download, size)

        def show_ticked(picked):
            note.value = get_note(picked)
            download_button.text = get_button_text(picked)
            download_button.disabled = not picked
            # The button styles don't change for a disabled button, so it's faded instead (see "get_button").
            download_button.opacity = 1 if picked else 0.5
            # Only the dialog: redrawing the whole page behind it took about a second.
            if dialog.page:
                dialog.update()

        def answer(download):
            page.close(dialog)
            if download and get_ticked():
                self.download_rows(storage.get_download_order(get_ticked()))

        def get_size_text(row):
            if not storage.is_to_download(row):
                return "Installed" if row.status == storage.RUNNING else "Downloaded"
            return format_size(row.download_size) if row.download_size else "Start it"

        table, get_ticked = get_ticked_table(
            rows,
            lambda row: [
                ft.Text(row.name),
                ft.Text(row.used_for, color=muted, size=12),
                ft.Text(
                    get_size_text(row),
                    color=None if storage.is_to_download(row) else muted,
                    no_wrap=True,
                ),
            ],
            show_ticked,
            link,
            get_locked=lambda row: None if storage.is_to_download(row) else True,
        )
        note = ft.Text(get_note(to_download), color=muted, size=13)
        download_button = ft.ElevatedButton(
            style=Nord.button_style("primary"),
            text=get_button_text(to_download),
            on_click=lambda e: answer(True),
            disabled=not to_download,
            opacity=1 if to_download else 0.5,
        )

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(
                "Download everything Panelyze needs?",
                size=18,
                weight=ft.FontWeight.BOLD,
            ),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.ALWAYS,  # Its scrollbar always shows: the last rows (Ollama, the GPU PyTorch) are often below the bottom.
                width=560,
                spacing=10,
                controls=[
                    ft.Text(
                        "Otherwise each AI model is downloaded the first time a tab needs it, so there's a wait at each tab. "
                        "In one go, you wait once, and everything then works, even offline (except the translators online)."
                    ),
                    table,
                    note,
                ],
            ),
            actions=[
                ft.TextButton(
                    "Cancel" if to_download else "Close",
                    on_click=lambda e: answer(False),
                    style=ft.ButtonStyle(
                        color=Nord.TEXT_BRIGHT,
                        shape=Nord.SQUARE,
                        side=Nord.get_focus_border(),
                    ),
                ),
                download_button,
            ],
        )
        page.open(dialog)

    def confirm_delete_gpu_pytorch(self, row):
        """
        Windows can't delete the GPU PyTorch while Panelyze uses it: Panelyze restarts by itself to delete it as it starts again (as after downloading it).
        """
        page = self.parent_gui.page
        bold = ft.TextStyle(weight=ft.FontWeight.BOLD)
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(
                "Delete the GPU PyTorch?", size=18, weight=ft.FontWeight.BOLD
            ),
            content=ft.Text(
                spans=[
                    ft.TextSpan("This deletes "),
                    ft.TextSpan(row.name, bold),
                    ft.TextSpan(
                        f" ({self.get_size_text(row)})",
                        ft.TextStyle(color=Nord.TEXT_MUTED),
                    ),
                    ft.TextSpan(
                        ". Windows can't delete it while Panelyze uses it, so Panelyze restarts by itself to delete it (a few seconds). "
                        "After that, the AI models run on the CPU (slower). Download gets it back."
                    ),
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
                get_button(
                    "Delete and restart",
                    None,
                    lambda e: self.delete([row], dialog, restart=True),
                    kind="danger",
                ),
            ],
        )
        page.open(dialog)

    def confirm_delete_all(self):
        """
        Delete every tool's saved files at once, after saying which folders and how much. A folder picked in a tab is left alone, as on its own row.
        """
        rows = self.get_deletable_saved_files_rows()
        bold = ft.TextStyle(weight=ft.FontWeight.BOLD, color=Nord.TEXT_BRIGHT)
        gray = ft.TextStyle(color=Nord.TEXT_MUTED)
        message = [ft.TextSpan("This deletes everything in these folders:\n")]
        for row in rows:
            message += [
                ft.TextSpan("• "),
                ft.TextSpan(row.name, bold),
                ft.TextSpan(f" ({self.get_size_text(row)})\n", gray),
            ]
        message += [
            ft.TextSpan("All together: "),
            ft.TextSpan(
                format_size(sum(self.sizes.get(row.name, 0) for row in rows))
                if self.sizes
                else CALCULATING_TEXT,
                bold,
            ),
            ft.TextSpan(". This can't be undone."),
        ]
        self.ask_to_delete(rows, "Delete all saved files?", message)

    def get_deletable_saved_files_rows(self):
        return [
            row
            for row in self.saved_files_rows
            if row.can_delete and os.path.isdir(row.folder_to_open)
        ]

    def confirm_delete_all_models(self):
        """
        "Delete everything": every model Panelyze downloaded, GPU PyTorch included, each ticked to start with (as in "Download everything"), how big the ticked ones are, and Delete or Cancel. Download everything's models that aren't there show too, with a box that's off, so the list is always the whole set.
        """
        page = self.parent_gui.page
        rows = self.get_deletable_model_rows()
        by_name = {row.name: row for row in rows}
        # Download everything's list (Storage can't list Ollama's models while Ollama isn't there), each one Storage can delete in its place, then any other model downloaded. Ollama last: its models are uninstalled through it first.
        everything = storage.get_everything_rows(with_downloaded=True)[0]
        used_for = {row.name: row.used_for for row in everything}
        all_rows = sorted(
            [by_name.get(row.name, row) for row in everything]
            + [row for row in rows if row.name not in used_for],
            key=lambda row: row.status == storage.RUNNING,
        )
        deletable = {id(row) for row in rows}
        muted = Nord.TEXT_MUTED

        sizes = dict(self.sizes or {})

        def get_size(picked):
            return format_size(sum(sizes.get(row.name, 0) for row in picked))

        def get_job_name():
            picked = get_ticked()
            return picked[0].name if len(picked) == 1 else f"{len(picked)} models"

        def has_gpu_pytorch(picked):
            return any(row.download is storage.download_gpu_pytorch for row in picked)

        def get_note(picked):
            return (
                f"All together: {get_size(picked)}. Each is downloaded again the next time it's needed, or with Download everything."
                + (
                    " Windows can't delete the GPU PyTorch while Panelyze uses it, so Panelyze restarts by itself at the end to delete it."
                    if has_gpu_pytorch(picked)
                    else ""
                )
                + (
                    " Ollama's own uninstaller opens for Ollama."
                    if any(row.status == storage.RUNNING for row in picked)
                    else ""
                )
            )

        def show_ticked(picked):
            note.value = get_note(picked)
            delete_button.text = get_ticked_button_text(
                "Delete", picked, rows, get_size(picked)
            )
            delete_button.disabled = not picked
            delete_button.opacity = 1 if picked else 0.5
            # Only the dialog: redrawing the whole page behind it took about a second.
            if dialog.page:
                dialog.update()

        # What isn't there says so under its name (a narrow window has no room on the right for it).
        def get_group_text(row):
            # What it's for, as in Download everything.
            text = used_for.get(row.name, row.group)
            if id(row) in deletable:
                return text
            if row.status in (storage.DOWNLOADED, storage.RUNNING):
                return f"{text} · Can't be deleted here"
            missing = "Not installed" if row.name == "Ollama" else "Not downloaded"
            return f"{text} · {missing}"

        table, get_ticked = get_ticked_table(
            all_rows,
            lambda row: [
                ft.Text(row.name),
                # Its heading in Storage.
                ft.Text(get_group_text(row), color=muted, size=12),
                ft.Text(
                    self.get_size_text(row) if id(row) in deletable else "–",
                    color=muted,
                    no_wrap=True,
                ),
            ],
            show_ticked,
            get_locked=lambda row: None if id(row) in deletable else False,
        )
        note = ft.Text(color=muted, size=13)
        delete_button = get_button(
            "",
            None,
            # With the GPU PyTorch, Panelyze restarts at the end, as after downloading it: it's deleted as Panelyze starts again.
            lambda e: self.delete(
                get_ticked(),
                dialog,
                restart=has_gpu_pytorch(get_ticked()),
                name=get_job_name(),
            ),
            kind="danger",
        )
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(
                "Delete everything downloaded?", size=18, weight=ft.FontWeight.BOLD
            ),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.ALWAYS,  # Its scrollbar always shows, so rows below the bottom aren't missed.
                width=480,
                spacing=10,
                controls=[table, note],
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
                delete_button,
            ],
        )
        show_ticked(rows)
        page.open(dialog)

    def get_deletable_model_rows(self):
        """
        Every model Panelyze downloaded that can be deleted, and Ollama itself (through its own uninstaller), last: its models are uninstalled through it first. Not an Ollama model downloaded outside Panelyze (only Panelyze's suggested ones have a download size).
        """
        rows = [
            row
            for row in self.model_rows
            if row.can_delete
            and (
                row.status == storage.RUNNING
                or not (row.delete and not row.download_size)
            )
        ]
        return sorted(rows, key=lambda row: row.status == storage.RUNNING)

    def ask_to_delete(self, rows, title, message, button_text="Delete"):
        page = self.parent_gui.page
        dialog = ft.AlertDialog(
            modal=True,
            # The name is in the message, in bold, so the title doesn't repeat it in a big font.
            title=ft.Text(title, size=18, weight=ft.FontWeight.BOLD),
            content=ft.Text(spans=message),
            actions=[
                # Plain text for the safe choice, and the filled red button for the one that deletes, as most dialogs do.
                ft.TextButton(
                    "Cancel",
                    on_click=lambda e: page.close(dialog),
                    style=ft.ButtonStyle(
                        color=Nord.TEXT_BRIGHT,
                        shape=Nord.SQUARE,
                        side=Nord.get_focus_border(),
                    ),
                ),
                get_button(
                    button_text,
                    None,
                    lambda e: self.delete(rows, dialog),
                    kind="danger",
                ),
            ],
        )
        page.open(dialog)

    def delete(self, rows, dialog, restart=False, name=None):
        self.parent_gui.page.close(dialog)
        name = name or (rows[0].name if len(rows) == 1 else "all saved files")
        # Deleting runs like a job, so no job can start in the middle of it (e.g. an upscale using the models being deleted). It also says so if a job started since the dialog was opened.
        if not self.parent_gui.try_to_start_job(f"Delete {name}"):
            return
        failed = False
        try:
            # One that fails doesn't stop the others (e.g. "Delete everything" with an Ollama model that's in use).
            for row in rows:
                try:
                    if row.status == storage.RUNNING:
                        row.delete()
                        print("Ollama's uninstaller is open.")
                        self.refresh_when_ollama_is_gone()
                    elif row.delete:
                        row.delete()
                        print(f"Uninstalled {row.name} from Ollama.")
                    else:
                        storage.delete_paths(row)
                        print(f"Deleted {row.name}: {', '.join(row.paths)}")
                # Ollama says why it couldn't uninstall a model as a RuntimeError ("delete_ollama_model").
                except (OSError, RuntimeError) as error:
                    failed = True
                    self.parent_gui.terminal_output.update_terminal_with_error_message(
                        f"ERROR: Couldn't {'uninstall' if row.delete else 'delete all of'} {row.name} ({error})."
                    )
        finally:
            self.parent_gui.set_job_running(False)
            self.refresh_everywhere()
        # "Delete and restart": the GPU PyTorch goes as Panelyze starts again (only once its marker is written, so not after a failed Delete). Not after an error either, so it can be read.
        if restart and not failed and os.path.exists(gpu_detection.get_remove_marker()):
            self.parent_gui.restart()

    def refresh_when_ollama_is_gone(self, seconds=600, every=2):
        """
        Ollama's uninstaller runs on its own (see "open_ollama_uninstaller"): Storage and Translate's settings are brought up to date once it has removed Ollama. Nothing happens if it's cancelled.
        """
        from panelyze.ollama_setup import is_ollama_installed

        def wait():
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                time.sleep(every)
                if not is_ollama_installed():
                    self.refresh_everywhere()
                    return

        threading.Thread(target=wait, daemon=True).start()

    def refresh_translate_settings(self):
        """
        Translate's settings list Ollama's models too ("Manage Ollama models", and the Model list), so they're brought up to date after one is downloaded or uninstalled here.
        """
        translate_view = getattr(self.parent_gui, "TranslateView", None)
        if not translate_view:
            return
        settings = (
            translate_view.pick_input_output_directories_container.settings_container
        )
        # Nothing of Ollama's is shown for the other translators (and filling their list asks their service).
        if settings.get_engine() != "ollama":
            return
        settings.fill_model_dropdown()
        # Only when it's on a page: updating a control that isn't fails.
        if settings.page:
            settings.update()
            settings.refresh_manage_models_if_open()

    def refresh_everywhere(self):
        """
        Storage and Translate's settings, once a delete or download is done. Logged, not raised: Flet sometimes fails to redraw ("AssertionError" in "build_update_commands", 2026-12-07), and that stopped "Delete and restart" and the GPU PyTorch's download from restarting Panelyze.
        """
        try:
            # What was deleted or downloaded changed: its old row and size aren't shown while they're found again (a deleted model's Delete button would still work).
            self.model_rows = []
            self.sizes = None
            self.refresh()
            self.refresh_translate_settings()
        except Exception:
            write_to_log_file_only(traceback.format_exc())

    def download(self, row):
        """
        Download a model now instead of the first time it's needed. It runs like any other job: one at a time, with its progress in the Status view.
        """
        self.download_rows([row])

    def download_rows(self, rows):
        """
        Download the rows one after the other, as one job ("Download everything" when there's more than one). Status's Cancel stops it: the one downloading is cancelled when it can be (Ollama's, the GPU PyTorch), otherwise it stops once that one is done. One that fails stops it too; what's downloaded is kept, so running it again carries on.
        """
        rows = [row for row in rows if row.download]
        if not rows:
            return
        if not self.parent_gui.try_to_start_job(
            f"Download {rows[0].name}" if len(rows) == 1 else "Download everything"
        ):
            return
        terminal_output = self.parent_gui.terminal_output
        restart = False
        stop = threading.Event()

        def cancel(row):
            stop.set()
            if row.cancel:
                row.cancel()

        try:
            for number, row in enumerate(rows, 1):
                if stop.is_set():
                    break
                result = self.download_row(
                    row,
                    f" ({number} of {len(rows)})" if len(rows) > 1 else "",
                    lambda row=row: cancel(row),
                    can_cancel=bool(row.cancel or len(rows) > 1),
                )
                if result is False:
                    break
                if stop.is_set() and number < len(rows):
                    terminal_output.hide_loading_text(
                        f"Downloaded {row.name}, then stopped: the rest isn't downloaded.",
                        success=False,
                        cancelled=True,
                    )
                    break
                # Even when Cancel was clicked just as it finished: it's downloaded (it comes last), and Status already says it restarts.
                restart = restart or row.download is storage.download_gpu_pytorch
        except Exception as error:
            # The full details go in the log file. The app shows a short message.
            write_to_log_file_only(traceback.format_exc())
            terminal_output.hide_loading_text("Failed.", success=False)
            terminal_output.update_terminal_with_error_message(
                f"ERROR: {get_error_text(error)}"
            )
        finally:
            self.downloading_row = None
            self.parent_gui.set_job_running(False)
            self.refresh_everywhere()
        # Only used once Panelyze starts again (a running app can't swap the PyTorch it has loaded). Downloading it was the choice to use it, so Panelyze restarts by itself.
        if restart:
            self.parent_gui.restart()

    def download_row(self, row, count_text, cancel, can_cancel):
        """
        One row's download, shown in Status ("Downloading LaMa... (2 of 8)"). Returns False when it was cancelled.
        """
        terminal_output = self.parent_gui.terminal_output
        # Turns the Download and Delete buttons off while it runs, and shows its Cancel button (Ollama's models).
        self.downloading_row = row
        self.render()
        terminal_output.show_loading_text(
            (
                "Starting Ollama..."
                if self.get_download_text(row) == "Start Ollama"
                else f"Downloading {row.name}..."
            )
            + count_text
        )
        # The download is this job itself, so it isn't shown again as a step of its own.
        terminal_output.progress_panel.shows_extra_stages = False
        # Status has its Cancel too: the download may have been started from another tab (the GPU PyTorch's question or link, or "Download everything").
        if can_cancel:
            terminal_output.progress_panel.show_cancel(cancel)
        result = row.download()
        if result is False:
            terminal_output.hide_loading_text(
                # Ollama's installer is deleted when cancelled; a model's download is kept. A cancelled GPU PyTorch is deleted (pip can't carry on).
                "Cancelled."
                if row.status == storage.NOT_RUNNING
                else "Download cancelled."
                if row.download is storage.download_gpu_pytorch
                else "Download cancelled. What was downloaded is kept, so downloading it again carries on.",
                success=False,
                cancelled=True,
            )
        elif row.status == storage.NOT_RUNNING:
            terminal_output.hide_loading_text("Ollama is running.")
        elif row.download is storage.download_gpu_pytorch:
            terminal_output.hide_loading_text(
                f"Downloaded {row.name}. Restarting Panelyze to use it..."
            )
        else:
            terminal_output.hide_loading_text(f"Downloaded {row.name}.")
        return result
