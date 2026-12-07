"""
Runs the MangaDex Downloader ("mangadex-downloader") with its command line arguments, so a chapter with no title gets a folder named "Vol. 78 Ch. 784" instead of "Vol. 78 Ch. 784 - ". Started on its own (see "get_mangadex_downloader_command" in download_from_mangadex.py), or by the packaged app with "--run-mangadex" (see gui.py).
"""

import sys

# As comix.to's and web pages' folders: a series' and a chapter's title in a folder name are at most 60 letters, so a panel's full path stays under Windows' 260-letter limit (when long paths aren't turned on).
MAX_TITLE_LETTERS = 60


def get_short_name(title):
    """
    "title" as it can be in a folder name, at most MAX_TITLE_LETTERS letters. A longer one ends with "…" (one letter, and no space or dot before it: Windows drops them at the end of a folder name, and then can't find the files inside it).
    """
    from pathvalidate import sanitize_filename

    title = sanitize_filename(title or "").strip()
    if len(title) > MAX_TITLE_LETTERS:
        title = title[: MAX_TITLE_LETTERS - 1].rstrip(" .") + "…"
    return title


def get_chapter_title_for_folder_name(title):
    """
    What "{chapter.title}" becomes in a chapter folder's name: " - Boss and The Panda", or nothing for a chapter with no title (so there's no dash with nothing after it).
    """
    title = get_short_name(title)
    return f" - {title}" if title else ""


def use_chapter_titles_without_a_lone_dash():
    """
    The downloader's folder name template can't leave out the " - " when there's no title, so its "{chapter.title}" placeholder is changed to bring its own dash (see "get_chapter_title_for_folder_name"). It only changes how folders are named.
    """
    from mangadex_downloader.path.placeholders import Placeholder

    get_allowed_attributes = Placeholder.get_allowed_attributes

    def get_allowed_attributes_with_tidy_titles(*args, **kwargs):
        attributes = get_allowed_attributes(*args, **kwargs)
        if "Chapter" in attributes:
            attributes["Chapter"]["title"] = get_chapter_title_for_folder_name
        if "Manga" in attributes:
            attributes["Manga"]["title"] = get_short_name
        return attributes

    Placeholder.get_allowed_attributes = staticmethod(
        get_allowed_attributes_with_tidy_titles
    )


def run_mangadex(args):
    from mangadex_downloader.cli import main

    use_chapter_titles_without_a_lone_dash()
    main(args)


if __name__ == "__main__":
    run_mangadex(sys.argv[1:])
