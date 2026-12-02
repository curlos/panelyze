"""
Runs the MangaDex Downloader ("mangadex-downloader") with its command line arguments, so a chapter with no title gets a folder named "Vol. 78 Ch. 784" instead of "Vol. 78 Ch. 784 - ". Started on its own (see "get_mangadex_downloader_command" in download_from_mangadex.py), or by the packaged app with "--run-mangadex" (see gui.py).
"""

import sys


def get_chapter_title_for_folder_name(title):
    """
    What "{chapter.title}" becomes in a chapter folder's name: " - Boss and The Panda", or nothing for a chapter with no title (so there's no dash with nothing after it).
    """
    from pathvalidate import sanitize_filename

    title = sanitize_filename(title or "").strip()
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
