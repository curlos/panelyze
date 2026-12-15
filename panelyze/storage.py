"""
Everywhere Panelyze keeps files on this computer (what the tabs saved, and the models it downloaded), for Settings → Storage. Every path comes from the app's own constants, never from what the user types, and deleting a row only deletes that row's own paths.
"""

import os
import shutil
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from panelyze import janai
from panelyze.EmotionAnalyzer import (
    EMOTION_CACHE_FOLDER,
    EMOTION_MODEL_NAME,
    EMOTION_MODEL_REVISION,
)
from panelyze import utils
from panelyze.gui_classes.ProgressPanel import format_size
from panelyze import default_settings
from panelyze.default_settings import OUTPUT_SUBFOLDERS, get_output_directory

# How much each download takes on disk (unzipped; checked 2026-11-26), shown before it's downloaded. The same as what Storage shows once it's there. Kept here instead of asked for online, so Settings shows them right away and without internet.
# waifu2x for this computer, without the photo model it doesn't use (see "download_missing_waifu2x" in waifu2x.py).
WAIFU2X_DOWNLOAD_BYTES = {"darwin": 54_085_110, "win32": 35_850_701}.get(
    sys.platform, 38_837_190
)
# Only the 2x models, taken out of the zips on GitHub (the whole zips are 433 MB and 159 MB, see "download_missing_model_file" in janai.py). On a Mac, a Core ML copy of each model is added the first time it's used.
MANGA_MODELS_DOWNLOAD_BYTES = 235_960_402
COLOR_MODEL_DOWNLOAD_BYTES = 16_198_963
# Magi's model file, and the emotion model's file and settings. They can't change: each is pinned to one commit ("MAGI_MODEL_REVISION" in magi.py, "EMOTION_MODEL_REVISION" in EmotionAnalyzer.py).
MAGI_DOWNLOAD_BYTES = 2_063_693_064
# What Magi takes on disk once downloaded: its model file, plus TrOCR's text settings and Hugging Face's own small files (measured). Shown in Storage, so the number is the same before and after.
MAGI_DISK_BYTES = 2_065_050_694
EMOTION_DOWNLOAD_BYTES = 331_156_595
EMOTION_PAGE_URL = (
    "https://huggingface.co/j-hartmann/emotion-english-distilroberta-base"
)

WAIFU2X_PAGE_URL = "https://github.com/nihui/waifu2x-ncnn-vulkan/releases"
# The same as "MAGI_MODEL_PAGE_URL" in magi.py, which isn't imported here: it loads PyTorch (slow), and Settings is built when the app starts.
MAGI_PAGE_URL = "https://huggingface.co/ragavsachdeva/magiv2"
# The same as "MAGI_MODEL_REVISION" in magi.py (see "MAGI_PAGE_URL").
MAGI_MODEL_REVISION = "fbc890fec52977142e8ee00bfe26e9458b65517c"
# Magi's folders in the Hugging Face cache: Magi itself, and TrOCR's text settings it loads with it (see "magi_model/processing_magiv2.py"). Its ResNet-50 part comes with Magi's own file ("use_pretrained_backbone" is false in "magi_model/full_config.json"), so it isn't downloaded separately. Other apps share the cache, so nothing else in it is ever touched.
MAGI_CACHE_FOLDERS = (
    "models--ragavsachdeva--magiv2",
    "models--microsoft--trocr-base-printed",
)
# The same as "PANELS_MODEL_FILE" in magi.py (see "MAGI_PAGE_URL").
PANELS_MODEL_FILE = os.path.join(
    default_settings.CODE_FOLDER, "magi_model", "panels_fp16.safetensors"
)

# What a model row's status is ("not running": Ollama, when it isn't running or installed; "running": Ollama itself, installed and running; "to be deleted": the GPU PyTorch after Delete, until Panelyze starts again).
DOWNLOADED, NOT_DOWNLOADED, BUILT_IN, NOT_RUNNING, RUNNING, TO_BE_DELETED = (
    "downloaded",
    "not downloaded",
    "built in",
    "not running",
    "running",
    "to be deleted",
)
# Where Ollama keeps its models (its own OLLAMA_MODELS setting, or its default folder), for the free space line.
OLLAMA_MODELS_FOLDER = os.environ.get("OLLAMA_MODELS") or os.path.join(
    os.path.expanduser("~"), ".ollama", "models"
)
# The Storage group of Translate's Ollama models.
OLLAMA_GROUP = "Ollama translators"
# Set by the Cancel button of an Ollama model's download (see "download_ollama_model_with_progress").
ollama_download_cancelled = threading.Event()


@dataclass
class StorageRow:
    name: str
    # The files and folders the row's size is counted from, and the only ones its Delete deletes.
    paths: list = field(default_factory=list)
    # The folder its Open button opens. None for no Open button.
    folder_to_open: str | None = None
    can_delete: bool = False
    # For a model: what it's for, where it comes from, its status, how big its download is, and what downloads it.
    description: str = ""
    url: str = ""
    status: str = ""
    # In bytes (0 for none).
    download_size: int = 0
    # For a model: what it's for ("Upscaling", ...), shown as the heading of the box its kind is in.
    group: str = ""
    # For an Ollama model: the small heading it's under in its box ("For 8 GB RAM or more"), as in Translate's "Manage Ollama models".
    heading: str = ""
    # What it returns isn't used, except False: the download was cancelled.
    download: Callable[[], object] | None = None
    # For an Ollama model: what stops its download ("download" then returns False), what uninstalls it (through Ollama, instead of deleting "paths"), and its size as Ollama counts it (instead of adding up "paths").
    cancel: Callable[[], object] | None = None
    delete: Callable[[], object] | None = None
    size: int | None = None
    # An Ollama model made for more memory than this computer has: its Download is off, as in "Manage Ollama models".
    too_big: bool = False
    # In "Download everything"'s list: the tabs it's for ("Translate, Images to Video").
    used_for: str = ""


def get_hugging_face_cache():
    """
    Where Hugging Face keeps its downloads: "~/.cache/huggingface/hub", unless HF_HOME (or another of Hugging Face's settings) says otherwise.
    """
    from huggingface_hub import constants

    # huggingface-hub 0.17.3 (pinned until spec 01 moved to 0.36.2) only has "HUGGINGFACE_HUB_CACHE". Newer versions have "HF_HUB_CACHE", which is what their transformers downloads to (it also follows an HF_HUB_CACHE setting), so that one is used when it's there.
    return getattr(constants, "HF_HUB_CACHE", constants.HUGGINGFACE_HUB_CACHE)


def get_size(paths):
    """
    The size of the files and folders in "paths" (0 for one that isn't there). A link counts as the link itself, not what it points to: the Hugging Face cache links each file to a copy of it in the same folder, which would otherwise be counted twice.
    """
    total = 0
    for path in paths:
        if os.path.isdir(path) and not os.path.islink(path):
            total += utils.get_folder_size(path)
        else:
            try:
                total += os.lstat(path).st_size
            except OSError:
                # Not there (anymore), or can't be read: it counts as nothing, so the sizes never get stuck.
                continue
    return total


def get_disk(path):
    """
    Where the disk "path" is on starts (e.g. "/" or "E:\\"), or None when it isn't there.
    """
    folder = utils.get_closest_existing_folder(path)
    while folder is not None and not os.path.ismount(folder):
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    return folder


def get_disks(paths):
    """
    Each disk "paths" are on (the saved files and the models), as (its name, its free bytes, its total bytes): ("This computer", 50.4 GB, 494 GB). A Panelyze folder picked on an external drive gets one of its own, named after the drive.
    """
    disks = {}
    for path in paths:
        disk = get_disk(path)
        # A drive that isn't there (e.g. unplugged) or can't be asked gets no line.
        if disk is None or disk in disks:
            continue
        try:
            disks[disk] = shutil.disk_usage(disk)
        except OSError:
            continue

    home_disk = get_disk(os.path.expanduser("~"))
    return [
        (
            "This computer"
            if disk == home_disk
            else os.path.basename(disk.rstrip("\\/")) or disk,
            usage.free,
            usage.total,
        )
        for disk, usage in disks.items()
    ]


def get_model_folders():
    """
    Where the downloaded models are kept (for "get_disks").
    """
    return [
        utils.DOWNLOADED_WAIFU2X_FOLDER,
        janai.MODELS_FOLDER,
        get_hugging_face_cache(),
        OLLAMA_MODELS_FOLDER,
    ]


def delete_paths(row):
    """
    Delete the row's files and folders, and nothing else.
    """
    # A JaNai model that's loaded is forgotten too (first, so it's also forgotten if a delete fails half-way), so the next upscale downloads, converts and loads it again, as after reopening the app (instead of using the one in memory without its files).
    for key in [key for key in janai._loaded_upscalers if key[0] in row.paths]:
        del janai._loaded_upscalers[key]
    from panelyze import gpu_detection

    for path in row.paths:
        # Windows can't delete the GPU PyTorch while the app uses it: it's deleted the next time Panelyze starts (see "get_remove_marker").
        if path == gpu_detection.GPU_PYTORCH_FOLDER:
            if os.path.isdir(path):
                open(gpu_detection.get_remove_marker(), "w").close()
        elif os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.remove(path)


def get_panelyze_folder(storage):
    return (
        default_settings.DEV_OUTPUT_FOLDER
        or storage.get("panelyze_folder")
        or default_settings.PANELYZE_FOLDER
    )


def get_saved_files_rows(storage):
    """
    One row for each tool's folder. When running from source, they're all in this repo's or worktree's own folder (see "get_dev_output_folder"), never another one's.
    """
    rows = []
    for setting_key, subfolder in OUTPUT_SUBFOLDERS.items():
        folder = get_output_directory(storage, setting_key)
        rows.append(
            StorageRow(
                # The folder's own name (e.g. "Upscaled Images"), so it matches what's in Finder.
                name=subfolder,
                paths=[folder],
                folder_to_open=folder,
                # A folder picked in a tab could be any folder (even the Desktop), so only the tool's own folder inside the Panelyze folder can be deleted here.
                can_delete=folder
                == os.path.join(get_panelyze_folder(storage), subfolder),
            )
        )
    return rows


def get_model_files(prefix):
    """
    The model files in the models folder whose names start with "prefix", and their Core ML copies (".mlpackage" folders, made the first time they run on a Mac).
    """
    if not os.path.isdir(janai.MODELS_FOLDER):
        return []
    return [
        os.path.join(janai.MODELS_FOLDER, name)
        for name in sorted(os.listdir(janai.MODELS_FOLDER))
        if name.startswith(prefix)
    ]


def download_manga_models():
    # One zip has all 7 models, so asking for any missing one downloads them all.
    missing_files = [
        file_name
        for file_name in janai.MANGA_MODEL_FILES.values()
        if not os.path.exists(os.path.join(janai.MODELS_FOLDER, file_name))
    ]
    if missing_files:
        janai.download_model_file(missing_files[0], janai.MANGA_MODELS_ZIP_URL)


def download_color_model():
    janai.download_model_file(janai.COLOR_MODEL_FILE, janai.COLOR_MODEL_ZIP_URL)


def download_waifu2x():
    from panelyze.waifu2x import download_waifu2x

    download_waifu2x()


def download_magi():
    # Its progress shows in the Status view (see "load_full_magi_model").
    print(
        f"Downloading the Magi model ({format_size(MAGI_DOWNLOAD_BYTES)}) from {MAGI_PAGE_URL}..."
    )
    from panelyze.magi import load_full_magi_model

    # Loading it downloads it the first time. The loaded model isn't kept.
    load_full_magi_model()


def get_waifu2x_row():
    row = StorageRow(
        name="waifu2x",
        description='Upscales images with the "Standard" model.',
        url=WAIFU2X_PAGE_URL,
        download_size=WAIFU2X_DOWNLOAD_BYTES,
        download=download_waifu2x,
    )
    if os.path.isdir(utils.DOWNLOADED_WAIFU2X_FOLDER):
        row.status = DOWNLOADED
        row.paths = [utils.DOWNLOADED_WAIFU2X_FOLDER]
        row.folder_to_open = utils.DOWNLOADED_WAIFU2X_FOLDER
        row.can_delete = True
    elif utils.is_running_as_packaged_app():
        # The packaged app comes with it (its self-test checks it's there).
        row.status = BUILT_IN
    else:
        row.status = NOT_DOWNLOADED
    return row


def get_janai_row(name, description, prefix, needed_files, download_size, download):
    paths = get_model_files(prefix)
    is_downloaded = all(
        os.path.exists(os.path.join(janai.MODELS_FOLDER, file_name))
        for file_name in needed_files
    )
    return StorageRow(
        name=name,
        description=description,
        url=janai.MODELS_PAGE_URL,
        paths=paths,
        folder_to_open=janai.MODELS_FOLDER if paths else None,
        # Also when only some of its files are there (e.g. a download that stopped half-way).
        can_delete=bool(paths),
        status=DOWNLOADED if is_downloaded else NOT_DOWNLOADED,
        download_size=download_size,
        download=download,
    )


def is_hugging_face_model_downloaded(repo, revision, file_name="pytorch_model.bin"):
    """
    Whether the model file of that exact version is in the Hugging Face cache. Its folder alone isn't enough: a download that stopped half-way leaves one too.
    """
    from huggingface_hub import try_to_load_from_cache

    return isinstance(
        try_to_load_from_cache(
            repo,
            file_name,
            revision=revision,
            cache_dir=get_hugging_face_cache(),
        ),
        str,
    )


def get_magi_row():
    cache = get_hugging_face_cache()
    paths = [os.path.join(cache, folder) for folder in MAGI_CACHE_FOLDERS]
    existing_paths = [path for path in paths if os.path.isdir(path)]
    return StorageRow(
        name="Magi (full model)",
        description="Finds and reads the text (for Translate, and videos timed by a voice or reading speed), and builds the panels-only model when running from source.",
        url=MAGI_PAGE_URL,
        paths=existing_paths,
        folder_to_open=existing_paths[0] if existing_paths else None,
        # Also when only part of it is there (e.g. a download that stopped half-way).
        can_delete=bool(existing_paths),
        status=DOWNLOADED
        if is_hugging_face_model_downloaded("ragavsachdeva/magiv2", MAGI_MODEL_REVISION)
        else NOT_DOWNLOADED,
        download_size=MAGI_DISK_BYTES,
        download=download_magi,
    )


def download_emotion_model():
    from panelyze.EmotionAnalyzer import load_emotion_pipeline

    print(
        f"Downloading the emotion model ({format_size(EMOTION_DOWNLOAD_BYTES)}) from {EMOTION_PAGE_URL}..."
    )
    # Loading it downloads it the first time. The loaded model isn't kept.
    load_emotion_pipeline()


def get_emotion_row():
    # Only its own folder in the Hugging Face cache, which other apps share.
    folder = os.path.join(get_hugging_face_cache(), EMOTION_CACHE_FOLDER)
    # Also when only part of it is there (e.g. a download that stopped half-way).
    is_there = os.path.isdir(folder)
    return StorageRow(
        name="Emotion English DistilRoBERTa",
        description='Finds the emotion of each line, so Azure reads it in a matching voice style (Images to Video, with Azure\'s "Auto" voice style).',
        url=EMOTION_PAGE_URL,
        paths=[folder] if is_there else [],
        folder_to_open=folder if is_there else None,
        can_delete=is_there,
        status=DOWNLOADED
        if is_hugging_face_model_downloaded(EMOTION_MODEL_NAME, EMOTION_MODEL_REVISION)
        else NOT_DOWNLOADED,
        download_size=EMOTION_DOWNLOAD_BYTES,
        download=download_emotion_model,
    )


def get_reading_model_rows():
    """
    Translate's reading and erasing models (Hayai OCR and LaMa, see "READING_MODELS" in translate.py), each only its own folder in the Hugging Face cache, like the emotion model.
    """
    from panelyze.translate import READING_MODELS, download_hayai, download_lama

    descriptions = {
        "Hayai OCR": "Reads the Japanese text on the pages Translate translates.",
        "LaMa": "Paints over the text on artwork (outside speech bubbles) before Translate letters the translation.",
    }
    downloads = {"Hayai OCR": download_hayai, "LaMa": download_lama}
    rows = []
    for name, model, file, revision, size in READING_MODELS:
        folder = os.path.join(
            get_hugging_face_cache(), "models--" + model.replace("/", "--")
        )
        # Also when only part of it is there (e.g. a download that stopped half-way).
        is_there = os.path.isdir(folder)
        rows.append(
            StorageRow(
                name=name,
                description=descriptions[name],
                url=f"https://huggingface.co/{model}",
                paths=[folder] if is_there else [],
                folder_to_open=folder if is_there else None,
                can_delete=is_there,
                status=DOWNLOADED
                if is_hugging_face_model_downloaded(model, revision, file)
                else NOT_DOWNLOADED,
                download_size=size,
                download=downloads[name],
            )
        )
    return rows


def download_ollama_model_with_progress(model):
    """
    Download an Ollama model as a job, with how many GB are done in the Status view and the Cancel of "ollama_download_cancelled". Returns False when it was cancelled. Used by Storage and by Translate's "Manage Ollama models".
    """
    from panelyze.gui_classes.ProgressPanel import report_progress
    from panelyze.translate import download_ollama_model

    ollama_download_cancelled.clear()
    report_progress(
        chapter=1,
        chapters=1,
        group_label="Model",
        pages_done=0,
        pages_total=None,
        unit="GB",
        detail=None,
    )
    try:
        # Stops with a clear message if there isn't the model's size + 2 GB free.
        return download_ollama_model(
            model,
            report=lambda done_gb, total_gb: report_progress(
                pages_done=round(done_gb, 1), pages_total=round(total_gb, 1)
            ),
            is_cancelled=ollama_download_cancelled.is_set,
        )
    finally:
        report_progress(
            chapter=None, chapters=None, pages_done=None, pages_total=None, unit=None
        )


def start_or_install_ollama():
    """
    Storage's and "Manage Ollama models"' Start or Install Ollama button. True once Ollama answers, False when it was cancelled; an error when it couldn't be started.
    """
    from panelyze.ollama_setup import get_install_question, make_sure_ollama_runs
    from panelyze.utils import DownloadCancelled

    ollama_download_cancelled.clear()
    try:
        # Clicking "Install Ollama" was the yes; not to installing a broken one again (Translate asks that).
        if not make_sure_ollama_runs(
            ask=lambda question: question == get_install_question(),
            is_cancelled=ollama_download_cancelled.is_set,
        ):
            raise RuntimeError(
                "Ollama won't start, even after restarting it. Restart your PC and try again, or install Ollama again from ollama.com."
                if sys.platform == "win32"
                else "Ollama couldn't be started. Open it yourself, then try again."
            )
        return True
    except DownloadCancelled:
        return False


def get_ollama_model_url(model):
    # "hf.co/pfnet/plamo-3-translate-8b-GGUF:Q4_K_M" is on Hugging Face; "translategemma:12b" is in Ollama's own library.
    if model.startswith("hf.co/"):
        return "https://huggingface.co/" + model.removeprefix("hf.co/").split(":")[0]
    return "https://ollama.com/library/" + model.split(":")[0]


def get_ollama_model_rows():
    """
    Translate's Ollama models: every suggested one (downloaded or not, with Download or Uninstall, as in Translate's "Manage Ollama models"), then any other model downloaded with Ollama. Ollama keeps them, so they're downloaded and uninstalled through it, never by deleting files. One line instead when Ollama isn't running.
    """
    from panelyze.translate import (
        OLLAMA_MODELS,
        delete_ollama_model,
        get_model_size_gb,
        get_ram_gb,
        is_too_big,
        list_installed_ollama_models,
    )

    installed = list_installed_ollama_models()
    if installed is None:
        from panelyze.ollama_setup import (
            INSTALLER_SIZES,
            can_install,
            find_ollama_app,
            is_ollama_installed,
        )

        is_installed = is_ollama_installed()
        # Only its app can be started: an "ollama" command alone (e.g. Homebrew's) is started by the user.
        can_start = find_ollama_app() is not None
        return [
            StorageRow(
                name="Ollama",
                description=(
                    "Ollama isn't running. It's needed for the free translators that run on this computer."
                    + (
                        ""
                        if can_start or not is_installed
                        else " Start it yourself (ollama serve)."
                    )
                    if is_installed or not can_install()
                    else "Ollama isn't installed. It's needed for the free translators that run on this computer: Install downloads it from ollama.com and installs it."
                ),
                url="https://ollama.com",
                status=NOT_RUNNING,
                # Its button starts it, or installs it (the button is the yes: it says "Install Ollama" and the size).
                download_size=0
                if is_installed
                else INSTALLER_SIZES.get(sys.platform, 0),
                download=start_or_install_ollama
                if can_start or (not is_installed and can_install())
                else None,
                cancel=ollama_download_cancelled.set,
            )
        ]
    from panelyze.ollama_setup import (
        find_ollama_app,
        find_ollama_uninstaller,
        open_ollama_uninstaller,
    )

    # Ollama itself first: its size, and Uninstall where its own uninstaller is (Windows).
    app = find_ollama_app()
    can_uninstall = find_ollama_uninstaller() is not None
    rows = [
        StorageRow(
            name="Ollama",
            # A Mac has no uninstaller to run.
            description="Runs the free translators on this computer."
            + (
                " To uninstall it, move Ollama.app to the Trash."
                if sys.platform == "darwin" and app
                else ""
            ),
            url="https://ollama.com",
            status=RUNNING,
            paths=[os.path.dirname(app) if sys.platform == "win32" else app]
            if app
            else [],
            can_delete=can_uninstall,
            delete=open_ollama_uninstaller if can_uninstall else None,
        )
    ]
    ram_gb = get_ram_gb()
    for model, info in OLLAMA_MODELS.items():
        is_installed = model in installed
        rows.append(
            StorageRow(
                too_big=is_too_big(get_model_size_gb(model), ram_gb),
                heading=f"For {info['memory_gb']} GB RAM or more",
                name=info["name"],
                description=info["about"],
                url=get_ollama_model_url(model),
                status=DOWNLOADED if is_installed else NOT_DOWNLOADED,
                # "5.3 GB", in GB of 1,000,000,000 bytes, as Ollama counts.
                download_size=round(float(info["size"].split()[0]) * 1e9),
                size=round(installed[model] * 1e9) if is_installed else None,
                download=None
                if is_installed
                else lambda model=model: download_ollama_model_with_progress(model),
                cancel=ollama_download_cancelled.set,
                can_delete=is_installed,
                delete=(lambda model=model: delete_ollama_model(model))
                if is_installed
                else None,
            )
        )
    rows += [
        StorageRow(
            heading="Other downloaded models",
            name=model,
            # No link: it came from somewhere outside Panelyze.
            description="Downloaded with Ollama, not one of Panelyze's suggested models.",
            status=DOWNLOADED,
            size=round(size_gb * 1e9),
            can_delete=True,
            delete=lambda model=model: delete_ollama_model(model),
        )
        for model, size_gb in installed.items()
        if model not in OLLAMA_MODELS
    ]
    return rows


def get_panels_model_row():
    return StorageRow(
        name="Magi (panels only)",
        description="Finds the panels. The small part of the full Magi model that finds panels, included with Panelyze, so nothing needs to be downloaded for it.",
        url=MAGI_PAGE_URL,
        status=BUILT_IN if os.path.exists(PANELS_MODEL_FILE) else NOT_DOWNLOADED,
    )


# The "Use my GPU" download (packaged Windows app only), so its Cancel button can stop it.
gpu_pytorch_process_manager = None


def download_gpu_pytorch():
    global gpu_pytorch_process_manager
    from panelyze import gpu_detection

    gpu_pytorch_process_manager = utils.ProcessManager()
    return gpu_detection.download_gpu_pytorch(
        gpu_detection.get_this_pcs_build(), gpu_pytorch_process_manager
    )


def cancel_gpu_pytorch_download():
    if gpu_pytorch_process_manager:
        gpu_pytorch_process_manager.cancel_process()


def get_gpu_pytorch_rows():
    """
    "Use my GPU": in the packaged Windows app, on a PC with a supported AMD or NVIDIA card, the PyTorch that runs Magi and "Best" on it (the app comes with the one for the processor). The same from source: its own folder, next to the venv's CPU PyTorch.
    """
    from panelyze import gpu_detection

    if sys.platform != "win32":
        return []
    build = gpu_detection.get_this_pcs_build()
    if not build:
        return []
    folder = gpu_detection.GPU_PYTORCH_FOLDER
    row = StorageRow(
        name="GPU PyTorch",
        description=f'Runs Magi and the "Best" upscaler on your GPU ({build["gpu_name"]}), several times faster than on the CPU. Once downloaded, Panelyze restarts by itself to use it.',
        url="https://pytorch.org"
        if build["kind"] == "nvidia"
        else "https://github.com/ROCm/TheRock",
        download_size=int(gpu_detection.DOWNLOAD_SIZE_GB[build["kind"]] * 1e9),
        download=download_gpu_pytorch,
        cancel=cancel_gpu_pytorch_download,
    )
    if os.path.exists(gpu_detection.get_remove_marker()):
        row.status = TO_BE_DELETED
        row.download = None
    # Like "use_gpu_pytorch_if_installed": only used when its torch is there.
    elif os.path.isdir(os.path.join(folder, "torch")):
        row.status = DOWNLOADED
        row.paths = [folder]
        row.folder_to_open = folder
        row.can_delete = True
    else:
        row.status = NOT_DOWNLOADED
    return [row]


def get_best_upscale_rows():
    return [
        get_janai_row(
            "MangaJaNai (7 models)",
            'The "Best" upscale models for black and white manga, one for each common page height.',
            "2x_MangaJaNai_",
            janai.MANGA_MODEL_FILES.values(),
            MANGA_MODELS_DOWNLOAD_BYTES,
            download_manga_models,
        ),
        get_janai_row(
            "IllustrationJaNai",
            'The "Best" upscale model for color images.',
            "2x_IllustrationJaNai_",
            [janai.COLOR_MODEL_FILE],
            COLOR_MODEL_DOWNLOAD_BYTES,
            download_color_model,
        ),
    ]


def get_translate_ollama_rows():
    """
    Ollama (to install or start it) and the models Translate's Automatic uses, picked for this computer's memory: PLaMo 3 Translate 8B and TranslateGemma 12B with 16 GB, their 2B and 4B ones with 8 GB. Whatever Translate is set to: "Download everything" is everything Panelyze needs, not what its settings use now.
    """
    from panelyze.translate import (
        OLLAMA_MODELS,
        get_default_model,
        get_model_size_gb,
        get_models_used,
        get_ram_gb,
        is_too_big,
    )

    models = [
        model
        for model in get_models_used(
            {"model": get_default_model("ollama"), "target_language": "english"}
        )
        if model in OLLAMA_MODELS
    ]
    ollama_rows = get_ollama_model_rows()
    ollama = ollama_rows[0]
    if ollama.status == NOT_RUNNING and not ollama.download:
        # Can't be started or installed from here: nothing to download with it.
        return []
    rows = [ollama]
    for model in models:
        name = OLLAMA_MODELS[model]["name"]
        row = next((row for row in ollama_rows if row.name == name), None)
        # While Ollama isn't running its models aren't listed: downloading one it already has only takes a moment.
        rows.append(
            row
            or StorageRow(
                name=name,
                description=OLLAMA_MODELS[model]["about"],
                status=NOT_DOWNLOADED,
                download_size=round(
                    float(OLLAMA_MODELS[model]["size"].split()[0]) * 1e9
                ),
                download=lambda model=model: download_ollama_model_with_progress(model),
                cancel=ollama_download_cancelled.set,
                too_big=is_too_big(get_model_size_gb(model), get_ram_gb()),
            )
        )
    return rows


def get_everything_rows(with_downloaded=False):
    """
    What "Download everything" gets, so nobody waits for a download at each tab (or several, on a slow connection): every model the tabs need, whatever the settings are now. In Settings → Storage's order: the GPU PyTorch (Panelyze restarts to use it), Magi (full model), Translate's reading models, Ollama and Translate's models, the "Best" upscale models and the emotion model of the videos' voice. They're downloaded in another order (see "get_download_order"). As (the ones still to download, whether any was downloaded already). "with_downloaded" also gives the ones that are there already (Ollama: running), for the dialog to show them as done (see "is_to_download").
    """
    rows = []
    for used_for, group_rows in [
        ("Every AI model, on your GPU", get_gpu_pytorch_rows()),
        ("Translate, Images to Video", [get_magi_row()]),
        ("Translate", get_reading_model_rows()),
        ("Translate", get_translate_ollama_rows()),
        ('Upscale ("Best")', get_best_upscale_rows()),
        ("Images to Video (Azure's Auto voice style)", [get_emotion_row()]),
    ]:
        for row in group_rows:
            row.used_for = used_for
            rows.append(row)
    shown = [
        row
        for row in rows
        if is_to_download(row)
        or (with_downloaded and row.status in (DOWNLOADED, RUNNING))
    ]
    return shown, any(row.status == DOWNLOADED for row in rows)


def is_to_download(row):
    return bool(
        row.download and not row.too_big and row.status in (NOT_DOWNLOADED, NOT_RUNNING)
    )


def get_download_order(rows):
    """
    "Download everything" downloads Ollama and its models after the others (the likeliest to fail: its installer, the disk filling up, which stops the rest), and the GPU PyTorch last (Panelyze restarts at the end to use it). The rest in the list's order.
    """
    from panelyze.translate import OLLAMA_MODELS

    ollama_names = {"Ollama", *(model["name"] for model in OLLAMA_MODELS.values())}
    return sorted(
        rows,
        key=lambda row: (
            row.download is download_gpu_pytorch,
            row.name in ollama_names,
        ),
    )


def get_model_rows():
    """
    The models, by what they're for, in the order the tabs use them.
    """
    groups = [
        ("GPU", get_gpu_pytorch_rows()),
        ("Panels and text", [get_panels_model_row(), get_magi_row()]),
        ("Translate", get_reading_model_rows()),
        (OLLAMA_GROUP, get_ollama_model_rows()),
        ("Upscaling", [get_waifu2x_row(), *get_best_upscale_rows()]),
        ("Voices", [get_emotion_row()]),
    ]
    rows = []
    for group, group_rows in groups:
        for row in group_rows:
            row.group = group
            rows.append(row)
    return rows
