import json
import os
from types import SimpleNamespace

import pytest
from PIL import Image

from panelyze import default_settings
import panelyze.gui_classes.UpscaleImagesView as upscale_module
from tests.test_utils import is_lossy_webp
from panelyze.utils import replace_extension


@pytest.fixture(autouse=True)
def small_sharpness(monkeypatch):
    # A "sharpness" of 200 px instead of 4K (3840 px), so the test images can stay small: a 100x80 image is upscaled 2x (to 200x160).
    monkeypatch.setitem(default_settings.DEFAULT_SETTINGS, "sharpness", 200)
    # Standard (waifu2x, faked in these tests) unless a test picks Best: the default is Best, which would run the real AI.
    monkeypatch.setitem(default_settings.DEFAULT_SETTINGS, "upscale_model", "fast")


def output_images(folder):
    # Without the "upscale-info.json" saved next to them (see "get_upscale_info").
    return sorted(name for name in os.listdir(folder) if name != "upscale-info.json")


def make_fake_waifu2x(monkeypatch, runs, fail_on=(), fail_times=None, fail_on_width=()):
    """
    A fake waifu2x that "upscales" a whole folder: it saves each image at the given ratio, in the output format, and prints a "done" line for each, like the real one. The images in "fail_on" aren't made (in its first "fail_times" runs only, if given, like a crash that doesn't happen again; counted over every run in "runs", not per image). Images whose width is in "fail_on_width" aren't made either (like waifu2x's crash on some exact sizes).
    """

    def fake_upscale(
        input_image, output_image, upscale_ratio, image_format, model, on_line, **kwargs
    ):
        file_names = sorted(os.listdir(input_image))
        runs.append({"ratio": upscale_ratio, "model": model, "files": file_names})

        for file_name in file_names:
            if file_name in fail_on and (fail_times is None or len(runs) <= fail_times):
                continue
            with Image.open(os.path.join(input_image, file_name)) as image:
                if image.width in fail_on_width:
                    continue
                # Like the real waifu2x, WebP is saved without loss (PNG ignores "lossless").
                image.resize(
                    (image.width * upscale_ratio, image.height * upscale_ratio)
                ).save(
                    os.path.join(
                        output_image, replace_extension(file_name, image_format)
                    ),
                    lossless=True,
                )
            on_line(f"{file_name} -> out done\n")

    monkeypatch.setattr(upscale_module, "upscale_with_waifu2x", fake_upscale)
    monkeypatch.setattr(upscale_module, "ProcessManager", lambda: SimpleNamespace())


def run_upscale(gui, tmp_path, sizes):
    chapter = tmp_path / "panels" / "Ch 1"
    chapter.mkdir(parents=True, exist_ok=True)
    for number, size in enumerate(sizes, start=1):
        Image.new("RGB", size, "white").save(chapter / f"panel_{number}.png")

    gui.UpscaleImagesView.process_image_folder(
        str(chapter),
        [{"name": f"panel_{number}.png"} for number in range(1, len(sizes) + 1)],
        str(tmp_path / "panels"),
        str(tmp_path / "upscaled"),
    )
    return tmp_path / "upscaled" / "panels" / "Ch 1"


@pytest.mark.parametrize("noise_level", ["-1", "0", "3"])
def test_the_noise_level_is_given_to_waifu2x(
    make_gui, tmp_path, monkeypatch, noise_level
):
    noise_levels = []
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    fake_upscale = upscale_module.upscale_with_waifu2x

    def record_noise_level(*args, noise_level, **kwargs):
        noise_levels.append(noise_level)
        return fake_upscale(*args, **kwargs)

    monkeypatch.setattr(upscale_module, "upscale_with_waifu2x", record_noise_level)
    gui = make_gui()
    gui.page.client_storage.set("noise_level", noise_level)

    run_upscale(gui, tmp_path, [(100, 80)])

    assert noise_levels == [noise_level]


def test_best_keeps_images_already_that_sharp_as_they_are(
    make_gui, tmp_path, monkeypatch
):
    # Smoothing is hidden with "Best", so a choice left from Standard isn't used, and waifu2x's clean-up isn't run (spec 53).
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "best")
    gui.page.client_storage.set("noise_level", "3")
    chapter = tmp_path / "panels" / "Ch 1"
    chapter.mkdir(parents=True)
    # Already sharper than the 200 px sharpness, with blocks of color to compare.
    image = Image.new("RGB", (400, 300), "white")
    image.paste((200, 30, 30), (0, 0, 200, 150))
    image.paste((20, 20, 20), (200, 150, 400, 300))
    image.save(chapter / "panel_1.png")
    # 16-bit gray (a scan): kept gray, not cut to white.
    Image.new("I;16", (400, 300), 40000).save(chapter / "panel_2.png")

    gui.UpscaleImagesView.process_image_folder(
        str(chapter),
        [{"name": "panel_1.png"}, {"name": "panel_2.png"}],
        str(tmp_path / "panels"),
        str(tmp_path / "upscaled"),
    )

    assert runs == []
    output = tmp_path / "upscaled" / "panels" / "Ch 1"
    with Image.open(output / "panel_1.webp") as saved:
        assert saved.size == (400, 300)
        for point, color in (((100, 75), (200, 30, 30)), ((300, 225), (20, 20, 20))):
            pixel = saved.convert("RGB").getpixel(point)
            assert isinstance(pixel, tuple)
            assert all(abs(a - b) <= 6 for a, b in zip(pixel, color))
    with Image.open(output / "panel_2.webp") as saved:
        gray = saved.convert("L").getpixel((200, 150))
        assert isinstance(gray, int) and abs(gray - 156) <= 3
    info = json.loads((output / "upscale-info.json").read_text())
    assert info["noise_level"] == -1


def test_smoothing_is_only_shown_for_standard(make_gui):
    from tests.fake_gui import fake_event, get_all_controls
    import flet as ft

    gui = make_gui()
    controls = list(get_all_controls(gui.UpscaleImagesView))
    model = next(
        c for c in controls if isinstance(c, ft.Dropdown) and c.label == "Upscale Model"
    )
    # The smoothing dropdown with its description under it (the dropdown is in a row with its "?").
    smoothing = next(
        c
        for c in controls
        if isinstance(c, ft.Column)
        and c.controls
        and isinstance(c.controls[0], ft.Row)
        and getattr(c.controls[0].controls[0], "label", None) == "Smoothing"
    )
    assert smoothing.visible

    assert model.on_change is not None
    model.on_change(fake_event(data="best", control=model))
    assert not smoothing.visible

    model.on_change(fake_event(data="fast", control=model))
    assert smoothing.visible


def test_images_already_that_sharp_with_no_clean_up_are_saved_without_waifu2x(
    make_gui, tmp_path, monkeypatch
):
    # The real waifu2x crashes at 1x with noise level -1 (there's nothing to do).
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("noise_level", "-1")

    # Both are already sharper than the 200 px sharpness: they keep their size. The transparent one is saved too.
    chapter = tmp_path / "panels" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.new("RGBA", (300, 240)).save(chapter / "panel_2.png")
    output = run_upscale(gui, tmp_path, [(300, 240)])
    gui.UpscaleImagesView.process_image_folder(
        str(chapter),
        [{"name": "panel_1.png"}, {"name": "panel_2.png"}],
        str(tmp_path / "panels"),
        str(tmp_path / "upscaled"),
    )

    assert runs == []
    assert output_images(output) == ["panel_1.webp", "panel_2.webp"]
    assert Image.open(output / "panel_1.webp").size == (300, 240)
    assert Image.open(output / "panel_2.webp").size == (300, 240)


def test_waifu2x_is_run_with_the_ratio_noise_level_format_and_model(
    monkeypatch, tmp_path
):
    from panelyze import waifu2x

    commands = []
    monkeypatch.setattr(
        waifu2x, "get_waifu2x_path", lambda: str(tmp_path / "waifu2x-ncnn-vulkan.exe")
    )
    monkeypatch.setattr(
        waifu2x.subprocess,
        "run",
        lambda command, check, creationflags: commands.append(command),
    )

    waifu2x.upscale_with_waifu2x(
        "in", "out", upscale_ratio=4, noise_level=2, image_format="webp", model="fast"
    )

    command = commands[0]
    assert command[command.index("-s") + 1] == "4"
    assert command[command.index("-n") + 1] == "2"
    assert command[command.index("-f") + 1] == "webp"
    assert command[command.index("-m") + 1].endswith(waifu2x.WAIFU2X_MODELS["fast"])


def test_a_folder_with_an_image_too_big_for_webp_is_saved_as_png(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()

    # A long webtoon strip, upscaled 2x for its width: 34,000 px tall is more than WebP allows (16383).
    output = run_upscale(gui, tmp_path, [(100, 17000), (100, 80)])

    assert output_images(output) == ["panel_1.png", "panel_2.png"]
    # A strip is resized to the width for its sharpness (112 px for a sharpness of 200), keeping its shape.
    assert Image.open(output / "panel_1.png").size == (112, 19040)


def test_a_strip_that_fits_in_webp_once_resized_is_saved_as_webp(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()

    # Upscaled 2x (140 x 18,000 px, too tall for WebP), then shrunk to 112 px wide (14,400 px tall, which fits): the folder stays WebP.
    output = run_upscale(gui, tmp_path, [(70, 9000), (100, 80)])

    assert runs[0]["ratio"] == 2
    assert output_images(output) == ["panel_1.webp", "panel_2.webp"]
    assert Image.open(output / "panel_1.webp").size == (112, 14400)


def test_webp_images_left_from_an_earlier_run_are_removed_when_the_folder_is_saved_as_png(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    # An earlier run of this folder saved WebP images.
    output = tmp_path / "upscaled" / "panels" / "Ch 1"
    output.mkdir(parents=True)
    (output / "panel_1.webp").write_bytes(b"old")

    run_upscale(gui, tmp_path, [(100, 17000)])

    assert output_images(output) == ["panel_1.png"]


def test_images_finished_before_a_cancel_are_still_resized_to_the_sharpness(
    make_gui, tmp_path, monkeypatch
):
    from panelyze.utils import DownloadCancelled

    gui = make_gui()
    view = gui.UpscaleImagesView
    gui.page.client_storage.set("sharpness", 3840)

    def fake_upscale(
        input_image, output_image, upscale_ratio, image_format, model, on_line, **kwargs
    ):
        # panel_1 is done (2x of 2100x3170 = 4200x6340, past 4K), panel_2 is cut off by the cancel, panel_3 never starts.
        with Image.open(os.path.join(input_image, "panel_1.png")) as image:
            image.resize(
                (image.width * upscale_ratio, image.height * upscale_ratio)
            ).save(os.path.join(output_image, "panel_1.png"))
        with open(os.path.join(output_image, "panel_2.png"), "wb") as file:
            file.write(b"\x89PNG half written")
        view.cancel_event.set()

    monkeypatch.setattr(upscale_module, "upscale_with_waifu2x", fake_upscale)
    monkeypatch.setattr(upscale_module, "ProcessManager", lambda: SimpleNamespace())
    errors = []
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )

    # The text Pages to Panels read is only copied along when the whole folder is done.
    from panelyze.utils import PANEL_TEXT_FILE_NAME

    (tmp_path / "panels" / "Ch 1").mkdir(parents=True)
    (tmp_path / "panels" / "Ch 1" / PANEL_TEXT_FILE_NAME).write_text("[]")

    with pytest.raises(DownloadCancelled):
        run_upscale(gui, tmp_path, [(2100, 3170), (2100, 3170), (2100, 3170)])

    output = tmp_path / "upscaled" / "panels" / "Ch 1"
    assert output_images(output) == ["panel_1.webp"]
    assert max(Image.open(output / "panel_1.webp").size) == 3840
    assert errors == []


def test_all_images_are_upscaled_in_one_run_with_the_fast_model(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()

    output = run_upscale(gui, tmp_path, [(100, 80), (60, 90), (80, 50)])

    assert runs == [
        {
            "ratio": 2,
            "model": "fast",
            "files": ["panel_1.png", "panel_2.png", "panel_3.png"],
        }
    ]
    assert output_images(output) == [
        "panel_1.webp",
        "panel_2.webp",
        "panel_3.webp",
    ]
    assert Image.open(output / "panel_1.webp").size == (200, 160)
    # waifu2x saves WebP without loss (about as big as PNG): it's saved again, much smaller.
    assert is_lossy_webp(output / "panel_1.webp")


def test_a_saved_better_model_which_was_removed_upscales_with_standard(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "better")

    run_upscale(gui, tmp_path, [(100, 80)])

    assert runs[0]["model"] == "fast"


def test_the_best_model_upscales_each_image_with_janai_except_ones_already_that_sharp(
    make_gui, tmp_path, monkeypatch
):
    from panelyze import janai

    runs, janai_runs = [], []
    make_fake_waifu2x(monkeypatch, runs)

    def fake_janai(input_image, output_image, upscale_ratio):
        janai_runs.append(
            (
                os.path.basename(input_image),
                os.path.basename(output_image),
                upscale_ratio,
            )
        )
        with Image.open(input_image) as image:
            image.resize(
                (image.width * upscale_ratio, image.height * upscale_ratio)
            ).save(output_image, lossless=True)

    monkeypatch.setattr(janai, "upscale_image_with_janai", fake_janai)
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "best")

    output = run_upscale(gui, tmp_path, [(100, 80), (400, 300), (60, 90)])

    assert janai_runs == [
        ("panel_1.png", "panel_1.png", 2),
        ("panel_3.png", "panel_3.png", 2),
    ]
    # The image that's already sharper than the sharpness is kept as it is: waifu2x isn't run.
    assert runs == []
    assert (output / "panel_2.webp").exists()
    assert output_images(output) == [
        "panel_1.webp",
        "panel_2.webp",
        "panel_3.webp",
    ]
    # Every image is saved small: the ones "Best" upscaled and the one kept as it is.
    assert is_lossy_webp(output / "panel_1.webp")
    assert is_lossy_webp(output / "panel_2.webp")


def test_best_skips_a_broken_image_and_still_upscales_the_others(
    make_gui, tmp_path, monkeypatch
):
    from panelyze import janai

    janai_runs, errors = [], []

    def fake_janai(input_image, output_image, upscale_ratio):
        janai_runs.append(os.path.basename(input_image))
        with Image.open(input_image) as image:
            image.resize(
                (image.width * upscale_ratio, image.height * upscale_ratio)
            ).save(output_image)

    monkeypatch.setattr(janai, "upscale_image_with_janai", fake_janai)
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "best")
    monkeypatch.setattr(
        gui.terminal_output, "update_terminal_with_error_message", errors.append
    )
    chapter = tmp_path / "panels" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.new("RGB", (100, 80), "white").save(chapter / "panel_1.png")
    # Cut off half-way, like a download that stopped: its size can be read, but not its pixels.
    Image.effect_noise((100, 80), 40).convert("RGB").save(chapter / "panel_2.png")
    data = (chapter / "panel_2.png").read_bytes()
    (chapter / "panel_2.png").write_bytes(data[: len(data) // 2])

    gui.UpscaleImagesView.process_image_folder(
        str(chapter),
        [{"name": "panel_1.png"}, {"name": "panel_2.png"}],
        str(tmp_path / "panels"),
        str(tmp_path / "upscaled"),
    )

    assert janai_runs == ["panel_1.png"]
    assert sorted(os.listdir(tmp_path / "upscaled" / "panels" / "Ch 1")) == [
        "panel_1.webp",
        "upscale-info.json",
    ]
    assert len(errors) == 1 and "panel_2.png" in errors[0]


def test_standard_downloads_waifu2x_at_the_start_of_the_job(make_gui, monkeypatch):
    from panelyze.gui_classes import UpscaleImagesView

    downloads = []
    monkeypatch.setattr(
        UpscaleImagesView, "download_waifu2x", lambda: downloads.append("waifu2x")
    )
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "fast")

    gui.UpscaleImagesView.before_job()

    assert downloads == ["waifu2x"]


@pytest.mark.parametrize(
    "sizes",
    [[(100, 80), (60, 90)], [(100, 80), (400, 300)]],
)
def test_best_never_downloads_waifu2x(make_gui, tmp_path, monkeypatch, sizes):
    from panelyze import janai
    from panelyze.gui_classes import UpscaleImagesView

    downloads = []
    monkeypatch.setattr(
        UpscaleImagesView, "download_waifu2x", lambda: downloads.append("waifu2x")
    )
    make_fake_waifu2x(monkeypatch, [])

    def fake_janai(input_image, output_image, upscale_ratio):
        with Image.open(input_image) as image:
            image.resize(
                (image.width * upscale_ratio, image.height * upscale_ratio)
            ).save(output_image)

    monkeypatch.setattr(janai, "upscale_image_with_janai", fake_janai)
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "best")

    gui.UpscaleImagesView.before_job()
    run_upscale(gui, tmp_path, sizes)

    # "Best" upscales with MangaJaNai or IllustrationJaNai, and keeps an image that's already that sharp as it is (spec 53): no waifu2x.
    assert downloads == []


def test_images_upscaled_less_get_their_own_run(make_gui, tmp_path, monkeypatch):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()

    # The second image is already sharper than the sharpness, so it isn't made bigger (only cleaned up, which only the better model can do).
    output = run_upscale(gui, tmp_path, [(100, 80), (400, 300)])

    assert runs == [
        {"ratio": 1, "model": "better", "files": ["panel_2.png"]},
        {"ratio": 2, "model": "fast", "files": ["panel_1.png"]},
    ]
    assert Image.open(output / "panel_2.webp").size == (400, 300)
    # The temporary folders for each run are gone.
    assert output_images(output) == ["panel_1.webp", "panel_2.webp"]


def test_progress_counts_each_finished_image_and_a_failed_one_is_reported(
    make_gui, tmp_path, monkeypatch
):
    import panelyze.gui_classes.UpscaleImagesView as view_module

    runs = []
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_2.png",))
    reports = []
    monkeypatch.setattr(
        view_module, "report_progress", lambda **fields: reports.append(fields)
    )
    gui = make_gui()
    errors = []
    gui.terminal_output.update_terminal_with_error_message = errors.append

    output = run_upscale(gui, tmp_path, [(100, 80), (60, 90), (80, 50)])

    assert reports == [
        {"pages_done": 0, "pages_total": 3, "unit": "images"},
        {"pages_done": 1},
        {"pages_done": 2},
    ]
    assert output_images(output) == ["panel_1.webp", "panel_3.webp"]
    assert len(errors) == 1 and "panel_2.png" in errors[0]


def test_an_image_that_cant_be_saved_is_reported_and_the_others_are_still_saved(
    make_gui, tmp_path, monkeypatch
):
    real_save_image = upscale_module.save_image

    def save_image(image, path):
        # Like an image open in a viewer on Windows.
        if path.endswith("panel_1.webp"):
            raise OSError(22, "Invalid argument")
        real_save_image(image, path)

    monkeypatch.setattr(upscale_module, "save_image", save_image)
    make_fake_waifu2x(monkeypatch, [])
    gui = make_gui()
    errors = []
    gui.terminal_output.update_terminal_with_error_message = errors.append

    output = run_upscale(gui, tmp_path, [(100, 80), (60, 90)])

    assert len(errors) == 1 and "panel_1.webp" in errors[0]
    # The next image was still resized to the sharpness and saved small.
    assert Image.open(output / "panel_2.webp").size == (133, 200)
    assert is_lossy_webp(output / "panel_2.webp")


def test_the_upscaled_chapter_is_also_saved_as_a_comic_file_when_turned_on(
    make_gui, tmp_path, monkeypatch
):
    import zipfile

    make_fake_waifu2x(monkeypatch, [])
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")

    output = run_upscale(gui, tmp_path, [(100, 80), (60, 90)])

    with zipfile.ZipFile(f"{output}.cbz") as cbz:
        assert cbz.namelist() == [
            "0001.webp",
            "0002.webp",
            "ComicInfo.xml",
            "panelyze.json",
        ]
        # They're panels, so they're shown one at a time like Pages to Panels' comic files.
        assert cbz.read("ComicInfo.xml").decode().count('DoublePage="true"') == 2


def test_upscaled_pages_are_not_marked_as_one_image_at_a_time(
    make_gui, tmp_path, monkeypatch
):
    import zipfile

    make_fake_waifu2x(monkeypatch, [])
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    chapter = tmp_path / "pages" / "Ch 1"
    chapter.mkdir(parents=True)
    Image.new("RGB", (60, 90), "white").save(chapter / "001.png")

    gui.UpscaleImagesView.process_image_folder(
        str(chapter),
        [{"name": "001.png"}],
        str(tmp_path / "pages"),
        str(tmp_path / "upscaled"),
    )

    with zipfile.ZipFile(tmp_path / "upscaled" / "pages" / "Ch 1.cbz") as cbz:
        # Pages can still be shown two at a time, like a book. Nothing else to say, so no ComicInfo.xml.
        assert cbz.namelist() == ["0001.webp", "panelyze.json"]


def test_an_image_is_copied_when_a_hard_link_cant_be_made(tmp_path, monkeypatch):
    source = tmp_path / "source.png"
    source.write_bytes(b"image")

    def fail_to_link(source_path, destination_path):
        raise OSError("cross-device link")

    monkeypatch.setattr(os, "link", fail_to_link)

    upscale_module.link_or_copy_file(str(source), str(tmp_path / "copy.png"))

    assert (tmp_path / "copy.png").read_bytes() == b"image"


def test_best_does_most_of_the_upscale_and_a_resize_lands_it_on_the_sharpness(
    make_gui, tmp_path, monkeypatch
):
    from panelyze import janai

    runs, janai_runs = [], []
    make_fake_waifu2x(monkeypatch, runs)

    def fake_janai(input_image, output_image, upscale_ratio):
        janai_runs.append((os.path.basename(input_image), upscale_ratio))
        with Image.open(input_image) as image:
            image.resize(
                (image.width * upscale_ratio, image.height * upscale_ratio)
            ).save(output_image)

    monkeypatch.setattr(janai, "upscale_image_with_janai", fake_janai)
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "best")
    gui.page.client_storage.set("sharpness", 3840)

    # A 350x429 panel (Absolute Batman): 16x would be 6864px, so "Best" does 8x (3432px) and a resize makes it 4K. A 500x1000 panel: 2x would be 2000px, too far short of 4K, so "Best" does 4x (4000px) and it's shrunk to 4K.
    output = run_upscale(gui, tmp_path, [(350, 429), (500, 1000)])

    assert janai_runs == [("panel_1.png", 8), ("panel_2.png", 4)]
    assert Image.open(output / "panel_1.webp").size == (3133, 3840)
    assert Image.open(output / "panel_2.webp").size == (1920, 3840)


def test_the_best_model_keeps_an_image_already_that_sharp_without_any_upscaler(
    make_gui, tmp_path, monkeypatch
):
    from panelyze import janai

    runs, janai_runs = [], []
    make_fake_waifu2x(monkeypatch, runs)
    monkeypatch.setattr(
        janai, "upscale_image_with_janai", lambda *args: janai_runs.append(args)
    )
    gui = make_gui()
    gui.page.client_storage.set("upscale_model", "best")

    output = run_upscale(gui, tmp_path, [(300, 240)])

    assert janai_runs == []
    assert runs == []
    assert Image.open(output / "panel_1.webp").size == (300, 240)


def test_an_upscaled_image_left_from_an_earlier_run_is_not_taken_for_a_new_one(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    # waifu2x exits with 0 even when it couldn't upscale an image.
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_1.png",))
    gui = make_gui()
    errors = []
    gui.terminal_output.update_terminal_with_error_message = errors.append
    earlier_output = tmp_path / "upscaled" / "panels" / "Ch 1"
    earlier_output.mkdir(parents=True)
    Image.new("RGB", (10, 10), "black").save(earlier_output / "panel_1.png")

    output = run_upscale(gui, tmp_path, [(100, 80)])

    # Only its info file, which names it as failed (so only it is done again next time).
    assert os.listdir(output) == ["upscale-info.json"]
    assert len(errors) == 1 and "panel_1.png" in errors[0]


def test_the_saved_sharpness_and_smoothing_are_shown_when_the_app_opens_again(
    make_gui,
):
    from tests.fake_gui import fake_event, get_all_controls
    import flet as ft

    gui = make_gui()
    dropdowns = {
        control.label: control
        for control in get_all_controls(gui.UpscaleImagesView)
        if isinstance(control, ft.Dropdown)
    }
    # What the dropdowns save when a choice is picked.
    for label, value in (("Sharpness", "7680"), ("Smoothing", "-1")):
        on_change = dropdowns[label].on_change
        assert on_change is not None
        on_change(fake_event(data=value, control=dropdowns[label]))

    # The app opened again with the same settings.
    gui_again = type(gui)(gui.page)
    dropdowns = {
        control.label: control
        for control in get_all_controls(gui_again.UpscaleImagesView)
        if isinstance(control, ft.Dropdown)
    }

    for label, value in (("Sharpness", "7680"), ("Smoothing", "-1")):
        assert dropdowns[label].value == value
        assert value in [option.key for option in dropdowns[label].options or []]
    # With its plain-words description.
    assert "Only makes the images bigger" in str(dropdowns["Smoothing"].helper_text)


def test_an_image_already_too_big_to_fit_in_memory_is_refused_before_anything_is_upscaled(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    # Instead of a real 268-megapixel image.
    monkeypatch.setattr(upscale_module, "MAX_UPSCALED_PIXELS", 50_000)

    with pytest.raises(ValueError, match="too big to upscale"):
        run_upscale(gui, tmp_path, [(100, 100), (300, 200)])

    assert runs == []


def test_tiny_and_thin_images_stay_within_waifu2x_s_limits_and_are_saved_as_webp(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("sharpness", "3840")

    # A tiny panel would need 38x: waifu2x does at most 32x, and a resize does the rest. A thin, wide spacer is measured by its width (it isn't a strip), so it doesn't turn into a huge image that would need PNG.
    output = run_upscale(gui, tmp_path, [(100, 80), (720, 40)])

    assert [run["ratio"] for run in runs] == [4, 32]
    assert output_images(output) == ["panel_1.webp", "panel_2.webp"]
    assert Image.open(output / "panel_1.webp").size == (3840, 3072)
    assert Image.open(output / "panel_2.webp").size == (3840, 213)


def test_an_upscale_is_refused_when_the_results_might_not_fit_on_the_disk(
    make_gui, tmp_path, monkeypatch
):
    from panelyze import utils

    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    # Only 1 MB free.
    monkeypatch.setattr(
        utils.shutil, "disk_usage", lambda path: SimpleNamespace(free=1_000_000)
    )

    # Two 1000 x 1000 px images, already that sharp (1x): up to 8 MB.
    with pytest.raises(utils.NotEnoughSpace, match="Not enough space"):
        run_upscale(gui, tmp_path, [(1000, 1000), (1000, 1000)])

    assert runs == []


def test_pillow_opens_every_image_as_big_as_an_upscale_can_make():
    # E.g. a webtoon strip 4x (2,760 x 89,600 px) is more than Pillow's default limit: it was made, then couldn't be opened to be saved.
    limit = upscale_module.Image.MAX_IMAGE_PIXELS
    assert limit is None or limit * 2 >= upscale_module.MAX_UPSCALED_PIXELS


def test_the_ai_writes_into_a_working_folder_and_only_final_images_reach_the_output(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    real_upscale = upscale_module.upscale_with_waifu2x
    final_folder = tmp_path / "upscaled" / "panels" / "Ch 1"
    images_in_output_while_upscaling = []

    def upscale(input_image, output_image, **kwargs):
        assert os.path.dirname(output_image) == str(final_folder)
        assert os.path.basename(output_image).startswith("panelyze-upscale-")
        real_upscale(input_image=input_image, output_image=output_image, **kwargs)
        # Right after the AI is done, nothing is in the output folder yet, where it could be opened (and locked) in a viewer.
        images_in_output_while_upscaling.extend(
            name
            for name in os.listdir(final_folder)
            if not name.startswith("panelyze-")
        )

    monkeypatch.setattr(upscale_module, "upscale_with_waifu2x", upscale)
    gui = make_gui()

    output = run_upscale(gui, tmp_path, [(100, 80), (60, 90)])

    assert images_in_output_while_upscaling == []
    # Only the final images are left: the working folder is gone.
    assert output_images(output) == ["panel_1.webp", "panel_2.webp"]
    assert Image.open(output / "panel_1.webp").size == (200, 160)


def test_the_working_folder_is_removed_after_an_error_and_an_old_one_before_a_run(
    make_gui, tmp_path, monkeypatch
):
    def fail(**kwargs):
        raise OSError("The disk is full")

    monkeypatch.setattr(upscale_module, "upscale_with_waifu2x", fail)
    monkeypatch.setattr(upscale_module, "ProcessManager", lambda: SimpleNamespace())
    gui = make_gui()
    # Left by a run that was killed (the app closed in the middle).
    output = tmp_path / "upscaled" / "panels" / "Ch 1"
    (output / "panelyze-upscale-old").mkdir(parents=True)

    with pytest.raises(OSError, match="The disk is full"):
        run_upscale(gui, tmp_path, [(100, 80)])

    assert os.listdir(output) == []


def test_an_image_waifu2x_crashes_on_is_tried_a_few_pixels_bigger_then_cut_back(
    tmp_path,
):
    # waifu2x crashes on some exact sizes (e.g. 1047 x 1201): one pixel more is fine.
    image = Image.new("RGB", (5, 4), "white")
    image.putpixel((4, 3), (255, 0, 0))
    image.save(tmp_path / "panel.png")
    upscale_module.save_with_extra_pixels(
        str(tmp_path / "panel.png"), str(tmp_path / "padded.png")
    )
    with Image.open(tmp_path / "padded.png") as padded:
        # Its edge copied: the new corner is the old corner's color.
        assert padded.size == (6, 5)
        assert padded.getpixel((5, 4)) == (255, 0, 0)
        padded.resize((12, 10)).save(tmp_path / "upscaled.png")
    upscale_module.save_with_extra_pixels(
        str(tmp_path / "panel.png"), str(tmp_path / "padded.png"), 3
    )
    with Image.open(tmp_path / "padded.png") as padded:
        assert padded.size == (8, 7)
        assert padded.getpixel((7, 6)) == (255, 0, 0)
        assert padded.getpixel((0, 6)) == (255, 255, 255)

    upscale_module.cut_off_the_extra_pixels(
        str(tmp_path / "panel.png"), str(tmp_path / "upscaled.png"), 2
    )
    with Image.open(tmp_path / "upscaled.png") as upscaled:
        # Back to its own size times 2, its corner still the red one (the copied edge is gone).
        assert upscaled.size == (10, 8)
        assert upscaled.getpixel((9, 7)) == (255, 0, 0)
        assert upscaled.getpixel((0, 0)) == (255, 255, 255)

    # A smaller one is left as it is (no black edge).
    Image.new("RGB", (8, 6), "white").save(tmp_path / "small.png")
    upscale_module.cut_off_the_extra_pixels(
        str(tmp_path / "panel.png"), str(tmp_path / "small.png"), 2
    )
    with Image.open(tmp_path / "small.png") as small:
        assert small.size == (8, 6)
