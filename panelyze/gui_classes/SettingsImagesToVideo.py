import flet as ft
from panelyze.gui_classes import Nord
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
from panelyze.gui_classes.SettingsBase import SettingsBase
from panelyze.gui_classes.TextToSpeechAzure import TextToSpeechAzure
from panelyze.gui_classes.HighlightTextBoxesInImages import HighlightTextBoxesInImages
from panelyze.gui_classes.DropdownTextOptions import DropdownTextOptions
from panelyze.gui_classes.ReadingDirectionSetting import get_reading_direction_dropdown


# The video resolutions to pick from (the shorter side of the video, e.g. 1080 = 1920x1080 for 16:9).
VIDEO_RESOLUTIONS = {
    360: "360p",
    480: "480p",
    720: "720p (HD)",
    1080: "1080p (Full HD)",
    1440: "1440p (2K)",
    2160: "2160p (4K)",
}


class SettingsImagesToVideo(
    SettingsBase,
):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.video_extensions = ["mp4", "mov"]
        default_video_extension = self.get_setting_value("video_extension")

        # Saved as "video_height" (its old name), but it's the resolution: the shorter side of the video.
        self.video_height_dropdown = DropdownTextOptions(
            label="Video Resolution",
            options=[
                ft.dropdown.Option(key=str(height), text=text)
                for height, text in VIDEO_RESOLUTIONS.items()
            ],
            value=str(self.get_setting_value("video_height")),
            on_change=lambda e: self.change_setting("video_height", e.data),
        )

        self.video_aspect_ratio_dropdown = DropdownTextOptions(
            label="Video Shape",
            options=[
                ft.dropdown.Option(key="16:9", text="16:9 Landscape"),
                ft.dropdown.Option(key="9:16", text="9:16 Vertical"),
                ft.dropdown.Option(key="1:1", text="1:1 Square"),
            ],
            value=self.get_setting_value("video_aspect_ratio"),
            on_change=lambda e: self.change_setting("video_aspect_ratio", e.data),
            descriptions={
                "16:9": "For YouTube",
                "9:16": "For TikTok, Shorts and Reels",
                "1:1": "",
            },
            help_key="video_aspect_ratio",
        )

        self.video_extensions_dropdown = DropdownTextOptions(
            label="Video Format",
            options=[
                ft.dropdown.Option(video_extension)
                for video_extension in self.video_extensions
            ],
            value=default_video_extension,
            on_change=lambda e: self.change_setting("video_extension", e.data),
        )

        # Reading Speed
        self.reading_speed_wpm_textfield = self.get_number_textfield(
            "Reading Speed (WPM)", "reading_speed_wpm"
        )

        self.reading_speed_wpm_col = ft.Column(
            controls=[
                self.reading_speed_wpm_textfield,
            ],
            visible=bool(self.page.client_storage.get("use_reading_speed_wpm")),
        )

        self.radio_use_reading_speed_wpm = ft.Radio(
            label="Use Reading Speed (WPM)",
            value="use_reading_speed_wpm",
        )

        # Image Displayed Duration
        self.image_displayed_duration_textfield = self.get_number_textfield(
            "Image Displayed Duration (sec.)", "image_displayed_duration"
        )

        self.image_displayed_duration_col = ft.Column(
            controls=[
                self.image_displayed_duration_textfield,
            ],
            visible=bool(self.page.client_storage.get("use_image_displayed_duration")),
        )

        self.radio_use_image_displayed_duration = ft.Radio(
            label="Use Image Displayed Duration (sec.)",
            value="use_image_displayed_duration",
        )

        self.radio_group_dict = {
            "use_reading_speed_wpm": {
                "elem": self.radio_use_reading_speed_wpm,
                "toggle_elem": self.reading_speed_wpm_col,
                "setting_key": "use_reading_speed_wpm",
            },
            "use_image_displayed_duration": {
                "elem": self.radio_use_image_displayed_duration,
                "toggle_elem": self.image_displayed_duration_col,
                "setting_key": "use_image_displayed_duration",
            },
        }

        # Use Minimum Image Duration
        self.minimum_image_duration_textfield = self.get_number_textfield(
            "Minimum Image Duration (seconds)", "minimum_image_duration"
        )

        self.minimum_image_duration_col = ft.Container(
            content=ft.Column(
                controls=[
                    self.minimum_image_duration_textfield,
                ],
                visible=bool(
                    self.page.client_storage.get("use_minimum_image_duration")
                ),
            ),
            padding=ft.padding.only(left=30),
        )

        self.text_to_speech_azure_col = TextToSpeechAzure(page, self.radio_group_dict)

        self.inner_content = [
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.RadioGroup(
                            content=ft.Column(
                                controls=[
                                    val["elem"]
                                    for val in self.radio_group_dict.values()
                                ]
                            ),
                            on_change=lambda e: self.handle_radio_group_change(
                                e, self.radio_group_dict
                            ),
                            value=self.get_radio_group_init_value(
                                radio_group_dict=self.radio_group_dict
                            ),
                        ),
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    self.reading_speed_wpm_col,
                                    self.image_displayed_duration_col,
                                    self.text_to_speech_azure_col,
                                ]
                            ),
                            padding=ft.padding.only(left=30),
                        ),
                    ],
                ),
                padding=ft.padding.only(bottom=10),
                margin=ft.margin.only(bottom=10),
                border=ft.border.only(bottom=ft.border.BorderSide(2, Nord.BLUE)),
            ),
            get_reading_direction_dropdown(self.page).with_description(),
            self.video_aspect_ratio_dropdown.with_description(),
            self.video_height_dropdown,
            self.video_extensions_dropdown,
            WrappingCheckbox(
                label="Use Minimum Image Duration (sec.)",
                value=self.page.client_storage.get("use_minimum_image_duration"),
                on_change=lambda e: self.toggle_setting_element_visibility(
                    e,
                    self.minimum_image_duration_col,
                    "use_minimum_image_duration",
                ),
            ),
            self.minimum_image_duration_col,
            HighlightTextBoxesInImages(self.page),
            # A chapter whose video was already made from the same panels with the same settings is kept (see "video-info.json"), unless this is on.
            WrappingCheckbox(
                label="Make the video again even if already made",
                value=self.page.client_storage.get("video_again"),
                on_change=lambda e: self.change_setting("video_again", e.data),
                help_key="video_again",
            ),
        ]

        self.content = self.get_full_content()
