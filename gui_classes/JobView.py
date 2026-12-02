import os
import traceback
import flet as ft
from gui_classes import Nord
from gui_classes.AppOutput import write_to_log_file_only
from gui_classes.ProgressPanel import report_output_folder, report_progress
from gui_classes.PickInputAndOutputDirectories import PickInputAndOutputDirectories
from utils import (
    get_error_text,
    DownloadCancelled,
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
    cancel_message = "Cancelling after the chapter being worked on..."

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

    def get_cancel_message(self):
        return self.cancel_message

    def cancel_job(self):
        """
        Called when Cancel is clicked, to stop anything running that doesn't check "cancel_event" itself.
        """

    def raise_if_cancelled(self):
        if self.cancel_event.is_set():
            raise DownloadCancelled("Cancelled. The chapters that finished are kept.")

    def set_locked(self, locked):
        self.pick_input_output_directories_container.set_locked(locked)

    def set_narrow(self, is_narrow):
        self.pick_input_output_directories_container.set_narrow(is_narrow)

    def handle_submit(self, input_directory, output_directory, only_folders=()):
        if not self.start_job(input_directory, output_directory, only_folders):
            return

        self.fill_in_next_tab_input(input_directory, output_directory, only_folders)

        if self.open_output_directory_when_finished:
            open_directory(
                self.get_folder_to_open(input_directory, output_directory, only_folders)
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

        # Images that can't be opened at all (e.g. an iPhone's HEIC photo named .png) are certain to fail, so they're skipped, and said at the end (the input box warned about them too). Anything else that goes wrong still stops the job: it could be the computer (no space or memory left), and then every chapter after it would fail too.
        skipped_images = []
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
                if readable_images:
                    self.process_image_folder(
                        image_folder, readable_images, naming_folder, output_directory
                    )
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
        if skipped_images:
            names = ", ".join(skipped_images[:3]) + (
                f" and {len(skipped_images) - 3:,} more"
                if len(skipped_images) > 3
                else ""
            )
            finished_text += f" Skipped {pluralize(len(skipped_images), 'image')} that can't be read ({names})."
        terminal_output.hide_loading_text(finished_text)
        return True

    def get_finished_text(self, chapter_count):
        """
        The result line when the job finished, for "chapter_count" folders of images.
        """
        return self.finished_text

    def before_job(self):
        """
        Anything to check or set up once before the image folders are processed. Raise an error to stop the job.
        """

    def process_image_folder(
        self, image_folder, images, input_directory, output_directory
    ):
        raise NotImplementedError
