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


def is_a_number(text):
    try:
        float(text)
        return True
    except (TypeError, ValueError):
        return False


# Panelyze's own option (taken out before the downloader reads its options): with a range of volumes, only the chapters in those volumes, not also every chapter with no volume (which the downloader always adds). Used by "Group chapters by volume" (see "get_volume_runs" in download_from_mangadex.py).
ONLY_CHAPTERS_IN_THE_VOLUMES = "--only-chapters-in-the-volumes"
only_chapters_in_the_volumes = False


def is_in_range_at_0(number, start, end):
    """
    False only for a 0 ("0", "0.0") that a range leaves out (e.g. "1 to 5", or "from 2"). Any other number, or no range, is left to the downloader.
    """
    if not is_a_number(number) or float(number) != 0:
        return True
    return (start is None or start <= 0) and (end is None or end >= 0)


def use_ranges_that_start_or_end_at_0():
    """
    Two fixes to the downloader's chapter, volume and page ranges:
    - A range of 0 counts: it only uses a range when one of its numbers isn't 0, so "chapters 0 to 0" (or "volumes 0 to 0") downloaded the whole series.
    - A chapter with no number (a oneshot) isn't in a range of chapters: it was downloaded with any range, e.g. Eyeshield 21's oneshot with "chapters 50 to 51". The same as Comix ("select_chapters_in_range" in download_from_comix.py).
    - Chapter 0 and volume 0 are only in ranges that include 0: the downloader never checks a volume 0, nor a chapter 0 that's a oneshot.
    """
    from mangadex_downloader.chapter import IteratorChapter

    if getattr(IteratorChapter, "uses_ranges_at_0", False):
        return
    setattr(IteratorChapter, "uses_ranges_at_0", True)
    init = IteratorChapter.__init__
    check = IteratorChapter._check_range_chapter_legacy

    def init_with_ranges_at_0(self, *args, **kwargs):
        init(self, *args, **kwargs)
        numbers = (
            self.start_chapter,
            self.end_chapter,
            self.start_page,
            self.end_page,
            self.start_volume,
            self.end_volume,
        )
        if any(number is not None for number in numbers):
            self.legacy_range = True

    def check_without_unnumbered_chapters(self, chapter):
        has_chapter_range = (
            self.start_chapter is not None or self.end_chapter is not None
        )
        if has_chapter_range and not is_a_number(chapter.chapter):
            return False
        if not is_in_range_at_0(chapter.chapter, self.start_chapter, self.end_chapter):
            return False
        if not is_in_range_at_0(chapter.volume, self.start_volume, self.end_volume):
            return False
        if only_chapters_in_the_volumes and not (
            is_a_number(chapter.volume)
            and (
                self.start_volume is None or float(chapter.volume) >= self.start_volume
            )
            and (self.end_volume is None or float(chapter.volume) <= self.end_volume)
        ):
            return False
        return check(self, chapter)

    IteratorChapter.__init__ = init_with_ranges_at_0
    setattr(
        IteratorChapter,
        "_check_range_chapter_legacy",
        check_without_unnumbered_chapters,
    )


def pick_group_uploads(chapters, groups):
    """
    "This group's": each chapter's upload by one of "groups", or, for a chapter none of them uploaded, the first other upload with pages (the one the downloader would pick without a group, e.g. the newest). An upload with no pages (a link to another site) can't be downloaded, so it doesn't count. The chapters with no number (oneshots) count as one: the group's own when it has one, otherwise every other one (the downloader then keeps the first). Keeps the order.
    """

    def is_the_groups(chapter):
        user = getattr(chapter, "user", None)
        return any(
            group.id in chapter.groups_id or (user and group.id == user.id)
            for group in groups
        )

    def get_number(chapter):
        # Not with its volume: groups often tag the same chapter with different volumes (or none), and it would then come twice. (A series that starts its numbers again in a later volume is rare.)
        return chapter.chapter

    numbers_the_groups_uploaded = {
        get_number(chapter)
        for chapter in chapters
        if chapter.pages and is_the_groups(chapter)
    }
    picked = []
    numbers_picked = set()
    for chapter in chapters:
        number = get_number(chapter)
        if not chapter.pages:
            continue
        if number in numbers_the_groups_uploaded:
            if is_the_groups(chapter):
                picked.append(chapter)
        elif chapter.chapter is None or number not in numbers_picked:
            picked.append(chapter)
            numbers_picked.add(number)
    return picked


def use_other_uploads_for_chapters_the_group_skipped():
    """
    With "--group-nomatch-behaviour fallback", the downloader is meant to download another upload of a chapter the group didn't upload, but it leaves it out too (`mangadex_downloader/chapter.py`, "_check_chapter"). The list is picked here instead (see "pick_group_uploads"), before the downloader goes through it.
    """
    import mangadex_downloader.chapter as chapter_module
    from mangadex_downloader.chapter import IteratorChapter

    if getattr(IteratorChapter, "uses_other_uploads", False):
        return
    setattr(IteratorChapter, "uses_other_uploads", True)
    fill_data = IteratorChapter._fill_data

    def fill_data_with_other_uploads(self):
        if (
            self.groups
            and not self.all_group
            and chapter_module.config.group_nomatch_behaviour == "fallback"
        ):
            self.chapters = pick_group_uploads(self.chapters, self.groups)
            # Already picked: the downloader's own group check would leave the other uploads out.
            self.groups = None
        fill_data(self)

    setattr(IteratorChapter, "_fill_data", fill_data_with_other_uploads)


def skip_the_update_check():
    """
    After every download, the downloader asks GitHub whether there's a newer version of it, and exits with an error when GitHub doesn't answer (`mangadex_downloader/cli/update.py`). GitHub answers a computer only 60 times an hour, and "Group chapters by volume" runs the downloader once per volume, so a download that went fine was shown as failed. Panelyze picks the downloader's version itself, so the check is left out.
    """
    import mangadex_downloader.cli as cli

    setattr(cli, "check_update", lambda: None)


def run_mangadex(args):
    from mangadex_downloader.cli import main

    global only_chapters_in_the_volumes
    only_chapters_in_the_volumes = ONLY_CHAPTERS_IN_THE_VOLUMES in args
    args = [arg for arg in args if arg != ONLY_CHAPTERS_IN_THE_VOLUMES]

    use_chapter_titles_without_a_lone_dash()
    use_ranges_that_start_or_end_at_0()
    use_other_uploads_for_chapters_the_group_skipped()
    skip_the_update_check()
    main(args)


if __name__ == "__main__":
    run_mangadex(sys.argv[1:])
