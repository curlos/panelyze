import flet as ft
from panelyze.gui_classes.DropdownTextOptions import DropdownTextOptions
from panelyze.gui_classes.SettingsBase import SettingsBase
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
from panelyze.default_settings import get_upscale_model
from panelyze.utils import SMOOTHING_LEVELS, SHARPNESS_LEVELS


# The upscalers to pick from, as (setting value, what's shown): waifu2x ("fast", shown as "Standard") and MangaJaNai / IllustrationJaNai ("best"). Named and described by how they look, not how fast they are: that depends on the computer (on an M1 Mac waifu2x is about 4x faster; on a Windows PC with an AMD graphics card "Best" is about 1.7x faster, see benchmarks/upscaling.md). "Better" (waifu2x cunet) was removed on 2026-12-02: barely cleaner than Standard, and the slowest everywhere.
UPSCALE_MODELS = {"best": "Best", "fast": "Standard"}
UPSCALE_MODEL_DESCRIPTIONS = {
    "best": "The highest quality: the cleanest lines and dot shading. Uses MangaJaNai for black and white images and IllustrationJaNai for color. Downloads its models the first time (252 MB).",
    "fast": "Good quality, a little softer and less clean than Best. Uses waifu2x.",
}
# How sharp the upscaled images look, like a video's quality setting: each image's longest side is made this many pixels (see SHARPNESS_LEVELS). Higher is sharper but slower, with bigger files.
SHARPNESS_DESCRIPTIONS = {
    "960": "A little soft even on phones. The fastest, on series with small panels.",
    "1280": "Fine on phones and handhelds like the Steam Deck. Up to twice as fast as 1080p.",
    "1600": "Looks like 1080p on phones, and faster on series with small panels",
    "1920": "Sharp on phones and laptops",
    "2560": "Sharp on tablets like an iPad, and on most monitors",
    "3840": "Sharp on any screen, even a 4K monitor",
    "7680": "For zooming in a lot or printing. Much slower, with bigger files.",
}
# What each Smoothing choice does, in plain words (see SMOOTHING_LEVELS).
SMOOTHING_DESCRIPTIONS = {
    "-1": "Only makes the images bigger. Any blockiness in the download gets bigger too.",
    "0": "Smooths away a little blockiness and keeps every detail. Right for most chapters.",
    "1": "For chapters that look rough or blocky, like small or old color downloads.",
    "2": "For very rough chapters. Can blur the dot shading of black and white manga.",
    "3": "The smoothest, but wipes out dot shading and thin lines, so faces can look flat.",
}


class SettingsUpscaleImages(SettingsBase):
    def __init__(self, page):
        super().__init__()
        self.page = page

        # Only for Standard: "Best" smooths by itself, so it's hidden then (see "show_smoothing_only_for_standard").
        self.smoothing_dropdown = DropdownTextOptions(
            label="Smoothing",
            options=[
                ft.dropdown.Option(key=str(level), text=name)
                for level, name in SMOOTHING_LEVELS.items()
            ],
            value=str(self.page.client_storage.get("noise_level")),
            on_change=lambda e: self.change_setting("noise_level", e.data),
            descriptions=SMOOTHING_DESCRIPTIONS,
            help_key="noise_level",
        )
        self.smoothing_column = self.smoothing_dropdown.with_description()
        self.show_smoothing_only_for_standard(
            get_upscale_model(self.page.client_storage)
        )

        self.inner_content = [
            DropdownTextOptions(
                label="Upscale Model",
                options=[
                    ft.dropdown.Option(key=model, text=text)
                    for model, text in UPSCALE_MODELS.items()
                ],
                value=get_upscale_model(self.page.client_storage),
                on_change=self.change_upscale_model,
                descriptions=UPSCALE_MODEL_DESCRIPTIONS,
                help_key="upscale_model",
            ).with_description(),
            # Panelyze picks how much to upscale each image (see "get_upscale_ratio" in utils.py), so every image comes out this sharp.
            DropdownTextOptions(
                label="Sharpness",
                options=[
                    ft.dropdown.Option(key=str(side), text=name)
                    for side, name in SHARPNESS_LEVELS.items()
                ],
                value=str(self.page.client_storage.get("sharpness")),
                on_change=lambda e: self.change_setting("sharpness", e.data),
                descriptions=SHARPNESS_DESCRIPTIONS,
                help_key="sharpness",
            ).with_description(),
            self.smoothing_column,
            # A chapter already upscaled from the same images with the same settings is kept (see "upscale-info.json"), unless this is on.
            WrappingCheckbox(
                label="Upscale again even if already upscaled",
                value=self.page.client_storage.get("upscale_again"),
                on_change=lambda e: self.change_setting(
                    "upscale_again", e.data == "true"
                ),
                help_key="upscale_again",
            ),
        ]

        self.content = self.get_full_content()

    def change_upscale_model(self, e):
        self.change_setting("upscale_model", e.data)
        self.show_smoothing_only_for_standard(e.data)

    def show_smoothing_only_for_standard(self, upscale_model):
        """
        Smoothing is only shown for Standard: "Best"'s models always smooth by themselves, so it would do nothing there.
        """
        self.smoothing_column.visible = upscale_model != "best"
        if self.smoothing_column.page:
            self.smoothing_column.update()
