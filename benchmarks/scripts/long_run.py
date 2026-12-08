"""
Runs one of Panelyze's tabs (or the Pipeline) on many chapters with the real models, with no window, and times it: the benchmarks of spec 41 (benchmarks/long-runs.md). It drives the same code as the app's buttons (the app's GUI on a fake page, like the tests), with the settings Panelyze has by default plus "--set".

Examples (from the repo folder, with the venv's Python):

    python benchmarks/scripts/long_run.py download --url https://mangadex.org/title/af0527c1-8734-4498-b128-7090340bc10d --chapters 1-10 --name db-download-10
    python benchmarks/scripts/long_run.py upscale --input "<folder>" --name db-upscale-10
    python benchmarks/scripts/long_run.py pipeline --steps "Download,Pages to Panels,Upscale Images" --url <link> --chapters 1-5 --set save_as_cbz=small --name db-pipeline-5

Everything is saved in "~/Documents/Panelyze/<worktree>/long-runs/<name>/", with "results.json" (times, chapters, pages, sizes) and "chapters.csv" (each chapter's time in each step).
"""

import argparse
import csv
import json
import os
import shutil
import sys
import time
from datetime import datetime

REPO_FOLDER = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.insert(0, REPO_FOLDER)

TAB_VIEWS = {
    "translate": "TranslateView",
    "panels": "MagiPanelByPanelView",
    "upscale": "UpscaleImagesView",
    "video": "ImagesToVideoView",
}
PIPELINE_STEP_VIEWS = {
    "Translate": "TranslateView",
    "Pages to Panels": "MagiPanelByPanelView",
    "Upscale Images": "UpscaleImagesView",
    "Images to Video": "ImagesToVideoView",
}


def parse_value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def make_gui():
    import flet as ft

    # No window: updating a control does nothing (like the tests, see "tests/fake_gui.py").
    ft.Control.update = lambda self, *args, **kwargs: None
    import gui
    from tests.fake_gui import FakePage

    # The output is printed as it is (this script's own output can be saved with "> run.log").
    gui.show_all_output_in_app = lambda terminal_output_list_view: None
    return gui.GUI(FakePage())


def count_images(folder):
    from panelyze.utils import is_image_file

    count = size = 0
    for directory, _, file_names in os.walk(folder):
        for file_name in file_names:
            path = os.path.join(directory, file_name)
            if is_image_file(file_name) or file_name.endswith((".cbz", ".mp4")):
                size += os.path.getsize(path)
            if is_image_file(file_name):
                count += 1
    return count, size


def time_each_chapter(gui, view_names, chapter_times):
    """
    Each chapter's time in each tab, from the tab's "process_image_folder".
    """
    for view_name in view_names:
        view = getattr(gui, view_name)
        real_process = view.process_image_folder

        def timed(image_folder, images, *args, real=real_process, view_name=view_name):
            started_at = time.monotonic()
            try:
                return real(image_folder, images, *args)
            finally:
                chapter_times.append(
                    {
                        "tab": view_name,
                        "chapter": os.path.basename(os.path.normpath(image_folder)),
                        "pages": len(images),
                        "seconds": round(time.monotonic() - started_at, 2),
                        "finished_at": datetime.now().strftime("%H:%M:%S"),
                    }
                )

        view.process_image_folder = timed


def main():
    # Like the app's own output (see "AppOutput"): a title or progress bar that the console's old Windows encoding can't show mustn't stop the job.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("tab", choices=["download", *TAB_VIEWS, "pipeline"])
    parser.add_argument("--name", required=True, help="the run's folder name")
    parser.add_argument("--input", help="the folder to work on (not for a download)")
    parser.add_argument("--url", help="a MangaDex, comix.to or other link to download")
    parser.add_argument(
        "--chapters", help='a range of chapters to download, e.g. "1-10"'
    )
    parser.add_argument(
        "--steps", help='the Pipeline\'s steps, e.g. "Download,Pages to Panels"'
    )
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        help='a setting, e.g. "save_as_cbz=small" (JSON values: true, 1920)',
    )
    parser.add_argument(
        "--fresh", action="store_true", help="delete the run's folder first"
    )
    args = parser.parse_args()

    from panelyze.default_settings import (
        DEFAULT_SETTINGS,
        DEV_OUTPUT_FOLDER,
        PANELYZE_FOLDER,
    )

    output_root = os.path.join(
        DEV_OUTPUT_FOLDER or PANELYZE_FOLDER, "long-runs", args.name
    )
    if args.fresh:
        shutil.rmtree(output_root, ignore_errors=True)
    os.makedirs(output_root, exist_ok=True)
    output_directory = os.path.join(output_root, "output")

    gui = make_gui()
    storage = gui.page.client_storage
    for key, value in DEFAULT_SETTINGS.items():
        if storage.get(key) is None:
            storage.set(key, value)
    settings = {}
    for setting in args.set:
        key, _, value = setting.partition("=")
        settings[key] = parse_value(value)
        storage.set(key, settings[key])
    if args.chapters:
        start, _, end = args.chapters.partition("-")
        storage.set("use_start_and_end_chapters", True)
        storage.set("start_chapter", start)
        storage.set("end_chapter", end or start)

    # Like a job started in the app (see "gui.set_job_running"), which a tab's "start_job" called here doesn't go through.
    from panelyze.keep_awake import start_keeping_awake

    start_keeping_awake()
    chapter_times = []
    started_at = time.monotonic()
    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    finished = False
    result_text = ""

    if args.tab == "download":
        from panelyze.gui_classes.MangaDexDownloaderView import (
            get_downloader,
            save_downloads_as_comic_files,
        )

        source, download = get_downloader(args.url)
        summary = download(
            args.url,
            output_directory,
            gui.terminal_output.terminal_output_list_view,
            storage,
            None,
        )
        result_text = str(summary or "")
        folder = getattr(summary, "folder", None)
        if storage.get("save_as_cbz") and folder:
            save_downloads_as_comic_files(
                folder,
                storage.get("save_as_cbz"),
                keep_only_comic_files=bool(storage.get("keep_only_comic_files")),
            )
        finished = True
        input_directory = None
    elif args.tab == "pipeline":
        steps = [step.strip() for step in args.steps.split(",")]
        time_each_chapter(
            gui,
            [
                PIPELINE_STEP_VIEWS[step]
                for step in steps
                if step in PIPELINE_STEP_VIEWS
            ],
            chapter_times,
        )
        pipeline = gui.PipelineView
        for name, checkbox in pipeline.step_checkboxes.items():
            checkbox.value = name in steps
        pipeline.mangadex_url_text_field.value = args.url or ""
        pipeline.input_directory = args.input
        pipeline.output_directory = output_directory
        from tests.fake_gui import fake_event, get_shown_text

        pipeline.handle_run_pipeline(fake_event())
        lines = [
            get_shown_text(control)
            for control in gui.terminal_output.terminal_output_list_view.controls
        ]
        finished = any("Pipeline finished" in line for line in lines)
        result_text = " | ".join(line for line in lines[-4:] if line)
        input_directory = args.input
    else:
        view = getattr(gui, TAB_VIEWS[args.tab])
        time_each_chapter(gui, [TAB_VIEWS[args.tab]], chapter_times)
        shown = []
        real_hide = gui.terminal_output.hide_loading_text

        def remember(text, *hide_args, **kwargs):
            shown.append(text)
            return real_hide(text, *hide_args, **kwargs)

        gui.terminal_output.hide_loading_text = remember
        finished = view.start_job(args.input, output_directory)
        result_text = shown[-1] if shown else ""
        input_directory = args.input

    seconds = round(time.monotonic() - started_at, 1)
    input_images, input_size = (
        count_images(input_directory) if input_directory else (None, None)
    )
    output_images, output_size = count_images(output_directory)
    results = {
        "name": args.name,
        "tab": args.tab,
        "steps": args.steps,
        "url": args.url,
        "chapters": args.chapters,
        "input": input_directory,
        "settings": settings,
        "started": started,
        "seconds": seconds,
        "finished": finished,
        "result": result_text,
        "chapters_done": len({(t["tab"], t["chapter"]) for t in chapter_times}),
        "input_images": input_images,
        "input_mb": round(input_size / 1e6, 1) if input_size else None,
        "output_images": output_images,
        "output_mb": round(output_size / 1e6, 1),
        "output": output_directory,
    }
    with open(os.path.join(output_root, "results.json"), "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)
    with open(
        os.path.join(output_root, "chapters.csv"), "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=["tab", "chapter", "pages", "seconds", "finished_at"]
        )
        writer.writeheader()
        writer.writerows(chapter_times)
    print("LONG RUN RESULTS: " + json.dumps(results), flush=True)
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
