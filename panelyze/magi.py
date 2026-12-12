import contextlib
import functools
import os
import subprocess
import sys
import threading
from panelyze import gpu_detection

# Scripts and tests that don't start from gui.py use the downloaded GPU PyTorch too (never deleting it: only the app's window does).
gpu_detection.use_gpu_pytorch_if_installed(clean_up=False)
from typing import cast

# Anything the Mac GPU can't do runs on the CPU instead of failing. It has to be set before "torch" is imported.
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

import json
from PIL import Image
import torch
import numpy
from panelyze.utils import (
    PANEL_TEXT_FILE_NAME,
    READING_DIRECTION_FILE_NAME,
    get_panels_folder,
    remove_old_panels,
    get_relative_output_path,
    list_images,
    paths_overlap,
    time_it,
)
import shutil
import tempfile
from panelyze.copy_panels_to_one_level_directory import (
    copy_panels_to_one_level_directory,
)
from panelyze.janai import get_page_height_info


# The exact version of Magi v2 on Hugging Face. Its code is copied into "magi_model/" at this version, and the full weights are downloaded at this version, so future changes to it can't silently change or break the output.
MAGI_MODEL_REVISION = "fbc890fec52977142e8ee00bfe26e9458b65517c"
# Where the Magi model comes from, shown when it's downloaded (and when that fails).
MAGI_MODEL_PAGE_URL = "https://huggingface.co/ragavsachdeva/magiv2"
MAGI_MODEL_DIRECTORY = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "magi_model"
)
# Only the parts of Magi that find panels (88 MB instead of 2 GB). Built from the full model by "build_panels_model_file".
PANELS_MODEL_FILE = os.path.join(MAGI_MODEL_DIRECTORY, "panels_fp16.safetensors")
PANELS_MODEL_PARTS = (
    "detection_transformer.",
    "bbox_predictor.",
    "class_labels_classifier.",
    # Three tiny parts (about 1 MB) that say who says each text, where its tail is, and whether it's dialogue, from what finding the panels already computed (see "get_text_links").
    "text_character_matching_head.",
    "text_tail_matching_head.",
    "is_this_text_a_dialogue.",
)
# Magi's own thresholds for those links (see "predict_detections_and_associations" in "magi_model/modelling_magiv2.py").
TAIL_DETECTION_THRESHOLD = 0.34
SPEAKER_THRESHOLD = 0.35
TAIL_THRESHOLD = 0.3
DIALOGUE_THRESHOLD = 0.5
# How sure Magi has to be that something is a panel (the same value Magi uses itself).
PANEL_DETECTION_THRESHOLD = 0.2
# A panel Magi left out comes back if at least this share of it is in no other panel (see "bring_back_lost_panels"). On the spec 49 test pages, real panels Magi left out had 40–49% in no panel; a strip along the top of a panel already kept had 26%.
LOST_ART_MIN_SHARE = 0.3
# The last step shows anything still in no image (see "show_lost_content"). A panel box Magi scored at least this can be added for it: Kingdom ch. 827 page 14's small "WHAT?!" panel was 0.13.
LOST_PANEL_MIN_SCORE = 0.1
# A character whose box is shorter than this share of the page's width on its shortest side is a speck, not content (a 26 x 28 px mark in Skip Beat ch. 2).
LOST_CHARACTER_MIN_SIZE = 0.04
# A line that gets its own image is shown with this share of its size around it on each side, so its speech bubble shows too.
LOST_LINE_MARGIN = 0.25
# Drawing in a box Magi barely saw as a panel is shown when at least this share of the box is in no image, and at least "LOST_DRAWING_MIN_DETAIL" of that part is drawing. On the spec 49 test chapters, real misses were 21–32% drawing (Fullmetal Alchemist ch. 2 page 18's faded tall panel, Kimi ni Todoke ch. 2 page 41's hair at the edge); blank margins, gutters and black bars were 0–2.6%.
LOST_DRAWING_MIN_SHARE = 0.1
LOST_DRAWING_MIN_DETAIL = 0.1
# Thinner than this share of the page's width, a part in no image is a panel's border just past an image's edge, not drawing that's missing.
LOST_DRAWING_MIN_THICKNESS = 0.01
# An image grows to show missing drawing only if that adds at most this share of its size. More is a panel of its own (Ashita no Joe ch. 2 page 15's small panel under another): it gets its own image instead of being joined to the one next to it.
LOST_DRAWING_MAX_GROWTH = 0.5
# Text that isn't dialogue is a title (and shown, see "show_lost_content") when the gap to the image right below it is at most this share of the page's height. On the spec 49 test chapters, every strip and page title (Tomo-chan, Death Fate) was within 5%.
TITLE_MAX_GAP = 0.05
# A character's drawing in no image is shown when at least this share of its box is in no image (see "LOST_DRAWING_MIN_SHARE" for a box Magi barely saw). Smaller, as a character's box is tight around it: Kamisama Hajimemashita ch. 2 page 18's man lost his mouth and chin, 5% of his box.
LOST_CHARACTER_DRAWING_MIN_SHARE = 0.02
# With "Skip text outside panels", an image narrower than this share of the page, mostly beside the others, is a strip of side text and is dropped (Tonikaku Kawaii's blurbs: 5%, Yotsuba to!'s: 6-7%).
SIDE_TEXT_MAX_WIDTH = 0.1
# A box Magi left out that's around several kept panels doesn't come back for a lost line when at least this share of it is inside them: it's those panels found again (Trigun ch. 2 page 21: 92%), not a real panel (Ouran ch. 2 page 33: 53%, Shachou ch. 1 page 4's boss: 58%).
LOST_LINE_BOX_MAX_COVERED = 0.75
# With "Show full characters", a character with at least this share in one image is only cut at its edge: that image grows to show it whole (if it can) instead of a near copy of it as an image of its own (Shachou ch. 19 page 5's boss: 98% in her panel; Holyland ch. 2 page 18's girl, the top of her head cut: 95%).
FULL_CHARACTER_MAX_SHOWN = 0.9
# A character's own image at least this much inside one panel would be nearly a copy of it: that panel grows instead ("show_lost_content").
FULL_CHARACTER_MAX_COPIED = 0.7
# A panel at least this much inside a character's own image is shown again by it: that panel grows instead ("show_lost_content").
FULL_CHARACTER_PANEL_INSIDE = 0.9
# How sure Magi has to be that something is text or a character before a panel grows to fit it.
TEXT_AND_CHARACTER_DETECTION_THRESHOLD = 0.3
# The most of another panel a panel may take when it grows to fit a speech bubble or character sticking out of it. Across 25 test chapters, 30% never pulled in another panel's dialogue, while 70% did 17 times. 40% let Japanese captions in the page margin swallow panels again, and showed some characters twice (see "benchmarks/panel-cropping.md").
PANEL_GROWTH_LIMIT = 0.3
# Room left around a speech bubble a panel grows to fit, so the bubble's outline isn't cut.
TEXT_MARGIN = 12
# Text split between two panels is only treated as dialogue to always show whole if at least this much of it is inside them. Captions in the page margin are mostly outside.
SPLIT_TEXT_MIN_INSIDE = 0.5
# Webtoons are too tall for Magi, which shrinks every image to at most 1333 px tall. So it looks at a window 2 screens tall (2x the strip's width), moving down 1 screen at a time: every panel up to 1 screen tall is whole in some window.
WEBTOON_WINDOW_SCREENS = 2
# How much smaller the strip is when looking for art Magi missed (see "get_webtoon_safety_net").
WEBTOON_DETAIL_SCALE = 4
# A chapter whose images are mostly more than this many times taller than wide is split as a webtoon, whatever reading direction was picked.
WEBTOON_IMAGE_HEIGHT_RATIO = 2.5
# On a 4-koma page, the narrowest panel in a strip is at least this share of the widest one's width (see "looks_like_four_koma_page").
FOUR_KOMA_MIN_WIDTH_SHARE = 0.8
# A phone screen is about 19.5 x 9, so about 2.17 times taller than wide.
PHONE_SCREEN_HEIGHT_RATIO = 2.17
# A webtoon panel is bubble-only if at most this share of it, outside its bubbles, isn't white (see "join_floating_bubbles"). On Lookism ch. 553 and Eleceed ch. 2, bubble-only panels had 0-5%; art with a bubble had 30-90%.
BUBBLE_ONLY_MAX_ART = 0.1
# A speech bubble between webtoon panels only joins a panel at most this far from it, as a share of the strip's width (see "join_floating_bubbles"). Further away, it's not a bubble floating next to its speaker (e.g. a chapter's title card).
FLOATING_BUBBLE_MAX_GAP = 0.5
# Panels taller than this many phone screens are split into screen-sized pieces (see "split_tall_panel"). Across 10 webtoon chapters, 17 of 1,178 panels were; no manga panel comes close.
TALL_PANEL_SCREENS = 2
# A panel whose lightest and darkest pixels (ignoring the 1% at each end) are closer than this, out of 255, is blank (see "remove_junk_panels").
BLANK_PANEL_SPREAD = 12
# How different (out of 255, on average) two faint images can be and still be copies of a watermark. Watermark copies were under 1 apart; falling petals in "Under the Oak Tree" were never closer than 10.
WATERMARK_MAX_DIFFERENCE = 8
# A webtoon panel is a repeat if less than this share of it is detailed art no other panel shows (see "remove_repeated_webtoon_panels").
REPEATED_PANEL_MAX_NEW_DETAIL = 0.05
# Only slivers narrower than this share of the strip can be repeats. In Lookism, full-size panels inside a bigger safety-net slice were being dropped.
REPEATED_PANEL_MAX_WIDTH = 0.3
# A character only counts as a panel's own if at least this much of it is inside the panel.
CHARACTER_MIN_SHARE = 0.3
# How many images Magi looks at in one go when finding the text, and how many lines of text it reads in one go.
# One image at a time is fastest: images looked at together are all padded to the size of the biggest one, and panels (and some pages, like double-page spreads) are all different sizes. On 50 panels: 60s one at a time vs 163s eight at a time.
FIND_TEXT_BATCH_SIZE = 1
# Lines read together all wait for the longest one to finish, so smaller groups are faster. On 110 lines: about 60s for 4 to 8 at a time vs 94s for 32.
READ_TEXT_BATCH_SIZE = 8


_shared_magi = None


def get_magi():
    """
    The one Magi model the whole app shares (Pages to Panels, Images to Video and the Pipeline). It's big and slow to load, so it's only loaded the first time it's needed.
    """
    global _shared_magi

    if _shared_magi is None:
        print("Loading the Magi AI Model (this can take a minute the first time)...")
        _shared_magi = Magi()

    return _shared_magi


_device_choice_lock = threading.Lock()


def get_device_choice():
    """
    Where the AI models run on this computer, a sentence saying so (shown in Settings and printed once), and the names of the devices in it, as (device, sentence, device_names). The device is the Mac GPU ("mps"), an NVIDIA or AMD GPU (PyTorch calls both "cuda"), or else the CPU. It's only worked out once: trying a GPU sets it up, which takes some of its memory for the whole run. The Settings page and a job can ask at the same time, so the second one waits for the first one's answer.
    """
    with _device_choice_lock:
        return find_device_choice()


@functools.cache
def find_device_choice():
    device = "cpu"
    working_gpus = []
    skipped_gpus = []
    if torch.backends.mps.is_available():
        device = "mps"
    elif torch.cuda.is_available():
        # A PC can show more than one GPU, like a graphics card and the CPU's built-in graphics. Use the most powerful one that works: AMD's PyTorch only runs on the chips it was installed for. Compute units say which is most powerful (memory doesn't: built-in graphics reports a share of the computer's memory).
        gpus = range(torch.cuda.device_count())
        working_gpus = [index for index in gpus if gpu_works(index)]
        skipped_gpus = [
            f"GPU ({torch.cuda.get_device_name(index)})"
            for index in gpus
            if index not in working_gpus
        ]
        if working_gpus:
            device = f"cuda:{max(working_gpus, key=lambda index: torch.cuda.get_device_properties(index).multi_processor_count)}"

    sentence = f"The AI models run on the {get_device_name(device)}"
    if len(working_gpus) > 1:
        sentence += f" (the most powerful of the {len(working_gpus)} GPUs)"
    # On a Windows PC with a supported card, it's only this PyTorch that can't use it (the CPU one): say how to get the one that can. Plain characters only: it's printed, and a Windows console or a file the output goes to may not take "→" (it stopped the job there).
    # Not when it's downloaded already (it's loaded, but sees no GPU: a driver problem, say): Storage would show it as downloaded.
    gpu_pytorch_build = (
        gpu_detection.get_this_pcs_build()
        if device == "cpu"
        and not any(
            isinstance(finder, gpu_detection.GpuPytorchFinder)
            for finder in sys.meta_path
        )
        else None
    )
    device_names = [get_device_name(device), *skipped_gpus]
    # Only when this PyTorch sees no GPU at all (the CPU one): one that sees the card but can't run on it is listed as "Not used" below.
    if gpu_pytorch_build and not skipped_gpus:
        gpu = f"GPU ({gpu_pytorch_build['gpu_name']})"
        device_names.append(gpu)
        sentence += f', which is slower. Your {gpu} can run them several times faster: download "GPU PyTorch" in Settings, under Storage'
    elif device == "cpu":
        sentence += ", which is slower: there's no GPU they can run on"
    sentence += "."
    if skipped_gpus:
        sentence += f" Not used: the {', the '.join(skipped_gpus)}, since PyTorch can't run on {'it' if len(skipped_gpus) == 1 else 'them'}."
    print(sentence)
    return device, sentence, device_names


def get_device():
    return get_device_choice()[0]


def get_device_name(device):
    """
    What "device" ("cuda:1", "mps", "cpu" or a torch.device) is, with its name as the computer calls it: "GPU (AMD Radeon RX 6700 XT)", "GPU (Apple M1)" or "CPU (AMD Ryzen 5 7600 6-Core Processor)".
    """
    device = torch.device(device)
    if device.type == "cuda":
        return f"GPU ({torch.cuda.get_device_name(device.index or 0)})"
    if device.type == "mps":
        return get_mac_gpu_name()
    return get_cpu_name()


def get_mac_gpu_name():
    """
    "GPU (Apple M1)", or "Mac GPU" when macOS can't say (see "get_mac_chip_name").
    """
    chip_name = get_mac_chip_name()
    return "Mac GPU" if chip_name == "Mac GPU" else f"GPU ({chip_name})"


@functools.cache
def get_cpu_name():
    """
    "CPU (AMD Ryzen 5 7600 6-Core Processor)", "CPU (Apple M1)", or just "CPU" when the computer doesn't say.
    """
    name = None
    if sys.platform == "win32":
        name = (gpu_detection.get_cpu() or {}).get("name")
    elif sys.platform == "darwin":
        with contextlib.suppress(OSError, subprocess.CalledProcessError):
            name = subprocess.run(
                ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
    return f"CPU ({name})" if name else "CPU"


@functools.cache
def get_mac_chip_name():
    """
    "Apple M1", "Apple M2 Pro", ...: a Mac's GPU is part of its chip, and PyTorch can't tell its name, so macOS is asked. "Mac GPU" if it can't say, or on an Intel Mac (there it's the Intel CPU's name, not the GPU's).
    """
    try:
        chip_name = subprocess.run(
            ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "Mac GPU"
    return chip_name if chip_name.startswith("Apple") else "Mac GPU"


def report_device(model):
    """
    Shows in the Status view where "model" runs (see "ProgressPanel.get_device_text").
    """
    from panelyze.gui_classes.ProgressPanel import report_progress

    report_progress(device=get_device_name(model.device))


def gpu_works(index):
    """
    Whether PyTorch can run on GPU "index". On a chip it has no code for, even adding 1 fails ("invalid kernel file").
    """
    try:
        (torch.ones(1, device=f"cuda:{index}") + 1).item()
        return True
    except RuntimeError:
        return False


# Pages to Panels' stages, shown in the Status view (see "ProgressPanel.get_stages_text"). The text stages are Images to Video's too (see VideoCreatorFromImages.py).
FINDING_PANELS_STAGE = "Finding the panels"
SAVING_PANELS_STAGE = "Saving the panels"
FINDING_TEXT_STAGE = "Finding the text"
READING_TEXT_STAGE = "Reading the text"


def load_magi_config(config_file_name):
    from magi_model.configuration_magiv2 import Magiv2Config

    return Magiv2Config.from_json_file(
        os.path.join(MAGI_MODEL_DIRECTORY, config_file_name)
    )


def load_full_magi_model():
    """
    The whole Magi model (2.06 GB), including the part that reads the text. Downloaded from Hugging Face the first time.
    """
    from huggingface_hub import try_to_load_from_cache
    from magi_model.modelling_magiv2 import Magiv2Model

    from panelyze.gui_classes.ProgressPanel import (
        DOWNLOAD_ONCE_DETAIL,
        show_extra_stage,
    )
    from panelyze.storage import MAGI_DOWNLOAD_BYTES, get_hugging_face_cache
    from panelyze.utils import check_free_space, report_folder_download

    is_downloaded = isinstance(
        try_to_load_from_cache(
            "ragavsachdeva/magiv2",
            "pytorch_model.bin",
            revision=MAGI_MODEL_REVISION,
            cache_dir=get_hugging_face_cache(),
        ),
        str,
    )
    # Hugging Face downloads it with its own code, so its progress in the Status view comes from watching its folder grow.
    magi_cache_folder = os.path.join(
        get_hugging_face_cache(), "models--ragavsachdeva--magiv2"
    )
    if not is_downloaded:
        check_free_space(
            get_hugging_face_cache(), MAGI_DOWNLOAD_BYTES, "the Magi model"
        )
    try:
        with (
            contextlib.nullcontext()
            if is_downloaded
            else show_extra_stage(
                "Downloading Magi (full model, one time only)", DOWNLOAD_ONCE_DETAIL
            ),
            report_folder_download(
                "the Magi model", magi_cache_folder, MAGI_DOWNLOAD_BYTES
            ),
        ):
            # "cast": with some transformers versions, the type checker thinks it can return a tuple (it only does with "output_loading_info").
            model = cast(
                Magiv2Model,
                Magiv2Model.from_pretrained(
                    "ragavsachdeva/magiv2",
                    revision=MAGI_MODEL_REVISION,
                    config=load_magi_config("full_config.json"),
                ),
            )
    except OSError as error:
        raise OSError(
            f"Couldn't download the Magi AI model (check your internet connection): {error}. It comes from {MAGI_MODEL_PAGE_URL}"
        ) from error
    return model.eval()


def build_panels_model_file():
    """
    Save just the panel-finding parts of the full Magi model into "PANELS_MODEL_FILE" (88 MB, half precision). The Mac app build bundles this file. When running from source, it's built automatically the first time it's needed.
    """
    from safetensors.torch import save_file

    print(
        f"Building the small panels-only Magi model (one time only, from the full model at {MAGI_MODEL_PAGE_URL})."
    )
    full_model = load_full_magi_model()
    panels_model_weights = {
        name: (weights.half() if weights.is_floating_point() else weights).contiguous()
        for name, weights in full_model.state_dict().items()
        if name.startswith(PANELS_MODEL_PARTS)
    }
    # Write to a temporary file first, so quitting halfway can't leave a broken model file behind.
    save_file(panels_model_weights, PANELS_MODEL_FILE + ".tmp")
    os.replace(PANELS_MODEL_FILE + ".tmp", PANELS_MODEL_FILE)


def load_panels_magi_model(rebuild_if_incomplete=True):
    """
    The small panels-only Magi model. When running from source, a file from an older version of Panelyze, without all of "PANELS_MODEL_PARTS", is built again (the packaged app's own file can't be).
    """
    from safetensors.torch import load_file
    from magi_model.modelling_magiv2 import Magiv2Model
    from panelyze.utils import is_running_as_packaged_app

    if not os.path.exists(PANELS_MODEL_FILE):
        build_panels_model_file()

    model = Magiv2Model(load_magi_config("panels_config.json"))
    weights = {
        name: weights.float() for name, weights in load_file(PANELS_MODEL_FILE).items()
    }
    # "strict=False" because the small model leaves out the parts Pages to Panels doesn't use (text reading, characters, etc.). But every panel-finding part must be there, or the panels would be garbage.
    missing_weights = model.load_state_dict(weights, strict=False).missing_keys
    missing_panel_weights = [
        name for name in missing_weights if name.startswith(PANELS_MODEL_PARTS)
    ]
    if (
        missing_panel_weights
        and rebuild_if_incomplete
        and not is_running_as_packaged_app()
    ):
        print("The panels model file is from an older version of Panelyze.")
        build_panels_model_file()
        return load_panels_magi_model(rebuild_if_incomplete=False)
    if missing_panel_weights:
        raise RuntimeError(
            f"The panels model file is incomplete ({len(missing_panel_weights)} parts missing). Delete {PANELS_MODEL_FILE} and try again to rebuild it."
        )

    return model.eval()


def get_mirrored_boxes(boxes, page_width):
    """
    Flip boxes ([x1, y1, x2, y2]) horizontally, as if the page were seen in a mirror.
    """
    return [[page_width - x2, y1, page_width - x1, y2] for x1, y1, x2, y2 in boxes]


def reorder_page_result_left_to_right(page_result, page_width):
    """
    Magi always puts panels and text in manga reading order (right to left). For comics (left to right), sort the mirrored boxes with Magi's own sorting, so its rules (rows, overlapping panels, etc.) work the same way, just from the other side.
    """
    from magi_model.utils import sort_panels, sort_text_boxes_in_reading_order

    page_result = dict(page_result)
    panels = list(page_result.get("panels") or [])

    if panels:
        panel_order = sort_panels(get_mirrored_boxes(panels, page_width))
        panels = [panels[index] for index in panel_order]
        page_result["panels"] = panels

    texts = list(page_result.get("texts") or [])

    if texts:
        text_order = sort_text_boxes_in_reading_order(
            get_mirrored_boxes(texts, page_width),
            get_mirrored_boxes(panels, page_width),
        )
        # The text, what it says, whether it's dialogue, and its speaker and tail all have to stay together.
        for key in ("texts", "ocr", "is_essential_text", "speakers", "tails"):
            values = page_result.get(key)
            if values is not None and len(values) == len(texts):
                page_result[key] = [values[index] for index in text_order]

    return page_result


def get_panel_crop_box(bbox, page):
    """
    The part of the page a panel is cut from: the panel's box in whole pixels, kept inside the page. "None" if nothing is left of it (the panel is then skipped).
    """
    page_height, page_width = page.shape[:2]
    x_min, y_min, x_max, y_max = map(int, bbox)

    x_min = max(0, min(x_min, page_width))
    y_min = max(0, min(y_min, page_height))
    x_max = max(0, min(x_max, page_width))
    y_max = max(0, min(y_max, page_height))

    if x_max <= x_min or y_max <= y_min:
        return None

    return [x_min, y_min, x_max, y_max]


def get_overlap_area(box, other_box):
    width = min(box[2], other_box[2]) - max(box[0], other_box[0])
    height = min(box[3], other_box[3]) - max(box[1], other_box[1])
    return max(0, width) * max(0, height)


def get_box_area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def get_box_width(box):
    return max(0, box[2] - box[0])


def get_panel_reading_order(panels, reading_direction):
    """
    The indices of "panels" (in manga order, as Magi sorts them) in the order they're read in "reading_direction".
    """
    from magi_model.utils import sort_panels

    if reading_direction == "4koma":
        return get_four_koma_panel_order(panels)

    if reading_direction == "ltr" and panels:
        # Mirrored, like "reorder_page_result_left_to_right". Any width works, since only the order matters.
        return list(
            sort_panels(get_mirrored_boxes(panels, max(panel[2] for panel in panels)))
        )

    return list(range(len(panels)))


def get_grown_panels(
    panels,
    texts,
    characters,
    character_growth_limit: float | None = PANEL_GROWTH_LIMIT,
    reading_direction="rtl",
):
    """
    Magi's panel boxes follow the panel borders, so speech bubbles and characters drawn over a border get cut. Each panel grows to fit the text and characters that are its own (they overlap it the most) but stick out of it.
    It doesn't grow when that would take more than "PANEL_GROWTH_LIMIT" of another panel, so a crop never pulls in the next panel and its dialogue. This also skips Japanese captions in the page margin, which Magi finds as text too.
    Dialogue split between panels is always shown whole in one of them, though, because the reader needs the words (see "grow_to_fit").
    "character_growth_limit=None" always fits the whole character ("Show full characters" on a webtoon; a manga page does it at the end, see "show_lost_content").
    Growing for a character never cuts text, and within the limit never takes another panel's text (see "get_growth_keeping_text_whole").
    """
    grown_panels = [list(panel) for panel in panels]
    position_in_reading_order = {
        index: position
        for position, index in enumerate(
            get_panel_reading_order(panels, reading_direction)
        )
    }

    def get_share_taken_of_another_panel(index, grown_panel):
        """
        The most of any other panel that growing panel "index" to "grown_panel" would take (0 to 1).
        """
        return max(
            (
                (
                    get_overlap_area(grown_panel, other)
                    - get_overlap_area(grown_panels[index], other)
                )
                / get_box_area(other)
                for other_index, other in enumerate(panels)
                if other_index != index and get_box_area(other) > 0
            ),
            default=0,
        )

    def get_panel_of_text(text):
        overlaps = [get_overlap_area(panel, text) for panel in grown_panels]
        return overlaps.index(max(overlaps)) if overlaps and max(overlaps) > 0 else None

    def get_growth_keeping_text_whole(index, grown_panel):
        """
        A panel growing to fit a character never cuts text: text it reaches is fitted whole too. Within the growth limit it also never takes another panel's text: if it reaches some, even whole, it doesn't grow ("None"). With "Show full characters" (no limit) it does, so the whole character is shown even if another panel's lines are shown again.
        """
        while True:
            reached = [
                text
                for text in texts
                if get_overlap_area(grown_panel, text)
                > get_overlap_area(grown_panels[index], text)
            ]
            if character_growth_limit is not None and any(
                get_panel_of_text(text) not in (None, index) for text in reached
            ):
                return None
            cut = [
                text for text in reached if get_share_inside(text, grown_panel) < 0.999
            ]
            if not cut:
                return grown_panel
            for text in cut:
                with_margin = get_box_with_margin(text)
                grown_panel = [
                    min(grown_panel[0], with_margin[0]),
                    min(grown_panel[1], with_margin[1]),
                    max(grown_panel[2], with_margin[2]),
                    max(grown_panel[3], with_margin[3]),
                ]

    def grow_to_fit(
        box, margin, min_share, limit, always_show_whole=False, keep_text_whole=False
    ):
        overlaps = [get_overlap_area(panel, box) for panel in grown_panels]
        box_area = get_box_area(box)

        # Not in any panel, mostly outside of them, or already all inside one.
        if (
            not overlaps
            or max(overlaps) == 0
            or max(overlaps) < min_share * box_area
            or max(overlaps) >= 0.999 * box_area
        ):
            return

        # The panels it's in, in reading order.
        panels_it_is_in = sorted(
            (index for index, overlap in enumerate(overlaps) if overlap > 0),
            key=lambda index: position_in_reading_order[index],
        )
        # Its own panel (the one it overlaps the most) first. Text can also go in the other panels it's in.
        indices = sorted(panels_it_is_in, key=lambda index: -overlaps[index])
        if not always_show_whole:
            indices = indices[:1]

        grown = {
            index: [
                min(grown_panels[index][0], box[0] - margin),
                min(grown_panels[index][1], box[1] - margin),
                max(grown_panels[index][2], box[2] + margin),
                max(grown_panels[index][3], box[3] + margin),
            ]
            for index in indices
        }
        if keep_text_whole:
            grown = {
                index: kept
                for index, grown_panel in grown.items()
                if (kept := get_growth_keeping_text_whole(index, grown_panel))
            }
            indices = [index for index in indices if index in grown]
            if not indices:
                return
        share_taken = {
            index: get_share_taken_of_another_panel(index, grown[index])
            for index in indices
        }

        if limit is None or share_taken[indices[0]] <= limit:
            grown_panels[indices[0]] = grown[indices[0]]
            return

        # A bubble split between two panels that its own panel can't fit within the limit: the first of the two in reading order shows it anyway, so the reader sees the whole line the first time they reach it. Text mostly outside the panels (like a caption in the page margin), or running across 3 or more panels (like a chapter title down the side of the page), isn't dialogue the reader needs.
        if (
            always_show_whole
            and len(panels_it_is_in) == 2
            and sum(overlaps) >= SPLIT_TEXT_MIN_INSIDE * box_area
        ):
            grown_panels[panels_it_is_in[0]] = grown[panels_it_is_in[0]]
            return

        # Otherwise, another panel it's in can fit it, within the limit.
        for index in indices[1:]:
            if share_taken[index] <= limit:
                grown_panels[index] = grown[index]
                return

    for text in texts:
        grow_to_fit(text, TEXT_MARGIN, 0, PANEL_GROWTH_LIMIT, always_show_whole=True)

    for character in characters:
        grow_to_fit(
            character,
            0,
            CHARACTER_MIN_SHARE,
            character_growth_limit,
            keep_text_whole=True,
        )

    return grown_panels


def get_share_inside(box, other_box):
    """
    How much of "box" is inside "other_box" (0 to 1).
    """
    return get_overlap_area(box, other_box) / (get_box_area(box) or 1)


def get_share_covered(box, panels):
    """
    How much of "box" is inside any of "panels" together (0 to 1), counting the parts where they overlap once.
    """
    from shapely.geometry import box as shape
    from shapely.ops import unary_union

    if not panels:
        return 0
    covered = unary_union([shape(*panel) for panel in panels])
    return covered.intersection(shape(*box)).area / (get_box_area(box) or 1)


def get_box_with_margin(box, margin=TEXT_MARGIN):
    return [box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin]


def get_box_without(box, region, texts_to_keep, texts):
    """
    "box" with one edge moved so it no longer overlaps "region": the move that keeps the most of it. "None" if every move would leave out part of "texts_to_keep", cut through one of "texts", or leave less than half of "box".
    """
    x0, y0, x1, y1 = box
    moves = [
        [x0, y0, x1, min(y1, region[1])],
        [x0, max(y0, region[3]), x1, y1],
        [x0, y0, min(x1, region[0]), y1],
        [max(x0, region[2]), y0, x1, y1],
    ]
    allowed = [
        moved
        for moved in moves
        if get_box_area(moved) >= get_box_area(box) / 2
        and all(get_share_inside(text, moved) >= 0.999 for text in texts_to_keep)
        and not any(0.001 < get_share_inside(text, moved) < 0.999 for text in texts)
    ]
    return max(allowed, key=get_box_area, default=None)


def bring_back_lost_panels(panels, dropped, texts, is_dialogue):
    """
    Magi leaves out a panel when more than half of it is inside panels it already kept. That's how it skips a panel found twice, but a character drawn across two panels makes a real panel overlap that much too (Shachou ch. 1 page 4: the boss, with 2 lines nobody would see). "dropped" is the boxes it left out (scoring at least "PANEL_DETECTION_THRESHOLD"), best score first. A dropped box comes back when:
    - It holds dialogue that's in no kept panel ("lost" lines), and isn't around several kept panels and mostly inside them ("LOST_LINE_BOX_MAX_COVERED"). Of the boxes that hold one, the one least inside the kept panels comes back (a box found twice holds more of them).
    - Or enough of it is in no panel ("LOST_ART_MIN_SHARE"), and it isn't several panels together or mostly one of them.
    A panel that comes back is trimmed so it doesn't show the kept panels' dialogue. Where a kept panel reaches into it, the overlap is cut from whichever of the two keeps more of itself, if that cuts no dialogue. Only dialogue counts: other text, like a sign, is part of the art. Each trim keeps at least half of the panel as it is then (the boss panel needs two: Magi's box held other panels' lines on two sides).
    Returns the kept panels with the ones brought back after them, and how many came back.
    """
    panels = [list(panel) for panel in panels]
    kept_count = len(panels)
    candidates = [list(box) for box in dropped if get_box_area(box) > 0]
    texts = [list(text) for text, dialogue in zip(texts, is_dialogue) if dialogue]

    def get_lost_texts():
        return [
            text
            for text in texts
            if all(get_share_inside(text, panel) < 0.5 for panel in panels)
        ]

    def get_texts_in_no_panel(box):
        return [
            text
            for text in texts
            if get_share_inside(text, box) >= 0.5
            and all(get_share_inside(text, panel) < 0.5 for panel in panels)
        ]

    def bring_back(candidate):
        candidates.remove(candidate)
        own_texts = get_texts_in_no_panel(candidate)
        # The other panels' text, with room for its outline, is trimmed off the panel coming back.
        for text in texts:
            if text in own_texts or get_overlap_area(text, candidate) == 0:
                continue
            if any(get_share_inside(text, panel) >= 0.5 for panel in panels):
                trimmed = get_box_without(
                    candidate, get_box_with_margin(text), own_texts, texts
                )
                if trimmed:
                    candidate = trimmed
        # Where a kept panel reaches into it, cut the overlap from whichever keeps more of itself.
        for index, panel in enumerate(panels):
            overlap = [
                max(panel[0], candidate[0]),
                max(panel[1], candidate[1]),
                min(panel[2], candidate[2]),
                min(panel[3], candidate[3]),
            ]
            if get_box_area(overlap) == 0:
                continue
            panel_texts = [
                text for text in texts if get_share_inside(text, panel) >= 0.5
            ]
            options = [
                (
                    get_box_without(panel, overlap, panel_texts, texts),
                    index,
                ),
                (
                    get_box_without(candidate, overlap, own_texts, texts),
                    None,
                ),
            ]
            options = [
                (trimmed, which, get_box_area(trimmed) / get_box_area(original))
                for (trimmed, which), original in zip(options, (panel, candidate))
                if trimmed
            ]
            if options:
                trimmed, which, _ = max(options, key=lambda option: option[2])
                if which is None:
                    candidate = trimmed
                else:
                    panels[which] = trimmed
        panels.append(candidate)

    def holds_several_panels(candidate):
        return sum(get_share_inside(panel, candidate) >= 0.5 for panel in panels) >= 2

    # Lost lines first. Not in a box around several kept panels and mostly inside them (a panel found twice, 92% covered on Trigun ch. 2 page 21): the last step finds a better one (see "show_lost_content"). A box mostly in no panel is a real one, cut down to it below (Ouran ch. 2 page 33: 53% covered).
    while lost_texts := get_lost_texts():
        holding = [
            candidate
            for candidate in candidates
            if any(get_share_inside(text, candidate) >= 0.5 for text in lost_texts)
            and not (
                holds_several_panels(candidate)
                and get_share_covered(candidate, panels) >= LOST_LINE_BOX_MAX_COVERED
            )
        ]
        if not holding:
            break
        bring_back(
            min(holding, key=lambda candidate: get_share_covered(candidate, panels))
        )

    # Then lost art, best score first.
    for candidate in list(candidates):
        is_lost_art = 1 - get_share_covered(candidate, panels) >= LOST_ART_MIN_SHARE
        # Several panels together, or mostly one of them: a panel found twice. A small panel inside it (an inset) doesn't count.
        panels_inside = [
            panel for panel in panels if get_share_inside(panel, candidate) >= 0.5
        ]
        is_found_twice = holds_several_panels(candidate) or any(
            get_share_inside(candidate, panel) >= 0.5 for panel in panels_inside
        )
        if is_lost_art and not is_found_twice:
            bring_back(candidate)

    return panels, len(panels) - kept_count


def get_text_problems(panels, texts):
    """
    For each text box, with the panel images ("panels", as cut from the page) in reading order: "lost" (less than half of it in any image), "cut" (in one, but not whole in any), "twice" (in 2 images that aren't next to each other, or in 3 or more), or "" (fine). A line in 2 images next to each other is fine: the voice doesn't say it again (see "remove_lines_said_in_the_image_before").
    """
    problems = []
    for text in texts:
        shares = [get_share_inside(text, panel) for panel in panels]
        inside = [index for index, share in enumerate(shares) if share >= 0.5]
        if not inside:
            problems.append("lost")
        elif max(shares) < 0.95:
            problems.append("cut")
        elif len(inside) > 2 or (len(inside) == 2 and inside[1] - inside[0] > 1):
            problems.append("twice")
        else:
            problems.append("")
    return problems


def get_text_home(text, panels, is_full_character=None, line_panels=()):
    """
    The image a line stays in with "Hide repeated text": of the images that show it whole, the first in reading order not made for "Show full characters" ("is_full_character", one flag per image), so it's read in its own panel, not in the image of a character drawn across panels, and where the reader first meets it. Only if no other image shows it whole, the first of those. A line given a panel by "show_lost_content" ("line_panels": its box and the panel's, see "get_line_panels") is read in the image holding that panel: its speaker's, or the one it was read in before another panel grew to show a character whole. None if no image shows it whole (then it's never hidden: spec 49's rule).
    """
    whole = [
        i for i, panel in enumerate(panels) if get_share_inside(text, panel) >= 0.95
    ]
    own_panels = [i for i in whole if not (is_full_character and is_full_character[i])]
    choices = own_panels or whole
    for line, panel in line_panels:
        # The same line: the voice's boxes are from Magi's full model, a little different from the panels'.
        if min(get_share_inside(text, line), get_share_inside(line, text)) >= 0.5:
            # The image most like that panel, of all that show the line whole (a character's own image too): it's the same one, or it grew since (and another image may have grown over it too). The last given wins: it's the newest.
            matches = {
                i: min(
                    get_share_inside(panel, panels[i]),
                    get_share_inside(panels[i], panel),
                )
                for i in whole
                if get_share_inside(panel, panels[i]) >= 0.95
            }
            if matches:
                choices = [max(matches, key=lambda i: matches[i])]
    return choices[0] if choices else None


def get_line_panels(page_result):
    """
    The lines "show_lost_content" gave a panel to, with that panel's box: those its speaker's panel grew to hold ("speaker_lines"), and those kept where they were read when another panel grew for a character ("kept_lines").
    """
    return [
        *(page_result.get("speaker_lines") or ()),
        *(page_result.get("kept_lines") or ()),
    ]


def is_speaker_in(speaker, tail, panel):
    """
    Whether most of a line's speaker and most of its bubble's tail are inside "panel". Only both together count: Magi's guess of the speaker alone is wrong more often.
    """
    return (
        get_share_inside(speaker, panel) >= 0.5 and get_share_inside(tail, panel) >= 0.5
    )


def get_hidden_texts(panels, texts, is_full_character=None, line_panels=()):
    """
    "Hide repeated text" (spec 64): for each panel image ("panels", as cut from the page), the lines ("texts", dialogue) to blank out in it: every line that reaches into it, cut or whole, but stays in another image (see "get_text_home"). Not one that overlaps a line the image keeps (Magi can find the same words in a short box and a longer one): erasing it would erase those words too.
    """
    homes = [
        get_text_home(text, panels, is_full_character, line_panels) for text in texts
    ]
    hidden = []
    for index, panel in enumerate(panels):
        kept = [text for text, home in zip(texts, homes) if home in (index, None)]
        hidden.append(
            [
                text
                for text, home in zip(texts, homes)
                if home not in (index, None)
                and get_overlap_area(text, panel) > 0
                and not any(get_overlap_area(text, other) > 0 for other in kept)
            ]
        )
    return hidden


def get_page_with_texts_blanked(page, boxes, all_texts):
    """
    A copy of "page" with the lines in "boxes" blanked out, the way Translate erases text: in a speech bubble, the letters are filled with the bubble's own paper color and its outline stays; on one flat color (a caption box), the box is filled with it. Text on the art is left as it is (painting it over would make up art). Returns the page and how many lines were left.
    """
    from PIL import ImageDraw

    from panelyze.translate import (
        erase_in_bubble,
        get_bubble,
        get_flat_color,
        get_light_areas,
    )

    def as_ints(box):
        return tuple(int(round(value)) for value in box)

    image = Image.fromarray(page)
    light_areas = get_light_areas(image)
    labels, sizes = light_areas

    def find_bubble(box):
        bubble = get_bubble(light_areas, box)
        if bubble is not None:
            return bubble
        # A caption box drawn tight around its text (Girls' Last Tour ch. 2 page 1): the ring around Magi's box touches the box's border, so the paper between the letters is the bubble. Only a light area not much bigger than the text box: a white shirt or sky behind text on the art is bigger, and stays as it is.
        inside = labels[max(0, box[1]) : box[3], max(0, box[0]) : box[2]]
        if inside.size == 0:
            return None
        paper = numpy.bincount(inside.ravel()).argmax()
        if (
            paper == 0
            or (inside == paper).mean() < 0.4
            or sizes[paper] > 3 * inside.size
        ):
            return None
        return int(paper)

    all_texts = [as_ints(text) for text in all_texts]
    bubbles = [find_bubble(text) for text in all_texts]
    left = 0
    for box in map(as_ints, boxes):
        bubble = find_bubble(box)
        if bubble is not None:
            in_bubble = [
                text for text, other in zip(all_texts, bubbles) if other == bubble
            ]
            before = numpy.asarray(image).copy()
            erase_in_bubble(
                image,
                light_areas,
                bubble,
                box,
                in_bubble if box in in_bubble else [box],
            )
            # Letters stay near their box. Erasing that reaches much further took a light texture for a bubble (Shachou ch. 4 page 2: "READ 7:22" on a phone screen's screentone, whose dots were erased as letters), so it's undone and the line left as it is.
            rows, columns = numpy.nonzero((numpy.asarray(image) != before).any(axis=2))
            reach = max(box[2] - box[0], box[3] - box[1]) // 2
            if len(rows) and (
                columns.min() < box[0] - reach
                or columns.max() >= box[2] + reach
                or rows.min() < box[1] - reach
                or rows.max() >= box[3] + reach
            ):
                image.paste(Image.fromarray(before))
                left += 1
            continue
        color = get_flat_color(numpy.asarray(image), box)
        if color is None:
            left += 1
            continue
        ImageDraw.Draw(image).rectangle(
            (box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1), fill=color
        )
    return numpy.asarray(image), left


def get_gap(box, other_box):
    """
    How far apart two boxes are (0 if they touch or overlap).
    """
    dx = max(0, box[0] - other_box[2], other_box[0] - box[2])
    dy = max(0, box[1] - other_box[3], other_box[1] - box[3])
    return (dx**2 + dy**2) ** 0.5


def show_lost_content(
    page_result,
    page,
    reading_direction="rtl",
    skip_side_text=False,
    full_characters=False,
    bubbles_with_speaker=False,
):
    """
    The last step for a manga page: every dialogue line and every character in no panel image still gets shown, even if that shows something twice (the user's call, spec 49). Each line not whole in any image, and each character less than half shown by the images together (not specks: "LOST_CHARACTER_MIN_SIZE"), in turn:
    - The smallest box Magi barely saw as a panel ("maybe_panels", scoring at least "LOST_PANEL_MIN_SCORE") that holds it, cuts no line once widened to hold the lines it cuts, and is mostly in no image yet is added as an image.
    - Else an image grows to hold it (see "grow_an_image": the nearest one that can).
    - Else it gets its own image.
    Then a title (text right above an image: "TITLE_MAX_GAP") is shown by growing that image.
    Then any drawing that no image shows ("get_drawing_in_no_image"), in a box Magi barely saw (like the bottom of a tall panel where the art fades) or in a character (any part of it, feet too), is shown the same way: an image grows to hold the missing part (by at most "LOST_DRAWING_MAX_GROWTH" of its size), or else the missing part is added (wide enough for any text it would cut), unless it would show a line again that's already shown.
    With "bubbles_with_speaker" ("Keep speech bubbles with their speaker"), an image that shows a line's speaker but cuts the line grows to hold it.
    Last, with "full_characters" ("Show full characters"), each character not whole in one image makes a panel grow to show it whole (one it's mostly in, or one its own image would mostly repeat or hold whole), or joins someone else's own image it would mostly repeat, or else gets an image of its own. Lines are still read where they were ("kept_lines").
    A page where Magi found no panel at all but has lines or characters (a cover, an afterword) is shown whole instead. A character drawn across panels (like someone standing across every row) is shown in pieces, so it isn't added again: showing it whole is what "Show full characters" is for. Boxes are counted only inside the page, as the images are cut. A new image goes in reading order, and the others keep theirs. Returns the page's result with the new panels, and how many lines, characters and drawings were shown.
    """
    from magi_model.utils import sort_panels

    panels = [list(panel) for panel in page_result["panels"]]
    page_width = page.shape[1]
    flags = page_result.get("is_essential_text") or []
    lines = get_boxes_on_page(
        [
            text
            for text, dialogue in zip(page_result.get("texts") or [], flags)
            if dialogue
        ],
        page,
    )
    characters = [
        character
        for character in get_boxes_on_page(page_result.get("characters") or [], page)
        if min(character[2] - character[0], character[3] - character[1])
        >= LOST_CHARACTER_MIN_SIZE * page_width
    ]

    def get_images():
        return [get_panel_crop_box(panel, page) or [0, 0, 0, 0] for panel in panels]

    def cuts_a_line(box):
        return any(0.05 < get_share_inside(line, box) < 0.95 for line in lines)

    def is_shown(item, is_line, images):
        if is_line:
            return any(get_share_inside(item, image) >= 0.95 for image in images)
        return get_share_covered(item, images) >= 0.5

    def add(new_panel):
        # Placed before the panel that comes right after it when all of them are sorted again. On a page where Magi's order and a new sort differ, it still goes next to a neighbor.
        boxes = [*panels, new_panel]
        if reading_direction in ("ltr", "4koma"):
            order = get_panel_reading_order(boxes, reading_direction)
        else:
            order = list(sort_panels(boxes))
        after = order[order.index(len(panels)) + 1 :]
        panels.insert(after[0] if after else len(panels), new_panel)

    def grow_an_image(
        item,
        margin=0,
        max_growth=None,
        only=None,
        moves_a_line=None,
        may_cut=False,
        may_take=PANEL_GROWTH_LIMIT,
    ):
        """
        Grows the nearest image that can hold "item" whole: the images are tried nearest first, and the first one whose growth takes at most "may_take" ("PANEL_GROWTH_LIMIT") of every other image and cuts no line it didn't already cut grows. With "max_growth", an image may also grow by at most that share of its own size; with "only", only those images are tried; with "moves_a_line", none may grow to "grown" when "moves_a_line(images, grown images)"; with "may_cut", it may cut another image's line. False if none can.
        """
        images = get_images()
        candidates = [
            i
            for i, image in enumerate(images)
            if get_box_area(image) > 0 and (only is None or i in only)
        ]
        for nearest in sorted(candidates, key=lambda i: get_gap(images[i], item)):
            grown = [
                min(images[nearest][0], item[0] - margin),
                min(images[nearest][1], item[1] - margin),
                max(images[nearest][2], item[2] + margin),
                max(images[nearest][3], item[3] + margin),
            ]
            takes_too_much = any(
                (
                    get_overlap_area(grown, image)
                    - get_overlap_area(images[nearest], image)
                )
                / get_box_area(image)
                > may_take
                for i, image in enumerate(images)
                if i != nearest and get_box_area(image) > 0
            )
            grows_too_much = max_growth is not None and get_box_area(grown) > (
                1 + max_growth
            ) * get_box_area(images[nearest])
            # A line the image already cut doesn't count: growing doesn't make it worse.
            cuts_a_new_line = not may_cut and any(
                0.05 < get_share_inside(line, grown) < 0.95
                and not 0.05 < get_share_inside(line, images[nearest]) < 0.95
                for line in lines
            )
            if (
                not takes_too_much
                and not grows_too_much
                and not cuts_a_new_line
                and not (
                    moves_a_line
                    and moves_a_line(
                        images, images[:nearest] + [grown] + images[nearest + 1 :]
                    )
                )
            ):
                panels[nearest] = grown
                return True
        return False

    maybe_panels = get_boxes_on_page(page_result.get("maybe_panels") or [], page)
    shown = [0, 0, 0]
    # A page where Magi found no panel (a cover, an afterword) is shown whole, not one small image per line.
    if not panels and (lines or characters):
        panels.append([0, 0, page.shape[1], page.shape[0]])
        shown = [len(lines), len(characters), 0]
    # "Skip text outside panels": in some series, the side margins are full of notes and blurbs (Tonikaku Kawaii, Yotsuba to!). Magi's images of them are dropped, and a lost line there isn't shown. A bubble between or beside panels still is, and so is a title.
    if skip_side_text:
        panels = [
            panel
            for panel in panels
            if not (
                get_box_width(panel) < SIDE_TEXT_MAX_WIDTH * page_width
                and is_beside(panel, panels, page_width)
            )
        ]
    items = [
        (line, True)
        for line in lines
        if not (skip_side_text and is_beside(line, panels, page_width))
    ] + [
        (c, False)
        for c in characters
        if not (skip_side_text and is_beside(c, panels, page_width))
    ]
    for item, is_line in items:
        images = get_images()
        if is_shown(item, is_line, images):
            continue
        shown[0 if is_line else 1] += 1

        # A box that cuts a line is widened to hold it (Trigun ch. 2 page 21's small panel cut a bubble by a few pixels).
        barely_seen = [
            box
            for box in (get_box_holding(box, lines) for box in maybe_panels)
            if is_shown(item, is_line, [box])
            and get_share_covered(box, images) < 0.5
            and not cuts_a_line(box)
        ]
        if barely_seen:
            add(min(barely_seen, key=get_box_area))
        elif grow_an_image(item, TEXT_MARGIN if is_line else 0):
            pass
        elif is_line:
            # Room for the speech bubble around the line.
            margin_x = LOST_LINE_MARGIN * (item[2] - item[0])
            margin_y = LOST_LINE_MARGIN * (item[3] - item[1])
            add(
                [
                    item[0] - margin_x,
                    item[1] - margin_y,
                    item[2] + margin_x,
                    item[3] + margin_y,
                ]
            )
        else:
            add(get_box_with_margin(item))

    # A title: text in no image (dialogue only with "Skip text outside panels", else already shown), right above an image (within "TITLE_MAX_GAP" of the page's height, over its width), like the strip titles of Tomo-chan wa Onnanoko or Death Fate's "page 2 Power". The image below grows to hold it. Side notes and page numbers aren't above an image, so they stay out.
    for text in page_result.get("texts") or []:
        text = get_panel_crop_box(text, page)
        images = get_images()
        if text is None or any(
            get_share_inside(text, image) >= 0.95 for image in images
        ):
            continue
        middle = (text[0] + text[2]) / 2
        below = [
            index
            for index, image in enumerate(images)
            if image[0] <= middle <= image[2]
            and -0.01 <= (image[1] - text[3]) / page.shape[0] <= TITLE_MAX_GAP
        ]
        if below:
            grow_an_image(text, TEXT_MARGIN, only=below)

    # Drawing in a box Magi barely saw as a panel, or in a character, that no image shows (like the bottom of a tall panel where the art fades, or a face's mouth in the gap between two images: Ouran ch. 2 page 33). Only the missing part is shown, not Magi's whole box, which often spans several panels.
    # A character's box counts a smaller missing share: in a tall box, a missing mouth and chin is only 5% of it (Kamisama Hajimemashita ch. 2 page 18's man).
    boxes = [(box, LOST_DRAWING_MIN_SHARE) for box in maybe_panels] + [
        (box, LOST_CHARACTER_DRAWING_MIN_SHARE)
        for box in characters
        if not (skip_side_text and is_beside(box, panels, page_width))
    ]
    for box, min_share in boxes:
        missing = get_drawing_in_no_image(box, get_images(), page, min_share)
        # Side text is drawing too: with "Skip text outside panels", the side margins are left out.
        if missing is None or (
            skip_side_text and is_beside(missing, panels, page_width)
        ):
            continue
        already_shown = [line for line in lines if is_shown(line, True, get_images())]
        if grow_an_image(missing, max_growth=LOST_DRAWING_MAX_GROWTH):
            shown[2] += 1
            continue
        # Else its own image, wide enough for any text it would cut (like the credits on Shimeji Simulation ch. 2 page 10), unless that would show a line again that's already shown.
        missing = get_box_holding(
            missing, get_boxes_on_page(page_result.get("texts") or [], page)
        )
        if not any(get_share_inside(line, missing) > 0.05 for line in already_shown):
            add(missing)
            shown[2] += 1

    # Each line its speaker's panel grew to hold, and each line kept where it was read when another panel grew for a character, with its panel's box ("get_line_panels").
    speaker_lines, kept_lines = [], []
    full_character_images = []

    def get_homes(images):
        own = [panel in full_character_images for panel in panels]
        return [
            get_text_home(line, images, own, speaker_lines + kept_lines)
            for line in lines
        ]

    def moves_another_line(images, grown, item=None):
        """
        Whether a line other than "item" would be read in another image ("get_text_home").
        """
        return any(
            before != after and line != item
            for line, before, after in zip(lines, get_homes(images), get_homes(grown))
        )

    def grow_for_character(character, **options):
        """
        "grow_an_image" for a character: every line is still read in the image it was read in before (the grown one only shows it again, and "Hide repeated text" blanks it there).
        """
        images = get_images()
        homes = get_homes(images)
        if not grow_an_image(character, may_cut=True, **options):
            return False
        grown = get_images()
        for line, before, after in zip(lines, homes, get_homes(grown)):
            if before is not None and after != before:
                kept_lines.append((line, grown[before]))
        return True

    # "Keep speech bubbles with their speaker": a bubble cut by the panel of the one who says it (Magi's speaker and tail both in that panel) makes that panel grow to hold it whole, if it can as any image grows and no other line is then read in another image (Shachou ch. 19 page 5: the boss's "Oddly enough…" sits mostly over Ishizumi's panel). "Hide repeated text" then keeps it there.
    if bubbles_with_speaker:
        texts = page_result.get("texts") or []
        for boxes in zip(
            texts,
            page_result.get("speakers") or [None] * len(texts),
            page_result.get("tails") or [None] * len(texts),
            flags,
        ):
            text, speaker, tail = (
                box is not None and get_panel_crop_box(box, page) for box in boxes[:3]
            )
            if not (boxes[3] and text and speaker and tail):
                continue
            images = get_images()
            own = [
                i for i in range(len(images)) if is_speaker_in(speaker, tail, images[i])
            ]
            shares = [get_share_inside(text, images[i]) for i in own]
            # Whole in an image with its speaker already: nothing to do, even if an earlier image cuts it (Sasayaku You ni Koi wo Utau ch. 57 page 1: "No, no!!" belongs to the last panel, not the tall first one beside it).
            if not own or shares[0] == 0 or max(shares) >= 0.95:
                continue
            # With a little space around the words, or just the words if that's too much.
            if any(
                grow_an_image(
                    text,
                    margin,
                    only=own[:1],
                    moves_a_line=functools.partial(moves_another_line, item=text),
                )
                for margin in (TEXT_MARGIN, 0)
            ):
                speaker_lines.append((text, get_images()[own[0]]))

    # "Show full characters": each character not whole in one image is shown whole, by a panel that grows or else in an image of its own (wide enough for any text it would cut). Done last, and every line is still read where it was ("kept_lines").
    if full_characters:
        texts_on_page = get_boxes_on_page(page_result.get("texts") or [], page)
        # The biggest first: Magi can find someone twice, as a small box and a bigger one.
        for character in sorted(characters, key=get_box_area, reverse=True):
            images = get_images()
            shares = [get_share_inside(character, image) for image in images]
            if not shares or max(shares) >= 0.99:
                continue
            # The same character found twice (two boxes): one image of her own is enough.
            if any(
                get_share_inside(character, image) >= FULL_CHARACTER_MAX_SHOWN
                for image in full_character_images
            ):
                continue
            # Mostly in one panel, cut at its edge (Holyland ch. 2 page 18's girl: the top of her head): that panel grows to show her whole instead. It may show another panel's line, cut or whole (the user's call: her head whole matters more), which is still read where it was and blanked in it.
            if max(shares) >= FULL_CHARACTER_MAX_SHOWN and grow_for_character(
                character, only=[shares.index(max(shares))]
            ):
                continue
            own_image = get_box_holding(get_box_with_margin(character), texts_on_page)
            on_page = get_panel_crop_box(own_image, page) or own_image

            def get_repeated(panel, image, on_page=on_page):
                """
                How much her own image would repeat this panel: 1 if it would hold all of it and a little more (Ouran ch. 2 page 50: the narrow panel of the man with glasses), else the share of her image in it, if most of it (Mieruko-chan ch. 39 page 34: all but the top of her head). 0 for someone's own image: those never grow to hold a panel.
                """
                if panel in full_character_images:
                    return 0
                if get_share_inside(image, on_page) >= FULL_CHARACTER_PANEL_INSIDE:
                    return 1
                share = get_share_inside(on_page, image)
                return share if share >= FULL_CHARACTER_MAX_COPIED else 0

            # Then that panel grows to show her whole instead.
            copied = [
                get_repeated(panel, image) for panel, image in zip(panels, images)
            ]
            if max(copied) > 0 and grow_for_character(
                character, only=[copied.index(max(copied))], may_take=1
            ):
                continue
            # Mostly in someone else's own image (two people side by side: Shachou ch. 1 page 5): that image grows to hold both.
            for index, other in enumerate(full_character_images):
                if get_share_inside(on_page, other) >= FULL_CHARACTER_MAX_COPIED:
                    both = [
                        min(other[0], own_image[0]),
                        min(other[1], own_image[1]),
                        max(other[2], own_image[2]),
                        max(other[3], own_image[3]),
                    ]
                    panels[panels.index(other)] = both
                    full_character_images[index] = both
                    break
            else:
                add(own_image)
                full_character_images.append(list(own_image))

    return {
        **page_result,
        "panels": panels,
        # Which images are a character's own.
        "full_character_panels": [panel in full_character_images for panel in panels],
        "speaker_lines": speaker_lines,
        "kept_lines": kept_lines,
    }, shown


def get_gray_page(page):
    """
    "page" in grayscale (still 3 channels), for finding panels. Magi learned on black-and-white pages (its own README opens them with ".convert("L").convert("RGB")"), and it's less sure of panels in color: One Piece ch. 567 page 10's strip scores about 0.1 in color and 0.26 in gray.
    """
    return numpy.asarray(Image.fromarray(page).convert("L").convert("RGB"))


def get_drawing_in_no_image(box, images, page, min_share=LOST_DRAWING_MIN_SHARE):
    """
    The box around the drawing in "box" that no image shows, if at least "min_share" of "box" is in no image and at least "LOST_DRAWING_MIN_DETAIL" of that part is drawing ("get_detail": lines, text, screentone), not blank paper or one flat color. Else "None". Slivers thinner than "LOST_DRAWING_MIN_THICKNESS" of the page's width don't count: they're a panel's border just past an image's edge.
    """
    from scipy import ndimage

    x0, y0, x1, y1 = map(int, box)
    if x1 <= x0 or y1 <= y0:
        return None
    missing = numpy.ones((y1 - y0, x1 - x0), bool)
    for image in images:
        missing[
            max(0, image[1] - y0) : max(0, image[3] - y0),
            max(0, image[0] - x0) : max(0, image[2] - x0),
        ] = False
    # Checked before and after the opening, which only takes pixels away: most boxes stop here, quickly.
    if missing.mean() < min_share:
        return None
    thickness = max(1, int(LOST_DRAWING_MIN_THICKNESS * page.shape[1]))
    missing = ndimage.binary_opening(
        missing, structure=numpy.ones((thickness, thickness), bool)
    )
    if missing.mean() < min_share:
        return None
    gray = numpy.asarray(Image.fromarray(page[y0:y1, x0:x1]).convert("L"), dtype=int)
    drawn = get_detail(gray) & missing
    if drawn.sum() < LOST_DRAWING_MIN_DETAIL * missing.sum():
        return None
    rows, columns = numpy.nonzero(drawn)
    return [
        x0 + int(columns.min()),
        y0 + int(rows.min()),
        x0 + int(columns.max()) + 1,
        y0 + int(rows.max()) + 1,
    ]


def is_beside(box, panels, page_width):
    """
    Whether most of "box" is left or right of the area the wide images span (wider than "SIDE_TEXT_MAX_WIDTH" of the page): in the side margin, like Tonikaku Kawaii's blurbs.
    """
    wide = [
        panel
        for panel in panels
        if get_box_width(panel) >= SIDE_TEXT_MAX_WIDTH * page_width
    ]
    if not wide or get_box_width(box) <= 0:
        return False
    left, right = min(p[0] for p in wide), max(p[2] for p in wide)
    inside = max(0, min(box[2], right) - max(box[0], left))
    return inside < 0.5 * get_box_width(box)


def get_box_holding(box, texts):
    """
    "box" widened to hold whole every text it holds part of (more than 5%).
    """
    for text in texts:
        if get_share_inside(text, box) > 0.05:
            box = [
                min(box[0], text[0]),
                min(box[1], text[1]),
                max(box[2], text[2]),
                max(box[3], text[3]),
            ]
    return box


def get_boxes_on_page(boxes, page):
    """
    The part of each box inside the page (Magi's boxes can stick out past its edge, but the images are cut inside it), leaving out any box entirely outside.
    """
    return [
        on_page
        for on_page in (get_panel_crop_box(box, page) for box in boxes)
        if on_page is not None
    ]


def report_text_problems(per_page_results, chapter_pages, report_twice=True):
    """
    Say in the Log which pages have dialogue in no panel image, cut, or shown twice apart, so it doesn't go unnoticed. "report_twice=False" with "Show full characters", which shows lines twice on purpose to show whole characters, and with "Hide repeated text", which blanks them.
    """
    descriptions = {
        "lost": "in no panel",
        "cut": "cut",
        "twice": "in 2 panels that aren't next to each other",
    }
    if not report_twice:
        del descriptions["twice"]
    for page_number, (page, page_result) in enumerate(
        zip(chapter_pages, per_page_results), 1
    ):
        flags = page_result.get("is_essential_text")
        if flags is None:
            continue
        panels = [
            crop_box
            for crop_box in (
                get_panel_crop_box(panel, page) for panel in page_result["panels"]
            )
            if crop_box is not None
        ]
        dialogue = get_boxes_on_page(
            [
                text
                for text, is_dialogue in zip(page_result["texts"], flags)
                if is_dialogue
            ],
            page,
        )
        problems = get_text_problems(panels, dialogue)
        counts = [
            f"{problems.count(problem)} line(s) {description}"
            for problem, description in descriptions.items()
            if problems.count(problem)
        ]
        if counts:
            print(f"Page {page_number}: {', '.join(counts)}.")


def get_distance_between_centers(box, other_box):
    return (
        ((box[0] + box[2]) - (other_box[0] + other_box[2])) ** 2
        + ((box[1] + box[3]) - (other_box[1] + other_box[3])) ** 2
    ) ** 0.5


def get_crop_boxes_and_flags(page, page_result):
    """
    The page's panel images as cut ("get_panel_crop_box", leaving out any that can't be), and for each whether "Show full characters" made it (see "show_lost_content").
    """
    flags = page_result.get("full_character_panels") or [False] * len(
        page_result["panels"]
    )
    pairs = [
        (box, flag)
        for box, flag in (
            (get_panel_crop_box(panel, page), flag)
            for panel, flag in zip(page_result["panels"], flags)
        )
        if box is not None
    ]
    return [box for box, _ in pairs], [flag for _, flag in pairs]


def get_dialogue_for_each_panel(
    page_result,
    panel_boxes,
    hide_repeated_text=False,
    is_full_character=None,
    page=None,
    line_panels=(),
    panel_lines=(),
):
    """
    The dialogue Magi read on a whole page, split up by the panel each line is in: the panel its text box overlaps the most, or the closest panel if it's in none (e.g. a bubble in the gutter between panels). With "hide_repeated_text", a line goes to the image it isn't hidden in ("get_text_home", with the same box it was hidden by: the one in "panel_lines", the panels' own dialogue boxes, that's most like it, else its own cut to the "page"). The lines stay in the page's reading order.
    """
    dialogue_for_each_panel = [[] for _ in panel_boxes]

    if not panel_boxes:
        return dialogue_for_each_panel

    for text_box, text, is_dialogue in zip(
        page_result["texts"], page_result["ocr"], page_result["is_essential_text"]
    ):
        if is_dialogue:
            on_page = page is not None and get_panel_crop_box(text_box, page)
            box = on_page or text_box
            # Magi's full model boxes the text a little differently from the panels model: a line near an image's edge could be whole in it with one box and not the other.
            alike = {
                index: min(get_share_inside(box, line), get_share_inside(line, box))
                for index, line in enumerate(panel_lines)
            }
            if alike and max(alike.values()) >= 0.5:
                box = panel_lines[max(alike, key=lambda index: alike[index])]
            home = (
                get_text_home(
                    box,
                    panel_boxes,
                    is_full_character,
                    line_panels,
                )
                # The other two settings decide where a line is read too, even with "Hide repeated text" off.
                if hide_repeated_text or line_panels or any(is_full_character or ())
                else None
            )
            if home is None:
                home = get_panel_index_of_text(text_box, panel_boxes)
            dialogue_for_each_panel[home].append(text)

    return dialogue_for_each_panel


def get_panel_index_of_text(text_box, panel_boxes):
    """
    The panel a text box belongs to: the one it overlaps the most, or the closest one if it's in none.
    """
    text_box = [float(value) for value in text_box]
    overlaps = [get_overlap_area(text_box, panel_box) for panel_box in panel_boxes]

    if max(overlaps) > 0:
        return overlaps.index(max(overlaps))

    return min(
        range(len(panel_boxes)),
        key=lambda index: get_distance_between_centers(text_box, panel_boxes[index]),
    )


def get_four_koma_panel_order(panels):
    """
    4-koma pages are strips of panels stacked top to bottom, read one strip (column) at a time from the right.
    """
    columns = get_four_koma_columns(panels)
    return [
        index
        for column in columns
        for index in sorted(column, key=lambda index: panels[index][1])
    ]


def get_four_koma_columns(panels):
    """
    The indices of "panels" grouped into columns, from the right. Panels that share most of their width are in the same column.
    """
    columns = []

    for index in sorted(
        range(len(panels)), key=lambda index: -(panels[index][0] + panels[index][2])
    ):
        panel = panels[index]
        for column in columns:
            first_panel = panels[column[0]]
            shared_width = min(panel[2], first_panel[2]) - max(panel[0], first_panel[0])
            if shared_width > 0.5 * min(
                panel[2] - panel[0], first_panel[2] - first_panel[0]
            ):
                column.append(index)
                break
        else:
            columns.append([index])

    return columns


def looks_like_four_koma_page(panels):
    """
    Whether a page is 2 strips of 4 panels each, all about the same width, like a 4-koma page. None for a page of just one strip: it's read top to bottom either way, and a manga page of stacked full-width panels looks the same. (A normal manga grid, like 2 columns of 3, isn't 4-koma.)
    """
    columns = get_four_koma_columns(panels)
    if len(columns) == 1:
        return None
    if len(columns) != 2:
        return False

    for column in columns:
        widths = [panels[index][2] - panels[index][0] for index in column]
        if len(column) != 4 or min(widths) < FOUR_KOMA_MIN_WIDTH_SHARE * max(widths):
            return False

    return True


def looks_like_four_koma(per_page_panels):
    """
    Whether most of the chapter's pages (not counting pages of one strip, see "looks_like_four_koma_page") look like 4-koma pages.
    """
    answers = [
        looks_like_four_koma_page(panels) for panels in per_page_panels if panels
    ]
    answers = [answer for answer in answers if answer is not None]
    return bool(answers) and sum(answers) > len(answers) / 2


def get_saved_reading_direction(reading_direction, chapter_directory):
    """
    The reading direction to use for a chapter. A direction picked in the app always wins. For "auto" (Automatic), it's the one the MangaDex download saved next to the images (see "READING_DIRECTION_FILE_NAME"), or still "auto" if there isn't one, to be guessed from the images.
    """
    if reading_direction and reading_direction != "auto":
        return reading_direction

    path = (
        os.path.join(chapter_directory, READING_DIRECTION_FILE_NAME)
        if chapter_directory
        else ""
    )
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as file:
            saved_direction = file.read().strip()
        if saved_direction in ("rtl", "ltr", "4koma", "webtoon"):
            print(f"Reading direction from the MangaDex download: {saved_direction}")
            return saved_direction

    return "auto"


def get_reading_direction_from_panels(per_page_results, nothing_saved=True):
    """
    For "auto" in manga order (saved by the download, or nothing saved): 4-koma if the pages look like 4-koma strips, otherwise manga order. MangaDex doesn't tag every 4-koma, so a saved "rtl" is checked too.
    """
    if looks_like_four_koma(
        [page_result.get("panels") or [] for page_result in per_page_results]
    ):
        print(
            "These pages look like 4-koma strips, so they're read as 4-koma (right strip first)."
        )
        return "4koma"

    if nothing_saved:
        print(
            "No reading direction found, using manga order (right to left). "
            "Pick 'Left to right (Comics)' if this is a Western comic."
        )
    return "rtl"


def get_automatic_reading_direction(reading_direction, chapter_directory):
    """
    "(reading_direction, is_automatic, nothing_saved)" for a chapter: the direction to find the panels with ("auto" becomes manga order until "get_reading_direction_from_panels" decides), whether it was "Automatic", and whether the download saved nothing.
    """
    is_automatic = reading_direction in (None, "", "auto")
    reading_direction = get_saved_reading_direction(
        reading_direction, chapter_directory
    )
    nothing_saved = reading_direction == "auto"
    return ("rtl" if nothing_saved else reading_direction), is_automatic, nothing_saved


def reorder_page_result_four_koma(page_result):
    """
    Put the panels in 4-koma order (see "get_four_koma_panel_order"), and the text in the order of the panels it's in.
    """
    page_result = dict(page_result)
    panels = list(page_result.get("panels") or [])

    if not panels:
        return page_result

    panel_order = get_four_koma_panel_order(panels)
    page_result["panels"] = [panels[index] for index in panel_order]
    texts = list(page_result.get("texts") or [])

    if texts:
        position_of_panel = {
            panel_index: position for position, panel_index in enumerate(panel_order)
        }
        # "sorted" keeps Magi's own order for text in the same panel.
        text_order = sorted(
            range(len(texts)),
            key=lambda index: position_of_panel[
                get_panel_index_of_text(texts[index], panels)
            ],
        )
        # The text, what it says, whether it's dialogue, and its speaker and tail all have to stay together.
        for key in ("texts", "ocr", "is_essential_text", "speakers", "tails"):
            values = page_result.get(key)
            if values is not None and len(values) == len(texts):
                page_result[key] = [values[index] for index in text_order]

    return page_result


def join_webtoon_strip(chapter_pages):
    """
    A webtoon chapter as one long image: its images stacked top to bottom, all at the most common width. Panels split between two image files become whole again.
    """
    widths = [page.shape[1] for page in chapter_pages]
    width = max(set(widths), key=widths.count)
    parts = [
        page
        if page.shape[1] == width
        else numpy.array(
            Image.fromarray(page).resize(
                (width, round(page.shape[0] * width / page.shape[1]))
            )
        )
        for page in chapter_pages
    ]
    return numpy.concatenate(parts)


def get_webtoon_safety_net(strip, panels):
    """
    Webtoon art Magi missed (soft-edged panels, sound effects between panels, narration on black) so none of it is lost. Only "detail" counts as art (lines, edges, text), not flat black, plain color or soft fades.
    A blob of missed detail touching a panel (like a bubble sticking out of it, or one letter of a title) is added to that panel, unless it's bigger than the panel. Any other blob becomes a panel of its own, trimmed to its content. Specks like watermarks and icons are left out.
    Returns the panels with the additions. Works at 1/4 size, which is plenty for this and saves memory.
    """
    from scipy import ndimage

    scale = WEBTOON_DETAIL_SCALE
    height, width = strip.shape[:2]
    gray = numpy.asarray(
        Image.fromarray(strip)
        .convert("L")
        .resize((max(1, width // scale), max(1, height // scale))),
        dtype=int,
    )
    # Thickened a little, so a line of text is one block.
    detail = ndimage.binary_dilation(get_detail(gray), iterations=2)

    # A panel's own border line sits just outside Magi's box, so detail that close counts as the panel's.
    border = 24 // scale
    covered = numpy.zeros(detail.shape, bool)
    for panel in panels:
        x0, y0, x1, y1 = [int(value) // scale for value in panel]
        covered[
            max(0, y0 - border) : y1 + 1 + border, max(0, x0 - border) : x1 + 1 + border
        ] = True
    missed = detail & ~covered

    # Missed detail within about 40 px of itself is one blob.
    blobs, _ = ndimage.label(
        ndimage.binary_dilation(missed, structure=numpy.ones((11, 11), bool))
    )  # pyright: ignore[reportGeneralTypeIssues]
    panels = [list(panel) for panel in panels]
    new_panels = []

    for index, area in enumerate(ndimage.find_objects(blobs)):
        blob = missed[area] & (blobs[area] == index + 1)
        ys, xs = numpy.nonzero(blob)
        box = [
            max(0, (area[1].start + xs.min()) * scale - 16),
            max(0, (area[0].start + ys.min()) * scale - 16),
            min(width, (area[1].start + xs.max() + 1) * scale + 16),
            min(height, (area[0].start + ys.max() + 1) * scale + 16),
        ]
        touching = [
            panel
            for panel in panels
            if panel[1] - 40 <= box[3]
            and box[1] <= panel[3] + 40
            and panel[0] - 40 <= box[2]
            and box[0] <= panel[2] + 40
        ]
        if touching:
            panel = min(
                touching, key=lambda panel: max(0, panel[1] - box[3], box[1] - panel[3])
            )
            if get_box_area(box) <= get_box_area(panel):
                panel[:] = [
                    min(panel[0], box[0]),
                    min(panel[1], box[1]),
                    max(panel[2], box[2]),
                    max(panel[3], box[3]),
                ]
                continue

        # Too small to be a panel on its own: a watermark, an icon, a stray mark. (Small art touching a panel, like one letter of a title, was added to it above.)
        if (
            blob.sum() < 150
            or box[3] - box[1] < 60
            or (box[2] - box[0] < 160 and box[3] - box[1] < 160)
        ):
            continue

        new_panels.append(box)

    return panels + new_panels


def looks_like_webtoon(chapter_pages):
    """
    Whether most of the chapter's images are far taller than a page (see "WEBTOON_IMAGE_HEIGHT_RATIO"), like a webtoon's. A manga page is about 1.4 times taller than wide; webtoon images are 3 to 25 times.
    """
    tall_images = [
        page
        for page in chapter_pages
        if page.shape[0] > WEBTOON_IMAGE_HEIGHT_RATIO * page.shape[1]
    ]
    return len(tall_images) > len(chapter_pages) / 2


def get_row_detail(page, crop_box, texts):
    """
    How much each row of "crop_box" on "page" changes, from left to right and from the row above: the lowest rows are the best place to cut it (white space, a panel border). A cut needs a few quiet rows in a row, not one. Rows with text (with a little room for the bubble's outline) are never cut ("inf").
    """
    x0, y0, x1, y1 = crop_box
    gray = page[y0:y1, x0:x1].mean(axis=2)
    detail = numpy.abs(numpy.diff(gray, axis=1)).sum(axis=1)
    detail[1:] += numpy.abs(numpy.diff(gray, axis=0)).sum(axis=1)
    detail = numpy.convolve(detail, numpy.ones(15) / 15, "same")

    for text in texts:
        if text[0] < x1 and text[2] > x0:
            detail[max(0, int(text[1]) - 12 - y0) : max(0, int(text[3]) + 12 - y0)] = (
                numpy.inf
            )
    return detail


def split_tall_panel(panel, page, texts):
    """
    A panel taller than "TALL_PANEL_SCREENS" phone screens (as wide as the page) is split into phone-screen-sized pieces, so on a phone it fills the screen instead of being a thin, unreadable strip. Nothing is left out: the pieces together are the whole panel.
    Each cut is at the quietest rows (white space, a panel border, little detail) near an even split, and never through text. Art can be cut, since the rest of it is in the next piece.
    The screen is as wide as the page, not the panel: a thin sliver isn't "many screens tall", and splitting it would only make tiny pieces.
    """
    crop_box = get_panel_crop_box(panel, page)
    if crop_box is None:
        return [panel]

    x0, y0, x1, y1 = crop_box
    height = y1 - y0
    screen_height = PHONE_SCREEN_HEIGHT_RATIO * page.shape[1]
    if height <= TALL_PANEL_SCREENS * screen_height:
        return [panel]

    detail = get_row_detail(page, crop_box, texts)
    pieces = int(numpy.ceil(height / screen_height))
    cuts = [0]
    for piece in range(1, pieces):
        even_cut = piece * height // pieces
        low = max(int(even_cut - screen_height / 3), cuts[-1] + int(screen_height / 3))
        high = min(int(even_cut + screen_height / 3), height - int(screen_height / 3))
        if low < high and numpy.isfinite(detail[low:high]).any():
            cuts.append(low + int(numpy.argmin(detail[low:high])))
    cuts.append(height)

    return [[x0, y0 + top, x1, y0 + bottom] for top, bottom in zip(cuts, cuts[1:])]


def get_detail(gray):
    """
    Where an image has detail (lines, edges, text), as True/False for each pixel. Flat color and soft fades have none.
    """
    detail = numpy.zeros(gray.shape, bool)
    detail[:, 1:] |= numpy.abs(numpy.diff(gray, axis=1)) > 40
    detail[1:, :] |= numpy.abs(numpy.diff(gray, axis=0)) > 40
    return detail


def remove_junk_panels(per_page_results, chapter_pages):
    """
    Leave out panels with nothing to read or see:
    - Blank ones: almost one flat color, like an all-white or all-black box.
    - A scanlator's watermark, which Magi boxes as a panel each time it's stamped between panels: a faint image with nearly identical copies 2 or more times in the chapter.
    Soft art and decorative bits like falling petals stay: they aren't one flat color, and they're never identical copies.
    """
    junk, faint_images = set(), []

    for page_number, (page, page_result) in enumerate(
        zip(chapter_pages, per_page_results)
    ):
        for panel_number, panel in enumerate(page_result["panels"]):
            crop_box = get_panel_crop_box(panel, page)
            if crop_box is None:
                continue

            x0, y0, x1, y1 = crop_box
            gray = Image.fromarray(page[y0:y1, x0:x1]).convert("L")
            small = numpy.asarray(gray.resize((64, 64)), dtype=float)

            if (
                numpy.percentile(small, 99) - numpy.percentile(small, 1)
                < BLANK_PANEL_SPREAD
            ):
                junk.add((page_number, panel_number))
            elif (small < 200).mean() < 0.02:
                # Faint: compared without the white around it, so copies boxed a little differently still match.
                ys, xs = numpy.nonzero(numpy.asarray(gray) < 245)
                if len(xs):
                    thumbnail = gray.crop(
                        (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
                    ).resize((24, 24))
                    faint_images.append(
                        (
                            (page_number, panel_number),
                            numpy.asarray(thumbnail, dtype=float),
                        )
                    )

    for key, thumbnail in faint_images:
        copies = sum(
            numpy.abs(thumbnail - other).mean() < WATERMARK_MAX_DIFFERENCE
            for _, other in faint_images
        )
        # "copies" includes the image itself.
        if copies >= 3:
            junk.add(key)

    if junk:
        print(f"Left out {len(junk)} blank or watermark panel(s).")

    return [
        {
            **page_result,
            "panels": [
                panel
                for panel_number, panel in enumerate(page_result["panels"])
                if (page_number, panel_number) not in junk
            ],
        }
        for page_number, page_result in enumerate(per_page_results)
    ]


def remove_repeated_webtoon_panels(strip, panels, texts):
    """
    A thin webtoon sliver whose content is all shown in other panels, like one holding the end of a speech bubble the next panel shows whole: all the text touching it is inside another panel, and almost none of its detailed art is outside the others.
    Only slivers narrower than "REPEATED_PANEL_MAX_WIDTH" of the strip are checked. A full-size panel inside a bigger one (like a slice the safety net added) is kept: it's the cleaner of the two.
    The smallest panels are checked first, and only against panels that are kept.
    """
    panels = sorted(panels, key=get_box_area)
    kept = list(panels)

    for panel in panels:
        others = [other for other in kept if other is not panel]
        crop_box = get_panel_crop_box(panel, strip)
        if (
            crop_box is None
            or not others
            or crop_box[2] - crop_box[0] > REPEATED_PANEL_MAX_WIDTH * strip.shape[1]
        ):
            continue

        touching_texts = [text for text in texts if get_overlap_area(text, panel) > 0]
        if not all(
            any(
                get_overlap_area(text, other) >= 0.95 * get_box_area(text)
                for other in others
            )
            for text in touching_texts
        ):
            continue

        x0, y0, x1, y1 = crop_box
        own_detail = get_detail(strip[y0:y1, x0:x1].mean(axis=2))
        inside_others = numpy.zeros(own_detail.shape, bool)
        for other in others:
            ox0, oy0, ox1, oy1 = [int(value) for value in other]
            inside_others[
                max(0, oy0 - y0) : max(0, oy1 - y0), max(0, ox0 - x0) : max(0, ox1 - x0)
            ] = True

        # It needs proof that it's shown elsewhere: its text is in another panel, or most of it is. Soft art like falling petals has little detail, but that alone doesn't mean another panel shows it.
        is_shown_elsewhere = touching_texts or inside_others.mean() >= 0.8
        if (
            is_shown_elsewhere
            and (own_detail & ~inside_others).mean() < REPEATED_PANEL_MAX_NEW_DETAIL
        ):
            kept.remove(panel)

    return kept


def join_floating_bubbles(strip, panels, texts, links, characters):
    """
    Webtoons put speech bubbles in the white space between panels, and Magi boxes them as a panel of their own, away from the character saying them. Each such bubble-only panel (dialogue, no character, and little else that isn't white: "BUBBLE_ONLY_MAX_ART") is split into pieces between its bubbles, never through text, and each piece joins the panel it belongs to:
    1. the panel of the character who says it (Magi's speaker link);
    2. else (or if that doesn't fit) the panel its tail points into;
    3. else the panel below it.
    Text that isn't dialogue (a thought, a narration) goes with the dialogue nearest to it. A piece only joins a panel if it's near it ("FLOATING_BUBBLE_MAX_GAP"), the joined image stays at most "TALL_PANEL_SCREENS" phone screens tall, and it takes no more than "PANEL_GROWTH_LIMIT" of any other panel; otherwise it stays an image of its own. Nothing is left out.
    "links" is, for each of "texts": (whether it's dialogue, its speaker's box, its tail's box), from "find_panels". "characters" is every character's box.
    """
    max_height = TALL_PANEL_SCREENS * PHONE_SCREEN_HEIGHT_RATIO * strip.shape[1]
    max_gap = FLOATING_BUBBLE_MAX_GAP * strip.shape[1]
    panels = [list(panel) for panel in panels]

    # Text seen in two windows is listed twice: once is enough here.
    bubbles = []
    # The biggest first: a bubble cut off by a window's edge is also seen whole in the next one.
    for text, link in sorted(
        zip(texts, links), key=lambda bubble: -get_box_area(bubble[0])
    ):
        if not any(get_share_inside(text, other) > 0.6 for other, _ in bubbles):
            bubbles.append((list(text), link))

    def get_texts_in(panel):
        return [
            (text, link)
            for text, link in bubbles
            if get_share_inside(text, panel) >= 0.5
        ]

    def has_little_art(panel):
        crop_box = get_panel_crop_box(panel, strip)
        if crop_box is None:
            return False
        x0, y0, x1, y1 = crop_box
        is_art = strip[y0:y1, x0:x1].mean(axis=2) < 235
        # The bubbles around the text (their outline and tail) aren't art.
        margin = int(0.08 * strip.shape[1])
        for text, _ in get_texts_in(panel):
            is_art[
                max(0, int(text[1]) - margin - y0) : max(0, int(text[3]) + margin - y0),
                max(0, int(text[0]) - margin - x0) : max(0, int(text[2]) + margin - x0),
            ] = False
        return is_art.mean() <= BUBBLE_ONLY_MAX_ART

    def is_bubble_only(panel):
        return (
            any(link[0] for _, link in get_texts_in(panel))
            and not any(
                get_share_inside(character, panel) >= 0.5 for character in characters
            )
            and has_little_art(panel)
        )

    bubble_only = [index for index, panel in enumerate(panels) if is_bubble_only(panel)]
    art_panels = [index for index in range(len(panels)) if index not in bubble_only]

    def get_panel_of(box):
        overlaps = {index: get_overlap_area(box, panels[index]) for index in art_panels}
        best = max(overlaps, key=lambda index: overlaps[index], default=None)
        return best if best is not None and overlaps[best] > 0 else None

    def get_panel_below(panel):
        below = [index for index in art_panels if panels[index][1] >= panel[3] - 4]
        return min(below, key=lambda index: panels[index][1], default=None)

    def try_to_join(piece, target, placed):
        """
        Join "piece" to panel "target" if it fits. "placed" is the pieces of the same bubble-only panel already placed, with the panel each joined ("None" if none): the joined image may not cover one that went elsewhere, or it would be shown twice.
        """
        target_box = panels[target]
        joined = [
            min(target_box[0], piece[0]),
            min(target_box[1], piece[1]),
            max(target_box[2], piece[2]),
            max(target_box[3], piece[3]),
        ]
        gap = max(target_box[1] - piece[3], piece[1] - target_box[3])
        if joined[3] - joined[1] > max_height or gap > max_gap:
            return False
        if any(
            destination != target and get_overlap_area(joined, other) > 0
            for other, destination in placed
        ):
            return False
        for index in art_panels:
            other = panels[index]
            if index == target or get_box_area(other) == 0:
                continue
            taken = get_overlap_area(joined, other) - get_overlap_area(
                target_box, other
            )
            if taken / get_box_area(other) > PANEL_GROWTH_LIMIT:
                return False
        panels[target] = joined
        return True

    leftover_pieces = []
    joined_count = 0
    for index in bubble_only:
        panel = panels[index]
        own = sorted(get_texts_in(panel), key=lambda bubble: bubble[0][1])
        # For each text, the panels it could join, best first (a speaker too far away may not fit).
        targets = []
        for _, (is_dialogue, speaker, tail) in own:
            choices = [get_panel_of(box) for box in (speaker, tail) if box]
            choices.append(get_panel_below(panel))
            targets.append(
                tuple(dict.fromkeys(c for c in choices if c is not None))
                if is_dialogue
                else ()
            )
        # Text that isn't dialogue goes with the nearest dialogue.
        dialogue = [i for i, (_, link) in enumerate(own) if link[0]]
        targets = [
            targets[i]
            if own[i][1][0]
            else targets[min(dialogue, key=lambda d: abs(own[d][0][1] - own[i][0][1]))]
            for i in range(len(own))
        ]

        # One piece for each run of text going to the same panel, cut at the quietest rows between them.
        crop_box = get_panel_crop_box(panel, strip)
        if crop_box is None:
            leftover_pieces.append(panel)
            continue
        detail = get_row_detail(strip, crop_box, [text for text, _ in own])
        cuts, piece_targets = [crop_box[1]], [targets[0]]
        for i in range(1, len(own)):
            if targets[i] == targets[i - 1]:
                continue
            low = int(own[i - 1][0][3]) - crop_box[1]
            high = int(own[i][0][1]) - crop_box[1]
            if low < high and numpy.isfinite(detail[low:high]).any():
                cuts.append(crop_box[1] + low + int(numpy.argmin(detail[low:high])))
                piece_targets.append(targets[i])
        cuts.append(crop_box[3])

        placed = []
        for top, bottom, choices in zip(cuts, cuts[1:], piece_targets):
            piece = [crop_box[0], top, crop_box[2], bottom]
            target = next(
                (target for target in choices if try_to_join(piece, target, placed)),
                None,
            )
            placed.append((piece, target))
            joined_count += target is not None
            # A piece another piece's joined image already shows whole isn't shown again.
            if target is None and not any(
                get_share_inside(piece, panels[i]) >= 0.999 for i in art_panels
            ):
                leftover_pieces.append(piece)

    if bubble_only:
        print(
            f"Joined {joined_count} piece(s) of {len(bubble_only)} bubble-only panel(s) to the panels next to them ({len(leftover_pieces)} piece(s) left as their own image)."
        )
    return [panels[index] for index in art_panels] + leftover_pieces


def apply_reading_direction(per_page_results, chapter_pages, reading_direction):
    if reading_direction == "4koma":
        return [
            reorder_page_result_four_koma(page_result)
            for page_result in per_page_results
        ]

    if reading_direction != "ltr":
        return per_page_results

    return [
        reorder_page_result_left_to_right(page_result, page.shape[1])
        for page_result, page in zip(per_page_results, chapter_pages)
    ]


def get_text_links(
    model, obj_tokens, t2c_token, text_indices, character_indices, tail_indices
):
    """
    For each text box on one page: whether it's dialogue, the index of the character who says it, and the index of its tail ("None" when Magi isn't sure enough). Uses Magi's own small parts and thresholds, on the tokens finding the panels already computed, the same way as Magi's "predict_detections_and_associations".
    """
    if not text_indices:
        return [], [], []

    with torch.no_grad():
        texts = obj_tokens[text_indices]
        is_dialogue = model._get_text_classification([texts], apply_sigmoid=True)[0]
        speaker_scores = model._get_text_character_affinity_matrices(
            [obj_tokens[character_indices]], [texts], [t2c_token], apply_sigmoid=True
        )[0]
        tail_scores = model._get_text_tail_affinity_matrices(
            [texts], [obj_tokens[tail_indices]], apply_sigmoid=True
        )[0]

    def get_best(scores, threshold):
        if scores.shape[1] == 0:
            return [None] * scores.shape[0]
        values, indices = scores.max(dim=1)
        return [
            index if value > threshold else None
            for value, index in zip(values.tolist(), indices.tolist())
        ]

    return (
        [bool(score > DIALOGUE_THRESHOLD) for score in is_dialogue.tolist()],
        get_best(speaker_scores, SPEAKER_THRESHOLD),
        get_best(tail_scores, TAIL_THRESHOLD),
    )


class Magi:
    # Pages to Panels' "Split very tall panels for phones" setting (see "split_tall_panel").
    split_tall_panels = True
    # Pages to Panels' "Skip text outside panels" setting (see "show_lost_content").
    skip_side_text = False
    # Pages to Panels' "Hide repeated text" setting (see "get_hidden_texts").
    hide_repeated_text = False
    # Pages to Panels' "Keep speech bubbles with their speaker" setting (see "show_lost_content").
    bubbles_with_speaker = False

    def __init__(self):
        # Each model is only loaded the first time it's needed.
        self._panels_model = None
        self._full_model = None
        # Pages to Panels' "Show full characters" setting (see "show_lost_content").
        self.show_full_characters = False

    @property
    def panels_model(self):
        if self._panels_model is None:
            from panelyze.gui_classes.ProgressPanel import (
                PYTORCH_LOAD_DETAIL,
                show_extra_stage,
            )

            # A step of its own in the Status view (a few seconds, the first time in each run of the app).
            with show_extra_stage(
                "Loading Magi (panels) into PyTorch", PYTORCH_LOAD_DETAIL
            ):
                self._panels_model = load_panels_magi_model().to(get_device())  # pyright: ignore[reportArgumentType]
        report_device(self._panels_model)
        return self._panels_model

    @property
    def full_model(self):
        if self._full_model is None:
            from panelyze.gui_classes.ProgressPanel import format_size
            from panelyze.storage import MAGI_DOWNLOAD_BYTES

            print(
                f"Loading the full Magi AI Model to read the text (the first time, this downloads {format_size(MAGI_DOWNLOAD_BYTES)} from {MAGI_MODEL_PAGE_URL})."
            )
            from panelyze.gui_classes.ProgressPanel import (
                PYTORCH_LOAD_DETAIL,
                show_extra_stage,
            )

            # Its download, the first time, is a step of its own before this one (see "load_full_magi_model").
            with show_extra_stage(
                "Loading Magi (full model) into PyTorch", PYTORCH_LOAD_DETAIL
            ):
                self._full_model = load_full_magi_model().to(get_device())  # pyright: ignore[reportArgumentType]
        report_device(self._full_model)
        return self._full_model

    def run_with_cpu_fallback(self, model_attribute, run):
        """
        Run "run()" with the model in "model_attribute" ("_panels_model" or "_full_model"). If it fails on the GPU (e.g. it ran out of memory), move that model to the CPU, which is slower but works, and run it again there. It stays on the CPU from then on.
        """
        try:
            return run()
        except RuntimeError as error:
            model = getattr(self, model_attribute)
            if model is None or model.device.type == "cpu":
                raise

            print(f"Magi failed on the GPU ({error}). Running it on the CPU instead.")
            setattr(self, model_attribute, model.to("cpu"))
            return run()

    def predict_panels(self, chapter_pages, reading_direction="rtl"):
        if reading_direction == "webtoon":
            return self.run_with_cpu_fallback(
                "_panels_model",
                lambda: [self.find_webtoon_panels(strip) for strip in chapter_pages],
            )

        return self.run_with_cpu_fallback(
            "_panels_model", lambda: self.find_panels(chapter_pages, reading_direction)
        )

    def find_webtoon_panels(self, strip):
        """
        The panels on a webtoon strip (see "join_webtoon_strip"), top to bottom, and the text boxes, as one page's result. Magi looks at overlapping windows (see "WEBTOON_WINDOW_SCREENS"). A panel cut off by a window's top or bottom edge is skipped there, since the next window sees it whole. The same panel found in two windows is kept once.
        """
        height, width = strip.shape[:2]
        window_height = WEBTOON_WINDOW_SCREENS * width
        window_tops = list(range(0, max(1, height - width), width))
        windows = [strip[top : top + window_height] for top in window_tops]
        whole_panels, cut_off_panels, texts = [], [], []
        # For each text: (whether it's dialogue, its speaker's box, its tail's box), and every character, for "join_floating_bubbles".
        links, characters = [], []

        def shift(box, top):
            return box and [box[0], box[1] + top, box[2], box[3] + top]

        # Webtoons are read left to right, like comics.
        for top, window, result in zip(
            window_tops,
            windows,
            self.find_panels(windows, "ltr", bring_back_panels=False),
        ):
            # Text seen in two windows is listed twice, which is fine: it's only used to not split a panel through text.
            window_texts = result.get("texts", [])
            texts += [shift(text, top) for text in window_texts]
            links += [
                (is_dialogue, shift(speaker, top), shift(tail, top))
                for is_dialogue, speaker, tail in zip(
                    result.get("is_essential_text") or [False] * len(window_texts),
                    result.get("speakers") or [None] * len(window_texts),
                    result.get("tails") or [None] * len(window_texts),
                )
            ]
            characters += [shift(box, top) for box in result.get("characters", [])]
            for panel in result["panels"]:
                is_cut_off = (panel[1] < 4 and top > 0) or (
                    panel[3] > window.shape[0] - 4 and top + window.shape[0] < height
                )
                (cut_off_panels if is_cut_off else whole_panels).append(
                    [panel[0], panel[1] + top, panel[2], panel[3] + top]
                )

        def is_same_panel(panel, other):
            return get_overlap_area(panel, other) > 0.6 * min(
                get_box_area(panel), get_box_area(other)
            )

        panels = []
        for panel in sorted(whole_panels, key=lambda panel: -get_box_area(panel)):
            if not any(is_same_panel(panel, kept) for kept in panels):
                panels.append(panel)

        # A panel taller than 1 screen is cut off in every window: its pieces are joined back together.
        tall_panels = []
        for piece in cut_off_panels:
            if any(is_same_panel(piece, kept) for kept in panels):
                continue
            for tall_panel in tall_panels:
                if get_overlap_area(piece, tall_panel) > 0:
                    tall_panel[:] = [
                        min(tall_panel[0], piece[0]),
                        min(tall_panel[1], piece[1]),
                        max(tall_panel[2], piece[2]),
                        max(tall_panel[3], piece[3]),
                    ]
                    break
            else:
                tall_panels.append(list(piece))
        panels += [
            panel
            for panel in tall_panels
            if not any(is_same_panel(panel, kept) for kept in panels)
        ]

        panels = join_floating_bubbles(
            strip, get_webtoon_safety_net(strip, panels), texts, links, characters
        )
        panels = remove_repeated_webtoon_panels(strip, panels, texts)
        panels = sorted(panels, key=lambda panel: (panel[1], panel[0]))
        return {"panels": panels, "texts": texts}

    def find_panels(
        self, chapter_pages, reading_direction="rtl", bring_back_panels=True
    ):
        """
        Find the panels on each page, in manga reading order ("apply_reading_direction" changes it for other formats). "reading_direction" decides which panel a speech bubble split between two panels goes in (see "get_grown_panels"). "bring_back_panels" brings back panels Magi left out (see "bring_back_lost_panels"); not for webtoon windows, where text between panels is normal (see "join_floating_bubbles"). Only runs the part of Magi that finds panels, which is about 18x faster than the full model (it skips reading the text and finding characters).
        """
        from transformers.image_transforms import center_to_corners_format
        from magi_model.utils import sort_panels
        from panelyze.gui_classes.ProgressPanel import report_progress

        model = self.panels_model
        per_page_results = []

        # A few pages at a time, so a long chapter doesn't use too much memory.
        batch_size = 8
        report_progress(pages_done=0, pages_total=len(chapter_pages))
        for batch_start in range(0, len(chapter_pages), batch_size):
            pages = chapter_pages[batch_start : batch_start + batch_size]

            with torch.no_grad():
                inputs = model.move_to_device(
                    model.processor.preprocess_inputs_for_detection(
                        [get_gray_page(page) for page in pages]
                    )
                )
                detection_output = model._get_detection_transformer_output(**inputs)  # pyright: ignore[reportCallIssue]
                scores, boxes = model._get_predicted_bboxes_and_classes(
                    detection_output
                )
                # Kept on the device for "get_text_links".
                obj_tokens = model._get_predicted_obj_tokens(detection_output)
                t2c_tokens = model._get_predicted_t2c_tokens(detection_output)
                # The rest is done on the CPU, with the page sizes.
                scores, boxes = scores.cpu(), boxes.cpu()

            # The same steps Magi's own "predict_detections_and_associations" uses for panels.
            batch_scores, batch_labels = scores.max(-1)
            batch_scores = batch_scores.sigmoid()
            batch_labels = batch_labels.long()
            boxes = cast(torch.Tensor, center_to_corners_format(boxes))
            page_heights, page_widths = torch.tensor(
                [page.shape[:2] for page in pages]
            ).unbind(1)
            boxes = (
                boxes
                * torch.stack(
                    [page_widths, page_heights, page_widths, page_heights], dim=1
                )[:, None, :]
            )
            panel_indices = model.processor._get_indices_of_panels_to_keep(
                batch_scores, batch_labels, boxes, PANEL_DETECTION_THRESHOLD
            )
            # The same pass also finds the text and characters, so the panels can grow to fit them at no extra cost.
            text_indices = model.processor._get_indices_of_texts_to_keep(
                batch_scores,
                batch_labels,
                boxes,
                TEXT_AND_CHARACTER_DETECTION_THRESHOLD,
            )
            character_indices = model.processor._get_indices_of_characters_to_keep(
                batch_scores,
                batch_labels,
                boxes,
                TEXT_AND_CHARACTER_DETECTION_THRESHOLD,
            )
            tail_indices = model.processor._get_indices_of_tails_to_keep(
                batch_scores, batch_labels, boxes, TAIL_DETECTION_THRESHOLD
            )

            for page_number in range(len(pages)):
                page_boxes = boxes[page_number]
                # Kept so a very tall panel is never split through text (see "split_tall_panel").
                texts = page_boxes[text_indices[page_number]].tolist()
                characters = page_boxes[character_indices[page_number]].tolist()
                tails = page_boxes[tail_indices[page_number]].tolist()
                is_dialogue, speakers, text_tails = get_text_links(
                    model,
                    obj_tokens[page_number],
                    t2c_tokens[page_number],
                    text_indices[page_number],
                    character_indices[page_number],
                    tail_indices[page_number],
                )
                # For each text box: whether it's dialogue (the same name as the full model's), and its speaker's and tail's boxes ("None" if not found).
                page_result = {
                    "texts": texts,
                    "is_essential_text": is_dialogue,
                    "speakers": [
                        None if index is None else characters[index]
                        for index in speakers
                    ],
                    "tails": [
                        None if index is None else tails[index] for index in text_tails
                    ],
                    "characters": characters,
                }

                panel_boxes = page_boxes[panel_indices[page_number]].tolist()
                if bring_back_panels:
                    # Label 2 is a panel, as in Magi's "_get_indices_of_panels_to_keep".
                    page_scores = batch_scores[page_number]
                    dropped = [
                        page_boxes[index].tolist()
                        for index in page_scores.argsort(descending=True).tolist()
                        if batch_labels[page_number][index] == 2
                        and page_scores[index] >= PANEL_DETECTION_THRESHOLD
                        and index not in panel_indices[page_number]
                    ]
                    panel_boxes, brought_back = bring_back_lost_panels(
                        panel_boxes, dropped, texts, is_dialogue
                    )
                    # For the last step, which shows anything still in no image (see "show_lost_content").
                    page_result["maybe_panels"] = [
                        page_boxes[index].tolist()
                        for index in page_scores.argsort(descending=True).tolist()
                        if batch_labels[page_number][index] == 2
                        and page_scores[index] >= LOST_PANEL_MIN_SCORE
                        and index not in panel_indices[page_number]
                    ]
                    if brought_back:
                        print(
                            f"Page {batch_start + page_number + 1}: brought back {brought_back} panel(s) Magi left out."
                        )
                if panel_boxes:
                    panel_boxes = [panel_boxes[i] for i in sort_panels(panel_boxes)]
                page_result["panels"] = get_grown_panels(
                    panel_boxes,
                    texts,
                    characters,
                    # On a manga page, "Show full characters" is done at the end, where a character can get its own image (see "show_lost_content"); webtoon windows don't have that step.
                    None
                    if self.show_full_characters and not bring_back_panels
                    else PANEL_GROWTH_LIMIT,
                    reading_direction=reading_direction,
                )
                per_page_results.append(page_result)

            report_progress(
                pages_done=len(per_page_results), pages_total=len(chapter_pages)
            )

        return per_page_results

    def get_image_as_numpy_array(self, image_path: str) -> numpy.ndarray:
        """
        Read an image path, convert it to a numpy array, and ensure it has 3 dimensions (RGB format).
        """
        with open(image_path, "rb") as file:
            pillow_image = Image.open(file)

            # Ensure the image is in RGB mode
            if pillow_image.mode != "RGB":
                pillow_image = pillow_image.convert("RGB")

            # Convert to numpy array
            image_numpy_array = numpy.array(pillow_image)

        return image_numpy_array

    def get_chapter_pages_image_numpy_array(self, chapter_directory):
        """
        From the passed in "chapter_directory", get the image numpy array of all of the image files in that directory.
        """
        return [
            self.get_image_as_numpy_array(image_path)
            for image_path in list_images(chapter_directory)
        ]

    def get_per_page_results(self, chapter_pages):
        return self.run_with_cpu_fallback(
            "_full_model", lambda: self.find_and_read_dialogue(chapter_pages)
        )

    def find_and_read_dialogue(self, chapter_pages):
        """
        Find the text boxes on each page, then read only the dialogue (the boxes Magi marks as "is_essential_text"). Sound effects and background text are never used, so reading them would be wasted time. They get "" in "ocr", so "ocr" still has one entry for each text box.
        """
        from tqdm import tqdm
        from panelyze.gui_classes.ProgressPanel import report_progress

        per_page_results = self.find_text_boxes(chapter_pages)

        # Set to "no_grad()" so that there's inference without tracking gradients. Basically, this saves memory and computational resources by turning off gradient tracking.
        with torch.no_grad():
            dialogue_boxes = [
                [
                    box
                    for box, is_dialogue in zip(
                        result["texts"], result["is_essential_text"]
                    )
                    if is_dialogue
                ]
                for result in per_page_results
            ]
            dialogue_on_each_page = self.read_text_in_parts(
                chapter_pages, dialogue_boxes, report_progress, tqdm
            )

        for result, dialogue in zip(per_page_results, dialogue_on_each_page):
            dialogue = iter(dialogue)
            result["ocr"] = [
                next(dialogue) if is_dialogue else ""
                for is_dialogue in result["is_essential_text"]
            ]

        return per_page_results

    def find_text_boxes(self, chapter_pages, text_detection_threshold=0.3):
        """
        Magi's results for each page ("panels", "texts", "is_essential_text", ...), without reading any text. Translate reads the text itself (e.g. Japanese, which Magi can't read), and passes a lower "text_detection_threshold" (Magi's own default is 0.3) so fewer speech bubbles are missed.
        """
        from tqdm import tqdm
        from panelyze.gui_classes.ProgressPanel import report_progress

        model = self.full_model
        per_page_results = []

        with torch.no_grad():
            # "stage" moves Images to Video's stages line on (see "VideoCreatorFromImages.create_video_from_images").
            report_progress(
                stage=FINDING_TEXT_STAGE,
                pages_done=0,
                pages_total=len(chapter_pages),
                unit="images",
                # No line of its own: the steps already say it (FINDING_TEXT_STAGE).
                detail=None,
            )
            for batch_start in tqdm(range(0, len(chapter_pages), FIND_TEXT_BATCH_SIZE)):
                per_page_results += model.predict_detections_and_associations(
                    chapter_pages[batch_start : batch_start + FIND_TEXT_BATCH_SIZE],
                    text_detection_threshold=text_detection_threshold,
                )
                report_progress(pages_done=len(per_page_results))

        return per_page_results

    def read_text_in_parts(
        self, chapter_pages, boxes_on_each_page, report_progress, tqdm
    ):
        """
        Read the text in "boxes_on_each_page" exactly "READ_TEXT_BATCH_SIZE" lines at a time (a page's lines can be split between two parts), so the progress can show how many lines have been read. Bigger parts would be slower: lines read together all wait for the longest one.
        """
        # Every line as (page number, text box), in reading order.
        lines = [
            (page_index, box)
            for page_index, boxes in enumerate(boxes_on_each_page)
            for box in boxes
        ]
        text_on_each_page = [[] for _ in chapter_pages]
        # Each is one text box (a speech bubble or a caption), not a line of words.
        report_progress(
            stage=READING_TEXT_STAGE,
            pages_done=0,
            pages_total=len(lines),
            unit="text boxes",
            # No line of its own: the steps already say it (READING_TEXT_STAGE).
            detail=None,
        )

        with tqdm(total=len(lines)) as progress_bar:
            for part_start in range(0, len(lines), READ_TEXT_BATCH_SIZE):
                part = lines[part_start : part_start + READ_TEXT_BATCH_SIZE]
                page_indexes = sorted({page_index for page_index, _ in part})
                part_text = self.full_model.predict_ocr(
                    [chapter_pages[page_index] for page_index in page_indexes],
                    [
                        [
                            box
                            for line_page_index, box in part
                            if line_page_index == page_index
                        ]
                        for page_index in page_indexes
                    ],
                    batch_size=READ_TEXT_BATCH_SIZE,
                )

                for page_index, page_text in zip(page_indexes, part_text):
                    text_on_each_page[page_index] += page_text

                progress_bar.update(len(part))
                report_progress(pages_done=part_start + len(part))

        return text_on_each_page

    def save_cropped_panels(
        self,
        image_as_np_array,
        predictions,
        output_folder,
    ):
        # Ensure the output directory exists
        if not os.path.exists(output_folder):
            os.makedirs(output_folder)  # Create the directory if it doesn't exist

        bboxes = predictions["panels"]
        hidden = self.get_hidden_texts_for_page(image_as_np_array, predictions)
        # One blanked copy of the page for each set of lines hidden (images next to each other often hide the same ones).
        blanked_pages = {}

        for i, bbox in enumerate(bboxes):
            crop_box = get_panel_crop_box(bbox, image_as_np_array)

            if crop_box is None:
                print(f"Skipping invalid panel {i + 1}: {bbox}")
                continue

            x_min, y_min, x_max, y_max = crop_box

            page = image_as_np_array
            if hidden[i]:
                key = tuple(map(tuple, hidden[i]))
                if key not in blanked_pages:
                    blanked_pages[key] = get_page_with_texts_blanked(
                        image_as_np_array,
                        hidden[i],
                        get_boxes_on_page(
                            predictions.get("texts") or [], image_as_np_array
                        ),
                    )[0]
                page = blanked_pages[key]

            # Crop the image
            cropped_image = page[y_min:y_max, x_min:x_max]

            # Save the cropped image
            output_path = os.path.join(output_folder, f"panel_{i + 1}.png")

            # Convert the cropped NumPy array to a PIL Image
            pil_image = Image.fromarray(cropped_image)
            # The page's height goes in the panel's file, because the "Best" upscaler (MangaJaNai) picks its model by the page's height.
            pil_image.save(
                output_path, pnginfo=get_page_height_info(image_as_np_array.shape[0])
            )
            print(f"Saved: {output_path}")

    def get_hidden_texts_for_page(self, page, page_result):
        """
        For each of the page's panels (as in "page_result"), the dialogue to blank out in it with "Hide repeated text" ("get_hidden_texts"). Nothing when the setting is off, or when Magi didn't say which text is dialogue.
        """
        panels = page_result["panels"]
        flags = page_result.get("is_essential_text")
        if not self.hide_repeated_text or flags is None:
            return [[] for _ in panels]
        crop_boxes = [get_panel_crop_box(panel, page) for panel in panels]
        dialogue = get_boxes_on_page(
            [text for text, flag in zip(page_result["texts"], flags) if flag], page
        )
        boxes, is_full_character = get_crop_boxes_and_flags(page, page_result)
        hidden = iter(
            get_hidden_texts(
                boxes,
                dialogue,
                is_full_character,
                get_line_panels(page_result),
            )
        )
        return [next(hidden) if box is not None else [] for box in crop_boxes]

    def get_data_from_images(self, input_directory, reading_direction="rtl"):
        """
        Everything Magi finds on each page (panels, text boxes, what the text says, which text is dialogue, etc.), in reading order. "reading_direction" is "auto" (see "get_saved_reading_direction"), "rtl" (manga), "ltr" (comics), "4koma" (strips, top to bottom) or "webtoon" (vertical scroll).
        """
        chapter_pages_image_numpy_array = self.get_chapter_pages_image_numpy_array(
            input_directory
        )
        per_page_results = self.get_per_page_results(chapter_pages_image_numpy_array)

        reading_direction, is_automatic, nothing_saved = (
            get_automatic_reading_direction(reading_direction, input_directory)
        )
        if is_automatic and reading_direction == "rtl":
            reading_direction = get_reading_direction_from_panels(
                per_page_results, nothing_saved
            )

        return apply_reading_direction(
            per_page_results, chapter_pages_image_numpy_array, reading_direction
        )

    def get_panels_for_chapter(
        self,
        input_directory,
        output_directory,
        selected_input_directory,
        reading_direction="rtl",
        group_by_page=False,
        read_text=False,
    ):
        """
        "reading_direction" is "auto" (from the MangaDex download, or else guessed from the images: see "get_saved_reading_direction"), "rtl" (manga, right to left), "ltr" (comics, left to right), "4koma" (strips, top to bottom, right strip first) or "webtoon" (vertical scroll: the chapter is joined into one strip, see "find_webtoon_panels").
        "group_by_page" saves each page's panels in their own "page_x" folder. Otherwise, all of the chapter's panels are saved together, numbered in reading order.
        "read_text" also reads the dialogue on the pages and saves it next to the panels (see "save_panel_text"), so Images to Video doesn't have to read the text on every panel later.
        "selected_input_directory" is the top-level directory the user picked. The output path keeps the whole path from that directory down (e.g. "One Piece/Vol 1/Ch 1") so different series don't overwrite each other.
        """
        print(f"Splitting into panels: {input_directory}")

        series_and_chapter_name_directory = get_relative_output_path(
            input_directory, selected_input_directory
        )
        chapter_pages_image_numpy_array = self.get_chapter_pages_image_numpy_array(
            input_directory
        )

        @time_it(custom_execution_time_name="Magi AI Model Split into Panels")
        def get_panels():
            self.get_panels_using_local_cpu(
                chapter_pages_image_numpy_array,
                series_and_chapter_name_directory,
                output_directory,
                chapter_input_directory=input_directory,
                reading_direction=reading_direction,
                group_by_page=group_by_page,
                read_text=read_text,
            )

        get_panels()

    def get_panels_using_local_cpu(
        self,
        chapter_pages_image_numpy_array,
        series_and_chapter_name_directory,
        output_directory,
        chapter_input_directory="",
        reading_direction="rtl",
        group_by_page=False,
        read_text=False,
    ):
        panels_output_dir = get_panels_folder(
            output_directory, series_and_chapter_name_directory, group_by_page
        )
        # E.g. Magi re-run on its own earlier output: the new panels would replace the images being split.
        if chapter_input_directory and paths_overlap(
            panels_output_dir, chapter_input_directory
        ):
            raise RuntimeError(
                f"The panels would be saved over the images being split ({chapter_input_directory}). Please pick a different output folder."
            )

        reading_direction, is_automatic, nothing_saved = (
            get_automatic_reading_direction(reading_direction, chapter_input_directory)
        )

        if reading_direction != "webtoon" and looks_like_webtoon(
            chapter_pages_image_numpy_array
        ):
            print(
                "These images are much taller than pages, so they're split as a webtoon (vertical scroll)."
            )
            reading_direction = "webtoon"

        if reading_direction == "webtoon":
            chapter_pages_image_numpy_array = [
                join_webtoon_strip(chapter_pages_image_numpy_array)
            ]

        from panelyze.gui_classes.ProgressPanel import report_progress

        # The stages shown in the Status view, like Images to Video's. The text is only read here for a Pipeline that also makes a video (see "save_panel_text").
        reads_text = read_text and not group_by_page and reading_direction != "webtoon"
        report_progress(
            stages=(
                FINDING_PANELS_STAGE,
                SAVING_PANELS_STAGE,
                *((FINDING_TEXT_STAGE, READING_TEXT_STAGE) if reads_text else ()),
            ),
            stage=FINDING_PANELS_STAGE,
            # Each chapter starts counting pages again (the text stages of the chapter before count text boxes).
            unit="pages",
        )
        per_page_predictions = self.predict_panels(
            chapter_pages_image_numpy_array, reading_direction
        )
        # The 4-koma check needs the panels, so with "Automatic" they're found in manga order first.
        if is_automatic and reading_direction == "rtl":
            reading_direction = get_reading_direction_from_panels(
                per_page_predictions, nothing_saved
            )

        per_page_results = apply_reading_direction(
            per_page_predictions,
            chapter_pages_image_numpy_array,
            reading_direction,
        )

        if self.split_tall_panels:
            per_page_results = [
                {
                    **page_result,
                    "panels": [
                        piece
                        for panel in page_result["panels"]
                        for piece in split_tall_panel(
                            panel, page, page_result.get("texts") or []
                        )
                    ],
                }
                for page, page_result in zip(
                    chapter_pages_image_numpy_array, per_page_results
                )
            ]

        per_page_results = remove_junk_panels(
            per_page_results, chapter_pages_image_numpy_array
        )
        if reading_direction != "webtoon":
            for page_number, page in enumerate(chapter_pages_image_numpy_array):
                per_page_results[page_number], (lines, characters, drawings) = (
                    show_lost_content(
                        per_page_results[page_number],
                        page,
                        reading_direction,
                        skip_side_text=self.skip_side_text,
                        full_characters=self.show_full_characters,
                        bubbles_with_speaker=self.bubbles_with_speaker,
                    )
                )
                if lines or characters or drawings:
                    print(
                        f"Page {page_number + 1}: showed {lines} line(s), {characters} character(s) and {drawings} drawing(s) that were in no panel."
                    )
        report_text_problems(
            per_page_results,
            chapter_pages_image_numpy_array,
            # Lines shown twice are hidden with "Hide repeated text", or shown twice on purpose with "Show full characters".
            report_twice=not (self.show_full_characters or self.hide_repeated_text),
        )

        # Remove this chapter's panels from any previous run first. Otherwise, if this run finds fewer panels or pages, the old leftover panels would get mixed in with the new ones. (It's never the folder being split: see the check at the top.)
        remove_old_panels(panels_output_dir)

        # Only the chosen version is saved. Not grouped panels are first saved page by page in a temporary folder, so they can be numbered in reading order across the whole chapter.
        pages_dir = (
            panels_output_dir if group_by_page else tempfile.mkdtemp(prefix="panelyze-")
        )

        report_progress(
            stage=SAVING_PANELS_STAGE,
            pages_done=0,
            pages_total=len(per_page_results),
            detail=None,
        )
        try:
            for i, (image_as_np_array, page_result_predictions) in enumerate(
                zip(chapter_pages_image_numpy_array, per_page_results)
            ):
                self.save_cropped_panels(
                    image_as_np_array,
                    page_result_predictions,
                    f"{pages_dir}/page_{i + 1}",
                )
                report_progress(pages_done=i + 1)

            if not group_by_page:
                copy_panels_to_one_level_directory(pages_dir, panels_output_dir)

            # A direction saved by the MangaDex download goes along with the panels, so Images to Video (on "Automatic") reads their text in the same order.
            if is_automatic and not nothing_saved:
                os.makedirs(panels_output_dir, exist_ok=True)
                with open(
                    os.path.join(panels_output_dir, READING_DIRECTION_FILE_NAME),
                    "w",
                    encoding="utf-8",
                ) as file:
                    file.write(reading_direction)
        finally:
            if not group_by_page:
                shutil.rmtree(pages_dir, ignore_errors=True)

        # Only for panels saved together. That's the folder Images to Video reads. A webtoon strip is far too tall for Magi to read its text in one go, so Images to Video reads it from the panels instead.
        if read_text and not group_by_page and reading_direction != "webtoon":
            self.save_panel_text(
                chapter_pages_image_numpy_array,
                per_page_results,
                panels_output_dir,
                reading_direction,
            )

        return per_page_results

    def save_panel_text(
        self, chapter_pages, per_page_panels, panels_output_dir, reading_direction
    ):
        """
        Read the dialogue on whole pages and save it as one list of lines for each saved panel, in "PANEL_TEXT_FILE_NAME" next to the panels. Reading whole pages is much faster than reading every panel on its own: Magi looks at each image at the same size, so one page costs about as much as one panel, and a page has several panels.
        """
        from panelyze.gui_classes.ProgressPanel import report_progress

        print("Reading the text on the pages for Images to Video...")
        report_progress(
            pages_done=None, pages_total=None, detail="Reading the text on the pages..."
        )
        per_page_text = apply_reading_direction(
            self.get_per_page_results(chapter_pages), chapter_pages, reading_direction
        )

        panel_text = []
        for page, page_panels, page_text in zip(
            chapter_pages, per_page_panels, per_page_text
        ):
            # The same panels "save_cropped_panels" saves, in the same order, so line "n" belongs to "panel_n".
            panel_boxes, is_full_character = get_crop_boxes_and_flags(page, page_panels)
            panel_text += get_dialogue_for_each_panel(
                page_text,
                panel_boxes,
                self.hide_repeated_text,
                is_full_character,
                page,
                get_line_panels(page_panels),
                get_boxes_on_page(
                    [
                        text
                        for text, is_dialogue in zip(
                            page_panels.get("texts") or [],
                            page_panels.get("is_essential_text") or [],
                        )
                        if is_dialogue
                    ],
                    page,
                ),
            )

        with open(
            os.path.join(panels_output_dir, PANEL_TEXT_FILE_NAME), "w", encoding="utf-8"
        ) as file:
            json.dump(panel_text, file, ensure_ascii=False, indent=1)
