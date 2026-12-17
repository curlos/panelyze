"""
Which graphics card this Windows PC has, and which PyTorch makes Magi and the "Best" upscaler run on it (spec 32). PyPI's PyTorch for Windows only uses the processor, which works on every PC but is about 10× slower.

Only the Radeon RX 6700 XT has been tried on a real card. The other rows come from AMD's and PyTorch's lists (checked 2026-12-02); a wrong one means the processor is used, as before.
"""

import importlib.abc
import importlib.machinery
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from functools import lru_cache

from panelyze.default_settings import APP_DATA_FOLDER

# AMD's PyTorch for Windows ("TheRock"): one package per chip family. A card's chip, by its model number ("Radeon RX 6700 XT" → 6700). Laptop cards ("RX 6800M") aren't listed: their chips don't follow the desktop numbers.
AMD_CHIPS = {
    "9070": "gfx1201",
    "9060": "gfx1200",
    "7900": "gfx1100",
    "7800": "gfx1101",
    "7700": "gfx1101",
    "7650": "gfx1102",
    "7600": "gfx1102",
    "6950": "gfx1030",
    "6900": "gfx1030",
    "6800": "gfx1030",
    "6750": "gfx1031",
    "6700": "gfx1031",
    "6650": "gfx1032",
    "6600": "gfx1032",
    "6500": "gfx1034",
    "6400": "gfx1034",
    "5700": "gfx1010",
    "5600": "gfx1010",
    "5500": "gfx1012",
    "5300": "gfx1012",
}
AMD_INDEX_URL = "https://nightly.repo.amd.com/rocm/whl-next/"
# TheRock is a nightly channel, so the version that was tried is pinned.
AMD_TORCH_VERSION = "2.15.0+rocm10.3.0a20261122"
AMD_TORCHVISION_VERSION = "0.29.2+rocm10.3.0a20261122"

# PyTorch's CUDA builds of the pinned torch 2.14.1 (torchvision 0.29.1 is its pair there). CUDA 12.6 runs GTX 900 up to RTX 40; RTX 50 needs CUDA 13.
NVIDIA_TORCH_VERSION = "2.14.1"
NVIDIA_TORCHVISION_VERSION = "0.29.1"

# What each takes once installed (AMD's measured on the RX 6700 XT: 3.9 GB in Settings → Storage; NVIDIA's not measured yet).
DOWNLOAD_SIZE_GB = {"amd": 4.2, "nvidia": 2.5}

# PCI vendor IDs, as Windows gives them ("PCI\VEN_1002&DEV_73DF...").
VENDORS = {"1002": "amd", "10DE": "nvidia", "8086": "intel"}


def list_gpus():
    """
    Each graphics card Windows knows about: [{"name": "AMD Radeon RX 6700 XT", "vendor": "amd"}, ...]. The processor's built-in graphics is listed too. An empty list on a Mac, or if Windows can't say.
    """
    if sys.platform != "win32":
        return []
    try:
        output = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_VideoController | Select-Object Name, PNPDeviceID | ConvertTo-Json",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        return parse_gpu_list(output)
    except (OSError, subprocess.SubprocessError):
        return []


def parse_gpu_list(powershell_json):
    """
    PowerShell's JSON: one object for one card, a list for several, nothing for none.
    """
    try:
        cards = json.loads(powershell_json or "[]")
    except ValueError:
        return []
    if isinstance(cards, dict):
        cards = [cards]

    gpus = []
    for card in cards:
        vendor_match = re.search(
            r"VEN_([0-9A-F]{4})", card.get("PNPDeviceID") or "", re.I
        )
        vendor_id = vendor_match.group(1).upper() if vendor_match else ""
        gpus.append(
            {"name": card.get("Name") or "", "vendor": VENDORS.get(vendor_id, "other")}
        )
    return gpus


def choose_pytorch_build(gpus):
    """
    The PyTorch for the best card that has one: {"kind": "amd", "chip": "gfx1031", "gpu_name": ...}, {"kind": "nvidia", "cuda": "cu126", "gpu_name": ...}, or None (the processor: Intel, built-in graphics only, an old or unknown card). NVIDIA comes first if a PC has both.
    """
    for gpu in gpus:
        if gpu["vendor"] == "nvidia":
            cuda = get_nvidia_cuda(gpu["name"])
            if cuda:
                return {"kind": "nvidia", "cuda": cuda, "gpu_name": gpu["name"]}
    for gpu in gpus:
        if gpu["vendor"] == "amd":
            chip = get_amd_chip(gpu["name"])
            if chip:
                return {"kind": "amd", "chip": chip, "gpu_name": gpu["name"]}
    return None


def get_amd_chip(name):
    # "AMD Radeon RX 6700 XT" → "6700". Built-in graphics ("AMD Radeon(TM) Graphics") has no RX number.
    match = re.search(r"\bRX\s*(\d{4})(?![0-9MS])", name, re.I)
    return AMD_CHIPS.get(match.group(1)) if match else None


def get_nvidia_cuda(name):
    if re.search(r"\bRTX\s*50\d0", name, re.I):
        return "cu130"
    # GTX 900 and newer (Maxwell). Older cards (GTX 700 and before) aren't supported by PyTorch any more.
    if re.search(r"\b(RTX\s*[2-4]0\d0|GTX\s*(9\d0|10\d0|16\d0))", name, re.I):
        return "cu126"
    return None


def get_pip_install_arguments(build):
    """
    What to pass to "pip install" for the build "choose_pytorch_build" picked.
    """
    if build["kind"] == "amd":
        chip = build["chip"]
        return [
            "--index-url",
            AMD_INDEX_URL,
            f"torch[device-{chip}]=={AMD_TORCH_VERSION}",
            f"torchvision[device-{chip}]=={AMD_TORCHVISION_VERSION}",
        ]
    return [
        "--index-url",
        f"https://download.pytorch.org/whl/{build['cuda']}",
        f"torch=={NVIDIA_TORCH_VERSION}",
        f"torchvision=={NVIDIA_TORCHVISION_VERSION}",
    ]


def describe_build(build):
    if build is None:
        return 'No supported AMD or NVIDIA GPU found: Magi and "Best" use the CPU.'
    if build["kind"] == "amd":
        return f"GPU ({build['gpu_name']}): AMD's PyTorch for {build['chip']}"
    return f"GPU ({build['gpu_name']}): PyTorch with CUDA ({build['cuda']})"


# Where the Windows app installs the GPU PyTorch ("Use my GPU" in Settings), packaged or from source (the same folder, so one download serves both). The CPU PyTorch the app (or the venv) comes with stays, and is used again once it's deleted. It's downloaded into "<folder>-downloading" first, and only renamed to this once pip has finished, so a half download is never used.
GPU_PYTORCH_FOLDER = os.path.join(APP_DATA_FOLDER, "gpu-pytorch")
DOWNLOADING_FOLDER = GPU_PYTORCH_FOLDER + "-downloading"
# The packages taken from that folder instead of the app's own (processor) PyTorch, by the start of their names (so "rocm" also covers "rocm_sdk_core", ...). Anything else pip put there (numpy, ...) stays the app's own copy, the version the app was tested with.
GPU_PYTORCH_PACKAGES = (
    "torch",
    "torchvision",
    "functorch",
    "torchgen",
    "rocm",
    "_rocm",
    "nvidia",
    "triton",
)


class GpuPytorchFinder(importlib.abc.MetaPathFinder):
    """
    Finds "torch" (and the packages it needs to use the GPU) in "folder" first. Put first in "sys.meta_path", it's asked before the packaged app's own importer, which a folder on "sys.path" alone wouldn't be.
    """

    def __init__(self, folder):
        self.folder = folder

    def find_spec(self, fullname, path=None, target=None):
        top_level_name = fullname.split(".")[0]
        if not top_level_name.startswith(GPU_PYTORCH_PACKAGES):
            return None
        # A submodule is looked for in its package's own folder (inside "folder").
        return importlib.machinery.PathFinder.find_spec(
            fullname, path if "." in fullname else [self.folder]
        )


def get_remove_marker(folder=None):
    """
    Settings → Storage's Delete leaves this file instead of deleting the folder: Windows can't delete the GPU PyTorch while the app is using it (half of it would be left, and the app wouldn't start). It's deleted the next time the app starts, before it's loaded.
    """
    return os.path.join(folder or GPU_PYTORCH_FOLDER, "delete-when-panelyze-starts")


def use_gpu_pytorch_if_installed(folder=GPU_PYTORCH_FOLDER, clean_up=True):
    """
    On Windows, when "Use my GPU" was installed: make "import torch" load it, in the packaged app and from source alike. Must run before anything imports torch (gui.py, and magi.py for scripts and tests). Returns whether it's used.
    "clean_up" is only for the app's window: it deletes the folder if Settings → Storage's Delete asked for it. The processes the app starts (the MangaDex downloader, pip, ...) never do, since the app may still be using it.
    """
    if sys.platform != "win32":
        return False
    deleting_folder = folder + "-deleting"
    if clean_up:
        # What a delete that stopped partway left behind (a file still in use): deleted every time, until it's gone.
        shutil.rmtree(deleting_folder, ignore_errors=True)
    if os.path.exists(get_remove_marker(folder)):
        if clean_up:
            # Moved first, so it's never half deleted: Windows refuses the move while another Panelyze window still uses it (then it's tried again next time).
            try:
                os.replace(folder, deleting_folder)
            except OSError:
                return False
            shutil.rmtree(deleting_folder, ignore_errors=True)
        return False
    if not os.path.isdir(os.path.join(folder, "torch")):
        return False
    # Already set up (gui.py, then magi.py): once is enough.
    if any(
        isinstance(finder, GpuPytorchFinder) and finder.folder == folder
        for finder in sys.meta_path
    ):
        return True
    # Too late once the CPU torch is loaded (e.g. a test imported it first): it would be mixed with the GPU one's libraries.
    if "torch" in sys.modules:
        return False
    sys.meta_path.insert(0, GpuPytorchFinder(folder))
    return True


def get_install_command(build):
    """
    The command that downloads the GPU PyTorch into "DOWNLOADING_FOLDER": the packaged app runs its own bundled pip ("--run-pip", see the top of gui.py), since it has no Python of its own; from source, the venv's pip.
    """
    pip = (
        [sys.executable, "--run-pip"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "pip"]
    )
    return [
        *pip,
        "install",
        "--disable-pip-version-check",
        "--no-cache-dir",
        "--progress-bar",
        "raw",
        "--target",
        DOWNLOADING_FOLDER,
        *get_pip_install_arguments(build),
    ]


@lru_cache(maxsize=1)
def get_this_pcs_build():
    """
    "choose_pytorch_build" for this PC, worked out once (listing the cards takes about a second).
    """
    return choose_pytorch_build(list_gpus())


def download_gpu_pytorch(build, process_manager):
    """
    Download the GPU PyTorch for "build", with pip's output in the Log. It's used from the next start. Returns False if it was cancelled; raises if pip failed.
    It goes in its own folder, packaged or from source: the CPU PyTorch stays, so deleting it leaves Panelyze working.
    """
    from panelyze.utils import check_free_space

    shutil.rmtree(DOWNLOADING_FOLDER, ignore_errors=True)
    # pip keeps the downloaded files while it unpacks them, so about twice the download.
    check_free_space(
        APP_DATA_FOLDER, 2 * DOWNLOAD_SIZE_GB[build["kind"]] * 1e9, "the GPU PyTorch"
    )
    process_manager.monitor_terminal_output(get_install_command(build))
    if process_manager.cancelled:
        shutil.rmtree(DOWNLOADING_FOLDER, ignore_errors=True)
        return False
    if process_manager.process.returncode != 0:
        shutil.rmtree(DOWNLOADING_FOLDER, ignore_errors=True)
        raise RuntimeError(
            'Couldn\'t download the GPU PyTorch (see the Log). Magi and "Best" keep using the CPU.'
        )
    shutil.rmtree(GPU_PYTORCH_FOLDER, ignore_errors=True)
    os.replace(DOWNLOADING_FOLDER, GPU_PYTORCH_FOLDER)
    print(
        f'Downloaded. Magi and "Best" run on the GPU ({build["gpu_name"]}) once Panelyze restarts.'
    )


# The build tools a package's build script imports, which the packaged app may have loaded already (see "run_python_script").
BUILD_TOOL_PACKAGES = ("setuptools", "pkg_resources", "distutils", "_distutils_hack")


def run_python_script(argv):
    """
    Run "argv[0]" (a .py file) with the rest as its arguments, as "python <script> ..." would. pip runs scripts like that when it builds a package, and in the packaged app it can only run the app itself (see the top of gui.py). PyInstaller ignores PYTHONPATH, which pip uses to show the script the packages it installed for the build, so it's added here, with the "sitecustomize" pip puts there.
    """
    sys.argv = list(argv)
    # The packaged app has already loaded its own setuptools when it started (it's bundled because torch.utils.cpp_extension imports it, and PyInstaller's "pyi_rth_setuptools" hook imports it at startup), and it's cut down: no "setuptools.build_meta". Forgotten here, before pip's sitecustomize runs, so the build gets the full one pip installed for it. (It also loaded "packaging" and a few other libraries setuptools uses, which stay: the build has worked with them.)
    distutils_hack = sys.modules.get("_distutils_hack")
    # Only on Python 3.11 and older (the app's); newer ones have no distutils shim.
    if distutils_hack is not None and hasattr(distutils_hack, "remove_shim"):
        distutils_hack.remove_shim()
    for name in list(sys.modules):
        if name.split(".")[0] in BUILD_TOOL_PACKAGES:
            del sys.modules[name]
    for path in reversed(os.environ.get("PYTHONPATH", "").split(os.pathsep)):
        if path:
            sys.path.insert(0, path)
    sys.path.insert(0, os.path.dirname(os.path.abspath(argv[0])))
    try:
        import sitecustomize  # noqa: F401  # pyright: ignore[reportMissingImports]
    except ImportError:
        pass
    # That sitecustomize takes the app's own folder off sys.path (to Windows' Python it's a "system site-packages" folder), but PyInstaller loads all the app's modules (even "glob") through it. Put back last, so the packages pip installed for the build come first.
    app_folder = getattr(sys, "_MEIPASS", None)
    if app_folder and app_folder not in sys.path:
        sys.path.append(app_folder)
    runpy.run_path(argv[0], run_name="__main__")


# How many calculations a second (in trillions, "TFLOPS") each supported GPU can do at most, from its maker's specs: the "on paper" speed the estimate for this PC compares (see "estimate_speedup"). RDNA 3 and 4 cards (RX 7000, 9000) without their "dual issue", which PyTorch rarely gets. Matched by the longest name in the card's name, so "rx 6700 xt" wins over "rx 6700". A card that isn't here (a laptop's, or a new one) gets no estimate, only the measured times.
GPU_TFLOPS = {
    "rx 5500 xt": 5.2, "rx 5600 xt": 7.2, "rx 5700": 7.9, "rx 5700 xt": 9.8,
    "rx 6400": 3.6, "rx 6500 xt": 5.8, "rx 6600": 8.9, "rx 6600 xt": 10.6,
    "rx 6650 xt": 10.8, "rx 6700": 11.3, "rx 6700 xt": 13.2, "rx 6750 xt": 13.3,
    "rx 6800": 16.2, "rx 6800 xt": 20.7, "rx 6900 xt": 23.0, "rx 6950 xt": 23.7,
    "rx 7600": 10.9, "rx 7600 xt": 11.3, "rx 7700 xt": 17.6, "rx 7800 xt": 18.7,
    "rx 7900 gre": 23.0, "rx 7900 xt": 26.0, "rx 7900 xtx": 30.7,
    "rx 9060 xt": 12.8, "rx 9070": 18.1, "rx 9070 xt": 24.4,
    "gtx 950": 1.8, "gtx 960": 2.3, "gtx 970": 3.9, "gtx 980": 4.6, "gtx 980 ti": 5.6,
    "gtx 1050": 1.9, "gtx 1050 ti": 2.1, "gtx 1060": 4.4, "gtx 1070": 6.5,
    "gtx 1070 ti": 8.2, "gtx 1080": 8.9, "gtx 1080 ti": 11.3,
    "gtx 1650": 3.0, "gtx 1650 super": 4.4, "gtx 1660": 5.0, "gtx 1660 super": 5.0,
    "gtx 1660 ti": 5.4,
    "rtx 2060": 6.5, "rtx 2060 super": 7.2, "rtx 2070": 7.5, "rtx 2070 super": 9.1,
    "rtx 2080": 10.1, "rtx 2080 super": 11.2, "rtx 2080 ti": 13.4,
    "rtx 3050": 9.1, "rtx 3060": 12.7, "rtx 3060 ti": 16.2, "rtx 3070": 20.3,
    "rtx 3070 ti": 21.7, "rtx 3080": 29.8, "rtx 3080 ti": 34.1, "rtx 3090": 35.6,
    "rtx 3090 ti": 40.0,
    "rtx 4060": 15.1, "rtx 4060 ti": 22.1, "rtx 4070": 29.1, "rtx 4070 super": 35.5,
    "rtx 4070 ti": 40.1, "rtx 4070 ti super": 44.1, "rtx 4080": 48.7,
    "rtx 4080 super": 52.2, "rtx 4090": 82.6,
    "rtx 5060": 19.2, "rtx 5060 ti": 23.7, "rtx 5070": 30.9, "rtx 5070 ti": 43.9,
    "rtx 5080": 56.3, "rtx 5090": 104.8,
}  # fmt: skip

# Each CPU core does up to 32 of those calculations a clock tick (two 8-number multiply-adds, AVX2), so a CPU's "on paper" speed is cores × clock × 32.
CPU_CALCULATIONS_PER_TICK = 32

# The PC the times below were measured on (spec 32, 2026-12-06), "on paper", as Windows describes it: an RX 6700 XT, and a Ryzen 5 7600 (6 cores at 3.8 GHz).
TEST_PC = {
    "gpu_name": "AMD Radeon RX 6700 XT",
    "cpu_name": "AMD Ryzen 5 7600",
    "gpu_tflops": 13.2,
    "cpu_tflops": 6 * 3.801 * CPU_CALCULATIONS_PER_TICK / 1000,
}

# What was measured on that PC, GPU against CPU, in the built app (benchmarks/upscaling.md and the spec): what was done, and the seconds each took.
JOB_BENCHMARKS = {
    "panels": {
        "name": "Splitting into panels",
        "what": "Shachou ch. 3 (27 pages)",
        "gpu_seconds": 9.3,
        "cpu_seconds": 26.0,
    },
    "upscale": {
        "name": 'The "Best" upscale',
        "what": "Shachou ch. 3's 96 panels at 1440p",
        "gpu_seconds": 245.6,
        "cpu_seconds": 2419.8,
    },
    "translate": {
        "name": "Translating",
        "what": "Shachou ch. 3 in Japanese (22 pages), not counting the translator itself",
        "gpu_seconds": 64.1,
        "cpu_seconds": 136.7,
    },
    "video": {
        "name": "Making a video that reads the text",
        "what": "Shachou ch. 3's 97 panels, read at a reading speed",
        "gpu_seconds": 111.4,
        "cpu_seconds": 560.4,
    },
}


def get_gpu_tflops(gpu_name):
    """
    The GPU's "on paper" speed from "GPU_TFLOPS", or None for a card that isn't there (a laptop's runs slower than the desktop one with its name, so it gets none either).
    """
    name = gpu_name.lower()
    if "laptop" in name or "mobile" in name:
        return None
    matches = [key for key in GPU_TFLOPS if re.search(rf"\b{re.escape(key)}\b", name)]
    return GPU_TFLOPS[max(matches, key=len)] if matches else None


@lru_cache(maxsize=1)
def get_cpu():
    """
    This PC's CPU as Windows describes it: {"name": "AMD Ryzen 5 7600 6-Core Processor", "cores": 6, "ghz": 3.801}, or None if Windows can't say.
    """
    if sys.platform != "win32":
        return None
    try:
        output = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, MaxClockSpeed | ConvertTo-Json",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        cpus = json.loads(output or "null")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    # A PC with two CPU sockets lists two: their cores add up.
    cpus = cpus if isinstance(cpus, list) else [cpus]
    if not cpus or not cpus[0] or not cpus[0].get("MaxClockSpeed"):
        return None
    return {
        "name": " ".join(str(cpus[0].get("Name") or "CPU").split()),
        "cores": sum(int(cpu.get("NumberOfCores") or 0) for cpu in cpus),
        "ghz": cpus[0]["MaxClockSpeed"] / 1000,
    }


def get_cpu_tflops(cpu):
    return cpu["cores"] * cpu["ghz"] * CPU_CALCULATIONS_PER_TICK / 1000


def estimate_speedup(job, gpu_name, cpu):
    """
    How many times faster "job" (a key of "JOB_BENCHMARKS") would be on the GPU than on the CPU: (measured on the test PC, estimated for this one). The estimate scales the measured one by how much faster this PC's GPU is than its CPU, on paper, compared to the test PC's; None when either isn't known. Kept between a quarter and 3 times the measured one: the parts of a job that aren't AI (opening and saving images) don't get faster with a faster GPU.
    """
    benchmark = JOB_BENCHMARKS[job]
    measured = benchmark["cpu_seconds"] / benchmark["gpu_seconds"]
    gpu_tflops = get_gpu_tflops(gpu_name)
    if not gpu_tflops or not cpu or not cpu["cores"]:
        return measured, None
    scale = (gpu_tflops / get_cpu_tflops(cpu)) / (
        TEST_PC["gpu_tflops"] / TEST_PC["cpu_tflops"]
    )
    return measured, measured * min(3, max(0.25, scale))
