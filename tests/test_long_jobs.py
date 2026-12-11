"""
Long jobs (whole series, specs 03, 08 and 41): a stopped job carries on where it was, one bad chapter doesn't stop it, "Keep only the comic files" leaves only the comic files, and the computer stays awake while it runs. The models are faked, so these run in seconds.
"""

import gc
import json
import os
import shutil
import threading
import tracemalloc
import zipfile

import pytest
from PIL import Image

from panelyze import default_settings
from panelyze import keep_awake
from panelyze import utils
from tests.test_pipeline import make_pipeline_view, save_image
import panelyze.gui_classes.UpscaleImagesView as upscale_module
from tests.test_upscale import make_fake_waifu2x
from panelyze.utils import NotEnoughSpace, delete_images_kept_in_comic_file


@pytest.fixture(autouse=True)
def small_sharpness(monkeypatch):
    # Like test_upscale.py: tiny images, and waifu2x (faked) instead of the real AI.
    monkeypatch.setitem(default_settings.DEFAULT_SETTINGS, "sharpness", 200)
    monkeypatch.setitem(default_settings.DEFAULT_SETTINGS, "upscale_model", "fast")


def make_chapters(folder, count, size=(100, 80)):
    for number in range(1, count + 1):
        chapter = folder / f"Ch {number}"
        chapter.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, "white").save(chapter / "panel_1.png")
    return folder


def upscale(gui, input_directory, output_directory):
    return gui.UpscaleImagesView.start_job(str(input_directory), str(output_directory))


# Resume (spec 03)


def test_upscale_keeps_a_chapter_it_already_upscaled_with_the_same_settings(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 2)
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)
    assert len(runs) == 2
    # Run again, e.g. after the computer was turned off: nothing is upscaled again.
    assert upscale(gui, series, output)
    assert len(runs) == 2
    assert gui.UpscaleImagesView.kept_chapters == ["Ch 1", "Ch 2"]
    assert gui.UpscaleImagesView.get_finished_text(2) == (
        "Already upscaled (kept): 2 chapters"
    )

    # A setting that changes the images: done again.
    gui.page.client_storage.set("sharpness", "400")
    assert upscale(gui, series, output)
    assert len(runs) == 4

    # "Upscale again even if already upscaled".
    gui.page.client_storage.set("upscale_again", True)
    assert upscale(gui, series, output)
    assert len(runs) == 6


def test_running_again_with_comic_files_on_makes_them_for_the_kept_chapters(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "")
    series = make_chapters(tmp_path / "Shachou", 2)
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)
    assert not list(output.rglob("*.cbz"))

    # Comic files turned on, and the same job run again: nothing is upscaled again, but the comic files are made, and the line at the end says so.
    gui.page.client_storage.set("save_as_cbz", "full")
    assert upscale(gui, series, output)
    assert len(runs) == 2
    assert len(list(output.rglob("*.cbz"))) == 2
    assert gui.UpscaleImagesView.get_finished_text(2) == (
        "Already upscaled (kept): 2 chapters. Their comic files were made now."
    )

    # Once more: they're up to date, so nothing new is said.
    assert upscale(gui, series, output)
    assert gui.UpscaleImagesView.get_finished_text(2) == (
        "Already upscaled (kept): 2 chapters"
    )


def test_only_the_failed_images_of_a_chapter_are_upscaled_again_next_time(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_2.png",))
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "upscaled"
    info_file = output / "Shachou" / "Ch 1" / "upscale-info.json"

    upscale(gui, series, output)
    # waifu2x tries the image it didn't make 3 more times (a pixel bigger each time); it failed again, so it's named in the info file.
    assert [run["files"] for run in runs] == [
        ["panel_1.png", "panel_2.png"],
        ["panel_2.png"],
        ["panel_2.png"],
        ["panel_2.png"],
    ]
    assert json.loads(info_file.read_text())["failed_images"] == ["panel_2.png"]
    assert gui.UpscaleImagesView.failed_chapters == ["Ch 1"]

    # Next time only that image is done; panel_1's is kept. Then the chapter is finished.
    make_fake_waifu2x(monkeypatch, runs)
    upscale(gui, series, output)
    assert runs[4:] == [{"ratio": 2, "model": "fast", "files": ["panel_2.png"]}]
    assert "failed_images" not in json.loads(info_file.read_text())
    assert gui.UpscaleImagesView.failed_chapters == []

    # And then it's kept.
    upscale(gui, series, output)
    assert len(runs) == 5


def test_a_chapter_with_failed_images_and_a_changed_setting_is_upscaled_again_whole(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_2.png",))
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "upscaled"
    upscale(gui, series, output)

    # The images it kept were made with the old setting, so they're all done again.
    make_fake_waifu2x(monkeypatch, runs)
    gui.page.client_storage.set("sharpness", "400")
    upscale(gui, series, output)
    assert runs[-1]["files"] == ["panel_1.png", "panel_2.png"]


def test_the_images_waifu2x_lost_in_a_crash_are_each_tried_on_their_own(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    # A crash on panel_2 loses panel_3 too (the images after it); on its own, each works.
    make_fake_waifu2x(
        monkeypatch, runs, fail_on=("panel_2.png", "panel_3.png"), fail_times=1
    )
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    for name in ("panel_2.png", "panel_3.png"):
        Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / name)
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)
    assert [run["files"] for run in runs] == [
        ["panel_1.png", "panel_2.png", "panel_3.png"],
        ["panel_2.png"],
        ["panel_3.png"],
    ]
    with Image.open(output / "Shachou" / "Ch 1" / "panel_2.webp") as image:
        # Its own size times 2 (the extra pixel is cut off).
        assert image.size == (200, 160)


def test_when_a_pixel_more_is_a_bad_size_too_it_tries_up_to_3_more(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    # 90, 91 and 92 px wide crash; 93 works.
    make_fake_waifu2x(monkeypatch, runs, fail_on_width=(90, 91, 92))
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    Image.new("RGB", (90, 60), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)
    assert [run["files"] for run in runs] == [
        ["panel_1.png", "panel_2.png"],
        ["panel_2.png"],
        ["panel_2.png"],
        ["panel_2.png"],
    ]
    with Image.open(output / "Shachou" / "Ch 1" / "panel_2.webp") as image:
        # At the Sharpness (200 px on its longest side), with the extra pixels cut off: 93 x 63 would give 200 x 135.
        assert image.size == (200, 133)

    # 93 crashes too: after 3 tries it's a failed image.
    runs.clear()
    make_fake_waifu2x(monkeypatch, runs, fail_on_width=(90, 91, 92, 93))
    gui.page.client_storage.set("upscale_again", True)
    upscale(gui, series, output)
    assert len(runs) == 4
    assert gui.UpscaleImagesView.failed_chapters == ["Ch 1"]


def test_a_crash_on_the_first_image_loses_them_all_and_each_is_still_tried(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    # It crashed on panel_1, which lost the others: none was made.
    make_fake_waifu2x(
        monkeypatch,
        runs,
        fail_on=("panel_1.png", "panel_2.png", "panel_3.png"),
        fail_times=1,
    )
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    for name in ("panel_2.png", "panel_3.png"):
        Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / name)
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)
    assert len(runs) == 4
    assert gui.UpscaleImagesView.failed_chapters == []


def test_when_waifu2x_cant_work_at_all_only_the_first_image_is_tried_again(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(
        monkeypatch, runs, fail_on=("panel_1.png", "panel_2.png", "panel_3.png")
    )
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    for name in ("panel_2.png", "panel_3.png"):
        Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / name)

    upscale(gui, series, tmp_path / "upscaled")
    assert [run["files"] for run in runs] == [
        ["panel_1.png", "panel_2.png", "panel_3.png"],
        ["panel_1.png"],
        ["panel_1.png"],
        ["panel_1.png"],
    ]


def test_a_broken_image_in_the_retry_doesnt_lose_the_chapter(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_2.png",))
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "upscaled"
    # Cut off after its header, so it can't be read for the retry.
    tries = []

    def broken(*args):
        tries.append(args)
        raise OSError("image file is truncated")

    monkeypatch.setattr(upscale_module, "save_with_extra_pixels", broken)

    upscale(gui, series, output)
    assert (output / "Shachou" / "Ch 1" / "panel_1.webp").exists()
    assert gui.UpscaleImagesView.failed_chapters == ["Ch 1"]
    # A broken image isn't tried again with more pixels.
    assert len(tries) == 1


def test_a_broken_first_image_doesnt_stop_the_others_being_tried(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    # None made the first time; on their own, panel_2 and panel_3 work.
    make_fake_waifu2x(
        monkeypatch,
        runs,
        fail_on=("panel_1.png", "panel_2.png", "panel_3.png"),
        fail_times=1,
    )
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    for name in ("panel_2.png", "panel_3.png"):
        Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / name)
    output = tmp_path / "upscaled"
    real_save = upscale_module.save_with_extra_pixels

    def panel_1_is_broken(image_path, *args):
        if image_path.endswith("panel_1.png"):
            raise OSError("image file is truncated")
        real_save(image_path, *args)

    monkeypatch.setattr(upscale_module, "save_with_extra_pixels", panel_1_is_broken)

    upscale(gui, series, output)
    assert (output / "Shachou" / "Ch 1" / "panel_2.webp").exists()
    assert (output / "Shachou" / "Ch 1" / "panel_3.webp").exists()


def test_waifu2x_is_tried_once_more_when_it_crashes_part_way(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    # Only the first run fails on panel_2 (like a crash), the retry makes it.
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_2.png",), fail_times=1)
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)
    assert [run["files"] for run in runs] == [
        ["panel_1.png", "panel_2.png"],
        ["panel_2.png"],
    ]
    assert gui.UpscaleImagesView.failed_chapters == []
    assert "failed_images" not in json.loads(
        (output / "Shachou" / "Ch 1" / "upscale-info.json").read_text()
    )


def test_a_cancelled_upscale_is_done_again_next_time(make_gui, tmp_path, monkeypatch):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 3)
    output = tmp_path / "upscaled"
    view = gui.UpscaleImagesView
    real_process = view.process_image_folder

    def cancel_during_chapter_2(image_folder, *args):
        if image_folder.endswith("Ch 2"):
            view.cancel_event.set()
            view.raise_if_cancelled()
        real_process(image_folder, *args)

    monkeypatch.setattr(view, "process_image_folder", cancel_during_chapter_2)
    assert not upscale(gui, series, output)
    monkeypatch.setattr(view, "process_image_folder", real_process)
    view.cancel_event.clear()

    assert upscale(gui, series, output)
    # Only chapters 2 and 3 were upscaled the second time.
    assert len(runs) == 3
    assert view.kept_chapters == ["Ch 1"]


def test_the_pipeline_keeps_the_folders_of_the_steps_that_can_carry_on(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    done_earlier = tmp_path / "output" / "4-upscaled-images" / "One Piece" / "Ch 9"
    save_image(str(done_earlier / "panel_1.png"))
    translated_earlier = tmp_path / "output" / "2-translated" / "One Piece" / "Ch 9"
    save_image(str(translated_earlier / "page_1.png"))
    video_earlier = tmp_path / "output" / "5-videos" / "One Piece" / "Ch 9.mp4"
    video_earlier.parent.mkdir(parents=True)
    video_earlier.write_bytes(b"video")

    view.run_pipeline(
        ["Translate", "Pages to Panels", "Upscale Images", "Images to Video"],
        view.input_directory,
    )

    # Every step can tell which chapters are done, so they're kept (each tab deletes a chapter's old images itself before doing it again).
    assert (done_earlier / "panel_1.png").exists()
    assert (translated_earlier / "page_1.png").exists()
    assert video_earlier.exists()


def use_fake_translator(monkeypatch, gui, translated, skipped_pages=None):
    """
    Translate runs its real job, with "translate_chapter" (the models) faked: each page is copied as it is, and its chapter added to "translated". "skipped_pages" (a list of lists, one per call) are pages it "couldn't translate".
    """
    from panelyze.gui_classes import TranslateView as translate_view_module

    def translate_chapter(image_folder, page_names, output_folder, settings, **kwargs):
        translated.append(os.path.basename(image_folder))
        os.makedirs(output_folder, exist_ok=True)
        for name in page_names:
            shutil.copy(
                os.path.join(image_folder, name), os.path.join(output_folder, name)
            )
        translation = os.path.join(output_folder, "translation.json")
        if not os.path.exists(translation):
            with open(translation, "w", encoding="utf-8") as file:
                file.write("{}")
        return skipped_pages.pop(0) if skipped_pages else []

    monkeypatch.setattr(translate_view_module, "translate_chapter", translate_chapter)
    monkeypatch.setattr(translate_view_module, "free_translate_models", lambda: None)
    monkeypatch.setattr(
        translate_view_module, "unload_ollama_models", lambda *args: None
    )
    view = gui.TranslateView

    # No model to download or Ollama to start.
    def before_job():
        view.settings = translate_view_module.get_translate_settings(
            gui.page.client_storage
        )
        view.skipped_pages = []
        view.chapters_with_skipped_pages = []

    monkeypatch.setattr(view, "before_job", before_job)
    return view


def test_translate_keeps_a_chapter_it_already_translated_with_the_same_settings(
    make_gui, tmp_path, monkeypatch
):
    translated = []
    gui = make_gui()
    view = use_fake_translator(monkeypatch, gui, translated)
    series = make_chapters(tmp_path / "Tofu", 2)
    output = tmp_path / "translated"

    assert view.start_job(str(series), str(output))
    assert view.start_job(str(series), str(output))
    assert translated == ["Ch 1", "Ch 2"]
    assert view.kept_chapters == ["Ch 1", "Ch 2"]
    assert view.get_finished_text(2) == "Already translated (kept): 2 chapters"

    # A line fixed by hand in Ch 1's translation.json: Ch 1 alone is done again, with its lines kept (the real translator reuses them instead of asking again).
    translation = output / "Tofu" / "Ch 1" / "translation.json"
    translation.write_text('{"fixed": "by hand"}', encoding="utf-8")
    assert view.start_job(str(series), str(output))
    assert translated == ["Ch 1", "Ch 2", "Ch 1"]
    assert "fixed" in translation.read_text(encoding="utf-8")

    # Another language: translated again, its lines still kept for "translate_chapter" (it reuses them only for the same model and language).
    gui.page.client_storage.set("translate_to", "Spanish")
    assert view.start_job(str(series), str(output))
    assert translated == ["Ch 1", "Ch 2", "Ch 1", "Ch 1", "Ch 2"]
    assert "fixed" in translation.read_text(encoding="utf-8")

    # "Translate again": translated again with the same settings too, from scratch (its lines are gone: the fake translator writes an empty translation.json when there's none).
    gui.page.client_storage.set("translate_again", True)
    assert view.start_job(str(series), str(output))
    assert translated == ["Ch 1", "Ch 2", "Ch 1", "Ch 1", "Ch 2", "Ch 1", "Ch 2"]
    assert "fixed" not in translation.read_text(encoding="utf-8")


def test_a_chapter_with_a_page_that_couldnt_be_translated_is_translated_again(
    make_gui, tmp_path, monkeypatch
):
    translated = []
    gui = make_gui()
    view = use_fake_translator(
        monkeypatch, gui, translated, skipped_pages=[["panel_1.png"], []]
    )
    series = make_chapters(tmp_path / "Tofu", 2)
    output = tmp_path / "translated"

    assert view.start_job(str(series), str(output))
    assert view.get_unfinished_chapters() == ["Ch 1"]
    assert view.start_job(str(series), str(output))

    assert translated == ["Ch 1", "Ch 2", "Ch 1"]


def test_a_chapter_translated_again_loses_its_old_pages_first(
    make_gui, tmp_path, monkeypatch
):
    translated = []
    gui = make_gui()
    view = use_fake_translator(monkeypatch, gui, translated)
    series = make_chapters(tmp_path / "Tofu", 1)
    output = tmp_path / "translated"
    assert view.start_job(str(series), str(output))

    # With other settings it fails: its old page isn't left for the next step.
    gui.page.client_storage.set("translate_to", "Spanish")

    def fail(*args, **kwargs):
        raise RuntimeError("a broken page")

    from panelyze.gui_classes import TranslateView as translate_view_module

    monkeypatch.setattr(translate_view_module, "translate_chapter", fail)
    assert not view.start_job(str(series), str(output))
    assert not (output / "Tofu" / "Ch 1" / "panel_1.png").exists()


def test_a_chapter_whose_translation_was_edited_by_hand_is_lettered_again(
    make_gui, tmp_path, monkeypatch
):
    translated = []
    gui = make_gui()
    view = use_fake_translator(monkeypatch, gui, translated)
    series = make_chapters(tmp_path / "Tofu", 2)
    output = tmp_path / "translated"
    assert view.start_job(str(series), str(output))

    (output / "Tofu" / "Ch 2" / "translation.json").write_text('{"fixed": "by hand"}')
    assert view.start_job(str(series), str(output))

    assert translated == ["Ch 1", "Ch 2", "Ch 2"]


def test_a_stopped_translation_is_done_again_next_time(make_gui, tmp_path, monkeypatch):
    translated = []
    gui = make_gui()
    view = use_fake_translator(monkeypatch, gui, translated)
    series = make_chapters(tmp_path / "Tofu", 2)
    output = tmp_path / "translated"
    real_process = view.process_image_folder

    def stop_during_chapter_2(image_folder, *args):
        if image_folder.endswith("Ch 2"):
            view.cancel_event.set()
            view.raise_if_cancelled()
        real_process(image_folder, *args)

    monkeypatch.setattr(view, "process_image_folder", stop_during_chapter_2)
    assert not view.start_job(str(series), str(output))
    monkeypatch.setattr(view, "process_image_folder", real_process)
    view.cancel_event.clear()

    assert view.start_job(str(series), str(output))
    assert translated == ["Ch 1", "Ch 2"]
    assert view.kept_chapters == ["Ch 1"]


def test_a_chapter_translated_again_with_fewer_pages_loses_the_old_extra_ones(
    make_gui, tmp_path, monkeypatch
):
    translated = []
    gui = make_gui()
    view = use_fake_translator(monkeypatch, gui, translated)
    series = make_chapters(tmp_path / "Tofu", 1)
    Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "translated"
    assert view.start_job(str(series), str(output))

    # Downloaded again from another group, with one page fewer.
    os.remove(series / "Ch 1" / "panel_2.png")
    assert view.start_job(str(series), str(output))

    assert not (output / "Tofu" / "Ch 1" / "panel_2.png").exists()


def use_fake_video_maker(monkeypatch, gui, made):
    view = gui.ImagesToVideoView

    def create_video_from_images(image_folder, output_file, full_output_directory):
        made.append(os.path.basename(image_folder))
        os.makedirs(full_output_directory, exist_ok=True)
        transcript = os.path.join(full_output_directory, "transcript.txt")
        if not os.path.exists(transcript):
            with open(transcript, "w", encoding="utf-8") as file:
                file.write("Hello!")
        with open(output_file, "wb") as file:
            file.write(b"video")

    monkeypatch.setattr(
        view.video_creator_from_images,
        "create_video_from_images",
        create_video_from_images,
    )
    return view


def test_images_to_video_keeps_a_video_it_already_made_with_the_same_settings(
    make_gui, tmp_path, monkeypatch
):
    made = []
    gui = make_gui()
    view = use_fake_video_maker(monkeypatch, gui, made)
    series = make_chapters(tmp_path / "Tofu", 2)
    output = tmp_path / "videos"

    assert view.start_job(str(series), str(output))
    assert view.start_job(str(series), str(output))
    assert made == ["Ch 1", "Ch 2"]
    assert view.get_finished_text(2) == "Already made (kept): 2 chapters"

    # A video that's gone is made again.
    os.remove(output / "Tofu" / "Ch 1.mp4")
    assert view.start_job(str(series), str(output))
    assert made == ["Ch 1", "Ch 2", "Ch 1"]

    # Another setting: every video is made again.
    gui.page.client_storage.set("video_height", 720)
    assert view.start_job(str(series), str(output))
    assert made == ["Ch 1", "Ch 2", "Ch 1", "Ch 1", "Ch 2"]

    # "Make the video again": made again with the same settings too.
    gui.page.client_storage.set("video_again", True)
    assert view.start_job(str(series), str(output))
    assert made[-2:] == ["Ch 1", "Ch 2"] and len(made) == 7


def test_a_video_whose_transcript_was_edited_is_made_again_and_a_retyped_number_is_not_a_change(
    make_gui, tmp_path, monkeypatch
):
    made = []
    gui = make_gui()
    view = use_fake_video_maker(monkeypatch, gui, made)
    series = make_chapters(tmp_path / "Tofu", 2)
    output = tmp_path / "videos"
    gui.page.client_storage.set("video_height", 1080)
    assert view.start_job(str(series), str(output))

    # The same height typed again (a text field saves it as text): nothing to redo.
    gui.page.client_storage.set("video_height", "1080")
    assert view.start_job(str(series), str(output))
    assert made == ["Ch 1", "Ch 2"]

    (output / "Tofu" / "Ch 1" / "transcript.txt").write_text("Hello, fixed by hand!")
    assert view.start_job(str(series), str(output))
    assert made == ["Ch 1", "Ch 2", "Ch 1"]


def test_every_video_setting_the_info_file_keeps_is_a_real_setting():
    from panelyze.gui_classes.ImagesToVideoView import VIDEO_INFO_SETTINGS

    assert set(VIDEO_INFO_SETTINGS) <= set(default_settings.DEFAULT_SETTINGS)


# One bad chapter (spec 41)


def test_a_chapter_that_fails_is_skipped_and_the_others_are_done(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 3)
    view = gui.UpscaleImagesView
    real_process = view.process_image_folder
    shown = []
    monkeypatch.setattr(
        gui.terminal_output,
        "hide_loading_text",
        lambda text, **kwargs: shown.append(text),
    )

    def fail_on_chapter_2(image_folder, *args):
        if image_folder.endswith("Ch 2"):
            raise RuntimeError("a broken chapter")
        real_process(image_folder, *args)

    monkeypatch.setattr(view, "process_image_folder", fail_on_chapter_2)

    assert upscale(gui, series, tmp_path / "upscaled")
    assert len(runs) == 2
    assert view.failed_chapters == ["Ch 2"]
    assert "Couldn't do 1 chapter (Ch 2)" in shown[-1]


@pytest.mark.parametrize(
    "error",
    [
        NotEnoughSpace("no space"),
        MemoryError(),
        OSError(28, "No space left on device"),
    ],
)
def test_a_full_disk_or_memory_still_stops_the_job(
    make_gui, tmp_path, monkeypatch, error
):
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 3)
    view = gui.UpscaleImagesView
    tried = []

    def fail(image_folder, *args):
        tried.append(image_folder)
        raise error

    monkeypatch.setattr(view, "process_image_folder", fail)

    assert not upscale(gui, series, tmp_path / "upscaled")
    # Every chapter after it would fail too, so it stopped at the first.
    assert len(tried) == 1


def test_a_job_where_every_chapter_fails_has_failed(make_gui, tmp_path, monkeypatch):
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 2)
    view = gui.UpscaleImagesView

    def fail(*args):
        raise RuntimeError("the model is missing")

    monkeypatch.setattr(view, "process_image_folder", fail)
    assert not upscale(gui, series, tmp_path / "upscaled")


# Comic files (spec 08)


def test_only_the_last_image_step_of_a_pipeline_makes_comic_files(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    makes_comic_files = {}
    for name in ("TranslateView", "MagiPanelByPanelView", "UpscaleImagesView"):
        step_view = getattr(view.parent_gui, name)
        real_start_job = step_view.start_job

        def start_job(
            input_directory,
            output_directory,
            only_folders=(),
            step_view=step_view,
            real=real_start_job,
        ):
            makes_comic_files[step_view.name] = not step_view.skip_comic_file
            assert step_view.keep_images
            return real(input_directory, output_directory, only_folders)

        step_view.start_job = start_job

    view.run_pipeline(
        ["Translate", "Pages to Panels", "Upscale Images", "Images to Video"],
        view.input_directory,
    )

    assert makes_comic_files == {
        "Translate": False,
        "Pages to Panels": False,
        "Upscale Images": True,
    }
    # Set back for the tabs' own jobs.
    assert not view.parent_gui.UpscaleImagesView.skip_comic_file
    assert not view.parent_gui.UpscaleImagesView.keep_images


def make_comic_file(chapter_folder):
    os.makedirs(os.path.dirname(chapter_folder), exist_ok=True)
    with zipfile.ZipFile(f"{chapter_folder}.cbz", "w") as cbz:
        cbz.writestr("0001.png", b"")


def test_keep_only_comic_files_in_a_tab_deletes_its_images_and_keeps_the_chapters(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", True)
    series = make_chapters(tmp_path / "Shachou", 2)
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)

    assert sorted(os.listdir(output / "Comic Files" / "Shachou")) == [
        "Ch 1.cbz",
        "Ch 2.cbz",
    ]
    assert not (output / "Shachou" / "Ch 1").exists()
    # The images it was made from (the input) are never deleted.
    assert (series / "Ch 1" / "panel_1.png").exists()

    # Run again: a chapter whose comic file is newer than its images is done.
    assert upscale(gui, series, output)
    assert len(runs) == 2
    assert gui.UpscaleImagesView.kept_chapters == ["Ch 1", "Ch 2"]

    # ...unless "Upscale again" is on.
    gui.page.client_storage.set("upscale_again", True)
    assert upscale(gui, series, output)
    assert len(runs) == 4


def test_keep_only_comic_files_in_a_pipeline_cleans_up_when_it_finishes(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    view.parent_gui.page.client_storage.update(
        save_as_cbz="small", keep_only_comic_files=True
    )
    save_image(str(tmp_path / "One Piece" / "Ch 2" / "page_1.png"))
    upscale_view = view.parent_gui.UpscaleImagesView
    real_start_job = upscale_view.start_job

    def start_job_with_comic_files(input_directory, output_directory, only_folders=()):
        finished = real_start_job(input_directory, output_directory, only_folders)
        make_comic_file(
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 1")
        )
        # Chapter 2 failed, with a comic file left from an earlier run.
        make_comic_file(
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 2")
        )
        upscale_view.failed_chapters.append("Ch 2")
        upscale_view.run_comic_files = [
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 1.cbz")
        ]
        # The series' cover, right in the series folder, with its own comic file next to it.
        save_image(os.path.join(input_directory, "cover.png"))
        save_image(os.path.join(output_directory, "One Piece", "cover.png"))
        make_comic_file(os.path.join(output_directory, "Comic Files", "One Piece"))
        return finished

    upscale_view.start_job = start_job_with_comic_files
    opened = []
    monkeypatch.setattr(
        "panelyze.gui_classes.PipelineView.open_directory", opened.append
    )

    view.run_pipeline(["Pages to Panels", "Upscale Images"], view.input_directory)

    output = tmp_path / "output"
    assert not (output / "3-panels" / "One Piece" / "Ch 1").exists()
    assert not (output / "4-upscaled-images" / "One Piece" / "Ch 1").exists()
    upscaled_comic_files = output / "4-upscaled-images" / "Comic Files"
    assert (upscaled_comic_files / "One Piece" / "Ch 1.cbz").exists()
    assert not (output / "3-panels" / "One Piece" / "cover.png").exists()
    assert not (output / "4-upscaled-images" / "One Piece" / "cover.png").exists()
    # The failed chapter keeps its images, so running it again only does that one.
    assert (output / "3-panels" / "One Piece" / "Ch 2" / "page_1.png").exists()
    assert (output / "4-upscaled-images" / "One Piece" / "Ch 2" / "page_1.png").exists()
    # The picked input is outside the Pipeline's folder: never deleted.
    assert (tmp_path / "One Piece" / "Ch 1" / "page_1.png").exists()
    # Only the comic files are kept, so they're shown (last, in front).
    assert opened[-1] == str(upscaled_comic_files / "One Piece")


def test_keep_only_comic_files_in_a_pipeline_never_deletes_the_picked_input(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    view.parent_gui.page.client_storage.update(
        save_as_cbz="small", keep_only_comic_files=True
    )
    # Pages the Pipeline downloaded in an earlier run, picked as the input of this one.
    picked = tmp_path / "output" / "1-downloads" / "One Piece"
    save_image(str(picked / "Ch 1" / "page_1.png"))
    view.input_directory = str(picked)
    upscale_view = view.parent_gui.UpscaleImagesView
    real_start_job = upscale_view.start_job

    def start_job_with_comic_files(input_directory, output_directory, only_folders=()):
        finished = real_start_job(input_directory, output_directory, only_folders)
        make_comic_file(
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 1")
        )
        return finished

    upscale_view.start_job = start_job_with_comic_files

    view.run_pipeline(["Pages to Panels", "Upscale Images"], view.input_directory)

    assert not (tmp_path / "output" / "3-panels" / "One Piece" / "Ch 1").exists()
    assert (picked / "Ch 1" / "page_1.png").exists()


def test_keep_only_comic_files_keeps_the_images_of_a_chapter_with_a_failed_image(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs, fail_on=("panel_2.png",))
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", True)
    series = make_chapters(tmp_path / "Shachou", 1)
    Image.new("RGB", (100, 80), "white").save(series / "Ch 1" / "panel_2.png")
    output = tmp_path / "upscaled"

    upscale(gui, series, output)
    assert os.listdir(output / "Shachou" / "Ch 1")
    # Said at the end, and a Pipeline's clean-up leaves it alone.
    assert gui.UpscaleImagesView.failed_chapters == ["Ch 1"]

    # Not kept: its failed image is done again (and then only the comic file is left).
    make_fake_waifu2x(monkeypatch, runs)
    assert upscale(gui, series, output)
    assert runs[-1]["files"] == ["panel_2.png"]
    assert os.listdir(output / "Comic Files" / "Shachou") == ["Ch 1.cbz"]
    assert not (output / "Shachou" / "Ch 1").exists()


def test_upscale_keeps_other_images_in_the_output_folder(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 1)
    output = tmp_path / "upscaled"
    save_image(str(output / "Shachou" / "Ch 1" / "my photo.png"))

    assert upscale(gui, series, output)
    assert (output / "Shachou" / "Ch 1" / "my photo.png").exists()


def test_a_job_fails_when_every_chapter_it_tried_failed(
    make_gui, tmp_path, monkeypatch
):
    gui = make_gui()
    series = make_chapters(tmp_path / "Shachou", 2)
    # A chapter with no image it can read.
    (series / "Ch 3").mkdir()
    (series / "Ch 3" / "broken.png").write_bytes(b"not an image")
    view = gui.UpscaleImagesView

    def fail(*args):
        raise RuntimeError("the model is missing")

    monkeypatch.setattr(view, "process_image_folder", fail)
    assert not upscale(gui, series, tmp_path / "upscaled")


def test_keep_only_comic_files_keeps_a_chapter_whose_video_failed(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    view.parent_gui.page.client_storage.update(
        save_as_cbz="small", keep_only_comic_files=True
    )
    upscale_view = view.parent_gui.UpscaleImagesView
    real_start_job = upscale_view.start_job

    def start_job_with_comic_files(input_directory, output_directory, only_folders=()):
        finished = real_start_job(input_directory, output_directory, only_folders)
        make_comic_file(
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 1")
        )
        upscale_view.run_comic_files = [
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 1.cbz")
        ]
        return finished

    upscale_view.start_job = start_job_with_comic_files
    view.parent_gui.ImagesToVideoView.failed_chapters = ["Ch 1"]
    opened = []
    monkeypatch.setattr(
        "panelyze.gui_classes.PipelineView.open_directory", opened.append
    )

    view.run_pipeline(
        ["Pages to Panels", "Upscale Images", "Images to Video"], view.input_directory
    )

    # A video was the last step: its folder is shown, not the comic files.
    assert opened[-1] == str(tmp_path / "output" / "5-videos")
    # Its panels are needed to make its video next time.
    assert (
        tmp_path / "output" / "3-panels" / "One Piece" / "Ch 1" / "page_1.png"
    ).exists()


def test_keep_only_comic_files_deletes_nothing_when_the_pipeline_stops(
    tmp_path, monkeypatch
):
    ran_steps = []
    view, _ = make_pipeline_view(tmp_path, monkeypatch, ran_steps)
    view.parent_gui.page.client_storage.update(
        save_as_cbz="small", keep_only_comic_files=True
    )
    upscale_view = view.parent_gui.UpscaleImagesView

    def make_comic_file_then_fail(input_directory, output_directory, only_folders=()):
        os.makedirs(os.path.join(output_directory, "One Piece", "Ch 1"))
        make_comic_file(
            os.path.join(output_directory, "Comic Files", "One Piece", "Ch 1")
        )
        return False

    upscale_view.start_job = make_comic_file_then_fail

    view.run_pipeline(["Pages to Panels", "Upscale Images"], view.input_directory)

    # It can carry on from the panels next time.
    assert (
        tmp_path / "output" / "3-panels" / "One Piece" / "Ch 1" / "page_1.png"
    ).exists()


def test_deleting_a_chapter_kept_as_a_comic_file_deletes_only_its_own_images(tmp_path):
    series = tmp_path / "Shachou"
    save_image(str(series / "cover.png"))
    (series / "panels-info.json").write_text("{}")
    (series / "notes.txt").write_text("mine")
    save_image(str(series / "page_1" / "panel_1.png"))
    # Another chapter inside the folder, with its own comic file (or none).
    save_image(str(series / "Ch 1" / "panel_1.png"))

    # No comic file: nothing is deleted.
    delete_images_kept_in_comic_file(str(series))
    assert (series / "cover.png").exists()

    make_comic_file(series)
    delete_images_kept_in_comic_file(str(series))

    assert sorted(os.listdir(series)) == ["Ch 1", "notes.txt"]
    assert (series / "Ch 1" / "panel_1.png").exists()


def test_a_comic_file_made_before_an_info_file_is_still_up_to_date(tmp_path):
    chapter = tmp_path / "Ch 1"
    save_image(str(chapter / "panel_1.png"))
    past = os.path.getmtime(chapter / "panel_1.png") - 10
    os.utime(chapter / "panel_1.png", (past, past))
    make_comic_file(chapter)
    (chapter / "upscale-info.json").write_text("{}")

    assert utils.is_comic_file_up_to_date(str(chapter))


# Keeping the computer awake (spec 41)


def test_the_computer_is_kept_awake_while_a_job_runs(make_gui, monkeypatch):
    calls = []
    monkeypatch.setattr(keep_awake.sys, "platform", "win32")
    monkeypatch.setattr(
        keep_awake,
        "set_thread_execution_state",
        lambda flags: calls.append((flags, threading.get_ident())),
    )
    gui = make_gui()

    assert gui.try_to_start_job("Upscale")
    awake_thread = keep_awake._awake_thread
    assert awake_thread and awake_thread.is_alive()
    # A second start (e.g. the Pipeline's steps) doesn't make a second thread.
    keep_awake.start_keeping_awake()
    assert keep_awake._awake_thread is awake_thread
    gui.set_job_running(False)

    # The thread is gone after the job, so nothing is left behind job after job.
    assert not awake_thread.is_alive()
    assert keep_awake._awake_thread is None

    assert [flags for flags, _ in calls] == [
        keep_awake.ES_CONTINUOUS | keep_awake.ES_SYSTEM_REQUIRED,
        keep_awake.ES_CONTINUOUS,
    ]
    # Windows ends the request with the thread that made it, so both come from the same thread, which isn't the job's.
    assert calls[0][1] == calls[1][1] != threading.get_ident()


# A long job (spec 41)


def test_a_long_job_does_not_keep_more_memory_with_more_chapters(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    small = make_chapters(tmp_path / "Small", 20)
    big = make_chapters(tmp_path / "Big", 200)

    tracemalloc.start()
    try:
        upscale(gui, small, tmp_path / "upscaled")
        gc.collect()
        after_20, _ = tracemalloc.get_traced_memory()
        upscale(gui, big, tmp_path / "upscaled")
        gc.collect()
        after_200, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert len(runs) == 220
    # 10 times as many chapters keep about the same memory (well under 1 MB more).
    assert after_200 - after_20 < 1_000_000


def test_a_tab_passes_the_series_info_and_cover_on_to_its_comic_files(
    make_gui, tmp_path, monkeypatch
):
    runs = []
    make_fake_waifu2x(monkeypatch, runs)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    series = make_chapters(tmp_path / "Shachou", 1)
    save_image(str(series / "cover.jpg"))
    info = {"data": {"id": "abc", "attributes": {"title": {"en": "Shachou!"}}}}
    (series / "Ch 1" / "series-info.json").write_text(json.dumps(info), "utf-8")
    output = tmp_path / "upscaled"

    assert upscale(gui, series, output)

    # Passed on, for the next step.
    assert (output / "Shachou" / "Ch 1" / "series-info.json").exists()
    assert (output / "Shachou" / "cover.jpg").exists()
    # Next to the comic files, for the reader apps.
    comic_files = output / "Comic Files" / "Shachou"
    assert sorted(os.listdir(comic_files)) == ["Ch 1.cbz", "cover.jpg", "details.json"]
    with zipfile.ZipFile(comic_files / "Ch 1.cbz") as cbz:
        assert "<Series>Shachou!</Series>" in cbz.read("ComicInfo.xml").decode()


def test_the_finished_line_names_the_comic_files_folder(tmp_path):
    from panelyze.gui_classes.JobView import get_comic_files_text

    comic_files = tmp_path / "out" / "Comic Files"
    for name in ("Shachou/Ch 1.cbz", "Shachou/Ch 2.cbz", "Bleach/Ch 1.cbz"):
        (comic_files / name).parent.mkdir(parents=True, exist_ok=True)
        (comic_files / name).write_bytes(b"zip")

    shachou = [str(comic_files / "Shachou" / "Ch 1.cbz")] * 2 + [
        str(comic_files / "Shachou" / "Ch 2.cbz")
    ]
    assert get_comic_files_text(shachou, str(tmp_path / "out")) == (
        " · 2 comic files in Comic Files/Shachou"
    )
    # Several series: the Comic Files folder they share.
    both = shachou + [str(comic_files / "Bleach" / "Ch 1.cbz")]
    assert get_comic_files_text(both, str(tmp_path / "out")) == (
        " · 3 comic files in Comic Files"
    )
    # None made (e.g. comic files off): nothing said.
    assert get_comic_files_text([str(comic_files / "Gone.cbz")], str(tmp_path)) == ""


@pytest.mark.parametrize("keep_only_comic_files", [False, True])
def test_a_tab_opens_the_images_or_the_comic_files_when_only_they_are_kept(
    make_gui, tmp_path, monkeypatch, keep_only_comic_files
):
    from panelyze.gui_classes import JobView

    runs, opened = [], []
    make_fake_waifu2x(monkeypatch, runs)
    monkeypatch.setattr(JobView, "open_directory", opened.append)
    gui = make_gui()
    gui.page.client_storage.set("save_as_cbz", "full")
    gui.page.client_storage.set("keep_only_comic_files", keep_only_comic_files)
    series = make_chapters(tmp_path / "Shachou", 2)
    output = tmp_path / "upscaled"

    gui.UpscaleImagesView.handle_submit(str(series), str(output))

    assert opened == [
        str(output / "Comic Files" / "Shachou")
        if keep_only_comic_files
        else str(output / "Shachou")
    ]
