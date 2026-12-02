from gui_classes.JobView import JobView
from gui_classes.ProgressPanel import report_progress
import os
import shutil
import tempfile
from gui_classes.SettingsUpscaleImages import SettingsUpscaleImages
from default_settings import DEFAULT_SETTINGS, get_upscale_model
from utils import (
    MAX_UPSCALED_PIXELS,
    SHARPNESS_LEVELS,
    check_free_space,
    DownloadCancelled,
    PANEL_TEXT_FILE_NAME,
    READING_DIRECTION_FILE_NAME,
    ProcessManager,
    get_last_directory,
    get_relative_output_path,
    get_sharpness_size,
    get_upscale_ratio,
    pluralize,
    replace_extension,
    save_folder_as_cbz,
    save_image,
)
from waifu2x import download_waifu2x, get_waifu2x_model, upscale_with_waifu2x
from PIL import Image

# Pillow refuses to open an image of more than twice this many pixels (about 179 million by default, to guard against "decompression bombs"), but Panelyze makes images of up to MAX_UPSCALED_PIXELS (e.g. a webtoon strip 4x: 2,760 x 89,600 px), so they could be made and then not opened again. (Pillow's setting is for the whole app.)
Image.MAX_IMAGE_PIXELS = MAX_UPSCALED_PIXELS

# The biggest side a WebP image can have.
WEBP_MAX_SIDE = 16383


class UpscaleImagesView(JobView):
    submit_text = "Upscale"
    loading_text = "Upscaling images..."
    finished_text = "Upscaling finished!"
    failed_text = "Upscaling failed."
    next_view_names = ("ImagesToVideoView",)
    open_output_directory_when_finished = True
    # Any images can be upscaled, not just manga pages.
    group_label = "Folder"

    def __init__(self, parent_gui):
        self.process_manager = None
        self.janai_is_running = False
        super().__init__(
            parent_gui,
            settings_container=SettingsUpscaleImages(parent_gui.page),
            output_setting_key="output_directory_upscale_images",
        )

    def get_next_tab_input_directory(self, input_directory, output_directory):
        return os.path.join(output_directory, get_last_directory(input_directory))

    def before_job(self):
        # An earlier run may have stopped in the middle of MangaJaNai.
        self.janai_is_running = False
        # "Best" only needs waifu2x for images that are already as sharp as the "Sharpness" setting, so it's only downloaded then (see "upscale_all_images").
        if get_upscale_model(self.parent_gui.page.client_storage) != "best":
            self.make_sure_waifu2x_is_downloaded()

    def make_sure_waifu2x_is_downloaded(self):
        # waifu2x is downloaded the first time it's needed. Without it, the button would silently do nothing.
        try:
            download_waifu2x()
        except Exception as error:
            raise RuntimeError(
                f'"waifu2x-ncnn-vulkan" couldn\'t be downloaded ({error}). Check your internet connection and try again. It comes from https://github.com/nihui/waifu2x-ncnn-vulkan/releases'
            ) from error

    def get_cancel_message(self):
        # MangaJaNai runs inside the app, so it can only stop between images. waifu2x is a program of its own and is stopped at once.
        if self.janai_is_running:
            return "Cancelling after the image being upscaled (MangaJaNai can't stop in the middle of one)..."
        # The images that finished are then still resized (see "process_image_folder"), which can take a little while.
        return "Stopping waifu2x, then resizing the images that finished..."

    def cancel_job(self):
        # waifu2x is a program of its own, so it's stopped right away.
        if self.process_manager:
            self.process_manager.cancel_process()

    def process_image_folder(
        self, image_folder, images, input_directory, output_directory
    ):
        series_and_chapter_name_directory = get_relative_output_path(
            image_folder, input_directory
        )
        # Saved as text by the dropdown ("3840"), so it's turned into a number here.
        sharpness = int(
            self.parent_gui.page.client_storage.get("sharpness")
            or DEFAULT_SETTINGS["sharpness"]
        )
        noise_level = self.parent_gui.page.client_storage.get("noise_level")
        # Always WebP: small, and every reader app opens it. PNG only when an image is too big for WebP (below).
        image_format = "webp"

        full_image_output_directory = os.path.join(
            output_directory, series_and_chapter_name_directory
        )
        os.makedirs(full_image_output_directory, exist_ok=True)

        upscale_model = get_upscale_model(self.parent_gui.page.client_storage)
        # Smoothing is hidden with "Best" (its models smooth by themselves), so a choice left from Standard doesn't change it: the few images waifu2x only cleans up get the default.
        if upscale_model == "best":
            noise_level = DEFAULT_SETTINGS["noise_level"]

        # How much the AI upscales each image, so every image comes out about as sharp as the "Sharpness" setting (small panels more, big pages less).
        image_upscale_ratios = {}
        # The size each upscaled image is resized to afterwards (for a strip: its width), from the original's size.
        sharpness_sizes = {}
        for image_info in images:
            file_name = image_info["name"]
            with Image.open(f"{image_folder}/{file_name}") as image:
                image_upscale_ratios[file_name] = get_upscale_ratio(
                    image.width, image.height, sharpness
                )
                sharpness_sizes[file_name] = get_sharpness_size(
                    image.width, image.height, sharpness
                )
        sharpness_name = SHARPNESS_LEVELS.get(sharpness, f"{sharpness}px")
        ratio_counts = [
            f"{pluralize(list(image_upscale_ratios.values()).count(ratio), 'image')} {ratio}x"
            for ratio in sorted(set(image_upscale_ratios.values()), reverse=True)
            if ratio > 1
        ]
        already_sharp = list(image_upscale_ratios.values()).count(1)
        if already_sharp:
            ratio_counts.append(
                f"{pluralize(already_sharp, 'image')} already that sharp (only cleaned up)"
            )
        print(f"Upscaling to {sharpness_name} sharpness: {', '.join(ratio_counts)}.")

        # Checked before anything is upscaled, so a job that can't work stops right away instead of half-way. Each image has to fit in memory as it's upscaled, and the results have to fit on the disk: at most 4 bytes a pixel (with transparency; PNG and WebP compress them, so they usually take much less).
        output_size_upper_bound = 0
        for file_name, image_upscale_ratio in image_upscale_ratios.items():
            with Image.open(f"{image_folder}/{file_name}") as image:
                width = image.width * image_upscale_ratio
                height = image.height * image_upscale_ratio
            # "get_upscale_ratio" never upscales past it, so only an image that's already this big gets here.
            if width * height > MAX_UPSCALED_PIXELS:
                raise ValueError(
                    f"{file_name} is {width:,} x {height:,} px ({width * height / 1e6:,.0f} megapixels): too big to upscale (at most {MAX_UPSCALED_PIXELS / 1e6:,.0f} megapixels, like 16,384 x 16,384 px)."
                )
            output_size_upper_bound += width * height * 4
        check_free_space(
            full_image_output_directory,
            output_size_upper_bound,
            "the upscaled images",
        )

        # A WebP image can't be more than 16383 px on a side (e.g. a long webtoon strip), so such a folder is saved as PNG. It's the final size that counts (after the resize to the sharpness), not the AI's, which can be bigger.
        for file_name, image_upscale_ratio in image_upscale_ratios.items():
            with Image.open(f"{image_folder}/{file_name}") as image:
                final_size = (
                    sharpness_sizes[file_name]
                    if image_upscale_ratio > 1
                    else image.size
                )
                if max(final_size) > WEBP_MAX_SIDE:
                    print(
                        f"{file_name} would be bigger than WebP allows ({WEBP_MAX_SIDE} px), so this folder is saved as PNG."
                    )
                    image_format = "png"
                    break

        for file_name in image_upscale_ratios:
            # An output image left over from a previous run is removed, so a failed image doesn't leave an old one behind (also a WebP one when this run saves PNG, so the folder doesn't have both).
            for extension in {image_format, "png", "webp"}:
                output_image = os.path.join(
                    full_image_output_directory, replace_extension(file_name, extension)
                )
                try:
                    if os.path.exists(output_image):
                        os.remove(output_image)
                except OSError:
                    # E.g. open in a viewer (Windows can't delete it then): saving the new one over it is reported below.
                    pass

        # The AI's images go in a working folder first, and each one lands in the output folder only once it's resized and saved small. So the output folder never shows a half-done image, and opening one there (e.g. in Photos, which locks it on Windows) can't get in the way of the run. One left by a run that was killed is removed first.
        for name in os.listdir(full_image_output_directory):
            if name.startswith("panelyze-upscale-"):
                shutil.rmtree(
                    os.path.join(full_image_output_directory, name), ignore_errors=True
                )
        working_folder = tempfile.mkdtemp(
            prefix="panelyze-upscale-", dir=full_image_output_directory
        )
        try:
            self.save_upscaled_images(
                images,
                image_folder,
                working_folder,
                full_image_output_directory,
                image_upscale_ratios,
                sharpness_sizes,
                noise_level,
                image_format,
                upscale_model,
            )
        finally:
            shutil.rmtree(working_folder, ignore_errors=True)

        # The text Pages to Panels read for these images, and their reading direction, go along with them, so Images to Video can still use them. An old one from an earlier run is removed so it can't be used for different images.
        for file_name in (PANEL_TEXT_FILE_NAME, READING_DIRECTION_FILE_NAME):
            input_file = os.path.join(image_folder, file_name)
            output_file = os.path.join(
                output_directory, series_and_chapter_name_directory, file_name
            )
            if os.path.exists(input_file):
                os.makedirs(os.path.dirname(output_file), exist_ok=True)
                shutil.copy(input_file, output_file)
            elif os.path.exists(output_file):
                os.remove(output_file)

        comic_file_size = self.parent_gui.page.client_storage.get("save_as_cbz")
        if comic_file_size:
            # Panels from Pages to Panels (named "panel_1.png", ...) are shown one at a time, like Pages to Panels' own comic files.
            save_folder_as_cbz(
                full_image_output_directory,
                size=comic_file_size,
                # A direction picked in the app, or (on "Automatic") the one saved next to the images.
                reading_direction=self.parent_gui.page.client_storage.get(
                    "reading_direction"
                ),
                one_image_at_a_time=all(
                    image_info["name"].startswith("panel_") for image_info in images
                ),
            )

        print(
            f"Waifu2X: Finished upscaling all images to {output_directory}/{series_and_chapter_name_directory}"
        )
        print(
            f"PIL: Finished resizing images in {output_directory}/{series_and_chapter_name_directory}"
        )

    def save_upscaled_images(
        self,
        images,
        image_folder,
        working_folder,
        output_folder,
        image_upscale_ratios,
        sharpness_sizes,
        noise_level,
        image_format,
        upscale_model,
    ):
        """
        Upscale the images into "working_folder", then resize each one to its sharpness and save it small into "output_folder", as "image_format".
        """
        cancelled = None
        try:
            # Always PNG there: the AI's image can be too big for WebP even when the final one isn't (e.g. a strip made 2x, then shrunk to its width), and it's only saved small once, below.
            self.upscale_all_images(
                image_folder,
                image_upscale_ratios,
                working_folder,
                noise_level,
                "png",
                upscale_model=upscale_model,
            )
        except DownloadCancelled as error:
            # The images that finished before the cancel are still resized to the sharpness below and saved small, so none is left bigger than asked. The others are skipped quietly.
            cancelled = error

        for image_info in images:
            file_name = image_info["name"]
            input_image = f"{image_folder}/{file_name}"
            upscaled_image = os.path.join(
                working_folder, replace_extension(file_name, "png")
            )
            output_image = os.path.join(
                output_folder, replace_extension(file_name, image_format)
            )
            image_upscale_ratio = image_upscale_ratios[file_name]

            # waifu2x exits with code 0 even when it fails, so "did the upscaled image get made?" is the real check. If it didn't, there's nothing to save.
            if not os.path.exists(upscaled_image):
                if not cancelled:
                    self.parent_gui.terminal_output.update_terminal_with_error_message(
                        f"Upscale: Failed to upscale {input_image}. Skipping it."
                    )
                continue
            try:
                # Its file is closed right after it's read (the image stays in memory), so the working folder can be deleted on Windows.
                with Image.open(upscaled_image) as pil_image:
                    pil_image.load()
            except OSError:
                # E.g. the image waifu2x was writing when it was stopped (cut off, skipped quietly), or a broken one. The others are still saved.
                if not cancelled:
                    self.parent_gui.terminal_output.update_terminal_with_error_message(
                        f"Upscale: Failed to upscale {input_image}. Skipping it."
                    )
                continue

            # The AI went a bit past the picked sharpness (e.g. 1000px x 4 = 4000px for 4K) or stopped a bit short of it, so it's resized to exactly that. Images that weren't upscaled (already that sharp) keep their size.
            if image_upscale_ratio > 1:
                sharpness_size = sharpness_sizes[file_name]
                if sharpness_size != pil_image.size:
                    pil_image = pil_image.resize(
                        sharpness_size, Image.Resampling.LANCZOS
                    )

            # Saved once, after the resize: the AI's images are PNG, so this is what makes the files small.
            try:
                save_image(pil_image, output_image)
            except OSError as error:
                # E.g. an image from an earlier run is open in a viewer: Windows can't replace it then. The others are still saved.
                self.parent_gui.terminal_output.update_terminal_with_error_message(
                    f"Upscale: Couldn't save {output_image} ({error}). If it's open in another app, close it and upscale again."
                )

        if cancelled:
            raise cancelled

    def upscale_all_images(
        self,
        image_folder,
        image_upscale_ratios,
        output_folder,
        noise_level,
        image_format,
        upscale_model="fast",
    ):
        """
        Upscale the images with the "Upscale Model" setting: "fast" (Standard: waifu2x) or "best" (MangaJaNai, or IllustrationJaNai for color images, see "janai.py").

        waifu2x runs as few times as possible: one for each upscale ratio (usually just one). That's about 2x faster than one run for each image, because waifu2x only starts up and loads its model once.
        """
        process_manager = self.process_manager = ProcessManager()
        images_done = 0

        def count_finished_image(line=" done"):
            nonlocal images_done
            if line.rstrip().endswith(" done"):
                images_done += 1
                report_progress(pages_done=images_done)

        report_progress(
            pages_done=0, pages_total=len(image_upscale_ratios), unit="images"
        )

        waifu2x_image_upscale_ratios = dict(image_upscale_ratios)
        # With "Best", only images that are already as sharp as the "Sharpness" setting are left for waifu2x. It's downloaded first, so a failed download doesn't come after minutes of upscaling.
        if upscale_model == "best" and 1 in image_upscale_ratios.values():
            self.make_sure_waifu2x_is_downloaded()
        if upscale_model == "best":
            from janai import upscale_image_with_janai

            self.janai_is_running = True
            for file_name, upscale_ratio in image_upscale_ratios.items():
                # Images that aren't made bigger (already that sharp) are only cleaned up, by waifu2x.
                if upscale_ratio == 1:
                    continue

                del waifu2x_image_upscale_ratios[file_name]
                self.raise_if_cancelled()
                # A broken image (e.g. cut off) is an OSError too, which would stop every image below: it's skipped first and reported as failed afterwards, like waifu2x does.
                try:
                    with Image.open(os.path.join(image_folder, file_name)) as image:
                        image.load()
                except OSError as error:
                    print(f"Couldn't upscale {file_name}: {error}")
                    count_finished_image()
                    continue
                try:
                    upscale_image_with_janai(
                        os.path.join(image_folder, file_name),
                        os.path.join(
                            output_folder, replace_extension(file_name, image_format)
                        ),
                        upscale_ratio,
                    )
                except OSError:
                    # E.g. no internet for downloading the model, or a full disk. That would happen for every image, so stop.
                    raise
                except Exception as error:
                    # The image is reported as failed afterwards, and the others still get upscaled.
                    print(f"Couldn't upscale {file_name}: {error}")
                count_finished_image()
            self.janai_is_running = False

        # With no clean-up (noise level -1), an image that isn't made bigger has nothing to do, and waifu2x crashes on it: it's copied as it is. It's saved in the output format with every other image afterwards ("process_image_folder" reads images by their content, not their name).
        if int(noise_level) == -1:
            for file_name in [
                name
                for name, ratio in waifu2x_image_upscale_ratios.items()
                if ratio == 1
            ]:
                del waifu2x_image_upscale_ratios[file_name]
                output_image = os.path.join(
                    output_folder, replace_extension(file_name, image_format)
                )
                try:
                    shutil.copy(os.path.join(image_folder, file_name), output_image)
                except Exception as error:
                    # The image is reported as failed afterwards, and the others still get saved.
                    print(f"Couldn't save {file_name}: {error}")
                count_finished_image()

        for upscale_ratio in sorted(set(waifu2x_image_upscale_ratios.values())):
            # waifu2x upscales a whole folder, so the images with this ratio go in a temporary folder of their own. Hard links take no time or space (waifu2x skips symlinks).
            group_folder = tempfile.mkdtemp(
                prefix="panelyze-upscale-", dir=output_folder
            )
            try:
                for (
                    file_name,
                    image_upscale_ratio,
                ) in waifu2x_image_upscale_ratios.items():
                    if image_upscale_ratio == upscale_ratio:
                        link_or_copy_file(
                            os.path.join(image_folder, file_name),
                            os.path.join(group_folder, file_name),
                        )

                self.raise_if_cancelled()
                upscale_with_waifu2x(
                    input_image=group_folder,
                    output_image=output_folder,
                    upscale_ratio=upscale_ratio,
                    noise_level=noise_level,
                    image_format=image_format,
                    terminal_output_list_view=self.parent_gui.terminal_output.terminal_output_list_view,
                    process_manager=process_manager,
                    model=get_waifu2x_model(upscale_model, upscale_ratio),
                    on_line=count_finished_image,
                )
                # Cancel stops waifu2x, which then ends like it finished.
                self.raise_if_cancelled()
            finally:
                shutil.rmtree(group_folder, ignore_errors=True)


def link_or_copy_file(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        # E.g. the images are on a different drive, where hard links aren't possible.
        shutil.copy(source, destination)
