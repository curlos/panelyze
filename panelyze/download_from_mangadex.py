import os
import re
import sys
import requests
from panelyze.gui_classes.ProgressPanel import report_progress
from panelyze.utils import (
    set_cancel_click,
    READING_DIRECTION_FILE_NAME,
    SERIES_INFO_FILE_NAME,
    DownloadCancelled,
    DownloadSummary,
    ProcessManager,
    is_image_file,
    is_running_as_packaged_app,
    natural_sort_key,
    pluralize,
    write_info_file,
)
import flet as ft

MANGADEX_API_URL = "https://api.mangadex.org"
# Languages written right to left. Comics first made in one of these are read right to left too, like manga (MangaDex's "originalLanguage" codes).
RIGHT_TO_LEFT_LANGUAGES = ("ja", "ar", "he", "fa", "ur", "yi", "ps", "sd", "ug", "dv")

# Each manga is saved in its own folder, and each chapter in a folder named like "Vol. 1 Ch. 3 - Boss and The Panda" ("Vol. 1 Ch. 3" with no title: "{chapter.title}" brings its own " - ", see run_mangadex.py). These are the downloader's own placeholders. Plain "-d <folder>" would replace its default manga folder, and "--use-chapter-title" doesn't change these folder names.
MANGA_FOLDER_NAME = "{manga.title}"
CHAPTER_FOLDER_NAME_WITH_TITLE = "{chapter.simple_name}{chapter.title}"

all_options_with_terminal_command = {
    "use_chapter_title": ["--filename-chapter", CHAPTER_FOLDER_NAME_WITH_TITLE],
    "language": ["--language", "en"],
    "start_page": 1,
    "end_page": 9999,  # Random max value just to show what the values could look like.
    "start_chapter": 1,
    "end_chapter": 9999,
    "start_volume": 1,
    "end_volume": 99,
    "replace_existing_manga": ["--replace", "-r"],
    "no_oneshot_chapters": "--no-oneshot-chapter",
    "upload_choice": "",
}


def get_additional_terminal_options(flet_page_client_storage):
    if not flet_page_client_storage:
        return ["--filename-chapter", CHAPTER_FOLDER_NAME_WITH_TITLE]

    additional_terminal_options = []

    use_start_and_end_pages = flet_page_client_storage.get("use_start_and_end_pages")
    use_start_and_end_chapters = flet_page_client_storage.get(
        "use_start_and_end_chapters"
    )
    use_start_and_end_volumes = flet_page_client_storage.get(
        "use_start_and_end_volumes"
    )

    for key, terminal_command in all_options_with_terminal_command.items():
        storage_value = flet_page_client_storage.get(key)

        print(f"{key}: {storage_value}")

        if key == "language":
            additional_terminal_options.extend(["--language", storage_value["code"]])
        elif key == "start_page" and storage_value:
            if use_start_and_end_pages:
                additional_terminal_options.extend(["--start-page", storage_value])
        elif key == "end_page" and storage_value:
            if use_start_and_end_pages:
                additional_terminal_options.extend(["--end-page", storage_value])
        elif key == "start_chapter" and storage_value:
            if use_start_and_end_chapters:
                additional_terminal_options.extend(["--start-chapter", storage_value])
        elif key == "end_chapter" and storage_value:
            if use_start_and_end_chapters:
                additional_terminal_options.extend(["--end-chapter", storage_value])
        elif key == "start_volume" and storage_value:
            if use_start_and_end_volumes:
                additional_terminal_options.extend(["--start-volume", storage_value])
        elif key == "end_volume" and storage_value:
            if use_start_and_end_volumes:
                additional_terminal_options.extend(["--end-volume", storage_value])
        elif key == "upload_choice":
            # By default, the downloader takes the newest upload of each chapter.
            preferred_group = (
                flet_page_client_storage.get("preferred_group") or ""
            ).strip()
            if storage_value == "first":
                additional_terminal_options.extend(["--order", "oldest"])
            elif storage_value == "group" and preferred_group:
                # This group's upload of each chapter, or the newest when that group skipped the chapter (made to work in run_mangadex.py: "use_other_uploads_for_chapters_the_group_skipped").
                additional_terminal_options.extend(
                    [
                        "--group",
                        preferred_group,
                        "--group-nomatch-behaviour",
                        "fallback",
                    ]
                )
        elif storage_value:
            if isinstance(terminal_command, list):
                additional_terminal_options.extend(terminal_command)
            else:
                additional_terminal_options.append(terminal_command)

    print(additional_terminal_options)

    return additional_terminal_options


def get_download_folder(output_directory):
    """
    The "-d" value: the manga's own folder inside the output folder. The braces of the placeholder are the downloader's, so any braces in the output folder's own name are escaped.
    """
    escaped_output_directory = output_directory.replace("{", "{{").replace("}", "}}")

    return os.path.join(escaped_output_directory, MANGA_FOLDER_NAME)


def get_tidy_chapter_folder_name(folder_name):
    """
    A chapter without a title downloaded before 2026-12-02 is named "Vol. 1 Ch. 3 - " (see "CHAPTER_FOLDER_NAME_WITH_TITLE"). This drops the dash that has nothing after it, for showing the name. The folder itself keeps the downloader's name: the downloader finds a chapter's pages by it, and a renamed folder was downloaded again into a second "Vol. 1 Ch. 3 - " folder.
    """
    return re.sub(r"\s*-\s*$", "", folder_name)


def get_mangadex_downloader_command():
    """
    How to start "mangadex-downloader" in its own process (so it can be cancelled and its output shown line by line).
    """
    # In the packaged app, "sys.executable" is Panelyze itself, not Python. Panelyze runs only the downloader when it's started with "--run-mangadex" (see the top of "gui.py").
    if is_running_as_packaged_app():
        return [sys.executable, "--run-mangadex"]

    return [sys.executable, os.path.join(os.path.dirname(__file__), "run_mangadex.py")]


def parse_mangadex_progress_line(line):
    """
    What a line of "mangadex-downloader" output says about its progress: ("page", chapter name, page number) when it starts a page, ("finished", chapter number) when a chapter is done, or None for any other line. It doesn't say how many pages or chapters there will be, so only what's been done so far can be shown.
    """
    page_match = re.search(r"Downloading (.+) page (\d+)\s*$", line)
    if page_match:
        # The scanlation group, like "[Some Scans]", isn't needed.
        chapter_name = re.sub(r"^\[.*?\]\s*", "", page_match.group(1))
        return ("page", chapter_name, int(page_match.group(2)))

    finished_match = re.search(r"Finished download chapter (\S+)", line)
    if finished_match:
        return ("finished", finished_match.group(1))

    return None


def get_mangadex_progress_reporter():
    """
    A function to call with each line of "mangadex-downloader" output, which updates the progress panel.
    """
    chapters_downloaded = 0

    def report_line(line):
        nonlocal chapters_downloaded
        progress = parse_mangadex_progress_line(line)

        if not progress:
            return

        if progress[0] == "finished":
            chapters_downloaded += 1
            report_progress(detail=f"{chapters_downloaded} chapter(s) downloaded")
            return

        _, chapter_name, page_number = progress
        done_text = (
            f"{chapters_downloaded} chapter(s) downloaded · "
            if chapters_downloaded
            else ""
        )
        report_progress(
            detail=f"{done_text}Downloading {chapter_name}, page {page_number}"
        )

    return report_line


def get_reading_direction_from_manga(manga_attributes):
    """
    The reading direction of a series, from its MangaDex attributes: "webtoon" for the "Long Strip" tag, "4koma" for the "4-Koma" tag (or "ltr" if it wasn't first made in a right-to-left language), otherwise "rtl" or "ltr" from its original language. Translating a series only changes its text, not how its pages are laid out, so the chapter's own language doesn't matter.
    """
    tag_names = {
        tag["attributes"]["name"].get("en")
        for tag in manga_attributes.get("tags") or []
    }
    is_right_to_left = (
        manga_attributes.get("originalLanguage") in RIGHT_TO_LEFT_LANGUAGES
    )

    if "Long Strip" in tag_names:
        return "webtoon"
    if "4-Koma" in tag_names and is_right_to_left:
        return "4koma"
    return "rtl" if is_right_to_left else "ltr"


def get_series_info_from_mangadex(mangadex_url):
    """
    What MangaDex says about the series a MangaDex series or chapter URL belongs to: its whole answer (title, description, tags, status, year..., and its authors' and artists' names), saved with each chapter (see "SERIES_INFO_FILE_NAME"). None if it can't be found (another kind of URL, or no internet).
    """
    if not re.search(r"/(title|chapter)/([0-9a-f-]{36})", mangadex_url):
        return None

    try:
        mangadex_id = get_manga_id(mangadex_url)
        # With the authors' and artists' names (as the downloader asks), not only their ids.
        series_info = requests.get(
            f"{MANGADEX_API_URL}/manga/{mangadex_id}?includes[]=author&includes[]=artist",
            timeout=10,
        ).json()
        # A KeyError (caught below) when it isn't a series.
        return (
            series_info if isinstance(series_info["data"]["attributes"], dict) else None
        )
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        StopIteration,
    ) as error:
        print(
            f"Couldn't get the reading direction from MangaDex ({error}). It will be guessed from the images."
        )
        return None


def get_reading_direction_from_mangadex(mangadex_url, series_info=None):
    """
    The reading direction of the series a MangaDex series or chapter URL belongs to (see "get_reading_direction_from_manga"), from what MangaDex says about it ("series_info", else asked now, see "get_series_info_from_mangadex"), or None if it can't be found.
    """
    series_info = series_info or get_series_info_from_mangadex(mangadex_url)
    if not series_info:
        return None
    return get_reading_direction_from_manga(series_info["data"]["attributes"])


# A volume's cover, added as the first page of the volume's first chapter (see "add_volume_covers"). The name sorts before the downloader's pages ("00.png", "01.png", ...), both by number ("natural_sort_key": 0, then "-" before ".") and letter by letter.
# Sorts before the downloader's first page ("00.png") both in the order every step uses (by number) and in Windows Explorer ("0-volume-cover" came after "00.png" there). Inside a comic file the pages are numbered again (0001, 0002, ...), so reader apps keep it first too.
VOLUME_COVER_NAME = "000-volume-cover"
MANGADEX_COVERS_URL = "https://uploads.mangadex.org/covers"
# "Vol. 1 Ch. 3 - Title" (the downloader's chapter folder names, see "CHAPTER_FOLDER_NAME_WITH_TITLE"): the volume and the chapter.
VOLUME_AND_CHAPTER_IN_FOLDER_NAME = re.compile(r"^Vol\. (\S+) Ch\. (\S+)")


def get_manga_id(mangadex_url):
    """
    The series' MangaDex id from a series or chapter URL (a chapter's is looked up), or None.
    """
    match = re.search(r"/(title|chapter)/([0-9a-f-]{36})", mangadex_url)
    if not match:
        return None
    kind, mangadex_id = match.groups()
    if kind == "title":
        return mangadex_id
    chapter = requests.get(
        f"{MANGADEX_API_URL}/chapter/{mangadex_id}", timeout=10
    ).json()
    return next(
        relationship["id"]
        for relationship in chapter["data"]["relationships"]
        if relationship["type"] == "manga"
    )


def as_number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def get_first_chapter_of_each_volume(manga_id, language_code):
    """
    The number of each volume's first chapter in "language_code" on MangaDex, as {"1": 1.0, "2": 8.0, ...}. From MangaDex's list of the series' chapters, not from what was downloaded, so it's the same chapter every time. Chapters with no volume ("none") have no cover.
    """
    aggregate = requests.get(
        f"{MANGADEX_API_URL}/manga/{manga_id}/aggregate",
        params={"translatedLanguage[]": language_code},
        timeout=10,
    ).json()
    first_chapters = {}
    for volume, volume_info in (aggregate.get("volumes") or {}).items():
        chapters = (volume_info or {}).get("chapters") or {}
        numbers = [as_number(chapter) for chapter in chapters]
        numbers = [number for number in numbers if number is not None]
        if volume != "none" and numbers:
            first_chapters[volume] = min(numbers)
    return first_chapters


def limit_chapters_to_volumes(
    options, manga_id, language_code, start_volume, end_volume
):
    """
    "Only some volumes": the downloader always adds the chapters with no volume (often a running series' newest ones, e.g. ch. 70 with "volumes 7 to 7"). So the chapters of those volumes, from MangaDex's chapter list, are also given as a chapter range (inside the one the user set, if any), which leaves the others out. Changes "options" (the downloader's arguments). If MangaDex can't be reached, the downloader's own volume range still applies.
    """
    start, end = as_number(start_volume), as_number(end_volume)
    try:
        aggregate = requests.get(
            f"{MANGADEX_API_URL}/manga/{manga_id}/aggregate",
            params={"translatedLanguage[]": language_code},
            timeout=10,
        ).json()
    except (requests.RequestException, ValueError) as error:
        print(f"Couldn't look up the chapters of those volumes: {error}")
        return
    numbers = []
    for volume, volume_info in (aggregate.get("volumes") or {}).items():
        volume_number = as_number(volume)
        if (
            volume_number is None
            or (start is not None and volume_number < start)
            or (end is not None and volume_number > end)
        ):
            continue
        for chapter in (volume_info or {}).get("chapters") or {}:
            if as_number(chapter) is not None:
                numbers.append(as_number(chapter))
    if not numbers:
        return
    for flag, value, pick in (
        ("--start-chapter", min(numbers), max),
        ("--end-chapter", max(numbers), min),
    ):
        if flag in options:
            index = options.index(flag) + 1
            set_value = as_number(options[index])
            options[index] = (
                f"{value if set_value is None else pick(set_value, value):g}"
            )
        else:
            options.extend([flag, f"{value:g}"])


def get_volume_cover_urls(manga_id, language_code):
    """
    The cover image of each volume, as {"1": url, ...}: like the downloader's own volume covers, the one in "language_code", else in the series' original language, else any (a Japanese cover is fine: it's the art that matters).
    """
    manga = requests.get(f"{MANGADEX_API_URL}/manga/{manga_id}", timeout=10).json()
    original_language = manga["data"]["attributes"].get("originalLanguage")
    # A long series has hundreds of covers (one per volume and language), 100 at a time.
    covers, offset, total = [], 0, 1
    while offset < total:
        page = requests.get(
            f"{MANGADEX_API_URL}/cover",
            params={"manga[]": manga_id, "limit": 100, "offset": offset},
            timeout=10,
        ).json()
        covers += page.get("data") or []
        offset += 100
        total = page.get("total") or 0
    preference = {language_code: 0, original_language: 1}
    best = {}
    for cover in covers:
        attributes = cover["attributes"]
        volume, rank = (
            attributes.get("volume"),
            preference.get(attributes.get("locale"), 2),
        )
        if volume and (volume not in best or rank < best[volume][0]):
            best[volume] = (
                rank,
                f"{MANGADEX_COVERS_URL}/{manga_id}/{attributes['fileName']}",
            )
    return {volume: url for volume, (_, url) in best.items()}


def has_volume_cover(chapter_folder):
    return any(
        os.path.splitext(name)[0] == VOLUME_COVER_NAME
        for name in os.listdir(chapter_folder)
    )


def add_volume_covers(mangadex_url, language_code, chapter_folders):
    """
    Add each volume's cover as the first page of the volume's first chapter, among "chapter_folders" (this download's chapters), like opening a printed volume. Only when it isn't there yet, so downloading again doesn't add it twice. Returns how many were added. MangaDex only (the downloader's own "--use-volume-cover" only works for whole volumes in one file, not a folder per chapter).
    """
    folders = []
    for folder in chapter_folders:
        match = VOLUME_AND_CHAPTER_IN_FOLDER_NAME.match(os.path.basename(folder))
        if match and os.path.isdir(folder) and not has_volume_cover(folder):
            folders.append((folder, match.group(1), as_number(match.group(2))))
    if not folders:
        return 0
    try:
        # A MangaDex list (several series) has no one series to ask about.
        manga_id = get_manga_id(mangadex_url)
        if not manga_id:
            return 0
        first_chapters = get_first_chapter_of_each_volume(manga_id, language_code)
        firsts = [
            (folder, volume)
            for folder, volume, chapter in folders
            if chapter is not None and first_chapters.get(volume) == chapter
        ]
        if not firsts:
            return 0
        cover_urls = get_volume_cover_urls(manga_id, language_code)
        added = 0
        for folder, volume in firsts:
            url = cover_urls.get(volume)
            if not url:
                continue
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            extension = os.path.splitext(url)[1] or ".jpg"
            with open(
                os.path.join(folder, VOLUME_COVER_NAME + extension), "wb"
            ) as file:
                file.write(response.content)
            print(f"Added the Vol. {volume} cover to {os.path.basename(folder)}")
            added += 1
        return added
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        StopIteration,
        OSError,
    ) as error:
        print(f"Couldn't add the volume covers from MangaDex ({error}).")
        return 0


def get_changed_chapter_folders(output_directory, chapter_folders_before):
    """
    The chapter folders that are new or changed since "chapter_folders_before" (see "get_chapter_folders").
    """
    return [
        chapter_directory
        for chapter_directory, changed_at in get_chapter_folders(
            output_directory
        ).items()
        if chapter_folders_before.get(chapter_directory) != changed_at
    ]


def get_chapter_folders(output_directory):
    """
    Each chapter folder (<output>/<manga>/<chapter>) in the output folder, with when it was last changed.
    """
    if not os.path.isdir(output_directory):
        return {}

    chapter_folders = {}
    for manga_folder_name in os.listdir(output_directory):
        manga_directory = os.path.join(output_directory, manga_folder_name)
        if not os.path.isdir(manga_directory):
            continue

        for chapter_folder_name in os.listdir(manga_directory):
            chapter_directory = os.path.join(manga_directory, chapter_folder_name)
            if os.path.isdir(chapter_directory):
                chapter_folders[chapter_directory] = os.path.getmtime(chapter_directory)

    return chapter_folders


def save_reading_direction(output_directory, reading_direction, chapter_folders_before):
    """
    Save "reading_direction" next to the images of each chapter folder that's new or changed since "chapter_folders_before" (see "get_chapter_folders"). The output folder can hold other series too, so the chapters from earlier downloads are left alone.
    """
    for chapter_directory, changed_at in get_chapter_folders(output_directory).items():
        if chapter_folders_before.get(chapter_directory) != changed_at:
            with open(
                os.path.join(chapter_directory, READING_DIRECTION_FILE_NAME),
                "w",
                encoding="utf-8",
            ) as file:
                file.write(reading_direction)


def get_download_summary(
    output_directory, chapter_folders_before, series_name=None, chapter_name=None
):
    """
    The result of a download in one line, like "Downloaded Slam Dunk Vol. 1 Ch. 3 - Blood · 20 pages" or "Downloaded Slam Dunk: 3 chapters · 77 pages". It's worked out from the chapter folders that are new or changed since "chapter_folders_before" (see "get_chapter_folders"), or None when there are none. "series_name" and "chapter_name" are used instead of the folders' names, if given.
    """
    changed_folders = get_changed_chapter_folders(
        output_directory, chapter_folders_before
    )
    if not changed_folders:
        return None

    page_count = sum(
        1
        for chapter_directory in changed_folders
        for file_name in os.listdir(chapter_directory)
        if is_image_file(file_name)
    )
    if not series_name:
        series_names = {
            os.path.basename(os.path.dirname(folder)) for folder in changed_folders
        }
        series_name = (
            next(iter(series_names))
            if len(series_names) == 1
            else pluralize(len(series_names), "series")
        )

    if len(changed_folders) == 1:
        chapter_name = chapter_name or get_tidy_chapter_folder_name(
            os.path.basename(changed_folders[0])
        )
        return DownloadSummary(
            f"Downloaded {series_name} {chapter_name} · {pluralize(page_count, 'page')}",
            changed_folders[0],
            changed_folders,
        )
    return DownloadSummary(
        f"Downloaded {series_name}: {pluralize(len(changed_folders), 'chapter')} · {pluralize(page_count, 'page')}",
        os.path.commonpath(changed_folders),
        changed_folders,
    )


def download_from_mangadex(
    mangadex_url_to_download_from: str = "",
    output_directory: str = "",
    terminal_output_list_view: ft.ListView | None = None,
    flet_page_client_storage=None,
    cancel_process_button=None,
) -> str:
    """
    @description Use the third-party "mangadex_downloader" command line tool to download manga from the given URL. URL must be a valid MangaDex URL. Returns what was downloaded in one line (see "get_download_summary"), and raises "DownloadCancelled" if the user cancelled.
    @IMPORTANT "mangadex_downloader" MUST be installed on your system to use this.
    """

    additional_terminal_options = get_additional_terminal_options(
        flet_page_client_storage
    )

    terminal_command = get_mangadex_downloader_command() + [
        mangadex_url_to_download_from,
        "-d",
        get_download_folder(output_directory),
    ]

    if flet_page_client_storage and flet_page_client_storage.get(
        "use_start_and_end_volumes"
    ):
        start_volume = flet_page_client_storage.get("start_volume")
        end_volume = flet_page_client_storage.get("end_volume")
        # A series link (a range of volumes can't be used with a chapter link, see "check_chapter_range_fits_link").
        manga_id = (
            (start_volume or end_volume)
            and "/title/" in mangadex_url_to_download_from
            and get_manga_id(mangadex_url_to_download_from)
        )
        if manga_id:
            language = flet_page_client_storage.get("language") or {}
            limit_chapters_to_volumes(
                additional_terminal_options,
                manga_id,
                language.get("code") or "en",
                start_volume,
                end_volume,
            )

    terminal_command.extend(additional_terminal_options)

    process_manager = ProcessManager()
    chapter_folders_before = get_chapter_folders(output_directory)

    if cancel_process_button:
        set_cancel_click(
            cancel_process_button,
            process_manager.cancel_process,
            "Stopping the download...",
        )

    # No output folder is given, so it doesn't open Finder by itself: the Download tab opens the folder that was downloaded, for every kind of link.
    report_line = get_mangadex_progress_reporter()
    # Where the downloader keeps the series and which chapters it found already downloaded, so "Nothing new" can still open their folder.
    series_folders, verified_chapters = [], []

    def on_line(line):
        report_line(line)
        series_match = re.search(r'Download directory is set to "(.+)"', line)
        if series_match:
            series_folders.append(series_match.group(1))
        verified_match = re.search(r"'(.+)' is verified", line)
        if verified_match:
            name = verified_match.group(1)
            # Windows drops a space or dot at the end of a folder name ("Vol. 78 Ch. 784 - " for a chapter with no title): that path seems to be there, but the folder's pages can't be listed through it.
            if os.name == "nt":
                name = name.rstrip(" .")
            verified_chapters.append(name)

    process_manager.monitor_terminal_output(
        terminal_command, terminal_output_list_view, on_line=on_line
    )

    if process_manager.cancelled:
        raise DownloadCancelled("Download stopped")

    # Only after a download that finished (not one that was cancelled or failed).
    process = process_manager.process
    series_info = (
        get_series_info_from_mangadex(mangadex_url_to_download_from)
        if process and process.returncode == 0
        else None
    )
    reading_direction = (
        get_reading_direction_from_mangadex(mangadex_url_to_download_from, series_info)
        if series_info
        else None
    )
    if reading_direction:
        print(f"Reading direction from MangaDex: {reading_direction}")
        save_reading_direction(
            output_directory, reading_direction, chapter_folders_before
        )

    summary = get_download_summary(output_directory, chapter_folders_before)
    # The chapters asked for that were already there count as what was downloaded too, so the later tabs get everything the link asked for (e.g. ch. 1.5 again, not the whole series).
    verified_folders = []
    for name in verified_chapters:
        for series in series_folders:
            folder = os.path.join(series, name)
            if os.path.isdir(folder) and folder not in verified_folders:
                verified_folders.append(folder)
                break
    if summary:
        # In reading order, new and already there mixed.
        summary.folders = sorted(
            set(summary.folders + verified_folders), key=natural_sort_key
        )
    # The volume covers go in after the summary is worked out, so a chapter that was already there isn't counted as downloaded because its cover was added.
    # Also for chapters that were already there ("Nothing new"), so turning covers on and downloading again adds them.
    if (
        process
        and process.returncode == 0
        and flet_page_client_storage
        and flet_page_client_storage.get("use_volume_cover")
    ):
        language = flet_page_client_storage.get("language") or {}
        add_volume_covers(
            mangadex_url_to_download_from,
            language.get("code") or "en",
            summary.folders if summary else verified_folders,
        )
    # Saved after the summary is worked out, like the covers. In every chapter of this download, also the ones that were already there, so their comic files get it.
    if series_info:
        for chapter_folder in summary.folders if summary else verified_folders:
            if os.path.isdir(chapter_folder):
                write_info_file(chapter_folder, SERIES_INFO_FILE_NAME, series_info)
    if summary is None and process and process.returncode != 0:
        raise RuntimeError(
            "MangaDex couldn't download anything from that link. Check the link; if it's right, MangaDex may be down, so try again later. See the Log for details."
        )
    if summary and process and process.returncode != 0:
        # E.g. the internet went away during a chapter: what was saved is still kept and used.
        return DownloadSummary(
            f"{summary} · stopped early, so the last chapter may be incomplete (see the Log)",
            summary.folder,
            summary.folders,
        )
    if summary:
        return summary
    # The chapter's folder for one chapter, the series' folder otherwise (only one that's really there).
    # A MangaDex list of several series: the folder they're all in.
    series_folder = os.path.commonpath(series_folders) if series_folders else None
    folders = (
        [os.path.join(series_folder, verified_chapters[0])]
        if series_folder and len(verified_chapters) == 1
        else []
    )
    folders += [series_folder] if series_folder else []
    folder = next((folder for folder in folders if os.path.isdir(folder)), None)
    return DownloadSummary(
        "Nothing new to download: it's already in the folder.", folder, verified_folders
    )
