from panelyze.gui_classes.JobView import JobView
from panelyze.gui_classes.ProgressPanel import report_progress
import os
from concurrent.futures import ThreadPoolExecutor
import shutil
import tempfile
from panelyze.gui_classes.SettingsUpscaleImages import SettingsUpscaleImages
from panelyze.default_settings import DEFAULT_SETTINGS, get_upscale_model
from panelyze.utils import (
    MAX_UPSCALED_PIXELS,
    SHARPNESS_LEVELS,
    check_free_space,
    DownloadCancelled,
    PANEL_TEXT_FILE_NAME,
    READING_DIRECTION_FILE_NAME,
    UPSCALE_INFO_FILE_NAME,
    ProcessManager,
    get_images_info,
    get_last_directory,
    get_relative_output_path,
    get_sharpness_size,
    get_upscale_ratio,
    pluralize,
    read_info_file,
    replace_extension,
    save_image,
    write_info_file,
)
from panelyze.waifu2x import download_waifu2x, get_waifu2x_model, upscale_with_waifu2x
from PIL import Image

# Pillow refuses to open an image of more than twice this many pixels (about 179 million by default, to guard against "decompression bombs"), but Panelyze makes images of up to MAX_UPSCALED_PIXELS (e.g. a webtoon strip 4x: 2,760 x 89,600 px), so they could be made and then not opened again. (Pillow's setting is for the whole app.)
Image.MAX_IMAGE_PIXELS = MAX_UPSCALED_PIXELS

# The biggest side a WebP image can have.
WEBP_MAX_SIDE = 16383
# How many upscaled images are resized and saved at the same time (see "save_upscaled_images"), unless one is bigger than BIG_IMAGE_PIXELS (then one at a time).
SAVING_THREADS = 4
BIG_IMAGE_PIXELS = 40_000_000


class UpscaleImagesView(JobView):
    gpu_job = "upscale"
    passes_series_info = True
    submit_text = "Upscale"
    loading_text = "Upscaling images..."
    finished_text = "Upscaling finished!"
    failed_text = "Upscaling failed."
    next_view_names = ("ImagesToVideoView",)
    open_output_directory_when_finished = True
    # Any images can be upscaled, not just manga pages.
    group_label = "Folder"
    do_again_setting = "upscale_again"
    kept_text = "Already upscaled (kept)"
    kept_words = "already upscaled"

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

    def uses_pytorch(self) -> bool:
        # Only "Best" (MangaJaNai and IllustrationJaNai). "Fast" is waifu2x, which runs on any GPU through Vulkan.
        return get_upscale_model(self.parent_gui.page.client_storage) == "best"

    def before_job(self):
        # An earlier run may have stopped in the middle of MangaJaNai.
        self.janai_is_running = False
        # "Best" doesn't use waifu2x (see "upscale_all_images").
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
            return "Stopping after the image being upscaled (MangaJaNai can't stop in the middle of one)..."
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
        # Smoothing is hidden with "Best" (its models smooth by themselves), so a choice left from Standard doesn't change it. Its images that are already as sharp as the "Sharpness" setting aren't made bigger, and are kept as they are (no clean-up, see "upscale_all_images"): waifu2x's clean-up looked the same zoomed in, took ~100 s for Shachou ch. 3's 13 such panels, and crashes on some sizes (spec 53).
        if upscale_model == "best":
            noise_level = -1

        # A chapter already upscaled from the same images with the same settings is kept (e.g. when a long job is run again after it stopped), unless "Upscale again" is on.
        upscale_info = get_upscale_info(
            image_folder, images, upscale_model, sharpness, noise_level
        )
        upscale_again = self.parent_gui.page.client_storage.get("upscale_again")
        saved_info = read_info_file(full_image_output_directory, UPSCALE_INFO_FILE_NAME)
        if not upscale_again and saved_info == upscale_info:
            print(f"{self.kept_text}: {full_image_output_directory}")
            self.kept_chapters.append(os.path.basename(os.path.normpath(image_folder)))
            report_progress(detail=self.kept_text)
            copy_panel_text(image_folder, full_image_output_directory)
            self.save_upscaled_comic_file(full_image_output_directory, images)
            return

        # A chapter upscaled from the same images with the same settings where some images failed (e.g. waifu2x crashed): only the images that aren't saved are done again, not the whole chapter.
        only_missing_images = (
            not upscale_again
            and isinstance(saved_info, dict)
            and bool(saved_info.get("failed_images"))
            and {
                key: value
                for key, value in saved_info.items()
                if key != "failed_images"
            }
            == upscale_info
        )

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
                f"{pluralize(already_sharp, 'image')} already that sharp ("
                + ("kept as they are" if int(noise_level) == -1 else "only cleaned up")
                + ")"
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

        # Only the images that failed last time or aren't saved (see "only_missing_images"); the chapter's other images are kept. The failed ones are redone even if there's a file: one being saved when the app was killed can be cut off.
        images_to_upscale = images
        if only_missing_images and isinstance(saved_info, dict):
            images_to_upscale = [
                image_info
                for image_info in images
                if image_info["name"] in saved_info["failed_images"]
                or not os.path.exists(
                    os.path.join(
                        full_image_output_directory,
                        replace_extension(image_info["name"], image_format),
                    )
                )
            ]
            if images_to_upscale:
                print(
                    f"Upscaling only the {pluralize(len(images_to_upscale), 'image')} that failed last time (the other {len(images) - len(images_to_upscale):,} are kept)."
                )

        # What a previous run saved for this chapter is removed (it wasn't kept above, so it's out of date): its images, so a failed image doesn't leave an old one behind (also a WebP one when this run saves PNG, so the folder doesn't have both), and its info file until this run finished. Only those: the output folder can be picked and may hold other images.
        # (A chapter doing only its failed images keeps its info file, so a stop now still leaves only those to do.)
        for name in ([] if only_missing_images else [UPSCALE_INFO_FILE_NAME]) + [
            replace_extension(image_info["name"], extension)
            for image_info in images_to_upscale
            for extension in {image_format, "png", "webp"}
        ]:
            try:
                os.remove(os.path.join(full_image_output_directory, name))
            except FileNotFoundError:
                pass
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
                images_to_upscale,
                image_folder,
                working_folder,
                full_image_output_directory,
                {
                    image_info["name"]: image_upscale_ratios[image_info["name"]]
                    for image_info in images_to_upscale
                },
                sharpness_sizes,
                noise_level,
                image_format,
                upscale_model,
            )
        finally:
            shutil.rmtree(working_folder, ignore_errors=True)

        copy_panel_text(image_folder, full_image_output_directory)

        # Only once the chapter got to the end, so a chapter that stopped half-way (cancelled, a crash, the computer turned off) is done again next time. With failed images, they're named in it, so next time only they are done again (see "only_missing_images").
        failed_images = [
            file_name
            for file_name in image_upscale_ratios
            if not os.path.exists(
                os.path.join(
                    full_image_output_directory,
                    replace_extension(file_name, image_format),
                )
            )
        ]
        every_image_saved = not failed_images
        write_info_file(
            full_image_output_directory,
            UPSCALE_INFO_FILE_NAME,
            {**upscale_info, "failed_images": failed_images}
            if failed_images
            else upscale_info,
        )

        # With a failed image, the chapter is said at the end and its images are kept (even with "Keep only the comic files", and also by a Pipeline's clean-up), so it's done again next time.
        if not every_image_saved:
            self.failed_chapters.append(
                os.path.basename(os.path.normpath(image_folder))
            )
        self.save_upscaled_comic_file(
            full_image_output_directory, images, delete_images=every_image_saved
        )

        print(f"Upscale Images: Finished {full_image_output_directory}")

    def save_upscaled_comic_file(self, folder, images, delete_images=True):
        self.save_comic_file(
            folder,
            delete_images=delete_images,
            # A direction picked in the app, or (on "Automatic") the one saved next to the images.
            reading_direction=self.parent_gui.page.client_storage.get(
                "reading_direction"
            ),
            # Panels from Pages to Panels (named "panel_1.png", ...) are shown one at a time, like Pages to Panels' own comic files.
            one_image_at_a_time=all(
                image_info["name"].startswith("panel_") for image_info in images
            ),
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

        def save_one(image_info):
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
                return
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
                return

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

        # Each image is read, resized and saved on its own thread, a few at a time: that's work for the processor (Pillow lets the threads run side by side), and doing it one image at a time left the graphics card waiting about 15% of the time with Best. One at a time for very big images (e.g. webtoon strips), so they don't all take memory at once.
        biggest_image = max(
            (width * height for width, height in sharpness_sizes.values()), default=0
        )
        workers = 1 if biggest_image > BIG_IMAGE_PIXELS else SAVING_THREADS
        with ThreadPoolExecutor(max_workers=workers) as executor:
            list(executor.map(save_one, images))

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
        # With "Best", only images that are already as sharp as the "Sharpness" setting are left, and they're kept as they are (noise level -1, below): waifu2x isn't used.
        if upscale_model == "best":
            from panelyze.janai import upscale_image_with_janai

            self.janai_is_running = True
            for file_name, upscale_ratio in image_upscale_ratios.items():
                # Images that aren't made bigger (already that sharp) are kept as they are (below).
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
                    input_image = os.path.join(image_folder, file_name)
                    with Image.open(input_image) as image:
                        is_16_bit = image.mode in ("I", "I;16", "I;16B", "I;16L")
                        if is_16_bit:
                            from panelyze.janai import get_8_bit_rgb_image

                            # Saving would cut every gray above 255 to white.
                            get_8_bit_rgb_image(image).save(output_image)
                    if not is_16_bit:
                        shutil.copy(input_image, output_image)
                except Exception as error:
                    # The image is reported as failed afterwards, and the others still get saved.
                    print(f"Couldn't save {file_name}: {error}")
                count_finished_image()

        def run_waifu2x(file_names, upscale_ratio, extra_pixels=0):
            # waifu2x upscales a whole folder, so the images with this ratio go in a temporary folder of their own. Hard links take no time or space (waifu2x skips symlinks).
            group_folder = tempfile.mkdtemp(
                prefix="panelyze-upscale-", dir=output_folder
            )
            try:
                for file_name in file_names:
                    if extra_pixels:
                        save_with_extra_pixels(
                            os.path.join(image_folder, file_name),
                            os.path.join(
                                group_folder, replace_extension(file_name, "png")
                            ),
                            extra_pixels,
                        )
                    else:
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

        for upscale_ratio in sorted(set(waifu2x_image_upscale_ratios.values())):
            file_names = [
                file_name
                for file_name, image_upscale_ratio in waifu2x_image_upscale_ratios.items()
                if image_upscale_ratio == upscale_ratio
            ]
            run_waifu2x(file_names, upscale_ratio)
            # waifu2x crashes (Windows' "access violation", 3221225477) on some exact sizes, whatever the image: its clean-up model on 1047 x 1201 px (Shachou ch. 3's panel 61), while 1046 or 1048 px wide is fine. The crash also loses the images after it in the folder. So the ones it didn't make are tried again, each on its own and a pixel bigger (up to 3, in case that size is a bad one too), cut off again afterwards.
            missing = [
                file_name
                for file_name in file_names
                if not os.path.exists(
                    os.path.join(
                        output_folder, replace_extension(file_name, image_format)
                    )
                )
            ]
            if missing:
                print(
                    f"waifu2x didn't make {pluralize(len(missing), 'image')}: trying each on its own, a few pixels bigger."
                )
            for file_name in missing:
                upscaled_path = os.path.join(
                    output_folder, replace_extension(file_name, image_format)
                )
                # 1, then 2, then 3 pixels bigger, in case that size is a bad one too.
                broken = False
                for extra_pixels in (1, 2, 3):
                    try:
                        try:
                            run_waifu2x([file_name], upscale_ratio, extra_pixels)
                        finally:
                            # Also when stopped: an image that finished is still saved, at its own size.
                            cut_off_the_extra_pixels(
                                os.path.join(image_folder, file_name),
                                upscaled_path,
                                upscale_ratio,
                            )
                    except OSError as error:
                        # A stop that came with it (its image cut off while being written) still stops.
                        self.raise_if_cancelled()
                        # E.g. a broken image (cut off): it's reported as failed afterwards, and the others are still tried.
                        print(f"Couldn't upscale {file_name}: {error}")
                        broken = True
                        break
                    if os.path.exists(upscaled_path):
                        break
                # It made none of them, and not this (readable) one on its own either: it can't work at all (e.g. no graphics card), so trying the others only takes longer.
                if (
                    len(missing) == len(file_names)
                    and not broken
                    and not os.path.exists(upscaled_path)
                ):
                    break


def save_with_extra_pixels(image_path, padded_path, extra_pixels=1):
    """
    The image with "extra_pixels" more columns on the right and rows at the bottom, copies of its edge (see "cut_off_the_extra_pixels"), saved as PNG.
    """
    with Image.open(image_path) as image:
        image.load()
    if image.mode not in ("L", "RGB", "RGBA"):
        image = image.convert("RGBA" if image.has_transparency_data else "RGB")
    width, height = image.size
    padded = Image.new(image.mode, (width + extra_pixels, height + extra_pixels))
    padded.paste(image, (0, 0))
    padded.paste(
        image.crop((width - 1, 0, width, height)).resize(
            (extra_pixels, height), Image.Resampling.NEAREST
        ),
        (width, 0),
    )
    padded.paste(
        padded.crop((0, height - 1, width + extra_pixels, height)).resize(
            (width + extra_pixels, extra_pixels), Image.Resampling.NEAREST
        ),
        (0, height),
    )
    padded.save(padded_path)


def cut_off_the_extra_pixels(image_path, upscaled_path, upscale_ratio):
    """
    The upscaled image of one saved with "save_with_extra_pixels", cut back to the image's own size times "upscale_ratio". Nothing if it wasn't made.
    """
    if not os.path.exists(upscaled_path):
        return
    with Image.open(image_path) as image:
        size = (image.width * upscale_ratio, image.height * upscale_ratio)
    with Image.open(upscaled_path) as upscaled:
        upscaled.load()
    # Only when it's bigger (the extra pixels times the ratio), so a smaller one never gets a black edge.
    if (
        upscaled.size != size
        and upscaled.width >= size[0]
        and upscaled.height >= size[1]
    ):
        upscaled.crop((0, 0, *size)).save(upscaled_path)


def copy_panel_text(image_folder, output_folder):
    """
    The text Pages to Panels read for these images, and their reading direction, go along with them, so Images to Video can still use them. An old one from an earlier run is removed so it can't be used for different images.
    """
    for file_name in (PANEL_TEXT_FILE_NAME, READING_DIRECTION_FILE_NAME):
        input_file = os.path.join(image_folder, file_name)
        output_file = os.path.join(output_folder, file_name)
        if os.path.exists(input_file):
            os.makedirs(output_folder, exist_ok=True)
            shutil.copy(input_file, output_file)
        elif os.path.exists(output_file):
            os.remove(output_file)


def get_upscale_info(image_folder, images, upscale_model, sharpness, noise_level):
    """
    What a chapter's upscaled images are made from: its images (names and sizes) and every setting that changes them. Saved next to them ("upscale-info.json"), so the next run can tell they're still up to date, like Pages to Panels' "panels-info.json".
    """
    return {
        "images": get_images_info(image_folder, [image["name"] for image in images]),
        "upscale_model": upscale_model,
        "sharpness": sharpness,
        "noise_level": int(noise_level or 0),
    }


def link_or_copy_file(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        # E.g. the images are on a different drive, where hard links aren't possible.
        shutil.copy(source, destination)
