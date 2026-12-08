import base64
from collections.abc import Callable
import os
import platform
import threading
import flet as ft
from panelyze.gui_classes import Nord
from panelyze.utils import (
    get_input_preview,
    get_page_size,
    get_preview_image,
    get_preview_tile_ratio,
    get_unreadable_images,
    get_unreadable_reason,
    open_directory,
    pluralize,
)

# How many images are shown. Enough to tell it's the right input: the rest are a click away in Finder.
PAGE_COUNT = 5
# Every tile is this tall, and as wide as the images' shape makes it (see "get_preview_tile_ratio").
TILE_HEIGHT = 120
# Why images can't be read, on their tiles and in the warning under the row (see "get_unreadable_reason"). The warning says what to do about it.
UNREADABLE_TILE_TEXTS = {
    "heic": "HEIC photo",
    "empty": "Empty file",
    "damaged": "Can't be read",
}
UNREADABLE_WARNINGS = {
    "heic": (
        "{names} is a HEIC photo (an iPhone format Panelyze can't read, whatever the file's name says). Convert it to PNG or JPEG to include it",
        "{names} are HEIC photos (an iPhone format Panelyze can't read, whatever the file's name says). Convert them to PNG or JPEG to include them",
    ),
    "empty": ("{names} is empty", "{names} are empty"),
    "damaged": (
        "{names} is damaged or not really an image",
        "{names} are damaged or not really images",
    ),
}
# What opening a folder is called, like the computer's own file manager.
OPEN_FOLDER_TOOLTIP = {
    "Darwin": "Open in Finder",
    "Windows": "Open in File Explorer",
}.get(platform.system(), "Open the folder")


def get_unreadable_warning(paths):
    """
    The line under the row for images that can't be read, with why: "17 images can't be read, so the job will skip them. IMG_1249.png, IMG_1250.png, IMG_1252.png and 14 more are HEIC photos (...). Convert them to PNG or JPEG to include them."
    """
    by_reason = {}
    for path in paths:
        by_reason.setdefault(get_unreadable_reason(path), []).append(
            os.path.basename(path)
        )
    sentences = []
    for reason, names in by_reason.items():
        listed = ", ".join(names[:3]) + (
            f" and {len(names) - 3:,} more" if len(names) > 3 else ""
        )
        one, several = UNREADABLE_WARNINGS[reason]
        sentences.append((one if len(names) == 1 else several).format(names=listed))
    skipped = "it" if len(paths) == 1 else "them"
    return f"{pluralize(len(paths), 'image')} can't be read, so the job will skip {skipped}. {'. '.join(sentences)}."


class InputPreviewRow(ft.Column):
    """
    Small thumbnails of a picked input's first images, in a row under its name (see "get_input_preview"), then cards for the rest ("+25 images", "+3 folders") that open them in Finder. Under the row, a warning when some images can't be read. The row scrolls sideways, so it fits a narrow window too. The small copies are made in the background, so the tab never waits for them: each tile fills in when its copy is ready.
    """

    def __init__(self, tile_color=Nord.BACKGROUND):
        super().__init__(spacing=4, visible=False)
        # A little darker than what the row is on, so an image with bars around it (a wide panel, a screenshot) still looks like an even tile.
        self.tile_color = tile_color
        # The first folder's name, when it's a folder inside the picked one.
        self.label_text = ft.Text("", color=Nord.TEXT_MUTED, size=12)
        self.tiles_row = ft.Row(spacing=6, scroll=ft.ScrollMode.AUTO)
        # Images that can't be read stop a job when it gets to them, so it's said before it runs.
        self.warning_text = ft.Text("", color=Nord.YELLOW, size=12, visible=False)
        self.controls = [self.label_text, self.tiles_row, self.warning_text]
        self.pages = []
        # The folder the images shown are in, opened by "+25 images"; the picked folder (or the folder picked comic files are in), opened by "+3 folders"; and whether several folders were picked one by one. Then "+3 folders" calls "on_show_folders" instead (they can be anywhere, so the input box lists them).
        self.folder = ""
        self.input_directory = ""
        self.has_several_folders = False
        self.on_show_folders: Callable[[], None] | None = None
        # Each input shown gets a new number, so what's still loading for the one before is dropped. The number is checked and the row changed under "lock", so an older input can never change the row after a newer one is shown.
        self.shown_number = 0
        self.lock = threading.Lock()
        self.loading_thread = None

    def show(self, input_directory="", image_paths=(), comic_paths=(), only_folders=()):
        """
        Show the thumbnails of a picked folder (or of "only_folders" inside it), images or comic files. "input_directory" is also the folder that picked images or comic files are in.
        """
        # The last input's thumbnails go at once, so they're never shown under the new input's name.
        self.clear()
        self.loading_thread = threading.Thread(
            target=self.load,
            args=(
                self.shown_number,
                input_directory,
                image_paths,
                comic_paths,
                only_folders,
            ),
            daemon=True,
            name="input-preview",
        )
        self.loading_thread.start()

    def clear(self):
        with self.lock:
            self.shown_number += 1
            self.visible = False
            self.warning_text.visible = False
            self.tiles_row.controls = []
        self.try_update(self)

    def load(
        self, shown_number, input_directory, image_paths, comic_paths, only_folders
    ):
        pages, label, more_text = get_input_preview(
            input_directory, image_paths, comic_paths, only_folders
        )
        shown_pages = pages[:PAGE_COUNT]
        # Every tile has the same shape, from the images shown.
        width = round(
            TILE_HEIGHT
            * get_preview_tile_ratio([get_page_size(page) for page in shown_pages])
        )
        tiles = [self.get_tile(width) for _ in shown_pages]
        with self.lock:
            if shown_number != self.shown_number:
                return
            self.pages = pages
            self.input_directory = input_directory
            self.has_several_folders = bool(only_folders)
            self.folder = (
                os.path.dirname(pages[0])
                if pages and isinstance(pages[0], str)
                else input_directory
            )
            self.label_text.value = label
            self.label_text.visible = bool(label)
            self.tiles_row.controls = tiles + self.get_cards(
                len(pages) - len(shown_pages), more_text, width
            )
            self.visible = bool(pages)
        self.try_update(self)

        for tile, page in zip(tiles, shown_pages):
            image_bytes = get_preview_image(page)
            if shown_number != self.shown_number:
                return
            tile.content = (
                ft.Image(
                    src_base64=base64.b64encode(image_bytes).decode(),
                    fit=ft.ImageFit.CONTAIN,
                )
                if image_bytes
                else self.get_unreadable_content(
                    get_unreadable_reason(page) if isinstance(page, str) else "damaged"
                )
            )
            self.try_update(tile)

        # All of them, not just the ones shown, as the job opens them all. (A comic file's pages are only checked when it's opened.)
        if image_paths:
            unreadable = [path for path in image_paths if get_page_size(path) is None]
        elif comic_paths:
            unreadable = []
        else:
            unreadable = get_unreadable_images(input_directory, only_folders)
        with self.lock:
            if shown_number != self.shown_number or not unreadable:
                return
            self.warning_text.value = get_unreadable_warning(unreadable)
            self.warning_text.visible = True
        self.try_update(self.warning_text)

    def get_cards(self, hidden_count, more_text, width):
        """
        The cards after the images, the same size as a tile: the images not shown, then what else the job runs on.
        """
        cards = []
        if hidden_count:
            cards.append(
                self.get_card(
                    f"+{hidden_count:,}",
                    pluralize(hidden_count, "image").split(" ", 1)[1],
                    width,
                    OPEN_FOLDER_TOOLTIP,
                    on_click=lambda e: open_directory(self.folder),
                )
            )
        if more_text:
            count, what = more_text.split(" ", 1)
            cards.append(
                self.get_card(
                    count,
                    what,
                    width,
                    "Show the folders"
                    if self.has_several_folders
                    else OPEN_FOLDER_TOOLTIP,
                    on_click=self.show_more,
                )
            )
        return cards

    def show_more(self, e):
        """
        The "+3 folders" or "+2 comic files" card: the folder they're in, or the list of several folders picked one by one.
        """
        if self.has_several_folders and self.on_show_folders:
            self.on_show_folders()
        else:
            open_directory(self.input_directory)

    def get_tile(self, width):
        return ft.Container(
            width=width,
            height=TILE_HEIGHT,
            bgcolor=self.tile_color,
            alignment=ft.alignment.center,
        )

    def get_unreadable_content(self, reason):
        # Said on its tile, as the job can't open it either.
        return ft.Column(
            controls=[
                ft.Icon(ft.Icons.BROKEN_IMAGE_OUTLINED, color=Nord.YELLOW),
                ft.Text(
                    UNREADABLE_TILE_TEXTS[reason],
                    color=Nord.YELLOW,
                    size=11,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=4,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def get_card(self, count, what, width, tooltip, on_click):
        card = self.get_tile(width)
        card.padding = 4
        card.border = ft.border.all(1, Nord.BLUE)
        card.on_click = on_click
        card.tooltip = Nord.tooltip(tooltip)
        # What the card counts, with the same icon as its button above ("Pick Input Image(s)", "Pick Comic File(s)").
        icon = (
            ft.Icons.MENU_BOOK
            if what.startswith("comic file")
            else ft.Icons.FOLDER
            if what.startswith("folder")
            else ft.Icons.IMAGE
        )
        card.content = ft.Column(
            controls=[
                ft.Text(
                    count, color=Nord.TEXT_BRIGHT, size=16, weight=ft.FontWeight.BOLD
                ),
                # The icon next to the word. On a narrow tile (e.g. webtoon strips) it goes above it instead.
                ft.Row(
                    controls=[
                        ft.Icon(icon, color=Nord.ACCENT, size=14),
                        ft.Text(
                            what,
                            color=Nord.ACCENT,
                            size=12,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    spacing=3,
                    wrap=True,
                    run_spacing=2,
                    alignment=ft.MainAxisAlignment.CENTER,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=2,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return card

    def try_update(self, control):
        # The tab might not be on screen (an earlier tab can fill in its input). It shows what's set here when it's opened.
        try:
            control.update()
        except Exception:
            pass
