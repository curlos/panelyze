import ast
import os
import re
import sys
from pathlib import Path
import time
import zipfile
from types import SimpleNamespace

import pytest
import requests

from panelyze import download_from_mangadex
from panelyze.default_settings import DEFAULT_SETTINGS
from panelyze.download_from_mangadex import (
    add_volume_covers,
    limit_chapters_to_volumes,
    CHAPTER_FOLDER_NAME_WITH_TITLE,
    get_additional_terminal_options,
    get_chapter_folders,
    get_download_folder,
    get_reading_direction_from_manga,
    get_reading_direction_from_mangadex,
    get_tidy_chapter_folder_name,
    save_reading_direction,
    ONLY_CHAPTERS_IN_THE_VOLUMES,
)
from panelyze.utils import READING_DIRECTION_FILE_NAME, DownloadSummary
from tests.fake_gui import FakeClientStorage


def get_storage(**settings):
    storage = FakeClientStorage()
    storage.values.update(DEFAULT_SETTINGS)
    storage.values.update(settings)
    return storage


def test_chapter_titles_are_in_the_chapter_folder_names_by_default():
    options = get_additional_terminal_options(get_storage())

    assert (
        options[options.index("--filename-chapter") + 1]
        == "{chapter.simple_name}{chapter.title}"
    )
    assert CHAPTER_FOLDER_NAME_WITH_TITLE == "{chapter.simple_name}{chapter.title}"


@pytest.mark.parametrize(
    "title, folder_name",
    [
        ("Boss and The Panda", "Vol. 1 Ch. 3 - Boss and The Panda"),
        # No title: no dash with nothing after it (it was "Vol. 1 Ch. 3 - ").
        (None, "Vol. 1 Ch. 3"),
        ("", "Vol. 1 Ch. 3"),
        # Only characters a folder name can't have.
        ("???", "Vol. 1 Ch. 3"),
        ("Who? Me/You", "Vol. 1 Ch. 3 - Who MeYou"),
    ],
)
def test_the_downloader_names_a_chapter_folder_with_a_dash_only_before_a_title(
    monkeypatch, title, folder_name
):
    from mangadex_downloader.path.placeholders import Placeholder
    from panelyze.run_mangadex import use_chapter_titles_without_a_lone_dash

    # Put back after the test (the change is for the whole downloader).
    monkeypatch.setattr(
        Placeholder,
        "get_allowed_attributes",
        Placeholder.__dict__["get_allowed_attributes"],
    )
    use_chapter_titles_without_a_lone_dash()
    chapter = SimpleNamespace(
        chapter="3",
        volume="1",
        title=title,
        pages=16,
        language="en",
        name="Volume. 1 Chapter. 3",
        simple_name="Vol. 1 Ch. 3",
        groups_name="Group",
        manga_title="Slam Dunk",
    )

    placeholder = Placeholder(obj=chapter, name="Chapter")

    assert CHAPTER_FOLDER_NAME_WITH_TITLE.format(chapter=placeholder) == folder_name


def test_a_long_series_or_chapter_title_is_cut_to_60_letters(monkeypatch):
    from mangadex_downloader.path.placeholders import Placeholder
    from panelyze.run_mangadex import (
        get_short_name,
        use_chapter_titles_without_a_lone_dash,
    )

    monkeypatch.setattr(
        Placeholder,
        "get_allowed_attributes",
        Placeholder.__dict__["get_allowed_attributes"],
    )
    use_chapter_titles_without_a_lone_dash()
    # Windows' old limit is 260 letters for a whole path (when long paths aren't on): "…" shows it was cut, with no space before it.
    long_title = "Isekai Ossan " * 10
    # The series' folder ("{manga.title}").
    assert Placeholder.get_allowed_attributes()["Manga"]["title"] is get_short_name
    assert get_short_name(long_title) == long_title[:59].rstrip() + "…"
    assert get_short_name("Slam Dunk") == "Slam Dunk"
    chapter = SimpleNamespace(
        chapter="3",
        volume="1",
        title=long_title,
        pages=16,
        language="en",
        name="Volume. 1 Chapter. 3",
        simple_name="Vol. 1 Ch. 3",
        groups_name="Group",
        manga_title="Slam Dunk",
    )
    folder = CHAPTER_FOLDER_NAME_WITH_TITLE.format(
        chapter=Placeholder(obj=chapter, name="Chapter")
    )
    assert folder == "Vol. 1 Ch. 3 - " + long_title[:59].rstrip() + "…"


def test_chapter_titles_can_be_left_out_of_the_folder_names():
    options = get_additional_terminal_options(get_storage(use_chapter_title=False))

    assert "--filename-chapter" not in options


def test_by_default_the_newest_upload_of_each_chapter_is_downloaded():
    options = get_additional_terminal_options(get_storage())

    assert "--group" not in options
    assert "--order" not in options


def test_a_preferred_group_is_used_when_it_uploaded_the_chapter():
    group = "https://mangadex.org/group/4f1de6a2-f0c5-4ac5-bce5-02c7dbb67deb/mangaplus"
    options = get_additional_terminal_options(
        get_storage(upload_choice="group", preferred_group=f"  {group} ")
    )

    # Another group's upload is used for the chapters that group skipped.
    assert options[options.index("--group") : options.index("--group") + 4] == [
        "--group",
        group,
        "--group-nomatch-behaviour",
        "fallback",
    ]


def test_the_first_upload_can_be_used_instead_of_the_newest():
    options = get_additional_terminal_options(get_storage(upload_choice="first"))

    assert options[options.index("--order") + 1] == "oldest"


def test_a_group_link_is_only_used_when_that_choice_is_picked():
    options = get_additional_terminal_options(
        get_storage(
            upload_choice="newest", preferred_group="https://mangadex.org/group/x"
        )
    )

    assert "--group" not in options


@pytest.mark.parametrize(
    "setting, option",
    [
        ("no_oneshot_chapters", "--no-oneshot-chapter"),
        ("replace_existing_manga", "--replace"),
    ],
)
def test_each_download_checkbox_gives_its_downloader_option(setting, option):
    assert option in get_additional_terminal_options(get_storage(**{setting: True}))
    assert option not in get_additional_terminal_options(
        get_storage(**{setting: False})
    )


@pytest.mark.parametrize("use_range", [True, False])
def test_the_chapter_and_page_ranges_are_only_used_when_turned_on(use_range):
    options = get_additional_terminal_options(
        get_storage(
            use_start_and_end_chapters=use_range,
            start_chapter="3",
            end_chapter="5",
            use_start_and_end_pages=use_range,
            start_page="2",
            end_page="10",
            use_start_and_end_volumes=use_range,
            start_volume="1",
            end_volume="3",
        )
    )

    for option, value in (
        ("--start-chapter", "3"),
        ("--end-chapter", "5"),
        ("--start-volume", "1"),
        ("--end-volume", "3"),
        ("--start-page", "2"),
        ("--end-page", "10"),
    ):
        if use_range:
            assert options[options.index(option) + 1] == value
        else:
            assert option not in options


def test_the_picked_language_is_downloaded():
    options = get_additional_terminal_options(
        get_storage(language={"name": "Spanish", "code": "es"})
    )

    assert options[options.index("--language") + 1] == "es"


def find_checkbox(root, label):
    from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
    from tests.fake_gui import get_all_controls

    return next(
        control
        for control in get_all_controls(root)
        if isinstance(control, WrappingCheckbox)
        and any(
            getattr(part, "value", None) == label for part in get_all_controls(control)
        )
    )


@pytest.mark.parametrize(
    "label, option",
    [
        ("No Oneshot Chapters", "--no-oneshot-chapter"),
        ("Download again even if already downloaded", "--replace"),
    ],
)
def test_ticking_a_download_checkbox_in_the_tab_adds_its_option(
    make_gui, label, option
):
    from tests.fake_gui import fake_event

    gui = make_gui()
    checkbox = find_checkbox(gui.MangaDexDownloaderView.settings, label)

    assert checkbox.checkbox.on_change is not None
    checkbox.checkbox.on_change(fake_event(data="true"))
    assert option in get_additional_terminal_options(gui.page.client_storage)

    checkbox.checkbox.on_change(fake_event(data="false"))
    assert option not in get_additional_terminal_options(gui.page.client_storage)


def test_picking_a_language_in_the_tab_saves_its_code(make_gui):
    from tests.fake_gui import fake_event

    from panelyze.utils import get_all_mangadex_languages

    gui = make_gui()
    # The name the downloader gives Spanish ("es"), as listed in the dropdown.
    spanish = next(
        language["name"]
        for language in get_all_mangadex_languages()["mangadex_languages"]
        if language["code"] == "es"
    )

    gui.MangaDexDownloaderView.settings.language_dropdown.on_change(
        fake_event(data=spanish)
    )

    assert gui.page.client_storage.get("language")["code"] == "es"
    options = get_additional_terminal_options(gui.page.client_storage)
    assert options[options.index("--language") + 1] == "es"


def test_each_manga_gets_its_own_folder_in_the_output_folder():
    assert get_download_folder("/Users/me/Panelyze/Downloads") == os.path.join(
        "/Users/me/Panelyze/Downloads", "{manga.title}"
    )


def test_braces_in_the_output_folder_are_not_mistaken_for_placeholders():
    assert get_download_folder("/Users/me/{odd}") == os.path.join(
        "/Users/me/{{odd}}", "{manga.title}"
    )


def test_a_dash_with_no_title_after_it_is_dropped():
    assert get_tidy_chapter_folder_name("Vol. 1 Ch. 3 - ") == "Vol. 1 Ch. 3"
    assert get_tidy_chapter_folder_name("Vol. 1 Ch. 3 -") == "Vol. 1 Ch. 3"
    assert (
        get_tidy_chapter_folder_name("Vol. 1 Ch. 3 - Boss and The Panda")
        == "Vol. 1 Ch. 3 - Boss and The Panda"
    )
    assert get_tidy_chapter_folder_name("Vol. 1 Ch. 3") == "Vol. 1 Ch. 3"


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows can't make a folder whose name ends with a space",
)
def test_a_chapter_folder_without_a_title_keeps_the_downloader_s_name_but_the_result_line_drops_the_dash(
    tmp_path,
):
    from panelyze.download_from_mangadex import get_download_summary

    # Renaming it made the next download of the same link miss its pages and download it again (Eleceed ch. 2).
    chapter = tmp_path / "Eleceed" / "Ch. 2 - "
    chapter.mkdir(parents=True)
    (chapter / "00.jpg").write_bytes(b"page")

    summary = get_download_summary(str(tmp_path), {})

    assert summary == "Downloaded Eleceed Ch. 2 · 1 page"
    assert os.listdir(tmp_path / "Eleceed") == ["Ch. 2 - "]


MANGA_ID = "a1c7c817-4e59-43b7-9365-09675a149a6f"
CHAPTER_ID = "0b2b5c3a-1111-4222-8333-944455556666"


def get_manga_attributes(original_language, *format_tags):
    return {
        "originalLanguage": original_language,
        "tags": [
            {"attributes": {"name": {"en": tag}, "group": "format"}}
            for tag in format_tags
        ],
    }


@pytest.mark.parametrize(
    "original_language, format_tags, reading_direction",
    [
        ("ja", [], "rtl"),
        ("ar", [], "rtl"),
        ("zh", [], "ltr"),
        ("en", ["Full Color"], "ltr"),
        ("ja", ["Long Strip"], "webtoon"),
        ("ko", ["Long Strip", "4-Koma"], "webtoon"),
        ("ja", ["4-Koma"], "4koma"),
        ("en", ["4-Koma"], "ltr"),
    ],
)
def test_reading_direction_from_the_series_language_and_format(
    original_language, format_tags, reading_direction
):
    assert (
        get_reading_direction_from_manga(
            get_manga_attributes(original_language, *format_tags)
        )
        == reading_direction
    )


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def fake_mangadex_api(monkeypatch, manga_attributes):
    asked_urls = []

    def get(url, timeout):
        asked_urls.append(url)
        if "/chapter/" in url:
            return FakeResponse(
                {
                    "data": {
                        "relationships": [
                            {"type": "scanlation_group", "id": "x"},
                            {"type": "manga", "id": MANGA_ID},
                        ]
                    }
                }
            )
        return FakeResponse({"data": {"attributes": manga_attributes}})

    monkeypatch.setattr(download_from_mangadex.requests, "get", get)
    return asked_urls


def test_a_series_url_looks_up_the_series(monkeypatch):
    asked_urls = fake_mangadex_api(monkeypatch, get_manga_attributes("zh"))

    assert (
        get_reading_direction_from_mangadex(
            f"https://mangadex.org/title/{MANGA_ID}/some-title"
        )
        == "ltr"
    )
    assert asked_urls == [
        f"https://api.mangadex.org/manga/{MANGA_ID}?includes[]=author&includes[]=artist"
    ]


def test_a_chapter_url_looks_up_its_series(monkeypatch):
    asked_urls = fake_mangadex_api(monkeypatch, get_manga_attributes("ja"))

    assert (
        get_reading_direction_from_mangadex(
            f"https://mangadex.org/chapter/{CHAPTER_ID}"
        )
        == "rtl"
    )
    assert asked_urls == [
        f"https://api.mangadex.org/chapter/{CHAPTER_ID}",
        f"https://api.mangadex.org/manga/{MANGA_ID}?includes[]=author&includes[]=artist",
    ]


def test_other_urls_are_not_looked_up(monkeypatch):
    asked_urls = fake_mangadex_api(monkeypatch, get_manga_attributes("ja"))

    assert (
        get_reading_direction_from_mangadex("https://mangadex.org/list/whatever")
        is None
    )
    assert asked_urls == []


def test_no_internet_means_no_reading_direction(monkeypatch):
    def get(url, timeout):
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(download_from_mangadex.requests, "get", get)

    assert (
        get_reading_direction_from_mangadex(f"https://mangadex.org/title/{MANGA_ID}")
        is None
    )


def test_the_reading_direction_is_saved_only_in_chapters_from_this_download(tmp_path):
    old_chapter = tmp_path / "Old Manga" / "Ch. 1"
    changed_chapter = tmp_path / "Old Manga" / "Ch. 2"
    new_chapter = tmp_path / "New Manga" / "Ch. 1"
    old_chapter.mkdir(parents=True)
    changed_chapter.mkdir()
    an_hour_ago = time.time() - 3600
    os.utime(changed_chapter, (an_hour_ago, an_hour_ago))
    before = get_chapter_folders(str(tmp_path))

    # The download adds a page to "Ch. 2" and makes a new chapter.
    (changed_chapter / "page_1.png").write_bytes(b"")
    new_chapter.mkdir(parents=True)
    save_reading_direction(str(tmp_path), "ltr", before)

    assert (new_chapter / READING_DIRECTION_FILE_NAME).read_text() == "ltr"
    assert (changed_chapter / READING_DIRECTION_FILE_NAME).read_text() == "ltr"
    assert not (old_chapter / READING_DIRECTION_FILE_NAME).exists()


def test_no_chapter_folders_in_a_missing_output_folder(tmp_path):
    assert get_chapter_folders(str(tmp_path / "missing")) == {}


@pytest.mark.parametrize("returncode, saved", [(0, "ltr"), (1, None), (-15, None)])
def test_the_reading_direction_is_saved_only_after_a_finished_download(
    tmp_path, monkeypatch, returncode, saved
):
    chapter = tmp_path / "Some Manga" / "Ch. 1"

    class FakeProcessManager:
        process = None
        cancelled = False

        def monitor_terminal_output(self, *args, **kwargs):
            chapter.mkdir(parents=True)
            self.process = SimpleNamespace(returncode=returncode)

    asked_urls = fake_mangadex_api(monkeypatch, get_manga_attributes("zh"))
    monkeypatch.setattr(download_from_mangadex, "ProcessManager", FakeProcessManager)

    download_from_mangadex.download_from_mangadex(
        f"https://mangadex.org/title/{MANGA_ID}", str(tmp_path)
    )

    saved_file = chapter / READING_DIRECTION_FILE_NAME
    assert (saved_file.read_text() if saved_file.exists() else None) == saved
    assert bool(asked_urls) == (returncode == 0)


def make_chapter(output, series, chapter, page_count):
    folder = output / series / chapter
    folder.mkdir(parents=True)
    for number in range(page_count):
        (folder / f"{number:02d}.jpg").write_bytes(b"page")
    (folder / READING_DIRECTION_FILE_NAME).write_text("rtl")
    return str(folder)


def test_a_download_is_summed_up_in_one_line(tmp_path):
    from panelyze.download_from_mangadex import (
        get_chapter_folders,
        get_download_summary,
    )

    old = make_chapter(tmp_path, "Other Series", "Ch. 1", 9)
    before = get_chapter_folders(str(tmp_path))
    assert old in before

    # Nothing new yet.
    assert get_download_summary(str(tmp_path), before) is None

    chapter_3 = make_chapter(tmp_path, "Slam Dunk", "Vol. 1 Ch. 3 - Blood", 20)
    summary = get_download_summary(str(tmp_path), before)
    assert summary == "Downloaded Slam Dunk Vol. 1 Ch. 3 - Blood · 20 pages"
    # What the later tabs work on.
    assert summary and summary.folders == [chapter_3]

    chapter_4 = make_chapter(tmp_path, "Slam Dunk", "Vol. 1 Ch. 4", 1)
    # Older downloads aren't counted, and the reading direction file isn't a page.
    summary = get_download_summary(str(tmp_path), before)
    assert summary == "Downloaded Slam Dunk: 2 chapters · 21 pages"
    assert summary and sorted(summary.folders) == [chapter_3, chapter_4]
    assert (
        get_download_summary(str(tmp_path), before, series_name="Slam Dunk!")
        == "Downloaded Slam Dunk!: 2 chapters · 21 pages"
    )


def run_fake_mangadex_download(
    tmp_path,
    monkeypatch,
    returncode=0,
    cancelled=False,
    make_chapter_folder=True,
    lines=(),
):
    class FakeProcessManager:
        process = None

        def __init__(self):
            self.cancelled = cancelled

        def monitor_terminal_output(self, *args, on_line=None, **kwargs):
            assert on_line is not None
            for line in lines:
                on_line(line)
            if make_chapter_folder:
                make_chapter(tmp_path, "Slam Dunk", "Vol. 1 Ch. 3", 5)
            self.process = SimpleNamespace(returncode=returncode)

    fake_mangadex_api(monkeypatch, get_manga_attributes("ja"))
    monkeypatch.setattr(download_from_mangadex, "ProcessManager", FakeProcessManager)
    return download_from_mangadex.download_from_mangadex(
        f"https://mangadex.org/title/{MANGA_ID}", str(tmp_path)
    )


def test_a_finished_mangadex_download_returns_what_was_downloaded(
    tmp_path, monkeypatch
):
    assert (
        run_fake_mangadex_download(tmp_path, monkeypatch)
        == "Downloaded Slam Dunk Vol. 1 Ch. 3 · 5 pages"
    )


def test_a_cancelled_mangadex_download_says_so(tmp_path, monkeypatch):
    from panelyze.utils import DownloadCancelled

    with pytest.raises(DownloadCancelled):
        run_fake_mangadex_download(
            tmp_path, monkeypatch, returncode=-15, cancelled=True
        )


def test_a_mangadex_download_that_got_nothing_is_an_error(tmp_path, monkeypatch):
    with pytest.raises(RuntimeError, match="couldn't download anything from that link"):
        run_fake_mangadex_download(
            tmp_path, monkeypatch, returncode=1, make_chapter_folder=False
        )


def test_a_mangadex_link_that_is_already_downloaded_is_not_an_error(
    tmp_path, monkeypatch
):
    assert "Nothing new" in run_fake_mangadex_download(
        tmp_path, monkeypatch, make_chapter_folder=False
    )


def test_a_download_summary_is_a_line_of_text_that_knows_its_folder(tmp_path):
    from panelyze.download_from_mangadex import (
        get_chapter_folders,
        get_download_summary,
    )

    before = get_chapter_folders(str(tmp_path))
    one = make_chapter(tmp_path, "Slam Dunk", "Vol. 1 Ch. 3", 2)

    summary = get_download_summary(str(tmp_path), before)
    assert summary == "Downloaded Slam Dunk Vol. 1 Ch. 3 · 2 pages"
    assert isinstance(summary, DownloadSummary) and summary.folder == one

    make_chapter(tmp_path, "Slam Dunk", "Vol. 1 Ch. 4", 2)
    # Several chapters: the series' folder.
    summary = get_download_summary(str(tmp_path), before)
    assert isinstance(summary, DownloadSummary) and summary.folder == str(
        tmp_path / "Slam Dunk"
    )


def test_a_mangadex_link_that_is_already_downloaded_still_knows_its_folder(
    tmp_path, monkeypatch
):
    chapter = tmp_path / "Slam Dunk" / "Vol. 1 Ch. 3 - Goku's Charge"
    chapter.mkdir(parents=True)
    # What the downloader prints when everything is already there.
    series_line = f'[INFO] Download directory is set to "{tmp_path / "Slam Dunk"}"'

    one = run_fake_mangadex_download(
        tmp_path,
        monkeypatch,
        make_chapter_folder=False,
        lines=[
            series_line,
            "[INFO] 'Vol. 1 Ch. 3 - Goku's Charge' is verified. no need to re-download",
        ],
    )
    several = run_fake_mangadex_download(
        tmp_path,
        monkeypatch,
        make_chapter_folder=False,
        lines=[
            series_line,
            "[INFO] 'Vol. 1 Ch. 3' is verified. no need to re-download",
            "[INFO] 'Vol. 1 Ch. 4' is verified. no need to re-download",
        ],
    )

    # One chapter: its folder. Several: the series' folder (opened in Finder by the Download tab).
    assert isinstance(one, DownloadSummary) and isinstance(several, DownloadSummary)
    assert one.folder == str(chapter)
    assert several.folder == str(tmp_path / "Slam Dunk")
    # A MangaDex list of several series: the folder they're all in.
    (tmp_path / "Bleach").mkdir()
    listed = run_fake_mangadex_download(
        tmp_path,
        monkeypatch,
        make_chapter_folder=False,
        lines=[
            series_line,
            "[INFO] 'Vol. 1 Ch. 3' is verified.",
            f'[INFO] Download directory is set to "{tmp_path / "Bleach"}"',
        ],
    )
    assert isinstance(listed, DownloadSummary) and listed.folder == str(tmp_path)


@pytest.mark.skipif(os.name != "nt", reason="Only Windows drops the space")
def test_a_chapter_with_no_title_already_there_is_found_without_its_trailing_space(
    tmp_path, monkeypatch
):
    # A chapter with no title is "Vol. 78 Ch. 784 - ", but Windows saves the folder as "Vol. 78 Ch. 784 -". The path with the space seems to be there, but its pages can't be listed (the comic file failed with "The system cannot find the path specified").
    chapter = tmp_path / "One Piece" / "Vol. 78 Ch. 784 -"
    chapter.mkdir(parents=True)
    (chapter / "1.png").write_bytes(b"")

    summary = run_fake_mangadex_download(
        tmp_path,
        monkeypatch,
        make_chapter_folder=False,
        lines=[
            f'[INFO] Download directory is set to "{tmp_path / "One Piece"}"',
            "[INFO] 'Vol. 78 Ch. 784 - ' is verified. no need to re-download",
        ],
    )

    assert isinstance(summary, DownloadSummary)
    assert summary.folder == str(chapter)
    assert summary.folders == [str(chapter)]
    assert sorted(os.listdir(summary.folder)) == ["1.png", "series-info.json"]


def test_a_mangadex_download_that_stopped_partway_says_so(tmp_path, monkeypatch):
    summary = run_fake_mangadex_download(tmp_path, monkeypatch, returncode=1)

    assert (
        summary
        == "Downloaded Slam Dunk Vol. 1 Ch. 3 · 5 pages · stopped early, so the last chapter may be incomplete (see the Log)"
    )
    # Its folder is still opened, and filled in as the next tab's input.
    assert isinstance(summary, DownloadSummary) and summary.folder == str(
        tmp_path / "Slam Dunk" / "Vol. 1 Ch. 3"
    )


def test_a_mangadex_download_counts_the_chapters_already_there_as_downloaded(
    tmp_path, monkeypatch
):
    series = tmp_path / "Slam Dunk"
    for name in ("Vol. 1 Ch. 1", "Vol. 1 Ch. 1.5", "Vol. 1 Ch. 2"):
        make_chapter(tmp_path, "Slam Dunk", name, 3)
    series_line = f'[INFO] Download directory is set to "{series}"'

    # Ch. 1.5 again: nothing new, but the later tabs get ch. 1.5, not the whole series.
    again = run_fake_mangadex_download(
        tmp_path,
        monkeypatch,
        make_chapter_folder=False,
        lines=[
            series_line,
            "[INFO] 'Vol. 1 Ch. 1.5' is verified. no need to re-download",
        ],
    )
    assert isinstance(again, DownloadSummary)
    assert again.folders == [str(series / "Vol. 1 Ch. 1.5")]

    # Ch. 1.5 (already there) and ch. 3 (new): both, in reading order.
    mixed = run_fake_mangadex_download(
        tmp_path,
        monkeypatch,
        lines=[
            series_line,
            "[INFO] 'Vol. 1 Ch. 1.5' is verified. no need to re-download",
        ],
    )
    assert isinstance(mixed, DownloadSummary)
    assert mixed.folders == [
        str(series / "Vol. 1 Ch. 1.5"),
        str(series / "Vol. 1 Ch. 3"),
    ]


MANGA_ID = "7991e715-40ae-4c3e-b0e0-aa8bee90ece7"


def fake_mangadex(monkeypatch, covers, chapters_by_volume, original_language="ja"):
    """
    MangaDex's answers for "add_volume_covers": the series, its chapters by volume, its covers ([(volume, locale, file name)]) and each cover's image (its own URL as bytes). Returns the URLs asked for.
    """
    asked = []

    def get(url, params=None, timeout=None):
        asked.append(url)
        if url.endswith("/aggregate"):
            data = {
                "volumes": {
                    volume: {"chapters": {chapter: {} for chapter in chapters}}
                    for volume, chapters in chapters_by_volume.items()
                }
            }
        elif url.endswith(f"/manga/{MANGA_ID}"):
            data = {"data": {"attributes": {"originalLanguage": original_language}}}
        elif url.endswith("/cover"):
            # 100 at a time, like MangaDex.
            offset = (params or {}).get("offset", 0)
            data = {
                "data": [
                    {
                        "attributes": {
                            "volume": volume,
                            "locale": locale,
                            "fileName": name,
                        }
                    }
                    for volume, locale, name in covers[offset : offset + 100]
                ],
                "total": len(covers),
            }
        else:
            return SimpleNamespace(content=url.encode(), raise_for_status=lambda: None)
        return SimpleNamespace(json=lambda: data)

    monkeypatch.setattr(download_from_mangadex.requests, "get", get)
    return asked


def make_chapters(tmp_path, *names):
    folders = []
    for name in names:
        folder = tmp_path / "Shachou" / name
        folder.mkdir(parents=True)
        (folder / "00.png").write_bytes(b"page")
        folders.append(str(folder))
    return folders


def test_each_volume_cover_goes_first_in_the_volume_first_chapter_only(
    tmp_path, monkeypatch
):
    from panelyze.utils import natural_sort_key

    fake_mangadex(
        monkeypatch,
        covers=[
            ("1", "ja", "one-ja.jpg"),
            ("2", "ja", "two-ja.png"),
            ("2", "en", "two-en.jpg"),
        ],
        chapters_by_volume={"1": ["1", "1.5", "2"], "2": ["8", "9"], "none": ["70"]},
    )
    ch1, ch2, ch8, ch9, ch70 = make_chapters(
        tmp_path,
        "Vol. 1 Ch. 1 - Boss and The Park",
        "Vol. 1 Ch. 2 - Boss and The Swing",
        "Vol. 2 Ch. 8 - Boss and The Patience",
        "Vol. 2 Ch. 9",
        "Ch. 70",
    )
    url = f"https://mangadex.org/title/{MANGA_ID}"

    assert add_volume_covers(url, "en", [ch1, ch2, ch8, ch9, ch70]) == 2

    # First, before the downloader's "00.png", in the order every step uses (by number) and in Windows Explorer.
    assert sorted(os.listdir(ch1), key=natural_sort_key) == [
        "000-volume-cover.jpg",
        "00.png",
    ]
    if sys.platform == "win32":
        import ctypes
        import functools

        explorer_compare = ctypes.windll.shlwapi.StrCmpLogicalW
        explorer_compare.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        assert (
            sorted(
                ["00.png", "01.png", "000-volume-cover.jpg"],
                key=functools.cmp_to_key(explorer_compare),
            )[0]
            == "000-volume-cover.jpg"
        )
    with open(os.path.join(ch1, "000-volume-cover.jpg"), "rb") as cover:
        assert cover.read().endswith(b"/one-ja.jpg")  # Only in Japanese: still added.
    # The download language's cover when there is one.
    with open(os.path.join(ch8, "000-volume-cover.jpg"), "rb") as cover:
        assert cover.read().endswith(b"/two-en.jpg")
    for folder in (ch2, ch9, ch70):
        assert os.listdir(folder) == ["00.png"]


def test_a_volume_cover_is_added_only_once(tmp_path, monkeypatch):
    asked = fake_mangadex(
        monkeypatch, covers=[("1", "en", "one.jpg")], chapters_by_volume={"1": ["1"]}
    )
    (chapter,) = make_chapters(tmp_path, "Vol. 1 Ch. 1")
    url = f"https://mangadex.org/title/{MANGA_ID}"

    assert add_volume_covers(url, "en", [chapter]) == 1
    asked.clear()
    assert add_volume_covers(url, "en", [chapter]) == 0
    # Nothing is asked of MangaDex when every chapter already has its cover.
    assert asked == []


def test_no_internet_adds_no_cover_and_does_not_stop_the_download(
    tmp_path, monkeypatch
):
    def offline(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(download_from_mangadex.requests, "get", offline)
    (chapter,) = make_chapters(tmp_path, "Vol. 1 Ch. 1")

    assert (
        add_volume_covers(f"https://mangadex.org/title/{MANGA_ID}", "en", [chapter])
        == 0
    )
    assert os.listdir(chapter) == ["00.png"]


def test_a_volume_range_cannot_be_used_with_a_link_to_one_chapter():
    from panelyze.gui_classes.MangaDexDownloaderView import (
        check_chapter_range_fits_link,
    )

    storage = get_storage(
        use_start_and_end_volumes=True, start_volume="1", end_volume="3"
    )
    with pytest.raises(ValueError, match='"volumes 1 to 3"'):
        check_chapter_range_fits_link(
            "https://mangadex.org/chapter/ac33cc50-a1b2-49b0-a388-0d0ee4ebce18", storage
        )
    # The series' link is fine, and comix.to has no volumes.
    check_chapter_range_fits_link(f"https://mangadex.org/title/{MANGA_ID}", storage)
    check_chapter_range_fits_link(
        "https://comix.to/title/w25zn-slam-dunk/1-chapter-1", storage
    )


def test_the_covers_of_a_long_series_are_all_found(tmp_path, monkeypatch):
    # E.g. One Piece: 100+ volumes, each with covers in several languages, so more than one page of covers.
    covers = [
        (str(volume), locale, f"{volume}-{locale}.jpg")
        for volume in range(1, 111)
        for locale in ("ja", "fr")
    ]
    fake_mangadex(monkeypatch, covers, {"110": ["1100"]})
    (folder,) = make_chapters(tmp_path, "Vol. 110 Ch. 1100")

    assert (
        add_volume_covers(f"https://mangadex.org/title/{MANGA_ID}", "en", [folder]) == 1
    )
    cover = os.path.join(folder, "000-volume-cover.jpg")
    assert open(cover, "rb").read().endswith(b"/110-ja.jpg")


@pytest.mark.parametrize(
    "options, expected",
    [
        # Only volume 7: ch. 43 to 49, so ch. 70 (no volume yet) is left out.
        ([], ["--start-chapter", "43", "--end-chapter", "49"]),
        # With a chapter range too: only the chapters in both.
        (
            ["--start-chapter", "45", "--end-chapter", "100"],
            ["--start-chapter", "45", "--end-chapter", "49"],
        ),
    ],
)
def test_only_some_volumes_leaves_out_the_chapters_with_no_volume(
    monkeypatch, options, expected
):
    fake_mangadex(
        monkeypatch,
        covers=[],
        chapters_by_volume={
            "6": ["36", "42"],
            "7": ["43", "44.5", "49"],
            "8": ["50"],
            "none": ["70"],
        },
    )

    limit_chapters_to_volumes(options, MANGA_ID, "en", "7", "7")

    assert options == expected


def test_only_some_volumes_without_internet_keeps_the_downloader_s_own_range(
    monkeypatch,
):
    def no_internet(*args, **kwargs):
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(download_from_mangadex.requests, "get", no_internet)
    options = ["--start-volume", "7"]

    limit_chapters_to_volumes(options, MANGA_ID, "en", "7", "7")

    assert options == ["--start-volume", "7"]


def test_the_three_ranges_are_together_and_volumes_and_pages_only_for_mangadex(
    make_gui,
):
    settings = make_gui().MangaDexDownloaderView.settings
    chapters, volumes, pages = (
        find_checkbox(settings.chapter_range, label)
        for label in ("Only some chapters", "Only some volumes", "Only some pages")
    )
    assert chapters and volumes and pages

    settings.show_settings_for("MangaDex")
    assert settings.chapter_range.visible and settings.mangadex_ranges.visible

    # Comix: only the chapters (its chapters have no volumes, and it has no page range).
    settings.show_settings_for("Comix")
    assert settings.chapter_range.visible and not settings.mangadex_ranges.visible


CHAPTERS_FOR_RANGES = {
    "ch 0": ("0", "1"),
    "ch 1": ("1", "1"),
    "ch 5": ("5", "2"),
    "oneshot": (None, "0"),
    "ch 70": ("70", None),
    # A oneshot numbered 0 (the downloader skips its chapter range check).
    "oneshot 0": ("0", None),
}


@pytest.mark.parametrize(
    "numbers, expected",
    [
        # A chapter 0 is in a range that starts at 0, not in one that starts at 1.
        ({"start_chapter": 1.0, "end_chapter": 5.0}, ["ch 1", "ch 5"]),
        (
            {"start_chapter": 0.0, "end_chapter": 5.0},
            ["ch 0", "ch 1", "ch 5", "oneshot 0"],
        ),
        # Only chapter 0 (the downloader took 0 to 0 as no range: the whole series).
        ({"start_chapter": 0.0, "end_chapter": 0.0}, ["ch 0", "oneshot 0"]),
        # Only volume 0 (here only the oneshot, and the chapters with no volume, which "limit_chapters_to_volumes" leaves out when it can).
        (
            {"start_volume": 0.0, "end_volume": 0.0},
            ["oneshot", "ch 70", "oneshot 0"],
        ),
        # Volume 0 isn't in volumes 2 to 3 (the downloader never checked a volume 0).
        ({"start_volume": 2.0, "end_volume": 3.0}, ["ch 5", "ch 70", "oneshot 0"]),
        # No range: everything.
        ({}, ["ch 0", "ch 1", "ch 5", "oneshot", "ch 70", "oneshot 0"]),
    ],
)
def test_the_downloader_s_ranges_work_at_0_and_leave_out_unnumbered_chapters(
    numbers, expected
):
    from mangadex_downloader.chapter import IteratorChapter

    from panelyze.run_mangadex import use_ranges_that_start_or_end_at_0

    use_ranges_that_start_or_end_at_0()
    chapters = [
        SimpleNamespace(
            chapter=chapter, volume=volume, oneshot=name.startswith("oneshot")
        )
        for name, (chapter, volume) in CHAPTERS_FOR_RANGES.items()
    ]
    iterator = IteratorChapter(chapters, None, "en", **numbers)

    kept = [
        name
        for name, chapter in zip(CHAPTERS_FOR_RANGES, chapters)
        if iterator._check_range_chapter(chapter)
    ]

    assert kept == expected


def test_this_group_s_uploads_and_another_for_a_chapter_the_group_skipped():
    from types import SimpleNamespace

    from panelyze.run_mangadex import pick_group_uploads

    def upload(id, number, group, pages=20, user=None):
        return SimpleNamespace(
            id=id, chapter=number, groups_id=[group], user=user, pages=pages
        )

    # The newest upload first, as the downloader lists them.
    chapters = [
        upload("a", "199", "jaimini"),
        upload("b", "200", "toor"),
        upload("c", "200", "zaibatsu"),
        upload("d", "201", "other", pages=0),
        upload("e", "201", "unknown"),
        upload("f", "201", "dropout"),
        # The group's upload is only a link to another site (no pages).
        upload("g", "202", "zaibatsu", pages=0),
        upload("h", "202", "other"),
        upload("i", None, "other"),
        upload("j", None, "zaibatsu"),
    ]
    picked = pick_group_uploads(chapters, [SimpleNamespace(id="zaibatsu")])

    # 199, 201 and 202 have no upload of the group to download: the first other upload with pages. 200 is the group's, though another upload is newer. The oneshot is the group's own.
    assert [chapter.id for chapter in picked] == ["a", "c", "e", "h", "j"]

    # Without a oneshot of the group: the others' (the downloader keeps the first).
    picked = pick_group_uploads(chapters[:-1], [SimpleNamespace(id="zaibatsu")])
    assert [chapter.id for chapter in picked] == ["a", "c", "e", "h", "i"]

    # A user who uploads, given instead of a group.
    uploader = SimpleNamespace(id="someone")
    chapters = [upload("k", "1", "other"), upload("l", "1", "none", user=uploader)]
    assert [chapter.id for chapter in pick_group_uploads(chapters, [uploader])] == ["l"]


def test_the_group_fallback_is_used_by_the_downloader():
    from mangadex_downloader.chapter import IteratorChapter

    from panelyze.run_mangadex import (
        use_other_uploads_for_chapters_the_group_skipped,
    )

    use_other_uploads_for_chapters_the_group_skipped()
    assert IteratorChapter._fill_data.__name__ == "fill_data_with_other_uploads"


def test_a_finished_download_is_not_failed_by_the_update_check(monkeypatch):
    import mangadex_downloader.cli as cli
    import mangadex_downloader.cli.update as update

    from panelyze.run_mangadex import skip_the_update_check

    def github_said_no():
        raise RuntimeError("403: rate limit")

    monkeypatch.setattr(update, "check_version", github_said_no)
    monkeypatch.setattr(cli, "check_update", update.check_update)
    skip_the_update_check()
    # The downloader's own check would exit with an error here.
    cli.check_update()


KEEP_ONLY_COMIC_FILES = {"save_as_cbz": "full", "keep_only_comic_files": True}


def run_mangadex_with_kept_chapters(
    tmp_path, monkeypatch, storage, runs, comic_files_output_folder=None
):
    """
    A fake MangaDex download of Slam Dunk where the downloader prints "runs" (one list of lines for each time it's run, the first one for the download itself) and makes the folder of each chapter it says it ignored, like the real one (it makes it before it finds the images gone). Returns the summary and the commands it was run with.
    """
    series = tmp_path / "Slam Dunk"
    commands = []

    class FakeProcessManager:
        process = None
        cancelled = False

        def monitor_terminal_output(self, command, *args, on_line=None, **kwargs):
            commands.append(command)
            assert on_line is not None
            nonlocal series
            for line in runs[len(commands) - 1]:
                # A function makes what the downloader saves at that moment, and gives its line.
                line = str(line() if callable(line) else line)
                # Where this run saves (a volume's folder when grouped by volume).
                folder = re.search(r'Download directory is set to "(.+)"', line)
                if folder:
                    series = Path(folder.group(1))
                ignored = download_from_mangadex.IGNORED_CHAPTER_LINE.search(line)
                if ignored:
                    name = ast.literal_eval(ignored.group(1))
                    (series / name).mkdir(parents=True, exist_ok=True)
                on_line(line)
            self.process = SimpleNamespace(returncode=0)

    fake_mangadex_api(monkeypatch, get_manga_attributes("ja"))
    monkeypatch.setattr(download_from_mangadex, "ProcessManager", FakeProcessManager)
    summary = download_from_mangadex.download_from_mangadex(
        f"https://mangadex.org/title/{MANGA_ID}",
        str(tmp_path),
        flet_page_client_storage={**DEFAULT_SETTINGS, **storage},
        comic_files_output_folder=comic_files_output_folder,
    )
    return summary, commands


def series_line(tmp_path):
    return f'[INFO] Download directory is set to "{tmp_path / "Slam Dunk"}"'


def ignored_line(name):
    # Quoted as the downloader does ("{name!r}"): in double quotes when the name has an apostrophe.
    return f"[INFO] {name!r} is missing but got ignored, since --ignore-missing-chapters is set"


def make_comic_file(output_folder, name):
    comic_file = output_folder / "Comic Files" / "Slam Dunk" / f"{name}.cbz"
    comic_file.parent.mkdir(parents=True, exist_ok=True)
    # A real zip with a page: an empty or broken file doesn't count as a kept chapter.
    with zipfile.ZipFile(comic_file, "w") as cbz:
        cbz.writestr("001.png", b"page")
    return str(comic_file)


def test_a_chapter_kept_only_as_a_comic_file_is_not_downloaded_again(
    tmp_path, monkeypatch
):
    comic_file = make_comic_file(tmp_path, "Vol. 1 Ch. 3")

    summary, commands = run_mangadex_with_kept_chapters(
        tmp_path,
        monkeypatch,
        KEEP_ONLY_COMIC_FILES,
        [[series_line(tmp_path), ignored_line("Vol. 1 Ch. 3")]],
    )

    assert "--ignore-missing-chapters" in commands[0] and len(commands) == 1
    assert summary == "Already done (kept as comic files): 1 chapter"
    assert isinstance(summary, DownloadSummary)
    assert summary.kept_comic_files == [comic_file] and summary.folders == []
    # The empty folder the downloader made for it is gone.
    assert not (tmp_path / "Slam Dunk" / "Vol. 1 Ch. 3").exists()


def test_new_chapters_and_kept_ones_are_summed_up_together(tmp_path, monkeypatch):
    make_comic_file(tmp_path, "Vol. 1 Ch. 3")

    def new_chapter_line():
        make_chapter(tmp_path, "Slam Dunk", "Vol. 1 Ch. 4", 5)
        return "[INFO] downloading Vol. 1 Ch. 4"

    summary, _ = run_mangadex_with_kept_chapters(
        tmp_path,
        monkeypatch,
        KEEP_ONLY_COMIC_FILES,
        [[series_line(tmp_path), ignored_line("Vol. 1 Ch. 3"), new_chapter_line]],
    )

    assert summary == (
        "Downloaded Slam Dunk Vol. 1 Ch. 4 · 5 pages · Already done (kept as comic files): 1 chapter"
    )
    assert isinstance(summary, DownloadSummary)
    assert summary.folders == [str(tmp_path / "Slam Dunk" / "Vol. 1 Ch. 4")]


def test_a_chapter_whose_comic_file_is_gone_too_is_downloaded_again_on_its_own(
    tmp_path, monkeypatch
):
    summary, commands = run_mangadex_with_kept_chapters(
        tmp_path,
        monkeypatch,
        KEEP_ONLY_COMIC_FILES,
        [[series_line(tmp_path), ignored_line("Vol. 1 Ch. 3 - Goku's Charge")], []],
    )

    assert len(commands) == 2
    again = commands[1]
    assert "--ignore-missing-chapters" not in again
    # Only Vol. 1's chapter 3: a series whose numbers start again in each volume has others.
    assert again[-9:] == [
        "--start-chapter",
        "3",
        "--end-chapter",
        "3",
        "--start-volume",
        "1",
        "--end-volume",
        "1",
        ONLY_CHAPTERS_IN_THE_VOLUMES,
    ]


@pytest.mark.parametrize(
    "name, number",
    [
        ("Vol. 1 Ch. 3 - Title", "3"),
        ("Ch. 15", "15"),
        ("Vol. 2 Ch. 10.5", "10.5"),
        # No number: it can't be asked for on its own.
        ("Vol. 1 Ch. None", None),
        ("Oneshot", None),
    ],
)
def test_the_chapter_number_in_a_folder_name(name, number):
    match = download_from_mangadex.CHAPTER_NUMBER_IN_FOLDER_NAME.search(name)
    assert (match.group(1) if match else None) == number


def test_a_pipeline_counts_the_comic_file_its_last_step_made(tmp_path, monkeypatch):
    upscaled = tmp_path / "4-upscaled-images"
    downloads = tmp_path / "1-downloads"
    downloads.mkdir()
    make_comic_file(upscaled, "Vol. 1 Ch. 3")

    summary, commands = run_mangadex_with_kept_chapters(
        downloads,
        monkeypatch,
        KEEP_ONLY_COMIC_FILES,
        [[series_line(downloads), ignored_line("Vol. 1 Ch. 3")]],
        comic_files_output_folder=str(upscaled),
    )

    assert summary.startswith("Already done (kept as comic files)")
    assert len(commands) == 1


@pytest.mark.parametrize(
    "storage",
    [
        {"save_as_cbz": "full"},
        {"save_as_cbz": "", "keep_only_comic_files": True},
        {**KEEP_ONLY_COMIC_FILES, "replace_existing_manga": True},
    ],
)
def test_missing_chapters_are_downloaded_again_without_keep_only_comic_files(
    tmp_path, monkeypatch, storage
):
    _, commands = run_mangadex_with_kept_chapters(
        tmp_path, monkeypatch, storage, [[series_line(tmp_path)]]
    )

    assert "--ignore-missing-chapters" not in commands[0]


# MangaDex's chapters of Shachou by volume ("/manga/{id}/aggregate", cut down): ch. 7.5 is an extra with no volume between Vol. 1 and Vol. 2, ch. 70 the newest, not in a volume yet.
SHACHOU_VOLUMES = {
    "none": {"chapters": {"7.5": {}, "70": {}}},
    "1": {"chapters": {"1": {}, "1.5": {}, "7": {}}},
    "2": {"chapters": {"8": {}, "14": {}}},
}
ONLY_VOLUME = ["--only-chapters-in-the-volumes"]


def test_each_volume_is_downloaded_into_its_own_folder():
    from panelyze.download_from_mangadex import get_volume_runs

    assert get_volume_runs(SHACHOU_VOLUMES) == [
        ("Vol. 1", ["--start-volume", "1", "--end-volume", "1"] + ONLY_VOLUME),
        ("Vol. 2", ["--start-volume", "2", "--end-volume", "2"] + ONLY_VOLUME),
        # Every chapter with no volume (ch. 7.5 between two volumes too), and only those (a volume no chapter has).
        ("Without Volume", ["--start-volume", "1000000", "--end-volume", "1000000"]),
    ]


def test_only_the_volumes_with_chapters_in_the_picked_ranges_are_downloaded():
    from panelyze.download_from_mangadex import get_volume_runs

    def names(**ranges):
        runs = get_volume_runs(SHACHOU_VOLUMES, **ranges)
        return runs and [name for name, _ in runs]

    # Chapters 7 to 9: the end of Vol. 1, ch. 7.5 (no volume) and the start of Vol. 2.
    assert names(start_chapter="7", end_chapter="9") == [
        "Vol. 1",
        "Vol. 2",
        "Without Volume",
    ]
    assert names(start_chapter="8", end_chapter="14") == ["Vol. 2"]
    # Only some volumes: those, and not the chapters with no volume.
    assert names(start_volume="2", end_volume="2") == ["Vol. 2"]
    # Nothing in the ranges: not grouped (downloaded as without it, which finds nothing).
    assert names(start_chapter="100", end_chapter="200") is None
    assert names(start_volume="5", end_volume="6") is None


def test_a_series_with_no_volumes_is_not_grouped():
    from panelyze.download_from_mangadex import get_volume_runs

    assert get_volume_runs({"none": {"chapters": {"1": {}, "2": {}}}}) is None


@pytest.mark.parametrize(
    "numbers, expected",
    [
        # Volume 2's run: only its chapter, not also those with no volume.
        ({"start_volume": 2.0, "end_volume": 2.0}, ["ch 5"]),
        # Volume 0's (in a range that has 0).
        ({"start_volume": 0.0, "end_volume": 0.0}, ["oneshot"]),
    ],
)
def test_a_volume_run_downloads_only_the_chapters_in_that_volume(
    monkeypatch, numbers, expected
):
    from mangadex_downloader.chapter import IteratorChapter

    from panelyze import run_mangadex

    run_mangadex.use_ranges_that_start_or_end_at_0()
    monkeypatch.setattr(run_mangadex, "only_chapters_in_the_volumes", True)
    chapters = [
        SimpleNamespace(
            chapter=chapter, volume=volume, oneshot=name.startswith("oneshot")
        )
        for name, (chapter, volume) in CHAPTERS_FOR_RANGES.items()
    ]
    iterator = IteratorChapter(chapters, None, "en", **numbers)

    assert [
        name
        for name, chapter in zip(CHAPTERS_FOR_RANGES, chapters)
        if iterator._check_range_chapter(chapter)
    ] == expected


def test_panelyze_s_own_downloader_option_is_taken_out_before_the_downloader_reads_them(
    monkeypatch,
):
    from panelyze import run_mangadex

    given = []
    monkeypatch.setattr("mangadex_downloader.cli.main", lambda args: given.append(args))
    run_mangadex.run_mangadex(["https://mangadex.org/title/x", *ONLY_VOLUME])
    assert given == [["https://mangadex.org/title/x"]]
    assert run_mangadex.only_chapters_in_the_volumes
    run_mangadex.run_mangadex(["https://mangadex.org/title/x"])
    assert not run_mangadex.only_chapters_in_the_volumes


def run_grouped_mangadex_download(tmp_path, monkeypatch, storage, volumes):
    """
    A fake MangaDex download with "Group chapters by volume" (MangaDex's chapters by volume: "volumes", None for no internet). Returns the downloader's commands.
    """
    commands = []

    class FakeProcessManager:
        process = None
        cancelled = False

        def monitor_terminal_output(self, command, *args, on_line=None, **kwargs):
            commands.append(command)
            self.process = SimpleNamespace(returncode=0)

    def get(url, params=None, timeout=None):
        if volumes is None:
            raise requests.ConnectionError("No internet")
        return FakeResponse({"volumes": volumes})

    monkeypatch.setattr(download_from_mangadex.requests, "get", get)
    monkeypatch.setattr(download_from_mangadex, "ProcessManager", FakeProcessManager)
    monkeypatch.setattr(
        download_from_mangadex, "get_series_info_from_mangadex", lambda url: None
    )
    download_from_mangadex.download_from_mangadex(
        f"https://mangadex.org/title/{MANGA_ID}",
        str(tmp_path),
        flet_page_client_storage={**DEFAULT_SETTINGS, **storage},
    )
    return commands


def get_download_folder_of(command):
    return command[command.index("-d") + 1]


def test_grouped_by_volume_the_downloader_runs_once_for_each_volume(
    tmp_path, monkeypatch
):
    commands = run_grouped_mangadex_download(
        tmp_path, monkeypatch, {"group_by_volume": True}, SHACHOU_VOLUMES
    )

    series = os.path.join(str(tmp_path), "{manga.title}")
    assert [get_download_folder_of(command) for command in commands] == [
        os.path.join(series, "Vol. 1"),
        os.path.join(series, "Vol. 2"),
        os.path.join(series, "Without Volume"),
    ]
    # The volume's range comes last, so it's the one the downloader uses.
    assert (
        commands[1][-5:] == ["--start-volume", "2", "--end-volume", "2"] + ONLY_VOLUME
    )


@pytest.mark.parametrize(
    "storage, volumes",
    [
        # Off by default.
        ({}, SHACHOU_VOLUMES),
        # MangaDex can't say which volume a chapter is in: one folder, as without it.
        ({"group_by_volume": True}, None),
    ],
)
def test_otherwise_the_chapters_are_downloaded_into_the_series_folder(
    tmp_path, monkeypatch, storage, volumes
):
    commands = run_grouped_mangadex_download(tmp_path, monkeypatch, storage, volumes)

    assert [get_download_folder_of(command) for command in commands] == [
        os.path.join(str(tmp_path), "{manga.title}")
    ]


def test_the_chapters_of_a_download_grouped_by_volume_are_found(tmp_path):
    from panelyze.download_from_mangadex import (
        get_chapter_folders,
        get_download_summary,
    )

    before = get_chapter_folders(str(tmp_path))
    make_chapter(tmp_path, "Slam Dunk", os.path.join("Vol. 1", "Vol. 1 Ch. 3"), 2)
    make_chapter(tmp_path, "Slam Dunk", os.path.join("Without Volume", "Ch. 70"), 3)

    assert sorted(get_chapter_folders(str(tmp_path))) == [
        str(tmp_path / "Slam Dunk" / "Vol. 1" / "Vol. 1 Ch. 3"),
        str(tmp_path / "Slam Dunk" / "Without Volume" / "Ch. 70"),
    ]
    # The series, not "Vol. 1".
    assert (
        get_download_summary(str(tmp_path), before)
        == "Downloaded Slam Dunk: 2 chapters · 5 pages"
    )


def test_a_kept_chapter_grouped_by_volume_is_found_in_its_volume(tmp_path, monkeypatch):
    volume = tmp_path / "Slam Dunk" / "Vol. 1"
    volume_run = ["--start-volume", "1", "--end-volume", "1"]
    monkeypatch.setattr(
        download_from_mangadex,
        "get_volume_runs_for",
        lambda url, storage: [("Vol. 1", volume_run)],
    )
    comic_file = make_comic_file(
        tmp_path, os.path.join("Vol. 1", "Vol. 1 Ch. 3 - Don't Cry")
    )
    volume_line = f'[INFO] Download directory is set to "{volume}"'

    summary, commands = run_mangadex_with_kept_chapters(
        tmp_path,
        monkeypatch,
        {**KEEP_ONLY_COMIC_FILES, "group_by_volume": True},
        [
            [
                volume_line,
                ignored_line("Vol. 1 Ch. 3 - Don't Cry"),
                ignored_line("Vol. 1 Ch. 4"),
            ],
            [volume_line],
        ],
    )

    assert isinstance(summary, DownloadSummary)
    assert summary.kept_comic_files == [comic_file]
    assert not (volume / "Vol. 1 Ch. 3 - Don't Cry").exists()
    # Ch. 4 has no comic file: downloaded again by its volume's run, into its volume's folder.
    again = commands[1]
    assert again[again.index("-d") + 1].endswith("Vol. 1")
    assert again[-13:-5] == volume_run + ["--start-chapter", "4", "--end-chapter", "4"]
    assert again[-5:] == volume_run + [ONLY_CHAPTERS_IN_THE_VOLUMES]


@pytest.mark.parametrize(
    "url, chapter_volume, expected",
    [
        (f"https://mangadex.org/chapter/{CHAPTER_ID}", "3", [("Vol. 3", [])]),
        # No volume yet, in a series that has volumes.
        (f"https://mangadex.org/chapter/{CHAPTER_ID}", None, [("Without Volume", [])]),
        # A list of several series.
        ("https://mangadex.org/list/0b2b5c3a-1111-4222-8333-944455556666", "3", None),
    ],
)
def test_a_chapter_link_goes_into_its_volume_s_folder(
    monkeypatch, url, chapter_volume, expected
):
    from panelyze.download_from_mangadex import get_volume_runs_for

    def get(url, params=None, timeout=None):
        if "/aggregate" in url:
            return FakeResponse({"volumes": SHACHOU_VOLUMES})
        return FakeResponse(
            {
                "data": {
                    "attributes": {"volume": chapter_volume},
                    "relationships": [{"type": "manga", "id": MANGA_ID}],
                }
            }
        )

    monkeypatch.setattr(download_from_mangadex.requests, "get", get)
    assert get_volume_runs_for(url, DEFAULT_SETTINGS) == expected
