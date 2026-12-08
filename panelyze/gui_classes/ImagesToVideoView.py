import os
from panelyze.gui_classes.JobView import JobView
from panelyze.default_settings import video_reads_the_text
from panelyze.gui_classes.ProgressPanel import report_progress
from panelyze.gui_classes.SettingsImagesToVideo import SettingsImagesToVideo
from panelyze.VideoCreatorFromImages import (
    VideoCreatorFromImages,
    VIDEO_CODECS_BY_EXTENSION,
)
from panelyze.utils import (
    PANEL_TEXT_FILE_NAME,
    READING_DIRECTION_FILE_NAME,
    VIDEO_INFO_FILE_NAME,
    get_file_hash,
    get_images_info,
    get_last_directory,
    get_relative_output_path,
    is_image_file,
    read_info_file,
    write_info_file,
)

# Every setting that changes a chapter's video (not the voice's key or region, or what's cleaned up afterwards), saved in its "video-info.json".
VIDEO_INFO_SETTINGS = (
    "video_height",
    "video_aspect_ratio",
    "video_extension",
    "reading_direction",
    "use_image_displayed_duration",
    "image_displayed_duration",
    "use_reading_speed_wpm",
    "reading_speed_wpm",
    "use_minimum_image_duration",
    "minimum_image_duration",
    "use_text_to_speech_azure",
    "image_pre_tts_audio_delay",
    "image_post_tts_audio_delay",
    "highlight_text_boxes_in_images",
    "images_to_video_text_box_background_color",
    "images_to_video_text_box_background_color_opacity",
    "images_to_video_text_box_border_color",
    "images_to_video_text_box_border_color_opacity",
    "images_to_video_text_box_border_style",
    "images_to_video_text_box_border_width",
    "images_to_video_text_box_padding",
    "tts_engine",
    "azure_voice_name",
    "azure_voice_pitch",
    "azure_voice_rate",
    "azure_voice_style",
    "azure_voice_style_degree",
    "azure_voice_volume",
    "azure_break_time_between_text",
)


def get_setting_for_info(value):
    """
    A setting's value as saved in "video-info.json": a number typed again ("1080" for 1080) isn't a new setting.
    """
    if isinstance(value, bool) or value is None:
        return value
    try:
        return float(value)
    except (TypeError, ValueError):
        return value


class ImagesToVideoView(JobView):
    gpu_job = "video"
    submit_text = "Create Video"
    loading_text = "Creating Video..."
    finished_text = "Video has been created!"
    failed_text = "Video creation failed."
    cancel_message = "Stopping after the video being made..."
    do_again_setting = "video_again"
    kept_text = "Already made (kept)"
    kept_words = "already made"
    open_output_directory_when_finished = True

    def __init__(self, parent_gui):
        super().__init__(
            parent_gui,
            settings_container=SettingsImagesToVideo(parent_gui.page),
            output_setting_key="output_directory_images_to_video",
        )
        self.video_creator_from_images = VideoCreatorFromImages(
            flet_page_client_storage=self.parent_gui.page.client_storage,
        )

    def uses_pytorch(self) -> bool:
        # Only when it reads the text (Magi): a voice-over, a reading speed or highlighting. Writing the video itself doesn't.
        return video_reads_the_text(self.parent_gui.page.client_storage)

    def get_folder_to_open(self, input_directory, output_directory, only_folders=()):
        # One chapter (its images are right in the input folder) is saved as "<output>/Ch 1.mp4". The "Ch 1" folder next to it only has its transcript and audio.
        if not only_folders and (
            os.path.isdir(input_directory)
            and any(is_image_file(name) for name in os.listdir(input_directory))
        ):
            return output_directory
        # Just one chapter of a series: its video is in the series' folder ("<output>/Shachou/Ch 62.mp4", see "get_named_image_folders").
        if len(only_folders) == 1:
            folder = os.path.join(
                output_directory,
                get_last_directory(os.path.dirname(os.path.normpath(only_folders[0]))),
            )
            return folder if os.path.isdir(folder) else output_directory
        return super().get_folder_to_open(
            input_directory, output_directory, only_folders
        )

    def before_job(self):
        # Use the latest settings.
        self.video_creator_from_images.initialize_flet_client_storage_values(
            self.parent_gui.page.client_storage
        )

    def process_image_folder(
        self, image_folder, images, input_directory, output_directory
    ):
        # Highlighted images made by an earlier video run aren't panels.
        if os.path.basename(image_folder) == "images-with-highlighted-text-boxes":
            return

        # For example, "One Piece/Chapter 1". Keeps videos from different series (that both have a "Chapter 1") from overwriting each other.
        relative_output_path = get_relative_output_path(image_folder, input_directory)
        video_extension = self.parent_gui.page.client_storage.get("video_extension")

        # Fall back to mp4 for anything unsupported (e.g. "webm" or "avi" saved by an older version of the app).
        if video_extension not in VIDEO_CODECS_BY_EXTENSION:
            video_extension = "mp4"

        # Each chapter gets its own folder for its transcript, TTS audio files and highlighted images. The video goes right next to that folder.
        full_output_directory = os.path.join(output_directory, relative_output_path)
        output_file = f"{full_output_directory}.{video_extension}"

        # A chapter whose video was already made from the same panels with the same settings is kept (e.g. when a long job is run again after it stopped), unless "Make the video again" is on.
        storage = self.parent_gui.page.client_storage
        transcript_path = os.path.join(full_output_directory, "transcript.txt")
        # Also the panels' text and reading direction from Pages to Panels, and the transcript (made by the run): a line fixed there by hand gets a new video on its own the next time.
        video_info = {
            "images": get_images_info(
                image_folder, [image["name"] for image in images]
            ),
            "settings": {
                key: get_setting_for_info(storage.get(key))
                for key in VIDEO_INFO_SETTINGS
            },
            "panel_text": get_file_hash(
                os.path.join(image_folder, PANEL_TEXT_FILE_NAME)
            ),
            "reading_direction": get_file_hash(
                os.path.join(image_folder, READING_DIRECTION_FILE_NAME)
            ),
            "transcript": get_file_hash(transcript_path),
        }
        if (
            not storage.get("video_again")
            and os.path.isfile(output_file)
            and read_info_file(
                full_output_directory, VIDEO_INFO_FILE_NAME, needs_images=False
            )
            == video_info
        ):
            print(f"{self.kept_text}: {output_file}")
            self.kept_chapters.append(os.path.basename(os.path.normpath(image_folder)))
            report_progress(detail=self.kept_text)
            return
        # Not up to date: its old info file goes until this run made the video.
        if os.path.exists(os.path.join(full_output_directory, VIDEO_INFO_FILE_NAME)):
            os.remove(os.path.join(full_output_directory, VIDEO_INFO_FILE_NAME))

        print(f'Creating video "{relative_output_path}.{video_extension}"')

        self.video_creator_from_images.create_video_from_images(
            image_folder,
            output_file,
            full_output_directory=full_output_directory,
        )
        video_info["transcript"] = get_file_hash(transcript_path)
        write_info_file(full_output_directory, VIDEO_INFO_FILE_NAME, video_info)

        print(f"Images to Video: Finished creating video to {output_file}")
