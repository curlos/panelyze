import hashlib
import pytest
from types import SimpleNamespace
import io
import os
import shutil
import sys
import zipfile
from typing import Any, cast

from tests.fake_pages import TINY_IMAGE
from panelyze import utils
from panelyze.utils import (
    ProcessManager,
    construct_directory_structure,
    get_relative_output_path,
    is_image_file,
    is_valid_number,
    output_dir_would_overwrite_input,
)


def test_is_image_file_skips_hidden_files_and_accepts_webp():
    assert is_image_file("page_1.webp")
    assert is_image_file("PAGE_1.JPG")
    assert not is_image_file("._page_1.jpg")
    assert not is_image_file("notes.txt")


def test_construct_directory_structure_skips_hidden_entries(tmp_path):
    chapter = tmp_path / "One Piece" / "Ch 1"
    chapter.mkdir(parents=True)
    (chapter / "page_1.png").write_bytes(b"x")
    (chapter / "._page_1.png").write_bytes(b"x")
    (tmp_path / "One Piece" / ".hidden").mkdir()

    structure = construct_directory_structure(str(tmp_path / "One Piece"))

    assert list(structure["One Piece"].keys()) == ["Ch 1"]
    image_names = [img["name"] for img in structure["One Piece"]["Ch 1"]["__images__"]]
    assert image_names == ["page_1.png"]


def test_is_valid_number_rejects_nan_inf_and_none():
    assert is_valid_number("720")
    assert is_valid_number("720.5")
    assert not is_valid_number("nan")
    assert not is_valid_number("inf")
    assert not is_valid_number("")
    assert not is_valid_number(None)


def test_output_dir_would_overwrite_input(tmp_path):
    manga = tmp_path / "Manga"
    series = manga / "One Piece"
    series.mkdir(parents=True)
    output = tmp_path / "Output"
    output.mkdir()

    # Parent of the input -> outputs would land on top of the original images.
    assert output_dir_would_overwrite_input(str(series), str(manga))
    # Same directory or inside the input.
    assert output_dir_would_overwrite_input(str(series), str(series))
    assert output_dir_would_overwrite_input(str(series), str(series / "out"))
    # A higher-up ancestor is fine: outputs go to "tmp/One Piece/...", not on top of "tmp/Manga/One Piece/...".
    assert not output_dir_would_overwrite_input(str(series), str(tmp_path))
    # A separate directory is fine, even one whose name starts the same.
    assert not output_dir_would_overwrite_input(str(series), str(output))
    assert not output_dir_would_overwrite_input(str(series), str(manga / "One Piece 2"))


def test_the_panels_folder_is_like_every_other_tab_s_and_grouped_panels_get_a_series_folder_of_their_own():
    from panelyze.utils import get_panels_folder

    assert get_panels_folder("/out", os.path.join("One Piece", "Ch 1")) == os.path.join(
        "/out", "One Piece", "Ch 1"
    )
    assert get_panels_folder(
        "/out", "One Piece/Ch 1", group_by_page=True
    ) == os.path.join("/out", "One Piece (grouped by page)", "Ch 1")
    assert get_panels_folder("/out", "Ch 1/", group_by_page=True) == os.path.join(
        "/out", "Ch 1 (grouped by page)"
    )


def test_paths_overlap(tmp_path):
    out = tmp_path / "out"
    chapter = out / "Series" / "Ch 1"
    chapter.mkdir(parents=True)

    # Re-running Magi on its own output: the folder it would clear IS the input chapter.
    assert utils.paths_overlap(str(chapter), str(chapter))
    assert utils.paths_overlap(str(out), str(chapter))
    assert not utils.paths_overlap(str(tmp_path / "other"), str(chapter))


def test_get_relative_output_path_keeps_series_apart():
    a = get_relative_output_path("/root/Series A/Vol 1/Ch 1", "/root/Series A")
    b = get_relative_output_path("/root/Series B/Vol 1/Ch 1", "/root/Series B/")

    assert a == os.path.join("Series A", "Vol 1", "Ch 1")
    assert b == os.path.join("Series B", "Vol 1", "Ch 1")
    # Images directly inside the picked directory.
    assert get_relative_output_path("/root/Ch 1", "/root/Ch 1") == "Ch 1"


def test_process_manager_reads_every_line_including_stderr():
    child_code = (
        "import sys\n"
        "for i in range(500): print(f'line {i}')\n"
        "print('the error line', file=sys.stderr)\n"
    )

    lines = ProcessManager().monitor_terminal_output([sys.executable, "-c", child_code])

    assert len(lines) == 501
    assert lines[0].strip() == "line 0"
    # Lines end with "\r\n" on Windows.
    assert "the error line" in [line.rstrip("\r\n") for line in lines]


def test_get_all_mangadex_languages_needs_no_process_or_internet(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Should not start a separate process")

    monkeypatch.setattr(ProcessManager, "monitor_terminal_output", fail)

    result = utils.get_all_mangadex_languages()

    assert {"name": "English", "code": "en"} in result["mangadex_languages"]
    assert result["mangadex_languages_by_name"]["Japanese"]["code"] == "ja"
    assert all(language["code"] for language in result["mangadex_languages"])
    names = [language["name"] for language in result["mangadex_languages"]]
    assert names == sorted(names)


def test_list_images_is_in_natural_order_and_skips_other_files(tmp_path):
    for name in [
        "page_10.png",
        "page_2.jpg",
        "page_1.webp",
        "notes.txt",
        "._page_3.png",
    ]:
        (tmp_path / name).write_bytes(TINY_IMAGE)

    file_names = [os.path.basename(path) for path in utils.list_images(str(tmp_path))]

    assert file_names == ["page_1.webp", "page_2.jpg", "page_10.png"]


def test_folder_scan_sorts_images_naturally(tmp_path):
    # Digits-only sorting used to put "ch2_page1" (21) after "ch1_page10" (110) the wrong way around.
    for name in ["ch1_page10.png", "ch1_page9.png", "ch2_page1.png"]:
        (tmp_path / name).write_bytes(b"")

    images = utils.construct_directory_structure(str(tmp_path))[tmp_path.name][
        "__images__"
    ]

    assert [image["name"] for image in images] == [
        "ch1_page9.png",
        "ch1_page10.png",
        "ch2_page1.png",
    ]


@pytest.mark.parametrize(
    "width, height, sharpness, expected_ratio",
    [
        (1000, 800, 3840, 4),  # 4000px, shrunk to 3840px afterwards
        (8000, 6000, 3840, 1),  # already sharper than 4K: not upscaled
        (3840, 2000, 3840, 1),  # exactly 4K: not upscaled
        (1920, 1080, 3840, 2),  # 3840px exactly
        (2000, 1400, 3840, 2),  # 4000px; a page always gets at least one pass
        (350, 458, 3840, 8),  # 16x would be 7328px; 8x is 3664px, a bit short of 4K
        (500, 1000, 3840, 4),  # 2x (2000px) would be 1.9x short of 4K, too much
        (320, 160, 3840, 8),  # 8x is 2560px, exactly 1.5x short of 4K: still allowed
        (300, 200, 3840, 16),  # 8x (2400px) would be 1.6x short of 4K, too much
        (1500, 600, 3840, 2),  # wide: 3000px, a bit short of 4K
        (
            1500,
            300,
            3840,
            2,
        ),  # very wide (not a strip, those are tall): by its longest side
        (50, 50, 3840, 32),  # at most 32x (waifu2x's limit); a resize does the rest
        (300, 400, 7680, 16),  # 8K on a small image: no limit, 6400px
        (500, 700, 1920, 2),  # 1080p: 1400px, a bit short of 1920px
        (
            330,
            458,
            1280,
            2,
        ),  # 720p, a typical panel: 916px, a bit short of 1280px (1080p needs 4x)
        (700, 1100, 1280, 2),  # 720p, a big panel: still one pass, then made smaller
        (415, 371, 960, 2),  # 540p: one pass where 720p needs two
        (415, 371, 1600, 4),  # 900p
        (988, 629, 960, 1),  # 540p: already that big, not made bigger
        # Strips (webtoons) are measured by their width, against the short side of the screen (2160px for 4K, 4320px for 8K).
        (800, 17600, 3840, 2),  # 1600px wide
        (690, 4000, 1280, 2),  # 720p: one pass, to 720px wide
        (800, 17600, 7680, 4),  # 3200px wide
        (3000, 17600, 3840, 1),  # already wider than 2160px
        # A long, thin strip at 8K: 32x would be 921 megapixels, more than an image can have, so 16x.
        (100, 9000, 7680, 16),
        # A comically long strip: 4x would be 480 megapixels, so 2x, at any sharpness.
        (600, 50000, 3840, 2),
        # Already 120 megapixels: even 2x would be too many, so it's not made bigger.
        (600, 200000, 3840, 1),
        # A small tall panel isn't a strip (it's not taller than 4K yet): measured by its height.
        (126, 400, 3840, 8),
    ],
)
def test_upscale_ratio_for_a_sharpness(width, height, sharpness, expected_ratio):
    assert utils.get_upscale_ratio(width, height, sharpness) == expected_ratio


@pytest.mark.parametrize(
    "width, height, sharpness, expected_size",
    [
        (4000, 3200, 3840, (3840, 3072)),  # shrunk to 4K
        (2700, 3600, 3840, (2880, 3840)),  # stretched to 4K
        (3000, 1200, 1920, (1920, 768)),  # wide
        (12000, 2400, 3840, (3840, 768)),  # very wide: not a strip, so it's resized too
        (126, 400, 3840, (1210, 3840)),  # small and tall: not a strip either
        (1600, 35200, 3840, (2160, 47520)),  # a strip: its width, for 4K 2,160 px
        (690, 4000, 1280, (720, 4174)),  # a strip at 720p: 720 px wide
        # A very long strip at 8K: 4,320 px wide would be more pixels than an image can have.
        (690, 22400, 7680, (2876, 93351)),
        # A comically long strip: shrunk to the most pixels an image can have, even at 4K.
        (600, 50000, 3840, (1795, 149565)),
    ],
)
def test_sharpness_size(width, height, sharpness, expected_size):
    assert utils.get_sharpness_size(width, height, sharpness) == expected_size


def is_lossy_webp(path):
    # A WebP file's first chunk says how it's compressed: "VP8 " is lossy, "VP8L" lossless.
    with open(path, "rb") as file:
        return file.read(16)[12:16] == b"VP8 "


def test_save_image_saves_webp_lossy_and_png_as_it_is(tmp_path):
    from PIL import Image

    image = Image.linear_gradient("L").convert("RGB")

    utils.save_image(image, str(tmp_path / "image.webp"))
    utils.save_image(image, str(tmp_path / "image.png"))

    assert is_lossy_webp(tmp_path / "image.webp")
    with Image.open(tmp_path / "image.png") as png:
        # Every pixel the same (getdata is deprecated in Pillow 13).
        assert png.mode == image.mode
        assert png.tobytes() == image.tobytes()


def test_picked_images_are_copied_into_a_folder_named_after_them(tmp_path):
    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    for name in ["page_5.png", "page_6.png", "page_7.png"]:
        (chapter / name).write_bytes(b"image")

    one_image_folder = utils.copy_picked_images_to_folder([str(chapter / "page_5.png")])
    three_images_folder = utils.copy_picked_images_to_folder(
        [str(chapter / name) for name in ["page_5.png", "page_6.png", "page_7.png"]]
    )

    assert os.path.basename(one_image_folder) == "Ch 1 - page_5"
    assert os.listdir(one_image_folder) == ["page_5.png"]
    assert os.path.basename(three_images_folder) == "Ch 1 - 3 images"
    assert sorted(os.listdir(three_images_folder)) == [
        "page_5.png",
        "page_6.png",
        "page_7.png",
    ]


def test_a_picked_image_whose_name_ends_in_a_space_still_gets_a_working_folder(
    tmp_path,
):
    # Windows drops a space at the end of a folder name, and then can't find the files inside it.
    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    (chapter / "page .png").write_bytes(b"image")

    folder = utils.copy_picked_images_to_folder([str(chapter / "page .png")])

    assert os.path.basename(folder) == "Ch 1 - page"
    assert os.listdir(folder) == ["page .png"]


def test_process_manager_reads_japanese_output(monkeypatch):
    # On Windows, a child Python writes in an older encoding unless it's told to use UTF-8. Some terminals already tell it, which would hide the bug.
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    lines = ProcessManager().monitor_terminal_output(
        [sys.executable, "-c", "print('呪術廻戦 ♥')"]
    )

    assert [line.rstrip("\r\n") for line in lines] == ["呪術廻戦 ♥"]


def test_waifu2x_path_uses_the_bundled_copy_in_the_packaged_app(tmp_path, monkeypatch):
    # "waifu2x-ncnn-vulkan.exe" on Windows (the app missed it there when it looked for the Mac's name).
    program_name = (
        "waifu2x-ncnn-vulkan.exe" if sys.platform == "win32" else "waifu2x-ncnn-vulkan"
    )
    bundled = tmp_path / "waifu2x" / program_name
    bundled.parent.mkdir()
    bundled.write_text("")
    # One installed on the computer is never used: only the app's own copies.
    monkeypatch.setattr(
        utils.shutil, "which", lambda name: "/usr/local/bin/waifu2x-ncnn-vulkan"
    )
    monkeypatch.setattr(
        utils, "DOWNLOADED_WAIFU2X_FOLDER", str(tmp_path / "not-downloaded")
    )

    assert utils.get_waifu2x_path() is None

    monkeypatch.setattr(utils.sys, "frozen", True, raising=False)
    monkeypatch.setattr(utils.sys, "_MEIPASS", str(tmp_path), raising=False)

    assert utils.get_waifu2x_path() == str(bundled)


def fake_waifu2x_download(tmp_path, monkeypatch, fail=False, extra_files=None):
    """
    waifu2x isn't installed, and its "download" is a zip made here, laid out like the real one. Returns the list of downloaded links.
    """
    from panelyze import waifu2x

    program_name = (
        "waifu2x-ncnn-vulkan.exe" if sys.platform == "win32" else "waifu2x-ncnn-vulkan"
    )
    zip_path = make_comic_file(
        tmp_path / "release.zip",
        {
            f"waifu2x-ncnn-vulkan-20250915/{program_name}": b"program",
            "waifu2x-ncnn-vulkan-20250915/models-cunet/a.bin": b"model",
            **(extra_files or {}),
        },
    )
    downloaded = []

    def fake_download_file(url, path, name=None):
        downloaded.append(url)
        if fail:
            raise OSError("No internet")
        shutil.copyfile(zip_path, path)

    folder = str(tmp_path / "Application Support" / "Panelyze" / "waifu2x")
    monkeypatch.setattr(utils, "DOWNLOADED_WAIFU2X_FOLDER", folder)
    monkeypatch.setattr(waifu2x, "DOWNLOADED_WAIFU2X_FOLDER", folder)
    monkeypatch.setattr(waifu2x, "download_file", fake_download_file)
    # This made-up program is the one "tested" (see "check_waifu2x_files").
    monkeypatch.setattr(
        waifu2x,
        "WAIFU2X_FINGERPRINTS",
        {waifu2x.get_system(): {program_name: hashlib.sha256(b"program").hexdigest()}},
    )
    return downloaded


def test_waifu2x_photo_model_is_not_kept(tmp_path, monkeypatch):
    from panelyze import waifu2x

    fake_waifu2x_download(
        tmp_path,
        monkeypatch,
        extra_files={"waifu2x-ncnn-vulkan-20250915/models-upconv_7_photo/b.bin": b"b"},
    )

    path = waifu2x.download_waifu2x(report=lambda message: None)

    # Panelyze only uses the models for drawings, so the size before downloading is the size after.
    assert not os.path.exists(
        os.path.join(os.path.dirname(path), "models-upconv_7_photo")
    )


def test_waifu2x_is_downloaded_the_first_time_it_is_needed(tmp_path, monkeypatch):
    from panelyze import waifu2x

    downloaded = fake_waifu2x_download(tmp_path, monkeypatch)
    assert utils.get_waifu2x_path() is None

    path = waifu2x.download_waifu2x(report=lambda message: None)

    assert path == utils.get_waifu2x_path()
    # Its models are next to it, where "upscale_with_waifu2x" looks for them.
    assert os.path.exists(os.path.join(os.path.dirname(path), "models-cunet", "a.bin"))
    if sys.platform != "win32":
        assert os.access(path, os.X_OK)
    # The second time, it's already there.
    waifu2x.download_waifu2x(report=lambda message: None)
    assert len(downloaded) == 1


def test_a_waifu2x_zip_made_on_a_mac_with_extra_entries_still_works(
    tmp_path, monkeypatch
):
    from panelyze import waifu2x

    # A zip made on a Mac can have a "__MACOSX" folder, and a stray file next to the program's folder.
    fake_waifu2x_download(
        tmp_path,
        monkeypatch,
        extra_files={
            "__MACOSX/waifu2x-ncnn-vulkan-20250915/._a.bin": b"mac",
            "README.txt": b"read me",
        },
    )

    path = waifu2x.download_waifu2x(report=lambda message: None)

    assert path == utils.get_waifu2x_path()


def test_a_half_finished_waifu2x_folder_is_downloaded_again(tmp_path, monkeypatch):
    from panelyze import waifu2x

    downloaded = fake_waifu2x_download(tmp_path, monkeypatch)
    # Only the models made it, not the program.
    os.makedirs(os.path.join(utils.DOWNLOADED_WAIFU2X_FOLDER, "models-cunet"))

    path = waifu2x.download_waifu2x(report=lambda message: None)

    assert os.path.exists(path)
    assert len(downloaded) == 1


def test_the_upscale_tab_downloads_waifu2x_and_then_upscales(
    make_gui, tmp_path, monkeypatch
):
    from panelyze.gui_classes import UpscaleImagesView

    from panelyze import waifu2x

    fake_waifu2x_download(tmp_path, monkeypatch)
    # The real download (with the fake internet above), not the stand-in every other test uses.
    monkeypatch.setattr(UpscaleImagesView, "download_waifu2x", waifu2x.download_waifu2x)
    gui = make_gui()
    # Standard uses waifu2x (Best only needs it for some images).
    gui.page.client_storage.set("upscale_model", "fast")

    gui.UpscaleImagesView.before_job()

    assert utils.get_waifu2x_path()


def test_download_file_saves_what_it_downloads(tmp_path):
    (tmp_path / "source.zip").write_bytes(b"zip")

    utils.download_file((tmp_path / "source.zip").as_uri(), str(tmp_path / "saved.zip"))

    assert (tmp_path / "saved.zip").read_bytes() == b"zip"


def test_the_waifu2x_download_is_the_one_for_this_computer(monkeypatch):
    from panelyze import waifu2x

    for platform, system in (
        ("win32", "windows"),
        ("darwin", "macos"),
        ("linux", "linux"),
    ):
        monkeypatch.setattr(waifu2x.sys, "platform", platform)
        assert waifu2x.get_waifu2x_zip_url().endswith(
            f"/20250915/waifu2x-ncnn-vulkan-20250915-{system}.zip"
        )


def test_a_failed_waifu2x_download_leaves_nothing_behind(tmp_path, monkeypatch):
    from panelyze import waifu2x

    fake_waifu2x_download(tmp_path, monkeypatch, fail=True)

    with pytest.raises(OSError, match="No internet"):
        waifu2x.download_waifu2x(report=lambda message: None)

    assert os.listdir(tmp_path / "Application Support" / "Panelyze") == []
    assert utils.get_waifu2x_path() is None


def test_mangadex_downloader_command_in_the_packaged_app(monkeypatch):
    from panelyze.download_from_mangadex import get_mangadex_downloader_command

    # From source: run_mangadex.py, which names chapter folders without a lone dash.
    assert get_mangadex_downloader_command()[1].endswith("run_mangadex.py")

    monkeypatch.setattr(utils.sys, "frozen", True, raising=False)

    assert get_mangadex_downloader_command()[1:] == ["--run-mangadex"]


def test_a_finished_command_does_not_open_a_finder_window_in_tests(
    tmp_path, monkeypatch
):
    import subprocess
    import sys

    launched = []
    monkeypatch.setattr(
        subprocess, "run", lambda command, *args, **kwargs: launched.append(command)
    )

    utils.ProcessManager().monitor_terminal_output(
        [sys.executable, "-c", "pass"], None, str(tmp_path)
    )

    # "open" is the command that shows a folder in Finder.
    assert not any(command and command[0] == "open" for command in launched)


def test_a_folder_is_saved_as_a_comic_file_in_reading_order(tmp_path):
    import zipfile

    from panelyze.utils import save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    for page, panel in [
        ("page_2", "panel_1.png"),
        ("page_10", "panel_1.png"),
        ("page_2", "panel_10.png"),
        ("page_2", "panel_2.png"),
    ]:
        (chapter / page).mkdir(parents=True, exist_ok=True)
        (chapter / page / panel).write_bytes(f"{page}/{panel}".encode())
    (chapter / "panel-text.json").write_text("[]")

    cbz_path = save_folder_as_cbz(str(chapter))

    assert cbz_path is not None and cbz_path == str(tmp_path / "Ch 1.cbz")
    with zipfile.ZipFile(cbz_path) as cbz:
        *images, info = cbz.namelist()
        assert images == ["0001.png", "0002.png", "0003.png", "0004.png"]
        assert info == "panelyze.json"
        # Pages in order (2 before 10), then panels in order inside each page. Only images.
        assert [cbz.read(name).decode() for name in images] == [
            "page_2/panel_1.png",
            "page_2/panel_2.png",
            "page_2/panel_10.png",
            "page_10/panel_1.png",
        ]


def test_a_series_folder_s_comic_file_has_only_its_own_images(tmp_path):
    import zipfile

    from panelyze.utils import save_folder_as_cbz

    # A downloaded series: its cover, and a folder for each chapter (each has a comic file of its own).
    series = tmp_path / "Dragon Ball"
    (series / "Ch 1").mkdir(parents=True)
    (series / "cover.jpg").write_bytes(b"cover")
    (series / "Ch 1" / "01.png").write_bytes(b"page")

    with zipfile.ZipFile(save_folder_as_cbz(str(series)) or "") as cbz:
        assert [
            cbz.read(name) for name in cbz.namelist() if name != "panelyze.json"
        ] == [b"cover"]


def test_a_panel_comic_file_shows_one_panel_at_a_time_and_reads_right_to_left(tmp_path):
    import zipfile

    from panelyze.utils import save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    for name in ["panel_1.png", "panel_2.png"]:
        (chapter / name).write_bytes(b"x")

    cbz_path = save_folder_as_cbz(
        str(chapter), reading_direction="rtl", one_image_at_a_time=True
    )
    assert cbz_path is not None
    with zipfile.ZipFile(cbz_path) as cbz:
        assert cbz.namelist() == [
            "0001.png",
            "0002.png",
            "ComicInfo.xml",
            "panelyze.json",
        ]
        comic_info = cbz.read("ComicInfo.xml").decode()

    # Every panel is marked as a two-page spread, so apps in two-page view never put two side by side.
    assert (
        '<Page Image="0" DoublePage="true" /><Page Image="1" DoublePage="true" />'
        in comic_info
    )
    assert "<Manga>YesAndRightToLeft</Manga>" in comic_info


def test_a_comic_file_reads_right_to_left_from_the_saved_reading_direction(tmp_path):
    import zipfile

    from panelyze.utils import (
        READING_DIRECTION_FILE_NAME,
        get_comic_info,
        save_folder_as_cbz,
    )

    manga, comic = tmp_path / "Manga", tmp_path / "Comic"
    for chapter, direction in [(manga, "rtl"), (comic, "ltr")]:
        chapter.mkdir()
        (chapter / "001.jpg").write_bytes(b"x")
        (chapter / READING_DIRECTION_FILE_NAME).write_text(direction)

    cbz_path = save_folder_as_cbz(str(manga), reading_direction="auto")
    assert cbz_path is not None
    with zipfile.ZipFile(cbz_path) as cbz:
        comic_info = cbz.read("ComicInfo.xml").decode()
    assert "<Manga>YesAndRightToLeft</Manga>" in comic_info
    assert "DoublePage" not in comic_info
    # 4-koma pages turn right to left too.
    assert "<Manga>YesAndRightToLeft</Manga>" in str(get_comic_info(1, "4koma", False))
    # Left to right is what apps do anyway, so there's nothing to tell them.
    cbz_path = save_folder_as_cbz(str(comic))
    assert cbz_path is not None
    with zipfile.ZipFile(cbz_path) as cbz:
        assert cbz.namelist() == ["0001.jpg", "panelyze.json"]


def test_a_folder_without_images_makes_no_comic_file(tmp_path):
    from panelyze.utils import save_folder_as_cbz

    assert save_folder_as_cbz(str(tmp_path)) is None
    assert not (tmp_path.parent / f"{tmp_path.name}.cbz").exists()


def test_a_small_comic_file_has_webp_images_sized_for_tablets_and_grayscale_for_black_and_white(
    tmp_path,
):
    import io
    import zipfile

    from PIL import Image

    from panelyze.utils import save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    Image.new("RGB", (3000, 1000), (128, 128, 130)).save(chapter / "panel_1.png")
    Image.new("RGB", (500, 400), (40, 140, 230)).save(chapter / "panel_2.png")

    cbz_path = save_folder_as_cbz(str(chapter), size="small")
    assert cbz_path is not None
    with zipfile.ZipFile(cbz_path) as cbz:
        assert cbz.namelist() == ["0001.webp", "0002.webp", "panelyze.json"]
        black_and_white = Image.open(io.BytesIO(cbz.read("0001.webp")))
        color = Image.open(io.BytesIO(cbz.read("0002.webp")))

    assert black_and_white.size == (2048, 683)
    # WebP has no grayscale mode, but the slight tint is gone: every pixel is pure gray.
    red, green, blue = black_and_white.convert("RGB").split()
    assert red.tobytes() == green.tobytes() == blue.tobytes()
    # Small images aren't made bigger, and color stays color.
    assert color.size == (500, 400) and color.mode == "RGB"


def test_a_small_comic_file_keeps_a_page_as_it_is_when_its_webp_would_be_bigger(
    tmp_path,
):
    import zipfile

    import numpy as np
    from PIL import Image

    from panelyze.utils import save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    # Noise saved as a very small JPG: as WebP 85 it would be several times bigger.
    noise = np.random.default_rng(0).integers(0, 255, (300, 300, 3), dtype=np.uint8)
    Image.fromarray(noise).save(chapter / "01.jpg", quality=10)

    cbz_path = save_folder_as_cbz(str(chapter), size="small")
    assert cbz_path is not None
    with zipfile.ZipFile(cbz_path) as cbz:
        assert cbz.namelist() == ["0001.jpg", "panelyze.json"]
        assert cbz.read("0001.jpg") == (chapter / "01.jpg").read_bytes()


def make_comic_file(path, entries):
    """
    A comic file (a zip) with "entries" as {path inside the file: content}.
    """
    import zipfile

    with zipfile.ZipFile(path, "w") as comic_file:
        for entry_name, content in entries.items():
            comic_file.writestr(entry_name, content)
    return str(path)


def read_pages(folder):
    return [
        (file_name, open(os.path.join(folder, file_name), "rb").read())
        for file_name in sorted(os.listdir(folder))
    ]


def delete_temporary_folder(folder):
    import shutil

    shutil.rmtree(os.path.dirname(folder))


def test_a_cbz_becomes_one_chapter_folder_in_page_order(tmp_path):
    cbz_path = make_comic_file(
        tmp_path / "Invincible 001.cbz", {"2.png": b"2", "10.png": b"10", "1.png": b"1"}
    )

    folder = utils.extract_comic_files_to_folder([cbz_path])

    assert os.path.basename(folder) == "Invincible 001"
    assert read_pages(folder) == [
        ("001.png", b"1"),
        ("002.png", b"2"),
        ("003.png", b"10"),
    ]
    delete_temporary_folder(folder)


def test_two_comic_files_make_two_chapter_folders(tmp_path):
    comics = tmp_path / "Comics"
    comics.mkdir()
    first = make_comic_file(comics / "Issue 1.cbz", {"a.jpg": b"a"})
    second = make_comic_file(comics / "Issue 2.zip", {"b.jpg": b"b"})

    folder = utils.extract_comic_files_to_folder([first, second])

    assert os.path.basename(folder) == "Comics - 2 comic files"
    assert sorted(os.listdir(folder)) == ["Issue 1", "Issue 2"]
    assert read_pages(os.path.join(folder, "Issue 2")) == [("001.jpg", b"b")]
    delete_temporary_folder(folder)


def test_a_comic_file_can_not_write_outside_its_folder(tmp_path):
    cbz_path = make_comic_file(tmp_path / "Evil.cbz", {"../../evil.png": b"evil"})

    folder = utils.extract_comic_files_to_folder([cbz_path])

    assert read_pages(folder) == [("001.png", b"evil")]
    assert not (tmp_path / "evil.png").exists()
    assert not os.path.exists(
        os.path.join(os.path.dirname(os.path.dirname(folder)), "evil.png")
    )
    delete_temporary_folder(folder)


def test_a_comic_file_keeps_only_its_images(tmp_path):
    cbz_path = make_comic_file(
        tmp_path / "Ch 1.cbz",
        {
            "ComicInfo.xml": b"<xml/>",
            "__MACOSX/._1.png": b"metadata",
            ".DS_Store": b"finder",
            "pages/1.png": b"1",
        },
    )

    folder = utils.extract_comic_files_to_folder([cbz_path])

    assert read_pages(folder) == [("001.png", b"1")]
    delete_temporary_folder(folder)


def test_an_epub_gives_its_images(tmp_path):
    epub_path = make_comic_file(
        tmp_path / "Book.epub",
        {
            "mimetype": b"application/epub+zip",
            "OEBPS/images/p1.jpg": b"p1",
            "OEBPS/p1.xhtml": b"<html/>",
        },
    )

    folder = utils.extract_comic_files_to_folder([epub_path])

    assert read_pages(folder) == [("001.jpg", b"p1")]
    delete_temporary_folder(folder)


def test_a_pdf_gives_one_image_per_page(tmp_path):
    from PIL import Image

    pdf_path = str(tmp_path / "Pepper&Carrot.pdf")
    pages = [Image.new("RGB", (100, 150), color) for color in ("red", "green", "blue")]
    pages[0].save(pdf_path, save_all=True, append_images=pages[1:])

    folder = utils.extract_comic_files_to_folder([pdf_path])

    assert sorted(os.listdir(folder)) == ["001.png", "002.png", "003.png"]
    with Image.open(os.path.join(folder, "002.png")) as page:
        assert (
            cast(
                tuple[int, int, int],
                page.convert("RGB").getpixel((page.width // 2, page.height // 2)),
            )[1]
            > 100
        )
    delete_temporary_folder(folder)


def test_only_comic_files_can_be_extracted(tmp_path):
    with pytest.raises(ValueError, match="Not a comic file"):
        utils.extract_comic_files_to_folder([str(tmp_path / "page.png")])


def test_a_cbr_gives_its_pages_in_order(tmp_path):
    # Many .cbr files are really zip files, which bsdtar opens too (real RAR files can't be made in a test).
    cbr_path = make_comic_file(
        tmp_path / "Pirates.cbr", {"p/10.jpg": b"10", "p/2.jpg": b"2"}
    )

    folder = utils.extract_comic_files_to_folder([cbr_path])

    assert read_pages(folder) == [("001.jpg", b"2"), ("002.jpg", b"10")]
    delete_temporary_folder(folder)


def test_a_cbr_with_a_japanese_name_gives_its_pages(tmp_path):
    # Windows' tar.exe can't read Japanese letters in its arguments.
    (tmp_path / "呪術廻戦").mkdir()
    cbr_path = make_comic_file(
        tmp_path / "呪術廻戦" / "呪術廻戦 01.cbr", {"1.jpg": b"1"}
    )

    folder = utils.extract_comic_files_to_folder([cbr_path])

    assert read_pages(folder) == [("001.jpg", b"1")]
    delete_temporary_folder(folder)


def test_a_comic_file_whose_name_ends_in_a_space_still_gives_its_pages(tmp_path):
    # Windows drops a space at the end of a folder name, and then can't find the pages inside it.
    cbz_path = make_comic_file(tmp_path / "Issue 1 .cbz", {"1.jpg": b"1"})

    folder = utils.extract_comic_files_to_folder([cbz_path])

    assert os.path.basename(folder) == "Issue 1"
    assert read_pages(folder) == [("001.jpg", b"1")]
    delete_temporary_folder(folder)


def test_a_cbr_without_bsdtar_gives_a_clear_error(tmp_path, monkeypatch):
    cbr_path = make_comic_file(tmp_path / "Pirates.cbr", {"1.jpg": b"1"})
    monkeypatch.setattr(utils.shutil, "which", lambda name: None)
    # Only bsdtar (or Windows' tar.exe) is missing; other files and folders are still there.
    real_exists = os.path.exists
    monkeypatch.setattr(
        utils.os.path,
        "exists",
        lambda path: "tar" not in os.path.basename(path) and real_exists(path),
    )

    with pytest.raises(RuntimeError, match="need bsdtar"):
        utils.extract_comic_files_to_folder([cbr_path])


def make_chapter_folder(folder, page_count):
    folder.mkdir(parents=True)
    for number in range(1, page_count + 1):
        (folder / f"{number}.png").write_bytes(b"image")


def test_a_picked_series_folder_says_how_many_chapters_and_pages_it_has(tmp_path):
    series = tmp_path / "One Piece"
    make_chapter_folder(series / "Ch 1", 20)
    make_chapter_folder(series / "Ch 2", 22)

    assert utils.get_input_summary(str(series)) == "2 folders · 42 images"


def test_a_single_folder_of_images_only_says_how_many_pages(tmp_path):
    chapter = tmp_path / "Ch 1"
    make_chapter_folder(chapter, 1)
    assert utils.get_input_summary(str(chapter)) == "1 image"

    make_chapter_folder(tmp_path / "Ch 2", 22)
    assert utils.get_input_summary(str(tmp_path / "Ch 2")) == "22 images"


def test_a_folder_without_images_gives_a_warning(tmp_path):
    (tmp_path / "Empty").mkdir()
    (tmp_path / "Empty" / "notes.txt").write_text("hi")

    assert (
        utils.get_input_summary(str(tmp_path / "Empty"))
        == "No images found in this folder"
    )
    assert (
        utils.get_input_summary(str(tmp_path / "Gone"))
        == "No images found in this folder"
    )


def test_picked_images_and_comic_files_are_counted(tmp_path):
    from PIL import Image

    assert utils.get_input_summary(image_paths=["a.png"]) == "1 image"
    assert (
        utils.get_input_summary(image_paths=["a.png", "b.png", "c.png"]) == "3 images"
    )

    cbz = make_comic_file(
        tmp_path / "One.cbz",
        {"1.png": b"1", "2.png": b"2", "ComicInfo.xml": b"x", "__MACOSX/._1.png": b"m"},
    )
    pages = [Image.new("RGB", (50, 50), "red") for _ in range(3)]
    pdf = str(tmp_path / "Two.pdf")
    pages[0].save(pdf, save_all=True, append_images=pages[1:])

    assert utils.get_input_summary(comic_paths=[cbz]) == "1 comic file · 2 images"
    assert utils.get_input_summary(comic_paths=[cbz, pdf]) == "2 comic files · 5 images"


def test_a_cbr_is_counted_as_a_chapter_without_its_pages(tmp_path):
    cbr = make_comic_file(tmp_path / "Old.cbr", {"1.jpg": b"1"})
    cbz = make_comic_file(tmp_path / "New.cbz", {"1.png": b"1"})

    # A .cbr's pages can't be counted without opening it, so no total is shown.
    assert utils.get_input_summary(comic_paths=[cbr, cbz]) == "2 comic files"


def test_a_cancel_clicked_before_the_job_set_what_it_stops_stops_it_right_away():
    from types import SimpleNamespace

    # Clicked while it was still starting: the button already says "Stopping..." and can't be clicked again.
    cancel_button = SimpleNamespace(
        on_click=None, disabled=True, text=utils.CANCELLING_TEXT
    )
    stopped = []

    utils.set_cancel_click(cancel_button, lambda: stopped.append(True))

    assert stopped == [True]


def test_a_program_cancelled_before_it_started_is_stopped_as_soon_as_it_starts():
    import time

    process_manager = ProcessManager()
    process_manager.cancel_process()
    started_at = time.monotonic()

    process_manager.monitor_terminal_output(
        [sys.executable, "-c", "import time; time.sleep(30)"]
    )

    assert (
        process_manager.cancelled
        and process_manager.process is not None
        and process_manager.process.returncode != 0
    )
    assert time.monotonic() - started_at < 10


def test_a_comic_file_that_cannot_be_opened_leaves_nothing_behind(
    tmp_path, monkeypatch
):
    import tempfile
    import zipfile

    broken = tmp_path / "Broken.cbz"
    broken.write_bytes(b"not a zip file")
    made_folders = []
    real_mkdtemp = tempfile.mkdtemp
    monkeypatch.setattr(
        utils.tempfile,
        "mkdtemp",
        lambda *args, **kwargs: (
            made_folders.append(real_mkdtemp(*args, **kwargs)) or made_folders[-1]
        ),
    )

    with pytest.raises(zipfile.BadZipFile):
        utils.extract_comic_files_to_folder([str(broken)])

    assert made_folders and not os.path.exists(made_folders[0])


def test_an_error_while_reading_the_output_stops_the_command():
    def fail(line):
        raise ValueError("can't show this line")

    process_manager = ProcessManager()
    child_code = "import time; print('first line', flush=True); time.sleep(30)"

    process_manager.monitor_terminal_output(
        [sys.executable, "-c", child_code], on_line=fail
    )

    # Not left running in the background (e.g. waifu2x still reading a folder that's being deleted).
    assert (
        process_manager.process is not None
        and process_manager.process.poll() is not None
    )
    assert process_manager.process.returncode != 0


def test_a_comic_file_that_fails_halfway_leaves_nothing_behind(tmp_path):
    from PIL import Image, UnidentifiedImageError
    from panelyze.utils import save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    Image.new("RGB", (20, 20), "white").save(chapter / "001.png")
    (chapter / "002.png").write_bytes(b"not an image")

    with pytest.raises(UnidentifiedImageError):
        save_folder_as_cbz(str(chapter), size="small")

    assert sorted(os.listdir(tmp_path)) == ["Ch 1"]


def test_a_broken_shortcut_to_an_image_is_skipped(tmp_path):
    from panelyze.utils import construct_directory_structure

    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    (chapter / "001.png").write_bytes(b"x")
    # A shortcut (symlink) to an image that was moved or deleted.
    try:
        os.symlink(tmp_path / "gone.png", chapter / "002.png")
    except OSError:
        pytest.skip(
            "Windows only lets you make shortcuts (symlinks) with Developer Mode on, or as an administrator"
        )

    assert construct_directory_structure(str(chapter)) == {
        "Ch 1": {"__images__": [{"name": "001.png", "size": 1}]}
    }


def test_the_output_folder_is_the_same_folder_in_another_case(tmp_path):
    from panelyze.utils import output_dir_would_overwrite_input

    (tmp_path / "Manga" / "One Piece").mkdir(parents=True)

    # Mac disks ignore case: "manga" is the "Manga" folder.
    assert output_dir_would_overwrite_input(
        str(tmp_path / "Manga" / "One Piece"), str(tmp_path / "manga")
    )
    assert output_dir_would_overwrite_input(
        str(tmp_path / "Manga" / "One Piece"),
        str(tmp_path / "manga" / "one piece" / "out"),
    )


def test_comic_file_pages_in_other_image_formats_are_saved_as_png(tmp_path):
    import io
    import shutil
    import zipfile
    from PIL import Image
    from panelyze.utils import count_comic_file_pages, extract_comic_files_to_folder

    def image_bytes(image_format):
        data = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(data, image_format)
        return data.getvalue()

    cbz_path = tmp_path / "comic.cbz"
    with zipfile.ZipFile(cbz_path, "w") as cbz:
        cbz.writestr("p1.gif", image_bytes("GIF"))
        cbz.writestr("p2.jpg", image_bytes("JPEG"))
        cbz.writestr("p3.bmp", image_bytes("BMP"))
        cbz.writestr("p10.tiff", image_bytes("TIFF"))

    assert count_comic_file_pages(str(cbz_path)) == 4
    folder = extract_comic_files_to_folder([str(cbz_path)])
    try:
        # One comic file gives a folder named after it with its pages.
        pages_folder = folder
        assert sorted(os.listdir(pages_folder)) == [
            "001.png",
            "002.jpg",
            "003.png",
            "004.png",
        ]
        with Image.open(os.path.join(pages_folder, "001.png")) as page:
            assert page.format == "PNG"
    finally:
        shutil.rmtree(os.path.dirname(folder))


def test_a_16_bit_tiff_page_in_a_comic_file_keeps_its_grays(tmp_path):
    import io
    import shutil
    import zipfile
    import numpy
    from PIL import Image
    from panelyze.utils import extract_comic_files_to_folder

    # Dark gray, as a 16-bit scan.
    data = io.BytesIO()
    Image.fromarray(numpy.full((8, 8), 16384, dtype=numpy.uint16)).save(data, "TIFF")
    cbz_path = tmp_path / "comic.cbz"
    with zipfile.ZipFile(cbz_path, "w") as cbz:
        cbz.writestr("p1.tif", data.getvalue())

    folder = extract_comic_files_to_folder([str(cbz_path)])
    try:
        with Image.open(os.path.join(folder, "001.png")) as page:
            assert page.convert("L").getpixel((0, 0)) == 64
    finally:
        shutil.rmtree(os.path.dirname(folder))


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows ignores chmod on folders, so the folder can't be made read-only this way",
)
def test_a_comic_file_that_cant_be_written_says_why(tmp_path):
    from panelyze.utils import save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    chapter.mkdir()
    (chapter / "001.png").write_bytes(b"x")
    os.chmod(tmp_path, 0o500)
    try:
        with pytest.raises(PermissionError):
            save_folder_as_cbz(str(chapter))
    finally:
        os.chmod(tmp_path, 0o700)


def test_the_download_tab_folder_in_another_case_is_the_same_folder(tmp_path):
    from panelyze.utils import get_library_directory

    (tmp_path / "Downloads").mkdir()

    assert (
        get_library_directory(
            str(tmp_path / "downloads"),
            {"output_directory_mangadex": str(tmp_path / "Downloads")},
        )
        is None
    )


def test_a_web_link_in_a_line_can_be_clicked():
    import flet as ft
    from panelyze.utils import set_text_with_links

    line = ft.Text()
    set_text_with_links(
        line,
        "Couldn't download it. It comes from https://github.com/the-database/MangaJaNai/releases. Try again.",
    )

    assert line.value is None
    spans = line.spans or []
    assert [span.text for span in spans] == [
        "Couldn't download it. It comes from ",
        "https://github.com/the-database/MangaJaNai/releases",
        ". Try again.",
    ]
    assert [bool(span.on_click) for span in spans] == [False, True, False]

    # Clicking it opens it in the browser.
    opened = []
    on_click = spans[1].on_click
    assert on_click is not None
    on_click(cast(Any, SimpleNamespace(page=SimpleNamespace(launch_url=opened.append))))
    assert opened == ["https://github.com/the-database/MangaJaNai/releases"]

    # A line without a link stays plain text.
    set_text_with_links(line, "Upscaling finished!")
    assert line.value == "Upscaling finished!" and not line.spans


def test_the_end_of_a_sentence_is_not_part_of_a_link():
    import flet as ft
    from panelyze.utils import set_text_with_links

    for text in (
        "(about 2 GB from https://huggingface.co/ragavsachdeva/magiv2).",
        "from https://github.com/the-database/MangaJaNai/releases...",
    ):
        line = ft.Text()
        set_text_with_links(line, text)
        assert [span.text for span in line.spans or [] if span.on_click] == [
            text.split("from ")[1].rstrip(".)")
        ]


def test_quotes_and_brackets_around_a_link_are_not_part_of_it():
    import flet as ft
    from panelyze.utils import set_text_with_links

    # E.g. an error that shows a list of addresses.
    line = ft.Text()
    set_text_with_links(
        line,
        "Couldn't open ['https://huggingface.co/ragavsachdeva/magiv2'] or \"https://example.com\"",
    )

    assert [span.text for span in line.spans or [] if span.on_click] == [
        "https://huggingface.co/ragavsachdeva/magiv2",
        "https://example.com",
    ]


def test_a_message_about_links_with_no_real_link_stays_plain_text():
    import flet as ft
    from panelyze.utils import set_text_with_links

    line = ft.Text()
    set_text_with_links(
        line, "Not a web link (it should start with https://): slam dunk"
    )

    assert (
        line.value == "Not a web link (it should start with https://): slam dunk"
        and not line.spans
    )


class FakeResponse:
    def __init__(self, status_code, headers, url, content):
        self.status_code = status_code
        self.headers = headers
        self.url = url
        self.content = content

    def raise_for_status(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class FakeRangeServer:
    """
    Stands in for "requests.Session": sends the parts of "data" asked for, like GitHub does (or the whole file, with "whole_files_only").
    """

    def __init__(self, data, whole_files_only=False):
        self.data = data
        self.whole_files_only = whole_files_only
        self.requests = 0

    def get(self, url, headers, timeout, stream=False):
        self.requests += 1
        start, end = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        if self.whole_files_only:
            return FakeResponse(200, {}, url, self.data)
        return FakeResponse(
            206,
            {"Content-Range": f"bytes {start}-{end}/{len(self.data)}"},
            url,
            self.data[start : end + 1],
        )


def test_a_zip_on_a_server_is_read_without_downloading_all_of_it(tmp_path, monkeypatch):
    import io
    import zipfile

    import requests

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as models_zip:
        models_zip.writestr("2x_small.pth", b"a" * 1000)
        # Random bytes don't compress, so the zip really is big.
        models_zip.writestr("4x_big.pth", os.urandom(5_000_000))
    server = FakeRangeServer(buffer.getvalue())
    monkeypatch.setattr(requests, "Session", lambda: server)

    with utils.open_remote_zip("https://example.com/models.zip") as remote_zip:
        assert remote_zip.read("2x_small.pth") == b"a" * 1000

    # A few small requests (the list of files, then the small one), not the 5 MB one.
    assert server.requests < 10


def test_a_server_that_only_sends_whole_files_is_said_so(monkeypatch):
    import requests

    monkeypatch.setattr(
        requests, "Session", lambda: FakeRangeServer(b"x" * 100, whole_files_only=True)
    )

    with pytest.raises(utils.PartialDownloadNotSupported):
        utils.open_remote_zip("https://example.com/models.zip")


def test_running_out_of_disk_space_gets_a_clear_message(tmp_path, monkeypatch):
    import errno
    from types import SimpleNamespace

    disk_full = OSError(errno.ENOSPC, "No space left on device")
    try:
        try:
            raise disk_full
        except OSError as error:
            # Like a failed download, which says what failed and keeps the cause.
            raise OSError("Couldn't download the model") from error
    except OSError as wrapped:
        assert "ran out of space" in utils.get_error_text(wrapped)
    assert utils.get_error_text(ValueError("Something else")) == "Something else"

    monkeypatch.setattr(
        utils.shutil, "disk_usage", lambda path: SimpleNamespace(free=800_000_000)
    )
    # The folder doesn't have to exist yet (e.g. before the first download).
    with pytest.raises(utils.NotEnoughSpace) as error:
        utils.check_free_space(
            str(tmp_path / "not" / "made" / "yet"), 2_063_693_064, "the Magi model"
        )
    assert utils.get_error_text(error.value).startswith(
        "Not enough space on this computer for the Magi model: it needs 2.06 GB, and 800 MB is free."
    )


def test_a_dropped_connection_is_tried_again(monkeypatch):
    import io
    import zipfile

    import requests

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as models_zip:
        models_zip.writestr("2x_small.pth", b"a" * 1000)
    server = FakeRangeServer(buffer.getvalue())
    real_get = server.get
    failures = []

    def get_with_one_dropped_connection(url, headers, timeout, stream=False):
        # The 2nd request (the first one after checking the server) fails once.
        if server.requests == 1 and not failures:
            failures.append(1)
            server.requests += 1
            raise requests.ConnectionError("Connection reset")
        return real_get(url, headers, timeout, stream)

    server.get = get_with_one_dropped_connection
    monkeypatch.setattr(requests, "Session", lambda: server)
    monkeypatch.setattr(utils.time, "sleep", lambda seconds: None)

    with utils.open_remote_zip("https://example.com/models.zip") as remote_zip:
        assert remote_zip.read("2x_small.pth") == b"a" * 1000
    assert failures == [1]


def test_a_download_that_ends_early_is_an_error(monkeypatch, tmp_path):
    import urllib.request

    from panelyze import utils

    class Response:
        headers = {"Content-Length": "10"}
        chunks = [b"half"]

        def read(self, size):
            return self.chunks.pop(0) if self.chunks else b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match="stopped early"):
        utils.download_file("https://example.com/f", str(tmp_path / "f"), "f")


@pytest.mark.parametrize(
    "returncode, stdout, extensions, expected",
    [
        (
            0,
            "/Users/me/Manga/\n",
            None,
            SimpleNamespace(path="/Users/me/Manga", paths=["/Users/me/Manga"]),
        ),
        (1, "/ignored\n", None, SimpleNamespace(path=None, paths=[])),
        (
            0,
            "/Users/me/a.jpg\n/Users/me/b.png\n",
            [".jpg", ".png"],
            ["/Users/me/a.jpg", "/Users/me/b.png"],
        ),
        (1, "/ignored.jpg\n", [".jpg"], []),
    ],
)
def test_open_picker_uses_the_macs_own_picker(
    monkeypatch, returncode, stdout, extensions, expected
):
    # Flet 0.28's picker doesn't open on a Mac: the Mac's own does, and its result goes to the picker's "on_result" like Flet's (Cancel is nothing picked).
    monkeypatch.setattr(utils.platform, "system", lambda: "Darwin")
    scripts = []

    def fake_run(command, **kwargs):
        scripts.append(command[2])
        return SimpleNamespace(
            returncode=returncode, stdout=stdout, stderr="User canceled. (-128)"
        )

    monkeypatch.setattr(utils.subprocess, "run", fake_run)
    results = []
    picker = SimpleNamespace(on_result=results.append)

    utils.open_picker(picker, extensions)

    if extensions is None:
        assert "choose folder" in scripts[0]
        assert results == [expected]
    else:
        assert 'of type {"jpg"' in scripts[0]
        assert "with multiple selections allowed" in scripts[0]
        assert [file.path for file in results[0].files] == expected


def test_the_macs_folder_picker_can_pick_several_folders(monkeypatch):
    monkeypatch.setattr(utils.platform, "system", lambda: "Darwin")
    scripts = []

    def fake_run(command, **kwargs):
        scripts.append(command[2])
        return SimpleNamespace(
            returncode=0, stdout="/Manga/Ch 27/\n/Manga/Ch 28/\n", stderr=""
        )

    monkeypatch.setattr(utils.subprocess, "run", fake_run)
    results = []

    utils.open_picker(SimpleNamespace(on_result=results.append), several_folders=True)

    assert "choose folder with multiple selections allowed" in scripts[0]
    assert results == [
        SimpleNamespace(path="/Manga/Ch 27", paths=["/Manga/Ch 27", "/Manga/Ch 28"])
    ]
    # Without it (e.g. the output folder): just one.
    utils.open_picker(SimpleNamespace(on_result=results.append))
    assert "multiple" not in scripts[1]


def test_several_folders_use_windows_own_picker_or_flets_if_it_fails(monkeypatch):
    monkeypatch.setattr(utils.platform, "system", lambda: "Windows")
    results, calls = [], []
    picker = SimpleNamespace(
        on_result=results.append,
        get_directory_path=lambda: calls.append("Flet's folder picker"),
    )
    monkeypatch.setattr(
        utils,
        "pick_folders_on_windows",
        lambda: ["C:\\Manga\\Ch 27", "C:\\Manga\\Ch 28"],
    )

    utils.open_picker(picker, several_folders=True)

    assert results == [
        SimpleNamespace(
            path="C:\\Manga\\Ch 27", paths=["C:\\Manga\\Ch 27", "C:\\Manga\\Ch 28"]
        )
    ]
    assert calls == []

    # It can't be opened (e.g. an older Windows): one folder at a time, with Flet's.
    def broken():
        raise OSError("no picker")

    monkeypatch.setattr(utils, "pick_folders_on_windows", broken)
    utils.open_picker(picker, several_folders=True)
    assert calls == ["Flet's folder picker"]
    # Cancel: nothing picked.
    monkeypatch.setattr(utils, "pick_folders_on_windows", lambda: [])
    utils.open_picker(picker, several_folders=True)
    assert results[-1] == SimpleNamespace(path=None, paths=[])


def test_open_picker_uses_flets_picker_on_windows(monkeypatch):
    monkeypatch.setattr(utils.platform, "system", lambda: "Windows")
    calls = []
    picker = SimpleNamespace(
        get_directory_path=lambda: calls.append("folder"),
        pick_files=lambda **kwargs: calls.append(kwargs["allowed_extensions"]),
    )

    utils.open_picker(picker)
    utils.open_picker(picker, [".jpg", ".png"])

    assert calls == ["folder", ["jpg", "png"]]


def open_preview(page):
    """
    The small copy of a page, opened with Pillow.
    """
    from PIL import Image

    image_bytes = utils.get_preview_image(page)
    assert image_bytes
    return Image.open(io.BytesIO(image_bytes))


def save_image(path, size, color="red"):
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return str(path)


def test_the_preview_of_a_folder_of_chapters_is_the_first_chapter_s_pages(tmp_path):
    series = tmp_path / "Dragon Ball"
    make_chapter_folder(series / "Ch 1", 3)
    make_chapter_folder(series / "Ch 2", 2)
    make_chapter_folder(series / "Ch 3", 2)
    # Not pages: never shown or counted.
    (series / "Ch 1" / "notes.txt").write_text("hi")
    (series / "Ch 1" / "clip.mp4").write_bytes(b"video")
    (series / "Empty").mkdir()

    pages, label, more_text = utils.get_input_preview(str(series))

    assert pages == [str(series / "Ch 1" / f"{number}.png") for number in (1, 2, 3)]
    assert (label, more_text) == ("Ch 1", "+2 folders")


def test_the_preview_of_a_series_with_its_cover_is_its_first_chapter(tmp_path):
    folder = tmp_path / "Mixed"
    make_chapter_folder(folder / "A extras", 2)
    (folder / "cover.jpg").write_bytes(b"image")

    pages, label, more_text = utils.get_input_preview(str(folder))

    # The cover next to the chapters isn't worked on (spec 60), so the preview shows the chapter, like the job.
    assert [os.path.basename(str(page)) for page in pages] == ["1.png", "2.png"]
    assert (label, more_text) == ("A extras", "")


def test_empty_folders_next_to_images_do_not_make_them_a_series_cover(tmp_path):
    # Only empty folders (no images anywhere in them) next to the images: they're still one chapter.
    (tmp_path / "extras" / "thumbs").mkdir(parents=True)
    (tmp_path / "1.png").write_bytes(b"image")

    assert construct_directory_structure(str(tmp_path)) == {
        tmp_path.name: {"__images__": [{"name": "1.png", "size": 5}]}
    }


def test_a_series_cover_next_to_comic_files_is_not_an_item(tmp_path):
    # "Keep only the comic files": the chapters' images are gone, only their .cbz files are left next to the cover.
    (tmp_path / "cover.jpg").write_bytes(b"image")
    (tmp_path / "Ch 1.cbz").write_bytes(b"zip")

    assert construct_directory_structure(str(tmp_path)) == {tmp_path.name: {}}


def test_the_preview_of_one_chapter_has_nothing_more(tmp_path):
    make_chapter_folder(tmp_path / "Ch 1", 2)

    assert utils.get_input_preview(str(tmp_path / "Ch 1"))[1:] == ("", "")
    assert utils.get_input_preview(str(tmp_path / "Gone")) == ([], "", "")
    assert utils.get_input_preview(str(tmp_path)) == (
        [str(tmp_path / "Ch 1" / "1.png"), str(tmp_path / "Ch 1" / "2.png")],
        "Ch 1",
        "",
    )


def test_the_preview_of_picked_images_is_those_images():
    assert utils.get_input_preview(image_paths=["/a/1.png", "/a/2.png"]) == (
        ["/a/1.png", "/a/2.png"],
        "",
        "",
    )


def test_the_preview_of_comic_files_is_the_first_file_s_pages(tmp_path):
    from PIL import Image

    cbz = make_comic_file(
        tmp_path / "One.cbz",
        {
            "p10.png": b"1",
            "p2.png": b"2",
            "ComicInfo.xml": b"x",
            "__MACOSX/._1.png": b"m",
        },
    )
    pages = [Image.new("RGB", (50, 80), "red") for _ in range(3)]
    pdf = str(tmp_path / "Two.pdf")
    pages[0].save(pdf, save_all=True, append_images=pages[1:])
    cbr = make_comic_file(tmp_path / "Old.cbr", {"1.jpg": b"1"})

    assert utils.get_input_preview(comic_paths=[cbz, pdf, cbr]) == (
        [(cbz, "p2.png"), (cbz, "p10.png")],
        "",
        "+2 comic files",
    )
    assert utils.get_input_preview(comic_paths=[pdf]) == (
        [(pdf, 0), (pdf, 1), (pdf, 2)],
        "",
        "",
    )
    # A .cbr is only opened when the job runs.
    assert utils.get_input_preview(comic_paths=[cbr])[0] == []


def test_small_copies_are_made_of_images_inside_comic_files(tmp_path):
    import zipfile
    from PIL import Image

    page = io.BytesIO()
    Image.new("RGB", (600, 900), "blue").save(page, "PNG")
    cbz = str(tmp_path / "One.cbz")
    with zipfile.ZipFile(cbz, "w") as comic_file:
        comic_file.writestr("1.png", page.getvalue())
    pdf = str(tmp_path / "Two.pdf")
    Image.new("RGB", (600, 900), "red").save(pdf)

    for page in ((cbz, "1.png"), (pdf, 0)):
        with open_preview(page) as copy:
            assert copy.height == utils.PREVIEW_IMAGE_HEIGHT
            assert abs(copy.width - 160) <= 1
        assert utils.get_page_size(page) in ((600, 900), (600.0, 900.0))


def test_a_small_copy_is_kept_in_memory_and_made_again_when_the_page_changes(
    tmp_path, monkeypatch
):
    page = save_image(tmp_path / "1.jpg", (1560, 2400))

    with open_preview(page) as copy:
        assert copy.size == (156, 240)
    assert len(utils.preview_images) == 1
    # Kept: not made again.
    made = []
    real_make_preview_image = utils.make_preview_image
    monkeypatch.setattr(
        utils, "make_preview_image", lambda page: made.append(page) or b""
    )
    utils.get_preview_image(page)
    assert made == []
    monkeypatch.setattr(utils, "make_preview_image", real_make_preview_image)

    # Changed: a new copy.
    save_image(tmp_path / "1.jpg", (2400, 1560), "green")
    os.utime(page, (1, 1))
    with open_preview(page) as copy:
        assert copy.size == (369, 240)
    assert len(utils.preview_images) == 2


def test_only_the_newest_small_copies_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(utils, "PREVIEW_IMAGES_KEPT", 2)
    pages = [save_image(tmp_path / f"{number}.png", (8, 8)) for number in range(3)]

    for page in pages:
        utils.get_preview_image(page)

    assert [os.path.basename(key[0]) for key in utils.preview_images] == [
        "1.png",
        "2.png",
    ]


def test_a_webtoon_strip_s_small_copy_is_its_top_part_fading_out(tmp_path):

    strip = save_image(tmp_path / "strip.png", (600, 17_600))

    with open_preview(strip) as copy:
        # 1:2, like the tallest tile.
        assert copy.size == (120, 240)
        assert copy.mode == "RGBA"
        assert copy.getchannel("A").getpixel((60, 10)) == 255
        assert cast(int, copy.getchannel("A").getpixel((60, 239))) < 20


def test_a_wide_panorama_s_small_copy_is_shown_whole(tmp_path):

    panorama = save_image(tmp_path / "wide.png", (4000, 1000))

    with open_preview(panorama) as copy:
        assert copy.size == (480, 120)


def test_a_broken_image_has_no_small_copy(tmp_path):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not an image")

    assert utils.get_preview_image(str(broken)) is None
    assert utils.get_preview_image(str(tmp_path / "gone.jpg")) is None
    assert utils.get_page_size(str(broken)) is None


def test_the_tiles_take_the_median_shape_of_the_pages_kept_between_1_2_and_2_1():
    pages = [(1560, 2400), (1500, 2400), (3000, 2400)]
    # The middle one: the wide double page doesn't change it.
    assert utils.get_preview_tile_ratio(pages) == 1560 / 2400
    assert utils.get_preview_tile_ratio([(1920, 1080)] * 3 + [None]) == 1920 / 1080
    assert utils.get_preview_tile_ratio([(600, 17_600)]) == 0.5
    assert utils.get_preview_tile_ratio([(8000, 100)]) == 2
    assert utils.get_preview_tile_ratio([None]) == utils.DEFAULT_PREVIEW_RATIO


def test_a_shortcut_back_up_the_folders_doesn_t_find_a_chapter_again(tmp_path):
    make_chapter_folder(tmp_path / "Series" / "Ch 1", 1)
    # A shortcut (symlink) inside the chapter, back to the series. Windows only lets an admin (or Developer Mode) make one.
    try:
        os.symlink(tmp_path / "Series", tmp_path / "Series" / "Ch 1" / "back")
    except OSError:
        pytest.skip("This computer doesn't allow making symlinks.")
    # And two shortcuts to the same folder somewhere else.
    make_chapter_folder(tmp_path / "Elsewhere" / "Extras", 1)
    os.symlink(tmp_path / "Elsewhere" / "Extras", tmp_path / "Series" / "Extras A")
    os.symlink(tmp_path / "Elsewhere" / "Extras", tmp_path / "Series" / "Extras B")

    folders = [
        os.path.relpath(folder, tmp_path)
        for folder, _ in utils.get_image_folders(str(tmp_path / "Series"))
    ]

    assert folders == [
        os.path.join("Series", "Ch 1"),
        os.path.join("Series", "Extras A"),
    ]


def test_every_sharpness_level_has_a_description():
    from panelyze.gui_classes.SettingsUpscaleImages import SHARPNESS_DESCRIPTIONS

    assert [int(side) for side in SHARPNESS_DESCRIPTIONS] == list(
        utils.SHARPNESS_LEVELS
    )


def test_file_explorer_selects_a_file_with_a_space_in_its_name(monkeypatch):
    import platform
    import subprocess

    from panelyze import utils

    commands = []
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(subprocess, "run", commands.append)

    utils.reveal_in_file_manager(r"C:\Panelyze\Downloads\Slam Dunk.zip")

    # Quotes around the path only: around all of "/select,..." File Explorer opened Documents instead.
    assert commands == [r'explorer /select,"C:\Panelyze\Downloads\Slam Dunk.zip"']


# Comic files for reader apps (spec 61)

SERIES_INFO = {
    "data": {
        "id": "abc",
        "attributes": {
            "title": {"ja-ro": "Shachou to Sake to Hoshi"},
            "altTitles": [{"ja": "社長と酒と星"}, {"en": "The Boss, Sake & Stars"}],
            "description": {"fr": "Une histoire", "en": "A story"},
            "year": 2021,
            "status": "ongoing",
            "tags": [
                {"attributes": {"name": {"en": "Comedy"}, "group": "genre"}},
                {"attributes": {"name": {"en": "Office Workers"}, "group": "theme"}},
                {"attributes": {"name": {"en": "Long Strip"}, "group": "format"}},
            ],
        },
        "relationships": [
            {"type": "author", "attributes": {"name": "Hana"}},
            {"type": "artist", "attributes": {"name": "Hana"}},
            {"type": "cover_art"},
        ],
    }
}


def write_image(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(TINY_IMAGE)


def test_a_chapter_s_comic_file_goes_in_its_tab_s_comic_files_folder(tmp_path):
    output = tmp_path / "4-upscaled-images"
    chapter = output / "Shachou" / "Vol. 1 Ch. 3"

    assert utils.get_comic_file_path(str(chapter), str(output)) == str(
        output / "Comic Files" / "Shachou" / "Vol. 1 Ch. 3.cbz"
    )
    # A web page's chapter has no series folder.
    assert utils.get_comic_file_path(str(output / "Page"), str(output)) == str(
        output / "Comic Files" / "Page.cbz"
    )
    # Outside the output folder (or with none): next to the chapter, as before.
    elsewhere = tmp_path / "Mine" / "Ch 1"
    assert utils.get_comic_file_path(str(elsewhere), str(output)) == f"{elsewhere}.cbz"
    assert utils.get_comic_file_path(str(elsewhere)) == f"{elsewhere}.cbz"
    assert utils.get_comic_files_folder(str(output), str(output)) is None


def test_an_old_comic_file_next_to_its_chapter_is_moved_once(tmp_path):
    chapter = tmp_path / "Shachou" / "Ch 1"
    comic_file = tmp_path / "Comic Files" / "Shachou" / "Ch 1.cbz"
    (tmp_path / "Shachou").mkdir()
    (tmp_path / "Shachou" / "Ch 1.cbz").write_bytes(b"old")

    utils.move_old_comic_file(str(chapter), str(comic_file))
    assert comic_file.read_bytes() == b"old"
    assert not (tmp_path / "Shachou" / "Ch 1.cbz").exists()

    # Already one in Comic Files: the old one is left alone.
    (tmp_path / "Shachou" / "Ch 1.cbz").write_bytes(b"older")
    utils.move_old_comic_file(str(chapter), str(comic_file))
    assert comic_file.read_bytes() == b"old"


@pytest.mark.parametrize(
    "name, parts",
    [
        ("Vol. 1 Ch. 3 - Boss & The Panda", ("1", "3", "Boss & The Panda")),
        ("Ch. 1.5 - Extra", (None, "1.5", "Extra")),
        ("Vol. 2 Ch. 8", ("2", "8", None)),
        # Windows drops a trailing space: "Vol. 78 Ch. 784 - " is saved as "... -".
        ("Vol. 78 Ch. 784 -", ("78", "784", None)),
        ("Ch. None - Oneshot", (None, None, "Oneshot")),
        ("Oneshot - Title", (None, None, None)),
        ("Absolute Batman #1", (None, None, None)),
    ],
)
def test_a_chapter_folder_name_gives_its_volume_number_and_title(name, parts):
    assert utils.get_chapter_name_parts(name) == parts


def test_comic_info_has_the_series_volume_number_and_title(tmp_path):
    comic_info = utils.get_comic_info(
        1, "ltr", False, "Vol. 1 Ch. 3 - Boss & The Panda", "Shachou"
    )
    assert comic_info is not None
    assert (
        "<Series>Shachou</Series><Volume>1</Volume><Number>3</Number>"
        "<Title>Boss &amp; The Panda</Title>"
    ) in comic_info
    # Nothing to say: no ComicInfo.xml.
    assert utils.get_comic_info(1, "ltr", False, "Absolute Batman #1") is None


def test_comic_info_takes_the_full_series_info_from_mangadex():
    comic_info = utils.get_comic_info(
        1, "rtl", False, "Vol. 1 Ch. 1", "Shachou to Sake to", SERIES_INFO
    )
    assert comic_info is not None
    for field in (
        "<Series>Shachou to Sake to Hoshi</Series>",
        "<LocalizedSeries>The Boss, Sake &amp; Stars</LocalizedSeries>",
        "<Summary>A story</Summary>",
        "<Writer>Hana</Writer>",
        "<Penciller>Hana</Penciller>",
        "<Genre>Comedy</Genre>",
        "<Tags>Office Workers</Tags>",
        "<Year>2021</Year>",
        "<Web>https://mangadex.org/title/abc</Web>",
        "<Manga>YesAndRightToLeft</Manga>",
    ):
        assert field in comic_info
    # Something else saved as series-info.json: just the folder names.
    assert utils.get_series_fields({"result": "error"}) == {}


def test_the_series_cover_and_mihon_details_go_next_to_its_comic_files(tmp_path):
    import json

    write_image(str(tmp_path / "Shachou" / "cover.jpg"))
    series_folder = tmp_path / "Comic Files" / "Shachou"
    series_folder.mkdir(parents=True)

    utils.save_series_extras(
        str(series_folder), str(tmp_path / "Shachou" / "Ch 1"), SERIES_INFO
    )

    assert (series_folder / "cover.jpg").exists()
    assert json.loads((series_folder / "details.json").read_text("utf-8")) == {
        "title": "Shachou to Sake to Hoshi",
        "author": "Hana",
        "artist": "Hana",
        "description": "A story",
        "genre": ["Comedy"],
        "status": "1",
    }
    # Not from MangaDex: no details.json.
    (series_folder / "details.json").unlink()
    utils.save_series_extras(
        str(series_folder), str(tmp_path / "Shachou" / "Ch 1"), None
    )
    assert not (series_folder / "details.json").exists()


def test_a_chapter_saved_in_comic_files_gets_its_series_and_extras(tmp_path):
    import json
    import zipfile

    chapter = tmp_path / "out" / "Shachou" / "Vol. 1 Ch. 1 - Start"
    write_image(str(chapter / "01.png"))
    write_image(str(tmp_path / "out" / "Shachou" / "cover.jpg"))
    (chapter / "series-info.json").write_text(json.dumps(SERIES_INFO), "utf-8")
    comic_file = utils.get_comic_file_path(str(chapter), str(tmp_path / "out"))

    utils.save_folder_as_cbz(str(chapter), "full", "ltr", False, comic_file=comic_file)

    with zipfile.ZipFile(comic_file) as cbz:
        assert "series-info.json" not in cbz.namelist()
        comic_info = cbz.read("ComicInfo.xml").decode()
    assert "<Series>Shachou to Sake to Hoshi</Series>" in comic_info
    assert "<Title>Start</Title>" in comic_info
    series_folder = tmp_path / "out" / "Comic Files" / "Shachou"
    assert sorted(os.listdir(series_folder)) == [
        "Vol. 1 Ch. 1 - Start.cbz",
        "cover.jpg",
        "details.json",
    ]


def test_a_lone_series_cover_is_not_a_chapter(tmp_path):
    write_image(str(tmp_path / "Shachou" / "cover.jpg"))
    assert list(utils.get_image_folders(str(tmp_path / "Shachou"))) == []


def test_the_series_of_a_comic_file_is_the_folder_it_is_in(tmp_path):
    comic_files = os.path.join("out", "Comic Files")
    assert utils.get_series_name(os.path.join(comic_files, "Shachou", "Ch 1.cbz")) == (
        "Shachou"
    )
    # From a folder of several series (e.g. a MangaDex list): still the series.
    assert (
        utils.get_series_name(
            os.path.join(comic_files, "1-downloads", "Shachou", "Ch 1.cbz")
        )
        == "Shachou"
    )
    # A web page's chapter, or a comic file outside a Comic Files folder: none.
    assert utils.get_series_name(os.path.join(comic_files, "Page.cbz")) is None
    assert utils.get_series_name(os.path.join("Shachou", "Ch 1.cbz")) is None


def test_a_volume_folder_is_not_the_series_of_a_comic_file():
    comic_files = os.path.join("out", "Comic Files")
    in_a_volume = os.path.join(comic_files, "Shachou", "Vol. 1", "Vol. 1 Ch. 1.cbz")
    assert utils.get_series_name(in_a_volume) == "Shachou"
    # Its cover and "details.json" go next to the series' volumes, not in each one.
    assert utils.get_series_folder_of_comic_file(in_a_volume) == os.path.join(
        comic_files, "Shachou"
    )
    assert (
        utils.get_series_name(
            os.path.join(comic_files, "Shachou", "Without Volume", "Ch. 70.cbz")
        )
        == "Shachou"
    )


def test_a_chapter_in_a_volume_folder_is_named_after_its_series(tmp_path):
    chapter = tmp_path / "Shachou" / "Vol. 1" / "Vol. 1 Ch. 3"
    write_image(str(chapter / "001.png"))

    assert utils.get_naming_folder(str(chapter)) == str(tmp_path / "Shachou")
    [(_, _, naming_folder)] = utils.get_named_image_folders(
        str(tmp_path), [str(chapter)]
    )
    assert utils.get_relative_output_path(str(chapter), naming_folder) == os.path.join(
        "Shachou", "Vol. 1", "Vol. 1 Ch. 3"
    )
    # A folder that isn't a volume's is still the one the chapter is named from.
    assert utils.get_naming_folder(str(tmp_path / "Shachou" / "Ch 3")) == str(
        tmp_path / "Shachou"
    )


def test_a_comic_file_gives_back_its_chapter_as_it_was(tmp_path):
    from panelyze.utils import extract_comic_file, save_folder_as_cbz

    chapter, unpacked = tmp_path / "Ch 1", tmp_path / "unpacked"
    chapter.mkdir()
    unpacked.mkdir()
    for number in (1, 2, 10):
        (chapter / f"panel_{number}.png").write_bytes(f"panel {number}".encode())
    (chapter / "panel-text.json").write_bytes('[["「はい」"],\r\n [], []]'.encode())
    (chapter / "reading-direction.txt").write_text("ltr")
    files = {path.name: path.read_bytes() for path in chapter.iterdir()}

    extract_comic_file(save_folder_as_cbz(str(chapter)), str(unpacked))

    # The same names and bytes, so a video made from them before is still up to date.
    assert {path.name: path.read_bytes() for path in unpacked.iterdir()} == files


@pytest.mark.parametrize(
    "names",
    [
        None,
        "ab",
        ["panel_1.png"],
        ["../../evil.png", "b.png"],
        ["C:evil.png", "b.png"],
        ["a\\b.png", "b.png"],
        ["page_1/panel_1.png", "page_2/panel_1.png"],
        ["a.png", "A.jpg"],
        ["a.png", 2],
        [" ", "b.png"],
        ["NUL.png", "b.png"],
        ["com1.png", "b.png"],
        ["a" * 200 + ".png", "b.png"],
    ],
)
def test_names_in_a_comic_file_that_are_not_safe_are_not_used(names):
    assert utils.get_saved_page_names(names, 2) == ["001", "002"]


def test_only_a_comic_file_made_with_the_same_steps_counts(tmp_path):
    from panelyze.utils import is_kept_comic_file, save_folder_as_cbz

    chapter = tmp_path / "Ch 1"
    write_image(str(chapter / "001.png"))
    upscaled_panels = ["Pages to Panels", "Upscale Images"]
    comic_file = save_folder_as_cbz(str(chapter), steps=upscaled_panels)

    assert is_kept_comic_file(comic_file, upscaled_panels)
    # Upscaled pages go to the same folder, but they aren't the panels.
    assert not is_kept_comic_file(comic_file, ["Upscale Images"])
    # The Download tab has no steps.
    assert is_kept_comic_file(comic_file)
    # One that doesn't say counts, and one that's gone never does.
    old_comic_file = save_folder_as_cbz(str(chapter))
    assert is_kept_comic_file(old_comic_file, ["Upscale Images"])
    os.remove(str(old_comic_file))
    assert not is_kept_comic_file(old_comic_file)
    # An empty or broken file, or a zip with no pages, never does either.
    old_comic_file = str(old_comic_file)
    with open(old_comic_file, "wb"):
        pass
    assert not is_kept_comic_file(old_comic_file)
    with open(old_comic_file, "wb") as broken:
        broken.write(b"PK not really a zip")
    assert not is_kept_comic_file(old_comic_file)
    with zipfile.ZipFile(old_comic_file, "w") as no_pages:
        no_pages.writestr("ComicInfo.xml", "<ComicInfo/>")
    assert not is_kept_comic_file(old_comic_file)


def test_chapters_without_a_volume_come_after_every_volume():
    names = [utils.NO_VOLUME_FOLDER_NAME, "Vol. 10", "Vol. 2", "Vol. 1.5", "Vol. 0"]

    assert sorted(names, key=utils.natural_sort_key) == [
        "Vol. 0",
        "Vol. 1.5",
        "Vol. 2",
        "Vol. 10",
        "Without Volume",
    ]
    # In a program that sorts by letters only, too.
    assert sorted(names)[-1] == "Without Volume"
