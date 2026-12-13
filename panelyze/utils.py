from collections.abc import Callable
import contextlib
import errno
from functools import wraps
import hashlib
import io
import json
from xml.etree import ElementTree
import re
import tempfile
import shutil
import time
import subprocess
import sys
import os
import platform
import threading
from types import SimpleNamespace
import zipfile
import flet as ft
import math
from dotenv import load_dotenv
from panelyze.default_settings import APP_DATA_FOLDER

# Passed to programs the app starts (waifu2x, tar.exe, the downloaders), so on Windows each one doesn't flash a black console window. 0 (nothing) elsewhere.
NO_CONSOLE_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Newer versions of Hugging Face's "transformers" also download a converted copy of a model ("model.safetensors", made by Hugging Face) next to the one Panelyze asks for, in the background. Panelyze never uses it, and it doubles the download (2 GB more for Magi). This is the library's own switch to turn that off, for every model (Magi, the emotion model, and any later one). Set here because every part of the app imports this file first.
os.environ.setdefault("DISABLE_SAFETENSORS_CONVERSION", "true")


def open_directory(path):
    if platform.system() == "Darwin":  # macOS
        subprocess.run(["open", path])
    elif platform.system() == "Windows":  # Windows
        os.startfile(path)  # pyright: ignore[reportAttributeAccessIssue]
    elif platform.system() == "Linux":  # Linux
        subprocess.run(["xdg-open", path])
    else:
        raise OSError(f"Unsupported operating system: {platform.system()}")


def reveal_in_file_manager(path):
    """
    Opens the folder "path" is in, with it selected (Finder or File Explorer).
    """
    if platform.system() == "Darwin":
        subprocess.run(["open", "-R", path])
    elif platform.system() == "Windows":
        # One string, with quotes only around the path: given as a list, Python puts quotes around all of "/select,..." when the path has a space (e.g. "Slam Dunk.zip"), and File Explorer then opens Documents instead.
        subprocess.run(f'explorer /select,"{os.path.normpath(path)}"')
    else:
        open_directory(os.path.dirname(path))


def pick_folders_on_windows():
    """
    Windows' own folder picker, set to let several folders be picked at once (Ctrl- or Shift-click), which Flet's can't. Returns the paths picked ([] for Cancel). Raises an error if it can't be opened, so Flet's one-folder picker is used instead (see "open_picker").

    It's opened through "ctypes" (no extra package): "IFileOpenDialog" with "FOS_PICKFOLDERS | FOS_ALLOWMULTISELECT". COM is set up in its own thread, so it doesn't matter how Flet's thread set it up.
    """
    import uuid

    import ctypes as ctypes_module

    # Only on Windows: looked up by name, so the code can still be checked on a Mac.
    windows_only = vars(ctypes_module)
    windll = windows_only["windll"]
    winfunctype = windows_only["WINFUNCTYPE"]
    hresult = windows_only["HRESULT"]
    c_void_p = ctypes_module.c_void_p

    class GUID(ctypes_module.Structure):
        _fields_ = [
            ("Data1", ctypes_module.c_ulong),
            ("Data2", ctypes_module.c_ushort),
            ("Data3", ctypes_module.c_ushort),
            ("Data4", ctypes_module.c_ubyte * 8),
        ]

    def get_guid(text):
        return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

    def get_method(com_object, index, *argument_types):
        # A COM object's methods are in a table at its start, in the order they're declared.
        table = ctypes_module.cast(
            com_object, ctypes_module.POINTER(ctypes_module.POINTER(c_void_p))
        ).contents
        method = winfunctype(hresult, c_void_p, *argument_types)(table[index])
        return lambda *arguments: method(com_object, *arguments)

    # Where each method is in the table (from Windows' shobjidl.h).
    release, show, set_options, get_options, get_results = 2, 3, 9, 10, 27
    get_count, get_item_at, get_display_name = 7, 8, 5
    pick_folders, allow_several, file_system_only = 0x20, 0x200, 0x40
    file_system_path = ctypes_module.c_int(0x80058000 - 0x100000000)
    cancelled = 0x800704C7 - 0x100000000

    result = {}

    def run():
        ole32 = windll.ole32
        # Apartment-threaded, as dialogs need.
        ole32.CoInitializeEx(None, 2)
        dialog = c_void_p()
        try:
            ole32.CoCreateInstance(
                ctypes_module.byref(get_guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")),
                None,
                1,
                ctypes_module.byref(get_guid("D57C7288-D4AD-4768-BE02-9D969532D960")),
                ctypes_module.byref(dialog),
            )
            if not dialog.value:
                raise OSError("Couldn't make Windows' folder picker.")
            options = ctypes_module.c_uint()
            get_method(dialog, get_options, c_void_p)(ctypes_module.byref(options))
            get_method(dialog, set_options, ctypes_module.c_uint)(
                options.value | pick_folders | allow_several | file_system_only
            )
            try:
                # On top of the app's window (the one that's in front when its button is clicked).
                get_method(dialog, show, c_void_p)(windll.user32.GetForegroundWindow())
            except OSError as error:
                if getattr(error, "winerror", None) == cancelled:
                    result["paths"] = []
                    return
                raise
            items = c_void_p()
            get_method(dialog, get_results, c_void_p)(ctypes_module.byref(items))
            count = ctypes_module.c_uint()
            get_method(items, get_count, c_void_p)(ctypes_module.byref(count))
            paths = []
            for number in range(count.value):
                item = c_void_p()
                get_method(items, get_item_at, ctypes_module.c_uint, c_void_p)(
                    number, ctypes_module.byref(item)
                )
                name = ctypes_module.c_wchar_p()
                get_method(item, get_display_name, ctypes_module.c_int, c_void_p)(
                    file_system_path, ctypes_module.byref(name)
                )
                if name.value:
                    paths.append(name.value)
                ole32.CoTaskMemFree(name)
                get_method(item, release)()
            get_method(items, release)()
            result["paths"] = paths
        except Exception as error:
            result["error"] = error
        finally:
            if dialog.value:
                get_method(dialog, release)()
            ole32.CoUninitialize()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join()
    if "error" in result:
        raise result["error"]
    return result.get("paths", [])


def open_picker(picker, extensions=None, several_folders=False):
    """
    Opens a Flet picker: a folder picker, or a file picker for files with one of "extensions". On a Mac it's the Mac's own instead (Flet 0.28's doesn't open there), and what's picked goes to the picker's "on_result" like Flet's result does. With "several_folders", the Mac's folder picker lets several be picked at once (⌘- or ⇧-click), given as the result's "paths" too ("path" is the first). On Windows it's Windows' own picker then (see "pick_folders_on_windows"), as Flet's only picks one; Flet's is still used if it can't open.
    """
    if platform.system() != "Darwin":
        if extensions is None and several_folders and platform.system() == "Windows":
            try:
                paths = [
                    path.rstrip("\\") or path for path in pick_folders_on_windows()
                ]
                picker.on_result(
                    SimpleNamespace(path=paths[0] if paths else None, paths=paths)
                )
                return
            except Exception as error:
                # Not tried on every Windows: if it can't open, Flet's picker still picks one folder.
                print(
                    f"Couldn't open Windows' own folder picker, so it's one folder at a time: {error}"
                )
        if extensions is None:
            picker.get_directory_path()
        else:
            picker.pick_files(
                allow_multiple=True,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[extension.lstrip(".") for extension in extensions],
            )
        return

    if extensions is None:
        choose = (
            "choose folder with multiple selections allowed"
            if several_folders
            else "choose folder"
        )
    else:
        types = ", ".join(f'"{extension.lstrip(".")}"' for extension in extensions)
        choose = f"choose file of type {{{types}}} with multiple selections allowed"
    # One path a line. "choose folder" alone gives one item, not a list, so it's made one.
    script = (
        f"set picked to {choose}\n"
        "if class of picked is not list then set picked to {picked}\n"
        'set paths to ""\n'
        "repeat with picked_item in picked\n"
        "set paths to paths & POSIX path of picked_item & linefeed\n"
        "end repeat\n"
        "return paths"
    )
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    # Cancel makes osascript fail (error -128), and is passed on as nothing picked, like Flet does. A folder's path ends with "/".
    paths = (
        [path.rstrip("/") or "/" for path in result.stdout.split("\n") if path]
        if result.returncode == 0
        else []
    )
    if result.returncode != 0 and "-128" not in result.stderr:
        print(f"ERROR: Couldn't open the Mac's picker: {result.stderr.strip()}")
    if extensions is None:
        event = SimpleNamespace(path=paths[0] if paths else None, paths=paths)
    else:
        event = SimpleNamespace(files=[SimpleNamespace(path=path) for path in paths])
    picker.on_result(event)


def add_line_to_terminal_output_list_view(
    terminal_output_list_view, text, color="white"
):
    # Imported here to avoid a circular import (gui_classes imports utils).
    from panelyze.gui_classes import AppOutput

    # Normally everything goes through "AppOutput" so it's also saved to the log file and shown in the right order.
    if AppOutput.current_app_output:
        AppOutput.current_app_output.add_line(text, color)
    elif terminal_output_list_view:
        line = ft.Text(color=color)
        set_text_with_links(line, text)
        terminal_output_list_view.controls.append(line)
        terminal_output_list_view.update()


# A web link in a line of text. A "." or ")" right after it (the end of the sentence), or a quote or "]" around it, isn't part of it.
WEB_LINK = re.compile(r"https?://[^\s()<>'\"\]]+?(?=[.,;:!?)'\"\]]*(?:\s|$))")


def set_text_with_links(text_control, text):
    """
    Show "text" in "text_control" (an "ft.Text"), with any web link in it (e.g. where a model is downloaded from) clickable: it opens in the browser.
    """
    from panelyze.gui_classes import Nord

    if not WEB_LINK.search(text):
        text_control.value = text
        text_control.spans = None
        return

    spans = []
    position = 0
    for match in WEB_LINK.finditer(text):
        if match.start() > position:
            spans.append(ft.TextSpan(text[position : match.start()]))
        url = match.group()
        link_style = ft.TextStyle(
            color=Nord.ACCENT, decoration=ft.TextDecoration.UNDERLINE
        )
        # "page.launch_url" opens it in the browser (the desktop app's default browser).
        spans.append(
            ft.TextSpan(
                url,
                style=link_style,
                on_click=lambda e, url=url: e.page.launch_url(url),
            )
        )
        position = match.end()
    if position < len(text):
        spans.append(ft.TextSpan(text[position:]))
    text_control.value = None
    text_control.spans = spans


def get_newest_subfolder(directory):
    """
    The folder inside "directory" that was changed most recently, or None if there isn't one. Not its "Comic Files" folder, which holds no images.
    """
    if not os.path.isdir(directory):
        return None

    subfolders = [
        entry.path
        for entry in os.scandir(directory)
        if entry.is_dir()
        and not entry.name.startswith(".")
        and entry.name != COMIC_FILES_FOLDER_NAME
    ]

    return max(subfolders, key=os.path.getmtime, default=None)


def get_last_directory(directory_path):
    return os.path.basename(directory_path.rstrip("/\\"))


# The "Sharpness" choices of the Upscale tab: the longest side (px) each upscaled image is made, like a video's quality (a 4K screen is 3,840 px wide). More pixels in the same space on the screen is what looks sharper.
SHARPNESS_LEVELS = {
    960: "540p",
    1280: "720p",
    1600: "900p",
    1920: "1080p",
    2560: "1440p",
    3840: "4K",
    7680: "8K",
}
# The "Smoothing" setting: how much waifu2x cleans up while it upscales (its "noise level", saved as "noise_level"): how much of a download's blockiness and grain is smoothed away. Higher also smooths away real detail, like the dot shading of black and white manga (compared on One Piece ch. 784 and Shachou ch. 3, 2026-12-02). "Best"'s models smooth by themselves, and it keeps panels already that sharp as they are (spec 53).
SMOOTHING_LEVELS = {-1: "Off", 0: "Light", 1: "Medium", 2: "Strong", 3: "Strongest"}
# A strip (a webtoon) is more than this many times taller than it's wide: its width is what has to be sharp, so it's measured against the short side of the screen (2,160 px for 4K).
STRIP_SIDE_RATIO = 3
# The most the AI upscales an image: waifu2x can't do more than 32x. A tiny image (e.g. a lone sound effect) gets the rest from a plain resize.
MAX_UPSCALE_RATIO = 32
# The AI upscales until the image is at most this much short of its sharpness; a plain resize does the rest. The last AI pass is by far the slowest (4x the pixels of the one before), and stretching a little adds no visible softness.
MAX_LEFT_FOR_RESIZE = 1.5
# The most pixels an upscaled image can have: 16,384 x 16,384 (268 megapixels, the biggest canvas of drawing apps like Procreate). An image has to fit in memory as it's upscaled (about 3 GB at this size), and a 4K page at 32x would be 8.5 billion pixels (about 25 GB).
MAX_UPSCALED_PIXELS = 16_384 * 16_384


class NotEnoughSpace(OSError):
    """
    There isn't enough free space on the computer for something (see "check_free_space").
    """


def get_closest_existing_folder(path):
    """
    "path", or the closest folder above it that's there (e.g. the models folder before the first download). None when even its drive isn't there (e.g. an unplugged USB drive on Windows, whose root is its own parent).
    """
    folder = os.path.abspath(path)
    while not os.path.exists(folder):
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent
    return folder


def get_free_space(path):
    """
    The free bytes on the disk "path" is on, or None when that can't be told (its drive isn't there, or the disk can't be asked).
    """
    folder = get_closest_existing_folder(path)
    if folder is None:
        return None
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def check_free_space(folder, needed_size, what):
    """
    Raise "NotEnoughSpace" (with a message that says how much is needed and free) if the disk "folder" is on has less than "needed_size" bytes free. "folder" doesn't have to exist yet.
    """
    from panelyze.gui_classes.ProgressPanel import format_size

    free_size = get_free_space(folder)
    # When it can't be told, the job just tries (and a full disk still gets a clear message, see "get_error_text").
    if free_size is not None and free_size < needed_size:
        error = NotEnoughSpace(
            f"Not enough space on this computer for {what}: it needs {format_size(needed_size)}, and {format_size(free_size)} is free. Settings → Storage shows what Panelyze keeps, and what can be deleted."
        )
        error.errno = errno.ENOSPC
        raise error


def get_error_text(error):
    """
    The message to show for an error that stopped a job. Running out of disk space (raised by Python as "[Errno 28] No space left on device", sometimes inside another error, like a failed download) gets a clear message instead.
    """
    cause = error
    seen = set()
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if isinstance(cause, NotEnoughSpace):
            return str(cause)
        if getattr(cause, "errno", None) == errno.ENOSPC:
            return "The computer ran out of space while saving. Free up some space (Settings → Storage shows what Panelyze keeps, and what can be deleted), then try again."
        cause = cause.__cause__ or cause.__context__
    return str(error)


def is_strip(width, height, sharpness):
    """
    A strip (a webtoon): more than STRIP_SIDE_RATIO times taller than it's wide, and already taller than "sharpness", so its height says nothing about how sharp it is. A small tall panel, or a wide one, is measured by its longest side like any other image.
    """
    return height > STRIP_SIDE_RATIO * width and height >= int(sharpness)


def get_upscale_ratio(width, height, sharpness):
    """
    How much the AI upscales an image (1, 2, 4, 8, ...: the upscalers make images 2x bigger at a time) for the "Sharpness" setting (e.g. 3840 for 4K, see SHARPNESS_LEVELS).

    The smallest ratio that makes the longest side reach "sharpness" (for a strip: the width reach the short side of that screen, see "is_strip"), or one 2x pass less when the image is then at most MAX_LEFT_FOR_RESIZE short of it (e.g. a 458px panel: 8x is 3,664px, 16x would be 7,328px), as long as it still gets at least one pass. The image is then resized to exactly "sharpness" (see "get_sharpness_size"). An image that's already that sharp isn't upscaled (ratio 1).

    At most MAX_UPSCALE_RATIO, and never more than MAX_UPSCALED_PIXELS (e.g. a very long, thin strip), so one odd image can't stop the whole folder.
    """
    side, target = (
        (width, int(sharpness) * 9 // 16)
        if is_strip(width, height, sharpness)
        else (max(width, height), int(sharpness))
    )
    ratio = 1
    while (
        side * ratio < target
        and ratio < MAX_UPSCALE_RATIO
        and width * height * (ratio * 2) ** 2 <= MAX_UPSCALED_PIXELS
    ):
        ratio *= 2
    if ratio > 2 and target / (side * ratio // 2) <= MAX_LEFT_FOR_RESIZE:
        ratio //= 2
    return ratio


def get_sharpness_size(width, height, sharpness):
    """
    The size to resize an image to after it's upscaled ("width" and "height" are the original's), so its longest side is exactly "sharpness" (it keeps its shape). A strip's width is what has to be sharp instead (see "is_strip"), so every strip of a chapter gets the same width.

    Never more than MAX_UPSCALED_PIXELS: a very long strip at 8K (e.g. 690 x 22,400 px) can only be about 2,870 px wide, not 4,320.
    """
    side, target = (
        (width, int(sharpness) * 9 // 16)
        if is_strip(width, height, sharpness)
        else (max(width, height), int(sharpness))
    )
    scale = min(target / side, (MAX_UPSCALED_PIXELS / (width * height)) ** 0.5)
    return (max(1, round(width * scale)), max(1, round(height * scale)))


# The quality upscaled images are saved as WebP at: it looks the same as the exact image (also on screentone and faces), while 5-8x smaller than the lossless WebP waifu2x makes. Measured in specs/08-smaller-files.md.
WEBP_QUALITY = 85


def save_image(image, path):
    """
    Save an upscaled image: WebP at WEBP_QUALITY, PNG (for images too big for WebP) as it is.
    """
    if path.lower().endswith(".webp"):
        image.save(path, quality=WEBP_QUALITY)
    else:
        image.save(path)


def copy_picked_images_to_folder(image_paths):
    """
    When individual images are picked instead of a folder, copy them into a new temporary folder so every tool can process them exactly like a picked folder.

    The folder is named after the images (e.g. "Ch 1 - page_05" or "Ch 1 - 3 images"), so their output goes into its own folder and never overwrites the output of the whole chapter. Delete the returned folder's parent when done.
    """
    parent_folder_name = get_last_directory(os.path.dirname(image_paths[0]))

    if len(image_paths) == 1:
        image_name = os.path.splitext(os.path.basename(image_paths[0]))[0]
        # Windows drops a space or dot at the end of a folder name ("page .png"), and then can't find the files inside it.
        folder_name = f"{parent_folder_name} - {image_name}".rstrip(" .")
    else:
        folder_name = f"{parent_folder_name} - {len(image_paths)} images"

    picked_images_folder = os.path.join(
        tempfile.mkdtemp(prefix="panelyze-"), folder_name
    )
    os.makedirs(picked_images_folder)

    for image_path in image_paths:
        shutil.copy2(image_path, picked_images_folder)

    return picked_images_folder


# Comic files that can be picked as input. .cbz, .zip and .epub are zip files with the pages inside, and .cbr is a RAR file.
COMIC_FILE_EXTENSIONS = (".cbz", ".zip", ".epub", ".cbr", ".pdf")

# How sharp PDF pages are rendered (most comic PDFs are made for about 150-300 DPI).
PDF_RENDER_DPI = 200


def is_comic_file(file_name):
    return file_name.lower().endswith(COMIC_FILE_EXTENSIONS)


def pluralize(count, word):
    # With commas in the thousands, like the Status view: "5,497 pages".
    return f"{count:,} {word}" if count == 1 else f"{count:,} {word}s"


def count_comic_file_pages(comic_path):
    """
    The number of pages in a comic file, or None when that can't be told cheaply (.cbr files are RAR files, which are only opened when they're processed).
    """
    try:
        if comic_path.lower().endswith(".pdf"):
            import pypdfium2

            pdf = pypdfium2.PdfDocument(comic_path)
            try:
                return len(pdf)
            finally:
                pdf.close()

        if comic_path.lower().endswith(".cbr"):
            return None

        with zipfile.ZipFile(comic_path) as comic_file:
            return sum(1 for name in comic_file.namelist() if is_comic_page_entry(name))
    except Exception:
        return None


def is_comic_page_entry(name):
    """
    A page inside a comic file ("name" is its path inside it), not a folder or the Mac's "__MACOSX" copies.
    """
    return not name.startswith("__MACOSX/") and is_comic_page_file(
        os.path.basename(name)
    )


def get_comic_page_order(name):
    # Pages inside a comic file are in natural order of their paths.
    return [natural_sort_key(part) for part in name.split("/")]


def get_input_summary(
    input_directory="", image_paths=(), comic_paths=(), only_folders=()
):
    """
    A short description of what was picked, shown under it: "3 folders · 87 images", "12 images", or a warning when a folder has no images. "Images" and "folders", not "pages" and "chapters": they can be panels, screenshots or anything else. "only_folders": see "get_image_folders".
    """
    if image_paths:
        return pluralize(len(image_paths), "image")

    if comic_paths:
        summary = pluralize(len(comic_paths), "comic file")
        page_counts = [count_comic_file_pages(comic_path) for comic_path in comic_paths]
        if None not in page_counts:
            summary += (
                f" · {pluralize(sum(count or 0 for count in page_counts), 'image')}"
            )
        return summary

    image_folders = (
        list(get_image_folders(input_directory, only_folders))
        if os.path.isdir(input_directory)
        else []
    )
    page_count = sum(len(images) for _, images in image_folders)

    if not page_count:
        return "No images found in this folder"
    # A single folder of images isn't worth calling "1 folder".
    if len(image_folders) == 1:
        return pluralize(page_count, "image")
    return (
        f"{pluralize(len(image_folders), 'folder')} · {pluralize(page_count, 'image')}"
    )


# The small copies of the pages shown under a picked input are this tall (twice the tile's height, so they're sharp on a Retina screen), and at most twice as wide.
PREVIEW_IMAGE_HEIGHT = 240
# The shapes (width / height) a thumbnail's tile can have: from 1:2 (tall) to 2:1 (wide), so one odd image can't break the row. A manga page's shape when no page could be read.
MIN_PREVIEW_RATIO = 0.5
MAX_PREVIEW_RATIO = 2
DEFAULT_PREVIEW_RATIO = 0.7


def get_input_preview(
    input_directory="", image_paths=(), comic_paths=(), only_folders=()
):
    """
    What the thumbnails under a picked input show, as (pages, label, more_text): every page of its first chapter in reading order (an image's path, or (comic file, page) for a page inside one, see "get_comic_file_pages"), the name of that chapter when it's a folder inside the picked one ("" otherwise), and what else the job runs on ("+3 folders", "+2 comic files", or ""). "only_folders": see "get_image_folders".
    """
    if image_paths:
        return list(image_paths), "", ""

    if comic_paths:
        others = len(comic_paths) - 1
        more_text = f"+{pluralize(others, 'comic file')}" if others else ""
        return get_comic_file_pages(comic_paths[0]), "", more_text

    try:
        image_folders = list(get_image_folders(input_directory, only_folders))
    except OSError:
        # E.g. the folder was moved or deleted meanwhile. The thumbnails are only a hint.
        image_folders = []
    if not image_folders:
        return [], "", ""

    # The picked folder's own images come first. Its subfolders aren't opened, but the job runs on them too.
    own_images = [
        images
        for folder, images in image_folders
        if os.path.normpath(folder) == os.path.normpath(input_directory)
    ]
    others = len(image_folders) - 1
    if own_images:
        pages = [
            os.path.join(input_directory, image["name"]) for image in own_images[0]
        ]
        return pages, "", f"+{pluralize(others, 'folder')}" if others else ""

    # Only folders (e.g. a series): the first chapter.
    folder, images = image_folders[0]
    pages = [os.path.join(folder, image["name"]) for image in images]
    more_text = f"+{pluralize(others, 'folder')}" if others else ""
    # Its path inside the picked folder ("Dragon Ball/Ch 1"), or just its name when only some folders are used: they can be from far apart, and the list of them says where each is.
    label = (
        get_last_directory(folder)
        if only_folders
        else os.path.relpath(folder, input_directory)
    )
    return pages, label, more_text


def get_unreadable_images(input_directory, only_folders=()):
    """
    The images in a picked folder that can't be opened (e.g. a broken download), which would stop a job when it gets to them. Only each file's header is read, so it's fast (about 0.03 ms an image). A file that's only cut short partway isn't found.
    """
    try:
        image_folders = list(get_image_folders(input_directory, only_folders))
    except OSError:
        return []
    return [
        os.path.join(folder, image["name"])
        for folder, images in image_folders
        for image in images
        if get_page_size(os.path.join(folder, image["name"])) is None
    ]


# Why an image can't be read, from its first bytes (what it really is, whatever its name says): an iPhone's HEIC photo, an empty file, or anything else.
HEIC_BRANDS = (
    b"heic",
    b"heix",
    b"heim",
    b"heis",
    b"hevc",
    b"hevm",
    b"hevs",
    b"mif1",
    b"msf1",
)


def get_unreadable_reason(path):
    """
    "heic" (a HEIC photo, e.g. from an iPhone, even when it's named .png or .jpg: Pillow can't read them), "empty", or "damaged" (a broken download, or not really an image).
    """
    try:
        with open(path, "rb") as image_file:
            header = image_file.read(12)
    except OSError:
        return "damaged"
    if not header:
        return "empty"
    if header[4:8] == b"ftyp" and header[8:12] in HEIC_BRANDS:
        return "heic"
    return "damaged"


def get_comic_file_pages(comic_path):
    """
    The pages of a comic file in reading order, as (comic file, page number) for a PDF, or (comic file, path inside it). Nothing for a .cbr file (a RAR file, only opened when the job runs) or a file that can't be read.
    """
    try:
        if comic_path.lower().endswith(".pdf"):
            page_count = count_comic_file_pages(comic_path) or 0
            return [(comic_path, number) for number in range(page_count)]
        if comic_path.lower().endswith(".cbr"):
            return []
        with zipfile.ZipFile(comic_path) as comic_file:
            names = [
                name for name in comic_file.namelist() if is_comic_page_entry(name)
            ]
        return [(comic_path, name) for name in sorted(names, key=get_comic_page_order)]
    except Exception:
        return []


def open_page(page, height=PREVIEW_IMAGE_HEIGHT):
    """
    A page from "get_input_preview" as a Pillow image. A PDF page is drawn only as big as its small copy needs ("height").
    """
    from PIL import Image

    if isinstance(page, str):
        return Image.open(page)
    comic_path, page_in_file = page
    if isinstance(page_in_file, int):
        import pypdfium2

        pdf = pypdfium2.PdfDocument(comic_path)
        try:
            pdf_page = pdf[page_in_file]
            width, page_height = pdf_page.get_size()
            scale = height / min(page_height, width / MIN_PREVIEW_RATIO)
            return pdf_page.render(scale=scale).to_pil()  # pyright: ignore[reportArgumentType]
        finally:
            pdf.close()
    with zipfile.ZipFile(comic_path) as comic_file:
        return Image.open(io.BytesIO(comic_file.read(page_in_file)))


def get_page_size(page):
    """
    The (width, height) of a page from "get_input_preview", reading as little of it as it can (only an image file's header), or None if it can't be read.
    """
    try:
        if not isinstance(page, str) and isinstance(page[1], int):
            import pypdfium2

            pdf = pypdfium2.PdfDocument(page[0])
            try:
                return tuple(pdf[page[1]].get_size())
            finally:
                pdf.close()
        with open_page(page) as image:
            return image.size
    except Exception:
        return None


def get_preview_tile_ratio(sizes):
    """
    The shape (width / height) of every tile in a row of thumbnails: the median shape of the pages' "sizes" (pages are rarely exactly the same size), from 1:2 to 2:1.
    """
    import statistics

    ratios = [width / height for width, height in filter(None, sizes) if height]
    if not ratios:
        return DEFAULT_PREVIEW_RATIO
    return min(max(statistics.median(ratios), MIN_PREVIEW_RATIO), MAX_PREVIEW_RATIO)


def make_preview_image(page):
    """
    A small copy of a page from "get_input_preview", as PNG or JPEG bytes "PREVIEW_IMAGE_HEIGHT" tall. A page taller than 1:2 (a webtoon strip) is cut to its top part, which fades out at the bottom to show it goes on.
    """
    from PIL import Image
    from panelyze.janai import get_8_bit_rgb_image

    with open_page(page) as image:
        width, height = image.size
        # A JPEG is read at 1/2, 1/4 or 1/8 of its size when that's still big enough, which is much faster.
        scale = PREVIEW_IMAGE_HEIGHT / min(height, width / MIN_PREVIEW_RATIO)
        if scale < 1:
            image.draft("RGB", (round(width * scale), round(height * scale)))
        image = get_8_bit_rgb_image(image)

    width, height = image.size
    is_cut = height > width / MIN_PREVIEW_RATIO
    if is_cut:
        image = image.crop((0, 0, width, round(width / MIN_PREVIEW_RATIO)))
    image.thumbnail(
        (round(PREVIEW_IMAGE_HEIGHT * MAX_PREVIEW_RATIO), PREVIEW_IMAGE_HEIGHT)
    )

    image_bytes = io.BytesIO()
    if is_cut:
        # The bottom quarter fades out (to the tile's color behind it).
        fade_height = max(image.height // 4, 1)
        fade = Image.linear_gradient("L").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        alpha = Image.new("L", image.size, 255)
        alpha.paste(
            fade.resize((image.width, fade_height)), (0, image.height - fade_height)
        )
        image.putalpha(alpha)
        image.save(image_bytes, "PNG")
    else:
        image.save(image_bytes, "JPEG", quality=85)
    return image_bytes.getvalue()


# The small copies made so far, in memory only (never saved on disk, so nothing is left behind), by the page's path and date changed: the 4 tabs often show the same input after a download. At most "PREVIEW_IMAGES_KEPT" (about 17 KB each), the oldest dropped first.
PREVIEW_IMAGES_KEPT = 500
preview_images = {}
preview_images_lock = threading.Lock()


def get_preview_image(page):
    """
    "make_preview_image", kept in memory while the app is open (see "preview_images"). None if the page can't be read (it gets a "Can't be read" tile).
    """
    path = page if isinstance(page, str) else page[0]
    try:
        stat = os.stat(path)
        key = (
            os.path.abspath(path),
            None if isinstance(page, str) else page[1],
            stat.st_mtime_ns,
            stat.st_size,
        )
        with preview_images_lock:
            if key in preview_images:
                return preview_images[key]
        image_bytes = make_preview_image(page)
    except Exception:
        return None

    with preview_images_lock:
        preview_images[key] = image_bytes
        while len(preview_images) > PREVIEW_IMAGES_KEPT:
            del preview_images[next(iter(preview_images))]
    return image_bytes


def extract_comic_files_to_folder(comic_paths):
    """
    Like "copy_picked_images_to_folder", but for comic files (.cbz, .zip, .epub, .pdf): their pages are saved into a new temporary folder, so every tool can process them exactly like a picked folder.

    One file gives a folder named after it with its pages ("Invincible 001/001.jpg"). Several files give a folder with one chapter folder for each of them ("Comics - 2 comic files/Invincible 001/001.jpg"). Delete the returned folder's parent when done.
    """
    for comic_path in comic_paths:
        if not is_comic_file(comic_path):
            raise ValueError(f"Not a comic file: {comic_path}")

    def get_name(comic_path):
        # Windows drops a space or dot at the end of a folder name ("Issue 1 .cbz"), and then can't find the pages inside it.
        return os.path.splitext(os.path.basename(comic_path))[0].rstrip(" .") or "Comic"

    if len(comic_paths) == 1:
        folder_name = get_name(comic_paths[0])
    else:
        parent_folder_name = get_last_directory(os.path.dirname(comic_paths[0]))
        folder_name = f"{parent_folder_name} - {len(comic_paths)} comic files"

    comic_files_folder = os.path.join(tempfile.mkdtemp(prefix="panelyze-"), folder_name)

    try:
        for comic_path in comic_paths:
            if len(comic_paths) == 1:
                chapter_folder = comic_files_folder
            else:
                # Files with the same name but another extension (e.g. "Issue 1.cbz" and "Issue 1.pdf") must not overwrite each other's pages.
                chapter_folder = os.path.join(comic_files_folder, get_name(comic_path))
                number = 2
                while os.path.exists(chapter_folder):
                    chapter_folder = os.path.join(
                        comic_files_folder, f"{get_name(comic_path)} ({number})"
                    )
                    number += 1
            os.makedirs(chapter_folder)
            extract_comic_file(comic_path, chapter_folder)
    except BaseException:
        # A file that couldn't be opened: the pages saved so far aren't left behind.
        shutil.rmtree(os.path.dirname(comic_files_folder), ignore_errors=True)
        raise

    return comic_files_folder


def extract_comic_file(comic_path, folder):
    """
    Save the pages of one comic file into "folder" as 001.jpg, 002.png, ... in reading order.
    """
    if comic_path.lower().endswith(".pdf"):
        save_pdf_pages(comic_path, folder)
    elif comic_path.lower().endswith(".cbr"):
        save_rar_pages(comic_path, folder)
    else:
        info = read_panelyze_info(comic_path)
        with zipfile.ZipFile(comic_path) as comic_file:
            save_pages_in_order(
                [
                    (entry.filename, lambda entry=entry: comic_file.read(entry))
                    for entry in comic_file.infolist()
                    if not entry.is_dir()
                ],
                folder,
                info.get("images"),
            )
        # What Panelyze saved next to the images, for Images to Video.
        saved_files = info.get("files")
        for name in FILES_KEPT_IN_COMIC_FILES:
            text = saved_files.get(name) if isinstance(saved_files, dict) else None
            if isinstance(text, str):
                with open(os.path.join(folder, name), "wb") as file:
                    file.write(text.encode("utf-8", errors="replace"))


def get_panelyze_info(folder, image_paths, steps=None):
    """
    What a comic file's "panelyze.json" says: the names its images had ("images"), the text of "FILES_KEPT_IN_COMIC_FILES", and in a Pipeline, the steps that made the images ("steps", e.g. ["Pages to Panels", "Upscale Images"]), since pages and panels that were upscaled go to the same Comic Files folder.
    """
    files = {}
    for name in FILES_KEPT_IN_COMIC_FILES:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            with open(path, "rb") as file:
                files[name] = file.read().decode("utf-8", errors="replace")
    return {
        "steps": steps,
        "images": [
            os.path.relpath(path, folder).replace(os.sep, "/") for path in image_paths
        ],
        "files": files,
    }


def read_panelyze_info(comic_file):
    """
    The "panelyze.json" in a comic file (see "get_panelyze_info"), or {} when it has none (made by something else or by an older version) or can't be read.
    """
    try:
        with zipfile.ZipFile(comic_file) as cbz:
            # Panelyze's is small: a much bigger one isn't Panelyze's.
            if cbz.getinfo(PANELYZE_INFO_FILE_NAME).file_size > 20_000_000:
                return {}
            info = json.loads(cbz.read(PANELYZE_INFO_FILE_NAME))
    # Anything a damaged zip can raise (e.g. NotImplementedError for a compression it doesn't know, zlib.error).
    except Exception:
        return {}
    return info if isinstance(info, dict) else {}


def get_saved_page_names(names, page_count):
    """
    The names (without extension) to save a comic file's pages as: the ones its images had ("names", see "get_panelyze_info"), or 001, 002, ... when it doesn't say, or they can't all be file names next to each other (a comic file can come from anywhere, so never a path).
    """
    if isinstance(names, list) and len(names) == page_count:
        stems = [
            os.path.splitext(name)[0] if isinstance(name, str) else "" for name in names
        ]
        if all(
            stem
            and stem == stem.strip(" .")
            and len(stem) <= 150
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]', stem)
            # Windows' device names ("NUL.png" isn't a file there).
            and not re.match(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)", stem)
            for stem in stems
        ) and len({stem.casefold() for stem in stems}) == len(stems):
            return stems
    return [f"{number:03d}" for number in range(1, page_count + 1)]


def save_pages_in_order(entries, folder, names=None):
    """
    Save the images among "entries" ((path inside the comic file, function that reads it)) into "folder" as 001.jpg, 002.png, ... in natural order of their paths (or with the "names" they had, see "get_saved_page_names").
    """
    image_entries = sorted(
        ((name, read) for name, read in entries if is_comic_page_entry(name)),
        key=lambda entry: get_comic_page_order(entry[0]),
    )

    # Only the page's number (or checked name) and the extension are used as the file name, never the path inside the file, so a file can't write outside "folder" (e.g. an entry named "../../page.png").
    page_names = get_saved_page_names(names, len(image_entries))
    for page_name, (name, read) in zip(page_names, image_entries):
        extension = os.path.splitext(name)[1].lower()
        if extension in CONVERTED_PAGE_EXTENSIONS:
            from PIL import Image

            from panelyze.janai import get_8_bit_rgb_image

            # The first frame of a GIF. 16-bit scans keep their grays and see-through parts turn white, like for upscaling.
            with Image.open(io.BytesIO(read())) as image:
                get_8_bit_rgb_image(image).save(
                    os.path.join(folder, f"{page_name}.png")
                )
            continue
        with open(os.path.join(folder, f"{page_name}{extension}"), "wb") as page_file:
            page_file.write(read())


def save_rar_pages(cbr_path, folder):
    """
    .cbr files are RAR files, which Python can't open. bsdtar can: it's built into macOS, and into Windows 10 and 11 as "System32\\tar.exe" (another "tar" on the PATH, like Git's, may be GNU tar, which can't open RAR).
    """
    windows_tar_path = os.path.join(
        os.environ.get("SystemRoot", "C:\\Windows"), "System32", "tar.exe"
    )
    bsdtar_path = shutil.which("bsdtar") or (
        windows_tar_path if sys.platform == "win32" else "/usr/bin/bsdtar"
    )
    if not os.path.exists(bsdtar_path):
        raise RuntimeError(
            ".cbr files need bsdtar, which wasn't found (it comes with macOS and Windows)."
        )

    working_folder = tempfile.mkdtemp(prefix="panelyze-cbr-")
    extracted_folder = os.path.join(working_folder, "pages")
    try:
        # Windows' tar.exe can't read Japanese (or other non-English) letters in its arguments, so it's given a copy with a plain name, in its own folder.
        shutil.copyfile(cbr_path, os.path.join(working_folder, "comic.cbr"))
        os.makedirs(extracted_folder)
        # bsdtar refuses paths with ".." or starting with "/", so nothing is written outside "extracted_folder".
        result = subprocess.run(
            [bsdtar_path, "-xf", "comic.cbr", "-C", "pages"],
            cwd=working_folder,
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=NO_CONSOLE_WINDOW,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Couldn't open {os.path.basename(cbr_path)}: {result.stderr.strip()}"
            )

        entries = []
        for directory, _, file_names in os.walk(extracted_folder):
            for file_name in file_names:
                path = os.path.join(directory, file_name)
                # A link could point to a file outside the comic.
                if os.path.islink(path):
                    continue
                name = os.path.relpath(path, extracted_folder).replace(os.sep, "/")
                entries.append((name, lambda path=path: open(path, "rb").read()))

        save_pages_in_order(entries, folder)
    finally:
        shutil.rmtree(working_folder, ignore_errors=True)


def save_pdf_pages(pdf_path, folder):
    import pypdfium2

    pdf = pypdfium2.PdfDocument(pdf_path)
    try:
        for number, page in enumerate(pdf, start=1):
            image = page.render(scale=PDF_RENDER_DPI / 72).to_pil()  # pyright: ignore[reportArgumentType]
            image.save(os.path.join(folder, f"{number:03d}.png"))
            page.close()
    finally:
        pdf.close()


def list_images(directory):
    """
    Full paths of the images directly inside "directory", in natural order (page_2 before page_10). Images that can't be opened at all (an iPhone's HEIC photo named .png, an empty or broken file, see "get_unreadable_reason") are left out: every tool would stop at them, so they're skipped instead (see "JobView.start_job").
    """
    image_file_names = sorted(
        (file_name for file_name in os.listdir(directory) if is_image_file(file_name)),
        key=natural_sort_key,
    )
    return [
        os.path.join(directory, file_name)
        for file_name in image_file_names
        if get_page_size(os.path.join(directory, file_name)) is not None
    ]


IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
# Page formats the tools don't read, which comic files sometimes have. They're saved as PNG when a comic file is opened.
CONVERTED_PAGE_EXTENSIONS = (".gif", ".bmp", ".tif", ".tiff")

# The dialogue Pages to Panels read on the pages, saved next to the panels as a list of lines for each panel (in the same order as the images). Images to Video uses it instead of reading the text on every panel again.
PANEL_TEXT_FILE_NAME = "panel-text.json"
# What a chapter's panels were made from (its pages and the settings), so a chapter that's already split can be skipped (see "get_panels_info").
PANELS_INFO_FILE_NAME = "panels-info.json"
# What a chapter's upscaled images were made from (its images and the settings), so a chapter that's already upscaled can be skipped (see "get_upscale_info").
UPSCALE_INFO_FILE_NAME = "upscale-info.json"
# The same for a chapter's translated pages, and for a chapter's video (saved in its folder next to the video, with its transcript).
TRANSLATE_INFO_FILE_NAME = "translate-info.json"
VIDEO_INFO_FILE_NAME = "video-info.json"

# The reading direction ("rtl", "ltr", "4koma" or "webtoon") the MangaDex download found for a chapter, saved next to its images. Pages to Panels and Images to Video use it when the Reading Direction is "Automatic".
READING_DIRECTION_FILE_NAME = "reading-direction.txt"
# What MangaDex says about the series (its whole answer: title, description, authors, tags...), saved next to each downloaded chapter's images and passed on by every step, for the comic files' "ComicInfo.xml" (see "get_comic_info") and later uses.
SERIES_INFO_FILE_NAME = "series-info.json"
# The series' cover, saved by the MangaDex downloader in the series folder, and copied next to the series' comic files (Komga and Mihon show it).
SERIES_COVER_NAME = "cover.jpg"
# Mihon's file with a series' title, author, description... next to its comic files (see "get_mihon_details").
MIHON_DETAILS_FILE_NAME = "details.json"
# Each tab saves its comic files in this folder inside its output folder, laid out like the images ("Comic Files/Shachou/Vol. 1 Ch. 1 - ....cbz"), so a series is one folder to drag to a reader app (see "get_comic_file_path").
COMIC_FILES_FOLDER_NAME = "Comic Files"
# Inside a comic file Panelyze makes: what its images alone don't say, so they can be used again without the folder they came from (see "get_panelyze_info"). Reader apps skip it.
PANELYZE_INFO_FILE_NAME = "panelyze.json"
# The files next to a chapter's images that go in there too: the dialogue Pages to Panels read for a video, and the reading direction.
FILES_KEPT_IN_COMIC_FILES = (PANEL_TEXT_FILE_NAME, READING_DIRECTION_FILE_NAME)

# "Group chapters by volume" (MangaDex): a series' chapters are in a folder for each volume ("Shachou/Vol. 1/Vol. 1 Ch. 1 - …"), and the ones with no volume in "Without Volume" (it sorts after every "Vol. N", in plain alphabetical order too: they're mostly the newest chapters).
NO_VOLUME_FOLDER_NAME = "Without Volume"
VOLUME_FOLDER_NAME = re.compile(rf"^(Vol\. \S+|{re.escape(NO_VOLUME_FOLDER_NAME)})$")


def is_volume_folder_name(name):
    return bool(VOLUME_FOLDER_NAME.match(name))


def is_image_file(file_name):
    # Skip hidden files like macOS "._page_1.jpg" metadata files. They end in an image extension but aren't real images.
    if file_name.startswith("."):
        return False

    return file_name.lower().endswith(IMAGE_EXTENSIONS)


def is_comic_page_file(file_name):
    """
    An image in a comic file: one the tools read, or one saved as PNG when it's opened ("CONVERTED_PAGE_EXTENSIONS").
    """
    return is_image_file(file_name) or (
        not file_name.startswith(".")
        and file_name.lower().endswith(CONVERTED_PAGE_EXTENSIONS)
    )


def construct_directory_structure(path):
    # The real folders already looked in. A shortcut (symlink) to a folder is followed, but never into a folder that's already been looked in: one pointing back up (e.g. "Ch 1/back" → the series) would find the same chapter over and over (33 times on a Mac), and two shortcuts to one folder would do it twice.
    looked_in = {os.path.realpath(path)}

    def traverse_directory(current_path):
        directory_content = {}

        # List all entries in the current directory
        try:
            entries = os.listdir(current_path)
        except PermissionError:
            return {}  # Skip directories without permissions

        images = []
        # Chapters already kept only as comic files (".cbz" next to the series' cover), see below.
        has_comic_files = False
        for entry in entries:
            entry_path = os.path.join(current_path, entry)

            # Skip hidden files and folders (".DS_Store", "._page_1.jpg", ".git", etc.)
            if entry.startswith("."):
                continue

            if os.path.isdir(entry_path):
                if os.path.realpath(entry_path) in looked_in:
                    continue
                looked_in.add(os.path.realpath(entry_path))
                # Recursively traverse subdirectories. A folder with no images anywhere in it is left out, so it doesn't count as a chapter next to a series' cover.
                subdirectory_content = traverse_directory(entry_path)
                if subdirectory_content:
                    directory_content[entry] = subdirectory_content
            # "isfile" also skips a shortcut (symlink) to an image that's gone.
            elif is_image_file(entry) and os.path.isfile(entry_path):
                # Add image files and their sizes to the list
                image_size = os.path.getsize(entry_path)
                images.append({"name": entry, "size": image_size})
            elif entry.lower().endswith(".cbz"):
                has_comic_files = True

        # Images next to folders of images aren't an item of their own: a series folder's "cover.jpg" next to its chapters isn't split into panels, upscaled, or made into a one-image comic file. Nor next to comic files: the chapters whose images were deleted ("Keep only the comic files"). A folder with only images (a chapter) still is.
        # Nor the series' cover alone, left in a series folder whose chapters' images were deleted ("Keep only the comic files").
        is_only_cover = [image["name"] for image in images] == [SERIES_COVER_NAME]
        if (
            images
            and not any(directory_content.values())
            and not has_comic_files
            and not is_only_cover
        ):
            # Sort images by their filenames
            images.sort(key=lambda x: natural_sort_key(x["name"]))
            directory_content["__images__"] = images

        # Sort the keys of the current directory level, numbers as numbers ("Vol. 8" before "Vol. 11", "Ch 2" before "Ch 10"), like the images.
        sorted_directory_content = dict(
            sorted(
                directory_content.items(), key=lambda item: natural_sort_key(item[0])
            )
        )
        return sorted_directory_content

    # Start traversal from the given path
    root_name = os.path.basename(path)
    return {root_name: traverse_directory(path)}


def is_showing_all_output_in_app():
    from panelyze.gui_classes import AppOutput

    return AppOutput.current_app_output is not None


# A small file in each folder that was downloaded, saying where it's from and how many pages (or images) it has. A download is only skipped as "already downloaded" when this is still true of the folder, so deleting the folder or some of its pages means it's downloaded again.
DOWNLOAD_INFO_FILE_NAME = "download-info.json"


def count_images(folder):
    return sum(1 for file_name in os.listdir(folder) if is_image_file(file_name))


def write_download_info(folder, **info):
    with open(
        os.path.join(folder, DOWNLOAD_INFO_FILE_NAME), "w", encoding="utf-8"
    ) as info_file:
        json.dump(info, info_file)


def read_download_info(folder):
    """
    What "write_download_info" saved in the folder, or None if there's none.
    """
    try:
        with open(
            os.path.join(folder, DOWNLOAD_INFO_FILE_NAME), encoding="utf-8"
        ) as info_file:
            info = json.load(info_file)
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def is_download_intact(folder, info):
    """
    Whether the folder still has all the pages its download info says it had. Images added to it later (by the user) don't count against it, so the folder isn't downloaded again and replaced, which would delete them.
    """
    return (
        bool(info.get("pages"))
        and os.path.isdir(folder)
        and count_images(folder) >= info["pages"]
    )


def find_downloaded_folder(directory, only_if_intact=True, **match):
    """
    The folder inside "directory" whose download info has all of "match", as (folder, info), or None. With "only_if_intact" (the default) that's only a folder that still has all its pages; without it a folder with pages missing is found too (to be replaced).
    """
    if not os.path.isdir(directory):
        return None

    for name in sorted(os.listdir(directory)):
        folder = os.path.join(directory, name)
        info = read_download_info(folder) if os.path.isdir(folder) else None
        if info and all(info.get(key) == value for key, value in match.items()):
            if not only_if_intact or is_download_intact(folder, info):
                return folder, info
    return None


def get_library_directory(output_directory, storage):
    """
    The Download tab's folder when "output_directory" is another one (a Pipeline's Download step), so what was already downloaded there can be copied instead of downloaded again. None when they're the same folder.
    """
    from panelyze.default_settings import get_output_directory

    if not storage:
        return None
    library_directory = get_output_directory(storage, "output_directory_mangadex")
    if get_comparable_path(library_directory) == get_comparable_path(output_directory):
        return None
    return library_directory


def copy_from_library(folder, library_directory, output_directory, replace=False):
    """
    Copies a downloaded folder (inside "library_directory") to the same place inside "output_directory", and returns the copy's path. A folder with the same name already there is never mixed with it: it gets " (2)", " (3)", ... added, or with "replace" (a comix.to chapter's own folder, holding an unfinished copy of it), the old one is replaced.
    """
    destination = os.path.join(
        output_directory, os.path.relpath(folder, library_directory)
    )
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    if (
        replace
        and os.path.exists(destination)
        and not paths_overlap(destination, folder)
    ):
        shutil.rmtree(destination)
    name, number = destination, 2
    while os.path.exists(destination):
        destination = f"{name} ({number})"
        number += 1
    shutil.copytree(folder, destination)
    return destination


class DownloadSummary(str):
    """
    What a download saved, in one line (it's a string, to show), the folder it was saved in ("folder", to open it in Finder when it's done), and the chapter folders the link asked for, new, changed or already there ("folders", what the later tabs and the Pipeline's next steps then work on), if it knows them.
    """

    folder: str | None
    folders: list[str]
    # The comic files of the chapters that weren't downloaded because only their comic file is kept (see "with_kept_comic_files").
    kept_comic_files: list[str]

    def __new__(cls, text, folder=None, folders=(), kept_comic_files=()):
        summary = super().__new__(cls, text)
        summary.folder = folder
        summary.folders = list(folders)
        summary.kept_comic_files = list(kept_comic_files)
        return summary


def skips_chapters_kept_as_comic_files(storage):
    """
    With "Keep only the comic files" (and comic files on), a chapter whose images were deleted but whose comic file is there counts as downloaded, unless "Download again" is on (see "get_kept_comic_file").
    """
    return bool(
        storage
        and storage.get("save_as_cbz")
        and storage.get("keep_only_comic_files")
        and not storage.get("replace_existing_manga")
    )


def get_kept_comic_file(
    chapter_folder, output_directory, comic_files_output_folder=None
):
    """
    The comic file that stands for a downloaded chapter ("chapter_folder", inside "output_directory") once its images are deleted: in the Comic Files folder of "comic_files_output_folder" (a Pipeline's last image step, which made it from the chapter at the same path), or of "output_directory" itself (the Download tab), as "get_comic_file_path" names it.
    """
    relative_path = os.path.relpath(
        os.path.normpath(chapter_folder), os.path.normpath(output_directory)
    )
    return f"{os.path.join(comic_files_output_folder or output_directory, COMIC_FILES_FOLDER_NAME, relative_path)}.cbz"


def is_kept_comic_file(comic_file, steps=None):
    """
    True if "comic_file" is there with at least one page and, for a Pipeline with "steps" (the ones that make its images), was made with the same ones: upscaled pages don't stand for upscaled panels. One that doesn't say (made by a tab, or before spec 66) counts.
    Only the zip's list of files is read, not the images: an empty or broken file (e.g. stopped while it was saved) doesn't count, so its chapter is made again.
    """
    try:
        with zipfile.ZipFile(comic_file) as cbz:
            if not any(is_comic_page_entry(name) for name in cbz.namelist()):
                return False
    except Exception:
        return False
    return not steps or (read_panelyze_info(comic_file).get("steps") or steps) == steps


def get_chapter_folder_of_comic_file(comic_file, output_folder):
    """
    The folder a comic file in "<output_folder>/Comic Files" was made from: the same path in "output_folder" (the opposite of "get_comic_file_path").
    """
    return os.path.join(
        output_folder,
        os.path.relpath(
            os.path.splitext(comic_file)[0],
            os.path.join(output_folder, COMIC_FILES_FOLDER_NAME),
        ),
    )


def with_kept_comic_files(
    summary: "DownloadSummary | None", kept_comic_files, folder=None
) -> "DownloadSummary":
    """
    A download's summary ("summary", or None when nothing else was downloaded or already there) with the chapters that only have their comic file left added: "… · Already done (kept as comic files): 2 chapters". "folder" is opened when "summary" has none.
    """
    if summary is not None and not kept_comic_files:
        return summary
    kept_text = f"Already done (kept as comic files): {pluralize(len(kept_comic_files), 'chapter')}"
    return DownloadSummary(
        f"{summary} · {kept_text}" if summary else kept_text,
        getattr(summary, "folder", None) or folder,
        getattr(summary, "folders", ()),
        kept_comic_files,
    )


class DownloadCancelled(Exception):
    """
    Raised when the user cancels a download. It's not an error, so it's shown as "cancelled" instead.
    """


# The button that stops a running job: "Stop", since what finished is kept and running it again carries on (not thrown away, as "Cancel" sounds).
CANCEL_TEXT = "Stop"
CANCELLING_TEXT = "Stopping..."


def set_cancel_click(
    cancel_button, stop, message: str | Callable[[], str] = CANCELLING_TEXT
):
    """
    What clicking "cancel_button" does: "stop" (what stops the job), and right away it can't be clicked again, says "Stopping..." and shows "message" (when it will stop, e.g. "Stopping after the image being upscaled...") in the Status view. The job's tab puts the button back with "reset_cancel_button" when the job is over.
    """

    def handle_click(e):
        if getattr(cancel_button, "disabled", False):
            return
        cancel_button.disabled = True
        cancel_button.text = CANCELLING_TEXT
        try:
            cancel_button.update()
        except Exception:
            pass

        from panelyze.gui_classes.ProgressPanel import report_cancelling

        report_cancelling(message() if callable(message) else message)
        stop()

    cancel_button.on_click = handle_click
    # Cancel was already clicked before the job said what it stops (e.g. while a download was starting), so it's stopped now instead of never.
    if getattr(cancel_button, "text", None) == CANCELLING_TEXT:
        stop()


def reset_cancel_button(cancel_button):
    cancel_button.disabled = False
    cancel_button.text = CANCEL_TEXT


def get_cancel_event(cancel_button=None, message="Stopping the download..."):
    """
    A flag that's set when "cancel_button" is clicked, for a download to check as it goes.
    """
    cancel_event = threading.Event()
    if cancel_button:
        set_cancel_click(cancel_button, cancel_event.set, message)
    return cancel_event


class ProcessManager:
    def __init__(self):
        self.process = None  # To store the running process
        self.cancelled = False

    def monitor_terminal_output(
        self,
        terminal_command: list[str],
        terminal_output_list_view: ft.ListView | None = None,
        output_directory: str = "",
        on_line=None,
    ):
        lines = []

        # Make a shallow copy of the OS environment variables.
        env = os.environ.copy()

        # Ensures that the subprocess writes output immediately to stdout/stderr without buffering so we data can be processed line-by-line in real-time programatically.
        # We need to take of the two running process with BOTH "PYTHONUNBUFFERED" (parent process - the running "download_from_mangadex.py" file) and bufsize=1 (subprocess) below.
        env["PYTHONUNBUFFERED"] = "1"
        # The output is read as UTF-8 below. Without this, Python on Windows writes it in an older encoding, and Japanese titles come out as "呪術".
        env["PYTHONIOENCODING"] = "utf-8"

        # Open a child "process" (it's a child because it's opened within the parent process, the process that executes the "download_from_mangadex.py" file)
        self.process = subprocess.Popen(
            terminal_command,
            stdout=subprocess.PIPE,  # Redirected to a PIPE so that the parent process (this python file) can manipulate the output and error lines in the code below instead of in the terminal.
            stderr=subprocess.STDOUT,  # Merge errors into the same stream so they're read in order with the normal output.
            bufsize=0,  # Don't wait for a buffer to fill up. Read the output as soon as it's written.
            env=env,  # Use the modified "env" variable so that it takes "PYTHONUNBUFFERED" which will give us access to each line output immediately instead of after the program is done executing.
            creationflags=NO_CONSOLE_WINDOW,
        )
        # Cancelled while it was being started.
        if self.cancelled:
            self.process.terminate()
        # newline="" keeps "\r" as it is (instead of turning it into a new line), so progress bars that redraw themselves with "\r" show up as one live line instead of hundreds of lines.
        assert self.process.stdout, "The command's output wasn't piped."
        process_output = io.TextIOWrapper(
            self.process.stdout, encoding="utf-8", errors="replace", newline=""
        )

        try:
            # Read line-by-line until the process closes its output. Unlike stopping as soon as the process exits, this never drops the last lines that were still sitting in the pipe.
            for line in process_output:
                # Printed output shows up in the real terminal, the app's terminal and the log file (see "AppOutput").
                print(line, end="", flush=True)

                if not is_showing_all_output_in_app():
                    add_line_to_terminal_output_list_view(
                        terminal_output_list_view, line.strip()
                    )

                lines.append(line)

                if on_line:
                    on_line(line)

            self.process.wait()
        except Exception as e:
            exception_str = f"An error occurred: {e}"

            print(exception_str)
            # Not left running on its own (e.g. waifu2x still reading a folder that's about to be deleted).
            self.process.kill()
            self.process.wait()
        finally:
            if self.process.returncode == 0:
                print("Command executed successfully!")

                if output_directory:
                    # Open the directory that contains the downloads.
                    open_directory(output_directory)

            else:
                print(f"Command failed with return code {self.process.returncode}")

        return lines

    def cancel_process(self):
        # Also before the process has started: "monitor_terminal_output" then stops it as soon as it starts.
        self.cancelled = True
        if self.process:
            self.process.terminate()  # Gracefully terminate the process
            print("Process terminated by user.")


def download_file(url, path, name="the file", is_cancelled=None):
    """
    Save "url" to "path". "is_cancelled", when given, is checked after each MB: it stops with "DownloadCancelled" (what's saved so far is left for the caller to delete). Uses certifi's list of certificates, like "requests" does: on Windows, Python's own check can fail for a site Windows hasn't fully trusted yet ("CERTIFICATE_VERIFY_FAILED"). The Status view shows how much of "name" is downloaded ("Downloading waifu2x: 12 MB of 40 MB").
    """
    import ssl
    import urllib.request

    import certifi

    from panelyze.gui_classes.ProgressPanel import (
        format_size,
        get_download_detail,
        report_progress,
    )

    context = ssl.create_default_context(cafile=certifi.where())
    # The timeout is for each read, not the whole download: a connection that stops answering fails after a minute instead of hanging forever.
    try:
        with (
            urllib.request.urlopen(url, context=context, timeout=60) as response,
            open(path, "wb") as file,
        ):
            # 0 when the server doesn't say how big it is.
            total_size = int(response.headers.get("Content-Length") or 0)
            downloaded_size = 0
            while chunk := response.read(1024 * 1024):
                if is_cancelled and is_cancelled():
                    raise DownloadCancelled(f"The download of {name} was stopped.")
                file.write(chunk)
                downloaded_size += len(chunk)
                of_total = f" of {format_size(total_size)}" if total_size else ""
                report_progress(
                    detail=get_download_detail(
                        f"Downloading {name}: {format_size(downloaded_size)}{of_total}"
                    ),
                    fraction_done=downloaded_size / total_size if total_size else None,
                )
        # The connection can end early without an error: what's saved is then only part of the file.
        if total_size and downloaded_size != total_size:
            raise RuntimeError(
                f"The download of {name} stopped early ({format_size(downloaded_size)} of {format_size(total_size)}). Check the internet connection, then try again."
            )
    finally:
        # Also when it fails, so the Status view doesn't keep saying it's downloading.
        report_progress(detail=None, fraction_done=None)


class PartialDownloadNotSupported(Exception):
    """
    The server sends whole files only (see "RemoteFile").
    """


class RemoteFile(io.RawIOBase):
    """
    A file on a web server, read like a file on the disk: each read downloads only the bytes it asks for (an HTTP "Range" request). With it, "zipfile" can take a few files out of a big zip on GitHub without downloading the rest. Raises "PartialDownloadNotSupported" if the server only sends whole files.
    """

    def __init__(self, url):
        import requests

        # One connection for every read (each one is a request).
        self.session = requests.Session()
        # "stream", so a server that sends the whole file instead isn't downloaded here just to find that out.
        with self.session.get(
            url, headers={"Range": "bytes=0-0"}, timeout=60, stream=True
        ) as response:
            response.raise_for_status()
            # "bytes 0-0/433383160" (or ".../*" when the server doesn't know the size).
            total_size = response.headers.get("Content-Range", "").split("/")[-1]
            if response.status_code != 206 or not total_size.isdigit():
                raise PartialDownloadNotSupported(url)
            # Where GitHub sent it (a download link that's good for about an hour).
            self.url = response.url
        self.size = int(total_size)
        self.position = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        start = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}
        self.position = start[whence] + offset
        return self.position

    def readinto(self, buffer):
        end = min(self.position + len(buffer), self.size) - 1
        if end < self.position:
            return 0
        import requests

        # A few tries, so one dropped connection doesn't stop a download of many parts.
        for _ in range(2):
            try:
                response = self.get_part(end)
                break
            except requests.RequestException:
                time.sleep(2)
        else:
            response = self.get_part(end)
        if response.status_code != 206:
            raise OSError("The server stopped sending parts of the file.")
        data = response.content
        buffer[: len(data)] = data
        self.position += len(data)
        return len(data)

    def get_part(self, end):
        response = self.session.get(
            self.url, headers={"Range": f"bytes={self.position}-{end}"}, timeout=60
        )
        response.raise_for_status()
        return response


def open_remote_zip(url):
    """
    A zip on a web server, opened without downloading it (see "RemoteFile"): only the list of its files is read, and then only the files that are opened.
    """
    # Reads of at least 1 MB, so the small reads "zipfile" makes aren't each a request.
    return zipfile.ZipFile(io.BufferedReader(RemoteFile(url), buffer_size=1024 * 1024))


def save_zip_files(zip_file, files, progress_name=None):
    """
    Save some of a zip's files: "files" is a list of (the file in the zip, the path to save it at). With "progress_name", the Status view shows how much is saved, unzipped, as for a download (for a zip on a server, see "open_remote_zip", saving is the download): "Downloading waifu2x: 12 MB of 54 MB", with the bar. Each file is saved under a temporary name first, so one that stops half-way is never left behind.
    """
    from panelyze.gui_classes.ProgressPanel import (
        format_size,
        get_download_detail,
        report_progress,
    )

    total_size = sum(member.file_size for member, _ in files)
    done_size = 0
    try:
        for member, path in files:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with zip_file.open(member) as source, open(f"{path}.tmp", "wb") as target:
                while chunk := source.read(8 * 1024 * 1024):
                    target.write(chunk)
                    done_size += len(chunk)
                    if progress_name:
                        report_progress(
                            detail=get_download_detail(
                                f"Downloading {progress_name}: {format_size(done_size)} of {format_size(total_size)}"
                            ),
                            fraction_done=done_size / total_size,
                        )
            os.replace(f"{path}.tmp", path)
    finally:
        if progress_name:
            report_progress(detail=None, fraction_done=None)
        for _, path in files:
            if os.path.exists(f"{path}.tmp"):
                os.remove(f"{path}.tmp")


def get_folder_size(folder):
    total = 0
    for directory, _, file_names in os.walk(folder):
        for file_name in file_names:
            try:
                # A link counts as itself, not what it points to: the Hugging Face cache links each file to its copy in the same folder, which would be counted twice.
                total += os.lstat(os.path.join(directory, file_name)).st_size
            except OSError:
                # E.g. a temporary file that was just renamed.
                continue
    return total


@contextlib.contextmanager
def report_folder_download(name, folder, total_size, interval=1.0):
    """
    For a download done by another library (e.g. Hugging Face's download of Magi): while it runs, the Status view shows how much of "name" is downloaded, like "download_file" does, by watching "folder" grow. Nothing is shown when nothing is downloaded (it was already there).
    """
    from panelyze.gui_classes.ProgressPanel import (
        format_size,
        get_download_detail,
        report_progress,
    )

    start_size = get_folder_size(folder)
    stop = threading.Event()

    def watch():
        while not stop.wait(interval):
            downloaded_size = get_folder_size(folder) - start_size
            if downloaded_size > 0:
                report_progress(
                    detail=get_download_detail(
                        f"Downloading {name}: {format_size(downloaded_size)} of {format_size(total_size)}"
                    ),
                    fraction_done=min(downloaded_size / total_size, 1),
                )

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        stop.set()
        watcher.join()
        report_progress(detail=None, fraction_done=None)


# Where waifu2x is downloaded the first time it's needed, if it isn't installed (see "download_waifu2x" in waifu2x.py).
DOWNLOADED_WAIFU2X_FOLDER = os.path.join(APP_DATA_FOLDER, "waifu2x")


def get_waifu2x_path():
    """
    Where the "waifu2x-ncnn-vulkan" program is: inside the packaged app (bundled by "build_mac_app.sh"), or downloaded by the app (from source). None if it isn't downloaded yet. A copy installed on the computer (e.g. on the PATH) isn't used: everyone gets the same version, and Settings → Storage can show and delete the app's own copy.
    """
    program_name = (
        "waifu2x-ncnn-vulkan.exe" if sys.platform == "win32" else "waifu2x-ncnn-vulkan"
    )
    bundled_waifu2x_path = os.path.join(
        getattr(sys, "_MEIPASS", ""), "waifu2x", program_name
    )

    if is_running_as_packaged_app() and os.path.exists(bundled_waifu2x_path):
        return bundled_waifu2x_path

    downloaded_waifu2x_path = os.path.join(DOWNLOADED_WAIFU2X_FOLDER, program_name)
    return downloaded_waifu2x_path if os.path.exists(downloaded_waifu2x_path) else None


def is_running_as_packaged_app():
    """
    True when running from an app packaged with "flet pack" (PyInstaller). In that case "sys.executable" is the app itself, not Python, so "sys.executable -m <module>" would open another copy of the app instead of running the module.
    """
    return getattr(sys, "frozen", False)


def get_mac_window_app_folder():
    """
    The folder in the packaged Mac app with its copy of Flet's window app, renamed "Panelyze" with the Panelyze icon (see "build_mac_app.sh"). Flet draws the window with that separate app; its own copy would show a second "Flet" icon in the Dock.
    """
    return os.path.join(os.path.dirname(sys.executable), "..", "Resources", "window")


def get_all_mangadex_languages():
    """
    The languages MangaDex Downloader can download in, read straight from its code. This is instant and needs no internet (it used to run "mangadex-downloader --list-language" in a separate process on every startup).
    """
    from mangadex_downloader.language import Language

    # By name, as people look for them (the library lists them in no clear order).
    mangadex_languages = sorted(
        (
            {"name": language.name, "code": language.value}
            for language in Language
            # "Other" has no language code, so it can't be passed to "--language".
            if language.value
        ),
        key=lambda language: language["name"],
    )

    mangadex_languages_by_name = {lang["name"]: lang for lang in mangadex_languages}

    return {
        "mangadex_languages": mangadex_languages,
        "mangadex_languages_by_name": mangadex_languages_by_name,
    }


def replace_extension(file_name: str, new_extension: str) -> str:
    """
    Replace the extension of a given file name with a new extension.

    Args:
        file_name (str): The original file name.
        new_extension (str): The new extension to replace with (e.g., "jpg" or ".jpg").

    Returns:
        str: The file name with the new extension.
    """
    # Ensure the new extension starts with a dot
    formatted_extension = f".{new_extension.lstrip('.')}"

    # Split the file name and replace the extension
    base_name = os.path.splitext(file_name)[0]
    return base_name + formatted_extension


def get_input_and_output_error(input_directory, output_directory, only_folders=()):
    """
    What's wrong with the picked input and output directories, or None if they're fine. "only_folders": see "get_image_folders".
    """
    if not input_directory and not output_directory:
        return "ERROR: Please enter valid input and output directories."
    elif not input_directory:
        return "ERROR: Please enter a valid input directory."
    elif not output_directory:
        return "ERROR: Please enter a valid output directory."
    elif not os.path.isdir(input_directory):
        return f"ERROR: The input directory no longer exists: {input_directory}"
    elif output_dir_would_overwrite_input(
        input_directory, output_directory, only_folders
    ):
        return "ERROR: The output directory can't be inside the input directory or be its parent directory. Otherwise, the original images could be overwritten. Please pick a different output directory."

    return None


def get_image_folders(input_directory, only_folders=()):
    """
    Every folder inside "input_directory" (including itself) that has images, as (folder path, list of its images), in natural order. With "only_folders" (folders inside it: the chapters just downloaded, or folders picked one by one), only the ones in those.
    """
    if only_folders:
        # A folder deleted since it was picked has nothing left to work on.
        for folder in only_folders:
            if os.path.isdir(folder):
                yield from get_image_folders(folder)
        return

    input_parent_directory = os.path.dirname(os.path.normpath(input_directory))

    def walk(level, relative_path):
        for key, value in level.items():
            if key == "__images__":
                yield os.path.join(input_parent_directory, relative_path), value
            else:
                yield from walk(
                    value, os.path.join(relative_path, key) if relative_path else key
                )

    yield from walk(construct_directory_structure(input_directory), "")


def get_named_image_folders(input_directory, only_folders=()):
    """
    "get_image_folders", with the folder each one's results are named from (the "input_directory" that "get_relative_output_path" takes), as (folder, its images, naming folder).

    A picked folder: itself, so "Shachou" gives "Shachou/Ch 1". "only_folders": each is named from the folder it's in, like a downloaded chapter ("Shachou/Ch 8"), however far apart they are: folders from different places never get the long path between them ("Documents/Panelyze/.../Shachou/Ch 8").
    """
    if not only_folders:
        return [
            (folder, images, input_directory)
            for folder, images in get_image_folders(input_directory)
        ]
    return [
        (folder, images, get_naming_folder(picked_folder))
        for picked_folder in only_folders
        if os.path.isdir(picked_folder)
        for folder, images in get_image_folders(picked_folder)
    ]


def get_naming_folder(picked_folder):
    """
    The folder a picked chapter's results are named from (see "get_named_image_folders"): the one it's in, or the series' folder above it when that's a volume's folder ("Shachou/Vol. 1/Ch 3" gives "Shachou/Vol. 1/Ch 3", not "Vol. 1/Ch 3", see "VOLUME_FOLDER_NAME").
    """
    folder = os.path.dirname(os.path.normpath(picked_folder))
    if is_volume_folder_name(os.path.basename(folder)):
        folder = os.path.dirname(folder)
    return folder


def output_dir_would_overwrite_input(
    input_directory, output_directory, only_folders=()
):
    """
    Outputs are saved to "output_directory/<input folder name>/...". So, if the output directory is the input directory's parent, the output paths would be the exact same as the input paths and the original images would be overwritten. If the output directory is inside the input directory (or inside one of "only_folders", when only those are used), then the outputs would get processed again the next time.
    """
    output = get_comparable_path(output_directory)
    # The folder each one's results are named from (see "get_named_image_folders"): a folder's results would land on it if the output is that folder's parent.
    naming_folders = (
        [get_naming_folder(folder) for folder in only_folders]
        if only_folders
        else [input_directory]
    )
    output_is_parent_of_input = any(
        output == os.path.dirname(get_comparable_path(folder))
        for folder in naming_folders
    )

    return output_is_parent_of_input or any(
        is_same_or_inside(output_directory, folder)
        for folder in only_folders or [input_directory]
    )


def get_comparable_path(path):
    """
    The real path, in lower case on Mac and Windows, where disks ignore case ("Manga" and "manga" are the same folder).
    """
    path = os.path.normcase(os.path.realpath(path))
    return path.casefold() if sys.platform == "darwin" else path


def is_same_or_inside(path, parent_path):
    """
    Returns True if "path" is "parent_path" itself or somewhere inside it.
    """
    path = get_comparable_path(path)
    parent_path = get_comparable_path(parent_path)

    try:
        return os.path.commonpath([path, parent_path]) == parent_path
    except ValueError:
        # On Windows, paths on different drives (C:\ vs D:\) have no common path.
        return False


def paths_overlap(path_a, path_b):
    """
    Returns True if the two paths are the same or one is inside the other.
    """
    return is_same_or_inside(path_a, path_b) or is_same_or_inside(path_b, path_a)


def get_panels_folder(output_directory, relative_path, group_by_page=False):
    """
    Where Pages to Panels saves a chapter's panels: "<output>/One Piece/Ch 1", like every other tab, or "<output>/One Piece (grouped by page)/Ch 1" with a folder for each page. The two never mix, also not in the series' folder that the next tab reads.
    """
    if group_by_page:
        first_folder, *other_folders = os.path.normpath(relative_path).split(os.sep)
        relative_path = os.path.join(
            f"{first_folder} (grouped by page)", *other_folders
        )
    return os.path.join(output_directory, relative_path)


def remove_old_panels(folder):
    """
    Delete what an earlier Pages to Panels run saved in "folder" (its panels, page folders, their text and reading direction), so leftovers don't mix with new panels. Only those: the output folder can be picked, so this folder might also hold other files (e.g. a downloaded chapter's pages), which are kept.
    """
    if not os.path.isdir(folder):
        return
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if name.startswith("page_") and os.path.isdir(path):
            shutil.rmtree(path)
        # Also the reading direction an earlier run saved: Magi only writes it when a download saved one, so an old one would be used for panels made in another order.
        elif (name.startswith("panel_") and is_image_file(name)) or name in (
            PANEL_TEXT_FILE_NAME,
            PANELS_INFO_FILE_NAME,
            READING_DIRECTION_FILE_NAME,
        ):
            os.remove(path)


def get_relative_output_path(chapter_directory, input_directory):
    """
    Get the path of "chapter_directory" relative to the parent of the selected "input_directory". For example, if the input directory is "/Manga/One Piece" and the chapter directory is "/Manga/One Piece/Vol 1/Ch 1", this returns "One Piece/Vol 1/Ch 1". This keeps outputs from different series apart, unlike only taking the last two directories.
    """
    input_parent_directory = os.path.dirname(os.path.normpath(input_directory))
    return os.path.relpath(chapter_directory, input_parent_directory)


def time_it(custom_execution_time_name=None):
    """Decorator to measure execution time and optionally print a custom message."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            print(f"Starting '{custom_execution_time_name or func.__name__}'...")

            result = func(*args, **kwargs)  # Call the wrapped function

            end_time = time.time()
            total_time = end_time - start_time
            print(
                f"'{custom_execution_time_name or func.__name__}' execution time: {total_time:.2f} seconds"
            )

            return result  # Return the result of the wrapped function

        return wrapper

    return decorator


def natural_sort_key(filename):
    """
    Extracts numbers from filenames for natural sorting.
    For example, 'panel_10.jpg' -> [10], so it can be sorted correctly.
    """
    return [int(s) if s.isdigit() else s for s in re.split(r"(\d+)", filename)]


# The longest a "small" comic file image can be: sharp on any iPad (even a 12.9" iPad Pro) and on phones, while about 10x smaller than full PNGs.
SMALL_COMIC_FILE_IMAGE_SIZE = (2048, 2732)


def get_comic_files_folder(folder, output_folder):
    """
    Where the comic files of what's in "folder" go: the same path inside "<output_folder>/Comic Files" ("4-upscaled-images/Shachou" gives "4-upscaled-images/Comic Files/Shachou"). None if "folder" isn't inside "output_folder" (or is it).
    """
    if not output_folder:
        return None
    try:
        relative_path = os.path.relpath(
            os.path.normpath(folder), os.path.normpath(output_folder)
        )
    except ValueError:
        # On another drive (Windows).
        return None
    if relative_path == "." or relative_path.split(os.sep)[0] == "..":
        return None
    return os.path.join(output_folder, COMIC_FILES_FOLDER_NAME, relative_path)


def get_comic_file_path(chapter_folder, output_folder=None):
    """
    Where a chapter's comic file goes: in its tab's "Comic Files" folder ("<output_folder>/Comic Files/Shachou/Vol. 1 Ch. 1 - ....cbz", see "get_comic_files_folder"), or "<chapter>.cbz" next to it when it isn't inside "output_folder" (as before spec 61).
    """
    comic_files_folder = get_comic_files_folder(chapter_folder, output_folder)
    if comic_files_folder:
        return f"{comic_files_folder}.cbz"
    return f"{os.path.normpath(chapter_folder)}.cbz"


def move_old_comic_file(chapter_folder, comic_file):
    """
    A chapter's comic file made before spec 61 ("<chapter>.cbz" next to it) is moved to "comic_file" (in the Comic Files folder), once, so it isn't made again. Moving keeps its time, so it's still up to date if it was.
    """
    old_comic_file = f"{os.path.normpath(chapter_folder)}.cbz"
    if (
        os.path.normpath(old_comic_file) == os.path.normpath(comic_file)
        or not os.path.isfile(old_comic_file)
        or os.path.exists(comic_file)
    ):
        return
    os.makedirs(os.path.dirname(comic_file), exist_ok=True)
    os.replace(old_comic_file, comic_file)


def get_series_name(comic_file):
    """
    The series of a comic file in a Comic Files folder: the folder it's in ("Comic Files/Shachou/Vol. 1 Ch. 1.cbz" gives "Shachou", and so does "Comic Files/1-downloads/Shachou/..." from a folder of several series), or the one above it when that's a volume's folder ("Comic Files/Shachou/Vol. 1/Vol. 1 Ch. 1.cbz", see "VOLUME_FOLDER_NAME"). None for a chapter with no series folder ("Comic Files/Ch 1.cbz", e.g. a web page) or a comic file outside a Comic Files folder.
    """
    series_folder = get_series_folder_of_comic_file(comic_file)
    return os.path.basename(series_folder) if series_folder else None


def get_series_folder_of_comic_file(comic_file):
    """
    The series' folder of a comic file in a Comic Files folder (see "get_series_name"), where the series' cover and Mihon's "details.json" go. None when it has none.
    """
    parts = os.path.normpath(comic_file).split(os.sep)
    if len(parts) > 3 and is_volume_folder_name(parts[-2]):
        # The volume's folder isn't the series.
        parts = parts[:-2] + parts[-1:]
    if COMIC_FILES_FOLDER_NAME not in parts[:-2]:
        return None
    return os.sep.join(parts[:-1])


def save_folder_as_cbz(
    folder,
    size="full",
    reading_direction=None,
    one_image_at_a_time=False,
    comic_file=None,
    steps=None,
):
    """
    Save the images of the chapter in "folder" (its own and its pages' folders, see "get_chapter_image_paths") as a comic file, "comic_file" (see "get_comic_file_path"; "<folder>.cbz" next to it when not given), in reading order. Comic reader apps (e.g. Panels on iPhone and iPad, Mihon on Android) open it like a book. Returns its path, or None if there were no images.

    "size" is "full" (the images as they are) or "small" (WebP 85 sized for phones and tablets, and grayscale for black and white pages; a page that would come out bigger is kept as it is. Measured 2026-12-04: Shachou ch. 3's PNG pages went from 27.4 MB to 8.8 MB, upscaled WebP panels only from 44.8 to 37.7 MB, and small JPG pages from 3.3 to 3.2 MB, where WebP alone would have made them 4.1 MB).

    A "ComicInfo.xml" inside tells reader apps that read it what the chapter is and how to show the images (see "get_comic_info"). "reading_direction" is the one picked in the app, or for "auto" (or None), the one saved next to the images. In a Comic Files series folder, the series' cover and Mihon's "details.json" are saved next to it (see "save_series_extras"). A "panelyze.json" says what the images alone don't ("steps": see "get_panelyze_info").
    """
    image_paths = sorted(
        get_chapter_image_paths(folder),
        key=lambda path: [
            natural_sort_key(part)
            for part in os.path.relpath(path, folder).split(os.sep)
        ],
    )
    if not image_paths:
        return None

    cbz_path = comic_file or f"{folder.rstrip(os.sep)}.cbz"
    os.makedirs(os.path.dirname(os.path.abspath(cbz_path)), exist_ok=True)
    series_info = read_info_file(folder, SERIES_INFO_FILE_NAME, needs_images=False)
    # Written to a temporary file first, so a half-written comic file is never left behind.
    try:
        with zipfile.ZipFile(f"{cbz_path}.tmp", "w", zipfile.ZIP_STORED) as cbz:
            for number, image_path in enumerate(image_paths, start=1):
                # Numbered with zeros in front (0001, 0002, ...), so every reader app keeps them in order.
                small_image = (
                    get_small_comic_file_image(image_path) if size == "small" else None
                )
                # A small image that came out bigger than the original (e.g. a small JPG download) isn't used: the original is.
                if small_image and len(small_image) < os.path.getsize(image_path):
                    cbz.writestr(f"{number:04d}.webp", small_image)
                else:
                    cbz.write(
                        image_path, f"{number:04d}{os.path.splitext(image_path)[1]}"
                    )
            if reading_direction in (None, "auto"):
                reading_direction = read_saved_reading_direction(folder)
            comic_info = get_comic_info(
                len(image_paths),
                reading_direction,
                one_image_at_a_time,
                chapter_name=os.path.basename(os.path.normpath(folder)),
                series_name=get_series_name(cbz_path),
                series_info=series_info,
            )
            if comic_info:
                cbz.writestr("ComicInfo.xml", comic_info)
            cbz.writestr(
                PANELYZE_INFO_FILE_NAME,
                json.dumps(
                    get_panelyze_info(folder, image_paths, steps), ensure_ascii=False
                ),
            )
    except BaseException:
        if os.path.exists(f"{cbz_path}.tmp"):
            os.remove(f"{cbz_path}.tmp")
        raise
    os.replace(f"{cbz_path}.tmp", cbz_path)
    if get_series_name(cbz_path):
        save_series_extras(
            get_series_folder_of_comic_file(cbz_path), folder, series_info
        )

    print(f"Saved a comic file to read in comic reader apps: {cbz_path}")
    return cbz_path


def copy_series_cover(from_folder, to_folder):
    """
    Copy the series' cover ("cover.jpg") from "from_folder" to "to_folder", if it's there and the copy is missing or older.
    """
    cover = os.path.join(from_folder, SERIES_COVER_NAME)
    copy = os.path.join(to_folder, SERIES_COVER_NAME)
    if not os.path.isfile(cover) or os.path.normpath(cover) == os.path.normpath(copy):
        return
    if os.path.isfile(copy) and os.path.getmtime(copy) >= os.path.getmtime(cover):
        return
    os.makedirs(to_folder, exist_ok=True)
    shutil.copy2(cover, copy)


def save_series_extras(series_folder, chapter_folder, series_info):
    """
    Next to a series' comic files ("series_folder", in a Comic Files folder): the series' cover ("cover.jpg" in the folder the chapter is in, from the MangaDex download, passed on by every step) for Komga and Mihon, and Mihon's "details.json" from what MangaDex says about the series. Only what's there; an older cover is replaced.
    """
    copy_series_cover(os.path.dirname(os.path.normpath(chapter_folder)), series_folder)
    details = get_mihon_details(series_info)
    if details:
        with open(
            os.path.join(series_folder, MIHON_DETAILS_FILE_NAME), "w", encoding="utf-8"
        ) as file:
            json.dump(details, file, ensure_ascii=False, indent=2)


def get_chapter_image_paths(folder):
    """
    The images of the chapter in "folder": its own, and those in its pages' folders (panels grouped by page, "page_1", ...). Not those in any other folder inside it, which is a chapter of its own (e.g. a downloaded series folder holds the series' cover image and a folder for each chapter).
    """
    for directory, folders, file_names in os.walk(folder):
        folders[:] = [name for name in folders if name.startswith("page_")]
        for file_name in file_names:
            if is_image_file(file_name):
                yield os.path.join(directory, file_name)


def get_newest_image_time(folder):
    """
    When the newest image of the chapter in "folder" was saved (see "get_chapter_image_paths"), or None if it has none.
    """
    return max(
        (os.path.getmtime(path) for path in get_chapter_image_paths(folder)),
        default=None,
    )


def is_comic_file_newer_than(comic_file, folder):
    """
    True if "comic_file" exists and was saved after every image in "folder", so it was made from them as they are now.
    """
    if not os.path.isfile(comic_file):
        return False
    newest_image = get_newest_image_time(folder)
    return newest_image is None or os.path.getmtime(comic_file) >= newest_image


def is_comic_file_up_to_date(chapter_folder, comic_file=None):
    """
    True if the chapter's comic file ("comic_file", see "get_comic_file_path"; "<chapter>.cbz" next to it when not given) was made after its images were saved. Only images count: an info file saved next to them afterwards (e.g. "upscale-info.json") doesn't make it old.
    """
    return is_comic_file_newer_than(
        comic_file or f"{chapter_folder.rstrip(os.sep)}.cbz", chapter_folder
    )


# What Panelyze saves next to a chapter's images, deleted with them when only the comic file is kept.
CHAPTER_INFO_FILE_NAMES = (
    PANEL_TEXT_FILE_NAME,
    PANELS_INFO_FILE_NAME,
    UPSCALE_INFO_FILE_NAME,
    TRANSLATE_INFO_FILE_NAME,
    READING_DIRECTION_FILE_NAME,
    DOWNLOAD_INFO_FILE_NAME,
    SERIES_INFO_FILE_NAME,
)


def get_images_info(image_folder, image_names):
    """
    Each image's name and size: what a chapter was made from, saved in its info file (e.g. "upscale-info.json") so the next run can tell it's still up to date.
    """
    return [
        [name, os.path.getsize(os.path.join(image_folder, name))]
        for name in image_names
    ]


def get_file_hash(path):
    """
    A fingerprint of the file at "path" (None if there's none), for a chapter's info file: a file edited by hand afterwards (e.g. "translation.json") then makes the chapter be done again, with the edit.
    """
    try:
        with open(path, "rb") as file:
            return hashlib.sha1(file.read()).hexdigest()
    except OSError:
        return None


def read_info_file(folder, file_name, needs_images=True):
    """
    A chapter's info file (e.g. "upscale-info.json"), saved once the chapter finished: None if it's missing or unreadable, or (with "needs_images") the images it describes are gone.
    """
    if not os.path.isdir(folder) or (
        needs_images and not any(is_image_file(name) for name in os.listdir(folder))
    ):
        return None
    try:
        with open(os.path.join(folder, file_name), encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def write_info_file(folder, file_name, info):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, file_name), "w", encoding="utf-8") as file:
        json.dump(info, file)


def delete_images_kept_in_comic_file(chapter_folder, comic_file=None):
    """
    With "Keep only the comic files": delete a chapter's images (and the info files Panelyze saved next to them) once its comic file is made: "comic_file" (in its tab's Comic Files folder, see "get_comic_file_path", or a Pipeline's last step's, made from this chapter), or "<chapter>.cbz" next to it when not given. Only images and those files: anything else in the folder (it can be picked) is kept, and so is the folder then. Nothing is deleted when there's no comic file.
    """
    comic_file = comic_file or f"{chapter_folder.rstrip(os.sep)}.cbz"
    if not os.path.isfile(comic_file) or not os.path.isdir(chapter_folder):
        return
    for name in os.listdir(chapter_folder):
        path = os.path.join(chapter_folder, name)
        if os.path.isdir(path):
            # Only the folders of a chapter's own pages (panels grouped by page). Any other folder can be another chapter (e.g. inside a series folder that has a cover image of its own), which isn't in this comic file.
            if name.startswith("page_"):
                delete_images_kept_in_comic_file(path, comic_file)
            continue
        if is_image_file(name) or name in CHAPTER_INFO_FILE_NAMES:
            try:
                os.remove(path)
            except OSError as error:
                # E.g. open in a viewer (Windows can't delete it then). The comic file is there, so it's only space.
                print(f"Couldn't delete {path}: {error}")
    try:
        # Only an empty folder is removed.
        os.rmdir(chapter_folder)
    except OSError:
        pass


def read_saved_reading_direction(folder):
    path = os.path.join(folder, READING_DIRECTION_FILE_NAME)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as file:
        return file.read().strip()


# The volume, chapter number and title in a MangaDex chapter folder's name: "Vol. 1 Ch. 3 - Title", "Ch. 3.5 - Extras", "Vol. 1 Ch. 3" (see "CHAPTER_FOLDER_NAME_WITH_TITLE" in download_from_mangadex.py).
CHAPTER_FOLDER_NAME_PARTS = re.compile(
    r"^(?:Vol\. (\S+) )?Ch\. (\S+?)(?: -(?: (.*))?)?$"
)


def get_chapter_name_parts(chapter_name):
    """
    The volume, chapter number and title in a chapter folder's name (see "CHAPTER_FOLDER_NAME_PARTS"), each None when it isn't there, or for the volume and number when they aren't numbers ("Ch. None"). All None for a name it doesn't understand (e.g. "Oneshot - Title", a web page's title).
    """
    match = CHAPTER_FOLDER_NAME_PARTS.match(chapter_name or "")
    if not match:
        return None, None, None
    volume, number, title = match.groups()
    return (
        volume if volume and volume.isdigit() else None,
        number if is_valid_number(number) else None,
        (title or "").strip() or None,
    )


def get_series_fields(series_info):
    """
    The "ComicInfo.xml" fields from what MangaDex says about the series ("series-info.json", its whole answer): the full title, the English title, the description (English, else the first), the authors, artists, genres, themes (as tags), year and link. Only what's there.
    """
    data = (series_info or {}).get("data") if isinstance(series_info, dict) else None
    if not isinstance(data, dict):
        return {}
    attributes = data.get("attributes") or {}

    def first(texts):
        texts = texts if isinstance(texts, dict) else {}
        return texts.get("en") or next(iter(texts.values()), None)

    def names(kind):
        found = [
            (relationship.get("attributes") or {}).get("name")
            for relationship in data.get("relationships") or []
            if relationship.get("type") == kind
        ]
        return ", ".join(dict.fromkeys(name for name in found if name))

    def tags(group):
        found = [
            first((tag.get("attributes") or {}).get("name"))
            for tag in attributes.get("tags") or []
            if (tag.get("attributes") or {}).get("group") == group
        ]
        return ", ".join(name for name in found if name)

    title = next(iter((attributes.get("title") or {}).values()), None)
    english_title = next(
        (
            alt_title["en"]
            for alt_title in attributes.get("altTitles") or []
            if isinstance(alt_title, dict) and alt_title.get("en")
        ),
        None,
    )
    return {
        "Series": title,
        "LocalizedSeries": english_title if english_title != title else None,
        "Summary": first(attributes.get("description")),
        "Writer": names("author"),
        "Penciller": names("artist"),
        "Genre": tags("genre"),
        "Tags": tags("theme"),
        "Year": attributes.get("year"),
        "Web": f"https://mangadex.org/title/{data['id']}" if data.get("id") else None,
    }


def get_mihon_details(series_info):
    """
    Mihon's "details.json" for a series (its title, author, artist, description, genres and status), from what MangaDex says about it (see "get_series_fields"). None without it.
    """
    fields = get_series_fields(series_info)
    if not fields.get("Series"):
        return None
    status = (series_info["data"].get("attributes") or {}).get("status")
    return {
        "title": fields["Series"],
        "author": fields["Writer"],
        "artist": fields["Penciller"],
        "description": fields["Summary"] or "",
        "genre": [genre for genre in (fields["Genre"] or "").split(", ") if genre],
        # Mihon's numbers: 0 unknown, 1 ongoing, 2 completed, 5 cancelled, 6 on hiatus.
        "status": {
            "ongoing": "1",
            "completed": "2",
            "cancelled": "5",
            "hiatus": "6",
        }.get(str(status), "0"),
    }


def get_comic_info(
    image_count,
    reading_direction,
    one_image_at_a_time,
    chapter_name=None,
    series_name=None,
    series_info=None,
):
    """
    The "ComicInfo.xml" for a comic file, or None if it has nothing to say. Reader apps that read it (Kavita, Komga) show the series, volume, chapter number and title from it ("chapter_name": the chapter folder's name, see "get_chapter_name_parts"; "series_name": its series folder), and with "series_info" (what MangaDex says, see "get_series_fields") the full title, description, authors, genres and tags. Panels only uses the file's name. Manga (and 4-koma) is marked right to left, so pages turn the right way. With "one_image_at_a_time" (panels), every image is marked as a two-page spread, so apps in two-page view still show one panel at a time instead of putting two narrow panels side by side.
    """
    volume, number, title = get_chapter_name_parts(chapter_name)
    series_fields = get_series_fields(series_info)
    fields = {
        "Series": series_fields.get("Series") or series_name,
        "LocalizedSeries": series_fields.get("LocalizedSeries"),
        "Volume": volume,
        "Number": number,
        "Title": title,
        **{
            name: series_fields.get(name)
            for name in (
                "Summary",
                "Writer",
                "Penciller",
                "Genre",
                "Tags",
                "Year",
                "Web",
            )
        },
    }
    root = ElementTree.Element("ComicInfo")
    for name, value in fields.items():
        if value:
            ElementTree.SubElement(root, name).text = str(value)
    if reading_direction in ("rtl", "4koma"):
        ElementTree.SubElement(root, "Manga").text = "YesAndRightToLeft"
    if one_image_at_a_time:
        pages = ElementTree.SubElement(root, "Pages")
        for index in range(image_count):
            ElementTree.SubElement(pages, "Page", Image=str(index), DoublePage="true")
    if not len(root):
        return None
    return f'<?xml version="1.0" encoding="utf-8"?>\n{ElementTree.tostring(root, encoding="unicode")}\n'


def get_small_comic_file_image(image_path):
    """
    The image as a small WebP for a comic file: no bigger than a tablet's screen, and grayscale if it's black and white.
    """
    from PIL import Image
    from panelyze.janai import is_color_image

    with Image.open(image_path) as image:
        image = image.convert("RGB")
        is_color = is_color_image(image)
        image.thumbnail(SMALL_COMIC_FILE_IMAGE_SIZE, Image.Resampling.LANCZOS)
        if not is_color:
            image = image.convert("L")

        output = io.BytesIO()
        # "method=4" (Pillow's default) is about 3x faster than 6, for files about 1% bigger.
        image.save(output, "WEBP", quality=WEBP_QUALITY, method=4)
        return output.getvalue()


def is_valid_number(value):
    """
    Checks if the input value is a valid number (int or float).
    Returns True if valid, False otherwise.
    """
    try:
        # Try converting to float (covers both int and float cases). "nan" and "inf" convert too, so reject them.
        return math.isfinite(float(value))
    except (ValueError, TypeError):
        return False


def utils_load_dotenv():
    env_path = ".env"
    load_dotenv(env_path)


def modify_filename(filepath, suffix):
    # Get the file directory, base name without extension, and extension
    directory, filename = os.path.split(filepath)
    basename, ext = os.path.splitext(filename)

    # Create the new file name by adding the suffix
    new_filename = f"{basename}-{suffix}{ext}"

    # Combine the directory with the new file name
    return os.path.join(directory, new_filename)


def get_from_site(site, url, retries=2, wait_seconds=2, **kwargs):
    """
    "requests.get(url, **kwargs)" for a download source ("site" is its name, e.g. "The Internet Archive"). When the site doesn't answer (no connection, or a server error), it's tried again "retries" times, waiting 2 s, then 4 s, and then it stops with a message saying it's the site, not the user. A timeout isn't tried again: it has already waited long enough.
    """
    import requests

    problem = None
    for attempt in range(retries + 1):
        try:
            response = requests.get(url, **kwargs)
        except requests.Timeout as error:
            print(f"{site} didn't answer in time ({error}).")
            raise RuntimeError(
                f"{site} didn't answer in time. It may be down or slow right now; try again later."
            ) from None
        except requests.ConnectionError as error:
            problem = f"no connection: {error}"
        else:
            if response.status_code < 500:
                return response
            problem = f"error {response.status_code}"
            response.close()
        if attempt < retries:
            wait = wait_seconds * (attempt + 1)
            print(f"{site} didn't answer ({problem}). Trying again in {wait} s...")
            # Imported here: the Status view imports this module.
            from panelyze.gui_classes.ProgressPanel import report_progress

            report_progress(detail=f"{site} isn't answering, trying again...")
            time.sleep(wait)
    print(f"{site} didn't answer ({problem}).")
    raise RuntimeError(
        f"{site} isn't responding right now. It may be down; try again later (or check your internet connection)."
    )
