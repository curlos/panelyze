import errno
import os
import shutil
import traceback
import flet as ft
from panelyze.gui_classes import Nord
from panelyze.gui_classes.AppOutput import write_to_log_file_only
from panelyze.gui_classes.ProgressPanel import report_output_folder, report_progress
from panelyze.gui_classes.PickInputAndOutputDirectories import (
    PickInputAndOutputDirectories,
)
from panelyze.utils import (
    get_error_text,
    DownloadCancelled,
    SERIES_INFO_FILE_NAME,
    copy_series_cover,
    get_comic_file_path,
    move_old_comic_file,
    NotEnoughSpace,
    delete_images_kept_in_comic_file,
    get_newest_image_time,
    is_comic_file_newer_than,
    is_comic_file_up_to_date,
    save_folder_as_cbz,
    get_named_image_folders,
    get_input_and_output_error,
    get_last_directory,
    get_page_size,
    get_relative_output_path,
    open_directory,
    pluralize,
)


def fill_in_tab_input(
    parent_gui, view_name, input_directory, refresh_kept=False, only_folders=()
):
    """
    Fill in a later tab's input folder with what an earlier tab just made (with "only_folders", only those folders inside it, see "get_image_folders"), unless the user picked a folder there themselves: that one is never replaced ("refresh_kept": its summary is updated, since it may have new chapters now).
    """
    picker = getattr(parent_gui, view_name).pick_input_output_directories_container
    if picker.input_directory and not picker.input_was_filled_in_by_app:
        if refresh_kept:
            picker.refresh_input_summary()
        return
    picker.set_input_directory(
        input_directory, filled_in_by_app=True, only_folders=only_folders
    )


class JobView(ft.Container):
    """
    A tab that runs a job on every folder of images in the picked input directory (Pages to Panels, Upscale Images and Images to Video). This class does everything they have in common: checking the directories, finding the image folders, the loading text and error handling. Each tab only says what to do with one folder of images ("process_image_folder").
    """

    loading_text = "Working..."
    finished_text = "Finished!"
    failed_text = "Failed."
    # Open the output directory in Finder when the job is started from this tab (not from the Pipeline).
    open_output_directory_when_finished = False
    # What each folder of images is called in the progress panel (e.g. "Chapter 2 of 5").
    group_label = "Chapter"
    # The text of the button that starts the job: what it does, e.g. "Upscale".
    submit_text = "Submit"
    # The later tabs, in order, that can work on this tab's results. When this tab finishes, their input folders are filled in with the results (see "get_next_tab_input_directory"); earlier tabs aren't (nobody translates panels after splitting them).
    next_view_names = ()
    # Shown as soon as Cancel is clicked: when the job will really stop.
    cancel_message = "Stopping after the chapter being worked on..."
    # The setting of the "... again even if already ..." checkbox, which makes the chapters that are already done be done again (None: the tab has none).
    do_again_setting = None
    # Said for a chapter that was already done and kept, e.g. "Already split into panels (kept)", and in the finished line ("2 of 5 chapters were already split (kept)").
    kept_text = "Already done (kept)"
    kept_words = "already done"
    # Makes images (Pages to Panels, Upscale, Translate): what MangaDex says about the series ("series-info.json") goes along with each chapter, and the series' cover with its series folder, so the comic files made from them (now, or by a later tab) have them (see "pass_on_series_info").
    passes_series_info = False
    # Its job in "gpu_detection.JOB_BENCHMARKS" ("panels", "upscale", ...), for the question about the GPU PyTorch; None for a job that never uses PyTorch.
    gpu_job: str | None = None

    def __init__(self, parent_gui, settings_container, output_setting_key=None):
        super().__init__()
        self.parent_gui = parent_gui
        self.bgcolor = Nord.BACKGROUND
        self.expand = True

        self.pick_input_output_directories_container = PickInputAndOutputDirectories(
            on_submit=self.handle_submit,
            parent_gui=parent_gui,
            settings_container=settings_container,
            output_setting_key=output_setting_key,
            submit_text=self.submit_text,
        )
        self.content = self.pick_input_output_directories_container
        # Clicking Cancel sets this, and the job stops at its next check ("raise_if_cancelled"). A tab with something running that can be stopped right away overrides "cancel_job".
        self.cancel_event = self.pick_input_output_directories_container.cancel_event
        self.pick_input_output_directories_container.on_cancel = self.cancel_job
        self.pick_input_output_directories_container.get_cancel_message = (
            self.get_cancel_message
        )
        self.pick_input_output_directories_container.get_gpu_jobs = self.get_gpu_jobs
        # The chapters already done (and kept), and the ones that failed and were skipped, in this run (see "start_job").
        self.kept_chapters = []
        self.failed_chapters = []
        # How many comic files this run made, and how many of them were for chapters that were already done (e.g. images made with comic files off, then the job run again with them on).
        self.comic_files_made = 0
        self.kept_chapters_with_new_comic_files = 0
        # This run's comic files (made now or already up to date), named in the finished line, and their folder opened (see "get_comic_files_text").
        self.run_comic_files = []
        # The output folder of the job running, where its Comic Files folder is (see "get_comic_file_path").
        self.output_directory = None
        # Set by the Pipeline: no comic file in this step (a later step makes the one to read), and no images deleted after it (the later steps need them; the Pipeline cleans up when it finishes).
        self.skip_comic_file = False
        self.keep_images = False
        # Also set by the Pipeline: the steps that make this run's comic files, said in each one (see "get_panelyze_info").
        self.comic_file_steps = None

    def uses_pytorch(self) -> bool:
        """
        Whether this tab's job uses PyTorch this time, so it asks about downloading the GPU's first (see "GUI.ask_about_gpu_pytorch"). Splitting into panels and translating always do (Magi); Upscale and Images to Video say for themselves.
        """
        return True

    def get_gpu_jobs(self) -> list[str]:
        return [self.gpu_job] if self.gpu_job and self.uses_pytorch() else []

    def deletes_images_after_comic_file(self):
        """
        True when "Keep only the comic files" is on (with comic files picked) and this job makes them: each chapter's images are then deleted once its comic file is saved (see "save_comic_file").
        """
        storage = self.parent_gui.page.client_storage
        return bool(
            storage.get("save_as_cbz")
            and storage.get("keep_only_comic_files")
            and not self.skip_comic_file
            and not self.keep_images
        )

    def save_comic_file(self, folder, delete_images=True, **options):
        """
        Save a chapter's images ("folder") as a comic file in the output's Comic Files folder (see "get_comic_file_path"), if comic files are picked in Settings. Not again when its comic file is already newer than its images (e.g. a chapter that was kept; one made before spec 61, next to the chapter, is moved there first). With "Keep only the comic files", its images are deleted then (unless "delete_images" is False: e.g. one failed, so the chapter is done again next time).
        """
        size = self.parent_gui.page.client_storage.get("save_as_cbz")
        if not size or self.skip_comic_file:
            return
        comic_file = get_comic_file_path(folder, self.output_directory)
        move_old_comic_file(folder, comic_file)
        if not is_comic_file_up_to_date(folder, comic_file):
            save_folder_as_cbz(
                folder,
                size=size,
                comic_file=comic_file,
                steps=self.comic_file_steps,
                **options,
            )
            self.comic_files_made += 1
        if os.path.isfile(comic_file):
            self.run_comic_files.append(comic_file)
        if delete_images and self.deletes_images_after_comic_file():
            delete_images_kept_in_comic_file(folder, comic_file)

    def pass_on_series_info(self, image_folder, output_folder):
        """
        Before a chapter is worked on: what MangaDex says about its series ("series-info.json" next to its images) goes next to what's made from it ("output_folder"), and the series' cover ("cover.jpg" in the folder it's in) next to that, so the comic files made from them, now or by a later tab, have them.
        """
        series_info = os.path.join(image_folder, SERIES_INFO_FILE_NAME)
        if os.path.isfile(series_info):
            os.makedirs(output_folder, exist_ok=True)
            shutil.copy2(
                series_info, os.path.join(output_folder, SERIES_INFO_FILE_NAME)
            )
        copy_series_cover(
            os.path.dirname(os.path.normpath(image_folder)),
            os.path.dirname(os.path.normpath(output_folder)),
        )

    def is_kept_as_comic_file(self, image_folder, naming_folder, output_directory):
        """
        With "Keep only the comic files", a chapter's images are deleted once its comic file is made, so a chapter is already done when its images are gone and its comic file is newer than every image it's made from. Only in a tab that keeps finished chapters (it has an "... again" checkbox to redo them). A chapter whose images are still there (e.g. one that had a failed image) is left to the tab's own check.
        """
        if (
            not self.do_again_setting
            or not self.deletes_images_after_comic_file()
            or self.parent_gui.page.client_storage.get(self.do_again_setting)
        ):
            return False
        output_folder = self.get_output_folder(
            output_directory, get_relative_output_path(image_folder, naming_folder)
        )
        comic_file = get_comic_file_path(output_folder, output_directory)
        move_old_comic_file(output_folder, comic_file)
        return get_newest_image_time(
            output_folder
        ) is None and is_comic_file_newer_than(comic_file, image_folder)

    def get_unfinished_chapters(self):
        """
        The chapters of this run that aren't fully done, so a Pipeline's clean-up keeps their images (see "delete_images_kept_in_comic_files"): the ones that failed.
        """
        return self.failed_chapters

    def get_cancel_message(self):
        return self.cancel_message

    def cancel_job(self):
        """
        Called when Cancel is clicked, to stop anything running that doesn't check "cancel_event" itself.
        """

    def raise_if_cancelled(self):
        if self.cancel_event.is_set():
            raise DownloadCancelled(
                "Stopped. The chapters that finished are kept: run it again to carry on."
            )

    def set_locked(self, locked):
        self.pick_input_output_directories_container.set_locked(locked)

    def set_narrow(self, is_narrow):
        self.pick_input_output_directories_container.set_narrow(is_narrow)

    def handle_submit(self, input_directory, output_directory, only_folders=()):
        if not self.start_job(input_directory, output_directory, only_folders):
            return

        self.fill_in_next_tab_input(input_directory, output_directory, only_folders)

        if self.open_output_directory_when_finished:
            # The images, or the comic files when only they are kept (the finished line says where they are).
            open_directory(
                (
                    self.deletes_images_after_comic_file()
                    and get_comic_files_folder_to_open(self.run_comic_files)
                )
                or self.get_folder_to_open(
                    input_directory, output_directory, only_folders
                )
            )

    def get_folder_to_open(self, input_directory, output_directory, only_folders=()):
        """
        The folder with what this job made, to open when it's done: "<output>/<series>" (or "<output>/<chapter>" for one chapter), like the input. With "only_folders": the one chapter's, or the series' when they're all in one, or else the whole output folder (they can be from anywhere). The whole output folder if it isn't there.
        """
        if not only_folders:
            relative_path = get_last_directory(input_directory)
        else:
            # Each one's results are "<the folder it's in>/<its name>" (see "get_named_image_folders").
            parents = {os.path.dirname(os.path.normpath(f)) for f in only_folders}
            if len(only_folders) == 1:
                relative_path = get_relative_output_path(
                    only_folders[0], os.path.dirname(os.path.normpath(only_folders[0]))
                )
            elif len(parents) == 1:
                relative_path = get_last_directory(parents.pop())
            else:
                return output_directory
        folder = self.get_output_folder(output_directory, relative_path)
        return folder if os.path.isdir(folder) else output_directory

    def get_output_folder(self, output_directory, relative_path):
        """
        Where this job saves what it made from the folder at "relative_path" (see "get_relative_output_path").
        """
        return os.path.join(output_directory, relative_path)

    def get_next_tab_input_directory(
        self, input_directory, output_directory
    ) -> str | None:
        """
        Where this tab saved its results, which is what the next tab should work on. None if there's nothing to pass on.
        """
        return None

    def fill_in_next_tab_input(
        self, input_directory, output_directory, only_folders=()
    ):
        next_input_directory = self.get_next_tab_input_directory(
            input_directory, output_directory
        )
        # The results of just those folders ("<output>/Shachou/Ch 8", see "get_named_image_folders"), in the folder they share.
        next_only_folders = [
            result
            for result in (
                self.get_output_folder(
                    output_directory,
                    get_relative_output_path(
                        folder, os.path.dirname(os.path.normpath(folder))
                    ),
                )
                for folder in only_folders
                if next_input_directory
            )
            if os.path.isdir(result)
        ]
        if next_only_folders:
            next_input_directory = os.path.commonpath(
                [os.path.dirname(result) for result in next_only_folders]
            )
        if not (next_input_directory and os.path.isdir(next_input_directory)) or (
            only_folders and not next_only_folders
        ):
            # Nothing to pass on (e.g. panels grouped by page): a folder filled in earlier by the app (the downloaded pages) would be stale now, so it's cleared; one the user picked stays.
            for view_name in self.next_view_names:
                picker = getattr(
                    self.parent_gui, view_name
                ).pick_input_output_directories_container
                if picker.input_was_filled_in_by_app:
                    picker.handle_clear_input_directory(None)
            return
        for view_name in self.next_view_names:
            fill_in_tab_input(
                self.parent_gui,
                view_name,
                next_input_directory,
                only_folders=next_only_folders,
            )

    def start_job(self, input_directory, output_directory, only_folders=()):
        """
        Run this tab's job, on every folder of images in "input_directory" (or in "only_folders" inside it, see "get_image_folders"). Returns True if it finished, False if it couldn't start or failed (the reason is shown in the terminal).
        """
        terminal_output = self.parent_gui.terminal_output

        error = get_input_and_output_error(
            input_directory, output_directory, only_folders
        )
        if error:
            terminal_output.update_terminal_with_error_message(error)
            return False

        terminal_output.show_loading_text(self.loading_text)

        # Images that can't be opened at all (e.g. an iPhone's HEIC photo named .png) are certain to fail, so they're skipped, and said at the end (the input box warned about them too). A chapter that fails is skipped too, so one bad chapter doesn't stop a long job (it's tried again next time), unless it's the computer (no space or memory left): then every chapter after it would fail too, so the job stops.
        skipped_images = []
        self.kept_chapters = []
        self.failed_chapters = []
        self.comic_files_made = 0
        self.kept_chapters_with_new_comic_files = 0
        self.run_comic_files = []
        self.output_directory = output_directory
        # How many chapters were worked on (not kept, and with images), and the last chapter's error.
        tried_chapters = 0
        last_error = None
        try:
            report_output_folder(output_directory)
            self.before_job()
            image_folders = get_named_image_folders(input_directory, only_folders)

            for chapter_number, (image_folder, images, naming_folder) in enumerate(
                image_folders, start=1
            ):
                self.raise_if_cancelled()
                report_progress(
                    chapter=chapter_number,
                    chapters=len(image_folders),
                    group_label=self.group_label,
                    group_name=os.path.basename(os.path.normpath(image_folder)),
                    pages_done=None,
                    pages_total=None,
                    detail=None,
                )
                readable_images = [
                    image
                    for image in images
                    if get_page_size(os.path.join(image_folder, image["name"]))
                    is not None
                ]
                skipped_images += [
                    image["name"] for image in images if image not in readable_images
                ]
                if not readable_images:
                    continue
                chapter_name = os.path.basename(os.path.normpath(image_folder))
                if self.is_kept_as_comic_file(
                    image_folder, naming_folder, output_directory
                ):
                    print(f"{self.kept_text}: {chapter_name}")
                    self.kept_chapters.append(chapter_name)
                    # Its comic file is part of this run's chapters, for the finished line.
                    self.run_comic_files.append(
                        get_comic_file_path(
                            self.get_output_folder(
                                output_directory,
                                get_relative_output_path(image_folder, naming_folder),
                            ),
                            output_directory,
                        )
                    )
                    report_progress(detail=self.kept_text)
                    continue
                tried_chapters += 1
                kept_before = len(self.kept_chapters)
                comic_files_before = self.comic_files_made
                try:
                    if self.passes_series_info:
                        self.pass_on_series_info(
                            image_folder,
                            self.get_output_folder(
                                output_directory,
                                get_relative_output_path(image_folder, naming_folder),
                            ),
                        )
                    self.process_image_folder(
                        image_folder, readable_images, naming_folder, output_directory
                    )
                    # A chapter that was already done, but got its comic file now.
                    if (
                        len(self.kept_chapters) > kept_before
                        and self.comic_files_made > comic_files_before
                    ):
                        self.kept_chapters_with_new_comic_files += 1
                except (DownloadCancelled, NotEnoughSpace, MemoryError):
                    raise
                except Exception as error:
                    if getattr(error, "errno", None) == errno.ENOSPC:
                        raise
                    # The full details go in the log file, and the chapter is said at the end.
                    write_to_log_file_only(traceback.format_exc())
                    print(
                        f"ERROR: Skipped {chapter_name}: {get_error_text(error)}",
                        flush=True,
                    )
                    self.failed_chapters.append(chapter_name)
                    last_error = error
            # Every chapter worked on failed: something is wrong with the job itself (e.g. a missing model), so it fails like before.
            if last_error and len(self.failed_chapters) == tried_chapters:
                raise last_error
        except DownloadCancelled as cancelled:
            terminal_output.hide_loading_text(
                str(cancelled), success=False, cancelled=True
            )
            return False
        except Exception as error:
            # The full details go in the log file. The app shows a short message.
            write_to_log_file_only(traceback.format_exc())
            # After the "failed" title, so the error stays under it in the Status view.
            terminal_output.hide_loading_text(self.failed_text, success=False)
            terminal_output.update_terminal_with_error_message(
                f"ERROR: {get_error_text(error)}"
            )
            return False

        finished_text = self.get_finished_text(len(image_folders))
        if self.failed_chapters:
            names = ", ".join(self.failed_chapters[:3]) + (
                f" and {len(self.failed_chapters) - 3:,} more"
                if len(self.failed_chapters) > 3
                else ""
            )
            finished_text += f" Couldn't do {pluralize(len(self.failed_chapters), 'chapter')} ({names}): the reason is in the Log. Run it again to try them again{' (the others are kept)' if self.do_again_setting else ''}."
        if skipped_images:
            names = ", ".join(skipped_images[:3]) + (
                f" and {len(skipped_images) - 3:,} more"
                if len(skipped_images) > 3
                else ""
            )
            finished_text += f" Skipped {pluralize(len(skipped_images), 'image')} that can't be read ({names})."
        finished_text += get_comic_files_text(self.run_comic_files, output_directory)
        terminal_output.hide_loading_text(finished_text)
        return True

    def get_finished_text(self, chapter_count):
        """
        The result line when the job finished, for "chapter_count" folders of images: with how many were already done and kept (like the Download tab's "Already downloaded").
        """
        if not self.kept_chapters:
            return self.finished_text
        # E.g. images made with comic files off, then the job run again with them on: the chapters are kept, and their comic files made now.
        made = self.kept_chapters_with_new_comic_files
        made_text = (
            ""
            if not made
            else " Its comic file was made now."
            if len(self.kept_chapters) == 1
            else f" {made:,} of their comic files were made now."
            if made < len(self.kept_chapters)
            else " Their comic files were made now."
        )
        if len(self.kept_chapters) == chapter_count:
            name = (
                self.kept_chapters[0]
                if chapter_count == 1
                else pluralize(chapter_count, "chapter")
            )
            return f"{self.kept_text}: {name}" + (f".{made_text}" if made else "")
        verb = "was" if len(self.kept_chapters) == 1 else "were"
        return f"{self.finished_text} {len(self.kept_chapters)} of {pluralize(chapter_count, 'chapter')} {verb} {self.kept_words} (kept).{made_text}"

    def before_job(self):
        """
        Anything to check or set up once before the image folders are processed. Raise an error to stop the job.
        """

    def process_image_folder(
        self, image_folder, images, input_directory, output_directory
    ):
        raise NotImplementedError


def get_comic_files_folder_to_open(comic_files):
    """
    The folder of a run's comic files (the series' folder in a Comic Files folder, or the folder they share), to open when it's done. None if it has none.
    """
    folders = {os.path.dirname(path) for path in comic_files if os.path.isfile(path)}
    if not folders:
        return None
    try:
        return os.path.commonpath(sorted(folders))
    except ValueError:
        # On different drives (Windows).
        return None


def get_comic_files_text(comic_files, output_directory):
    """
    For the finished line: how many comic files the run has and where, e.g. " · 12 comic files in Comic Files/Shachou to Sake to Hoshi" (from "output_directory"). Nothing without any.
    """
    comic_files = [path for path in dict.fromkeys(comic_files) if os.path.isfile(path)]
    folder = get_comic_files_folder_to_open(comic_files)
    if not folder:
        return ""
    try:
        where = os.path.relpath(folder, output_directory)
    except ValueError:
        where = folder
    if where == "." or where.startswith(".."):
        where = folder
    return f" · {pluralize(len(comic_files), 'comic file')} in {where.replace(os.sep, '/')}"
