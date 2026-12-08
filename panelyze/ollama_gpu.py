"""
Makes Ollama run its models on the graphics card on a Windows PC that also has the processor's built-in graphics (e.g. a Ryzen 7000 with a Radeon RX 6700 XT).

Ollama (0.40) runs an AMD or Intel card through Vulkan. When it starts it picks the graphics card, then tells the program that loads a model to use "device 0". That program numbers the devices in Windows' own order, where the one the screen is plugged into comes first: with the screen on the motherboard, "device 0" is the built-in graphics, the model runs several times slower there, and "ollama ps" still says "100% GPU". Ollama's documented fix is to start it with GGML_VK_VISIBLE_DEVICES set to the graphics card's number in that order (https://docs.ollama.com/windows), which changes when the screen is plugged in elsewhere. So before Translate uses Ollama, the number is found here (from Windows' own Vulkan, in that same order) and, only when Ollama runs the card through Vulkan with another number, Ollama's tray app is restarted with it. Nothing is saved: other apps that read the same setting (LM Studio, llama.cpp) aren't affected, and it's found again each time, wherever the screen is.
"""

import ctypes
import functools
import os
import re
import subprocess
import sys
import time

SETTING = "GGML_VK_VISIBLE_DEVICES"
# Vulkan's device types (VkPhysicalDeviceType).
INTEGRATED, DISCRETE = 1, 2
OLLAMA_FOLDER = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama")
OLLAMA_LOG = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ollama", "server.log")
TRAY_APP = "ollama app.exe"
# Restarted once per Panelyze session at most: if Ollama ever ignores the setting, it isn't closed again before every job.
_restarted = False


@functools.cache
def list_vulkan_gpus():
    """
    The graphics devices as Vulkan lists them (the order Ollama's model loader uses), each as (name, is_integrated, is_discrete, memory in bytes), or [] when Vulkan isn't there. Windows only. Read once: the GPUs don't change while the app runs.
    """

    class ApplicationInfo(ctypes.Structure):
        _fields_ = [
            ("sType", ctypes.c_uint32),
            ("pNext", ctypes.c_void_p),
            ("pApplicationName", ctypes.c_char_p),
            ("applicationVersion", ctypes.c_uint32),
            ("pEngineName", ctypes.c_char_p),
            ("engineVersion", ctypes.c_uint32),
            ("apiVersion", ctypes.c_uint32),
        ]

    class InstanceCreateInfo(ctypes.Structure):
        _fields_ = [
            ("sType", ctypes.c_uint32),
            ("pNext", ctypes.c_void_p),
            ("flags", ctypes.c_uint32),
            ("pApplicationInfo", ctypes.POINTER(ApplicationInfo)),
            ("enabledLayerCount", ctypes.c_uint32),
            ("ppEnabledLayerNames", ctypes.c_void_p),
            ("enabledExtensionCount", ctypes.c_uint32),
            ("ppEnabledExtensionNames", ctypes.c_void_p),
        ]

    try:
        vulkan = ctypes.WinDLL("vulkan-1.dll")  # pyright: ignore[reportAttributeAccessIssue]
    except (OSError, AttributeError):
        return []
    application = ApplicationInfo(0, None, b"Panelyze", 1, b"Panelyze", 1, 1 << 22)
    create_info = InstanceCreateInfo(
        1, None, 0, ctypes.pointer(application), 0, None, 0, None
    )
    instance = ctypes.c_void_p()
    # Without the overlays other apps add to every Vulkan program (Steam, OBS, Discord, Afterburner): only the devices are listed, and an overlay can't crash or hang the app here.
    layers_before = os.environ.get("VK_LOADER_LAYERS_DISABLE")
    os.environ["VK_LOADER_LAYERS_DISABLE"] = "~implicit~"
    try:
        created = vulkan.vkCreateInstance(
            ctypes.byref(create_info), None, ctypes.byref(instance)
        )
    finally:
        if layers_before is None:
            os.environ.pop("VK_LOADER_LAYERS_DISABLE", None)
        else:
            os.environ["VK_LOADER_LAYERS_DISABLE"] = layers_before
    if created != 0:
        return []
    gpus = []
    try:
        count = ctypes.c_uint32()
        vulkan.vkEnumeratePhysicalDevices(instance, ctypes.byref(count), None)
        devices = (ctypes.c_void_p * count.value)()
        vulkan.vkEnumeratePhysicalDevices(instance, ctypes.byref(count), devices)
        for device in devices[: count.value]:
            # VkPhysicalDeviceProperties: 4 numbers, the device type, then its name (256 bytes). The rest isn't needed (the buffer is bigger than the whole structure).
            properties = ctypes.create_string_buffer(4096)
            vulkan.vkGetPhysicalDeviceProperties(ctypes.c_void_p(device), properties)
            device_type = int.from_bytes(properties.raw[16:20], "little")
            name = properties.raw[20:276].split(b"\0")[0].decode("utf-8", "replace")
            # VkPhysicalDeviceMemoryProperties: 32 memory types (8 bytes each) after their count, then the heap count and 16 heaps (size, flags; 16 bytes each). The device's own memory is the heaps marked "device local" (flag 1).
            memory = ctypes.create_string_buffer(1024)
            vulkan.vkGetPhysicalDeviceMemoryProperties(ctypes.c_void_p(device), memory)
            heap_count = int.from_bytes(memory.raw[260:264], "little")
            own_memory = sum(
                int.from_bytes(memory.raw[264 + 16 * heap : 272 + 16 * heap], "little")
                for heap in range(min(heap_count, 16))
                if int.from_bytes(
                    memory.raw[272 + 16 * heap : 276 + 16 * heap], "little"
                )
                & 1
            )
            gpus.append(
                (name, device_type == INTEGRATED, device_type == DISCRETE, own_memory)
            )
    finally:
        vulkan.vkDestroyInstance(instance, None)
    return gpus


def get_graphics_card_number(gpus):
    """
    The number of the graphics card Ollama should use, in Vulkan's order, or None when there's nothing to choose: only on a PC with both built-in graphics and a graphics card (with one GPU, Ollama already uses it). With several cards, the one with the most memory of its own.
    """
    cards = [number for number, gpu in enumerate(gpus) if gpu[2]]
    if not cards or not any(gpu[1] for gpu in gpus):
        return None
    return max(cards, key=lambda number: gpus[number][3])


def read_last_start():
    """
    Ollama's log since its server last started (the tray app's server.log, started afresh each time), or None when there's none.
    """
    try:
        with open(OLLAMA_LOG, encoding="utf-8", errors="replace") as log:
            text = log.read()
    except OSError:
        return None
    start = text.rfind('msg="server config"')
    return text[start:] if start >= 0 else None


def get_ollama_setting():
    """
    The GGML_VK_VISIBLE_DEVICES Ollama's server was started with ("" for none), or None when its log doesn't say (it never ran, or isn't the Windows app).
    """
    log = read_last_start()
    found = re.search(rf"\b{SETTING}:(\S*)", log or "")
    return found.group(1) if found else None


def uses_vulkan(name):
    """
    Whether Ollama's server runs the device "name" through Vulkan (an NVIDIA card runs through CUDA, some AMD cards through ROCm: those don't have this problem).
    """
    log = read_last_start() or ""
    return any(
        "library=Vulkan" in line and f'description="{name}"' in line
        for line in log.splitlines()
        if 'msg="inference compute"' in line
    )


def get_ollama_device():
    """
    The name of the device Ollama loaded its last model on (e.g. "AMD Radeon RX 6700 XT"), from its log, or None.
    """
    # "using device Vulkan0 (AMD Radeon(TM) Graphics) (unknown id) - ...": the name can have brackets of its own.
    devices = re.findall(r"using device \S+ \((.*?)\) \(", read_last_start() or "")
    return devices[-1] if devices else None


def is_ollama_answering():
    import requests

    from panelyze import translate

    try:
        answering = requests.get(f"{translate.OLLAMA_URL}/api/version", timeout=2).ok
    except requests.RequestException:
        return False
    # It runs now (e.g. just started): the models are asked for again right away (see "list_installed_ollama_models").
    if answering:
        translate.ollama_not_running_until = 0.0
    return answering


def close_tray_app():
    """
    Closes Ollama's tray app with everything it started (its server, and the model loaded in it).
    """
    subprocess.run(
        ["taskkill", "/F", "/T", "/IM", TRAY_APP],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,  # pyright: ignore[reportAttributeAccessIssue]
    )


def restart_ollama(value=None, wait_seconds=60, folder=None):
    """
    Closes Ollama's tray app with everything it started (its server, and the model loaded in it) and opens it again (from "folder", its usual one when None), with GGML_VK_VISIBLE_DEVICES set to "value" when one is given. Returns whether it answers again. An Ollama started some other way (a service, "ollama serve" in a terminal) is never closed: when one still answers after the tray app is closed, nothing is started and False is returned.
    """
    close_tray_app()
    time.sleep(1)
    if is_ollama_answering():
        return False
    open_tray_app({SETTING: value} if value is not None else None, folder=folder)
    return wait_for_ollama(wait_seconds)


def get_ollama_environment(settings=None):
    """
    The environment for Ollama, or its installer (which starts it): Panelyze's own, without its API keys and the graphics card picked for PyTorch (which would change the GPUs Ollama finds). "settings" are added.
    """
    return {
        **{
            name: setting
            for name, setting in os.environ.items()
            if not name.endswith("_API_KEY")
            and name
            not in (
                "HIP_VISIBLE_DEVICES",
                "CUDA_VISIBLE_DEVICES",
                "ROCR_VISIBLE_DEVICES",
            )
        },
        **(settings or {}),
    }


def open_tray_app(settings=None, folder=None):
    """
    Opens Ollama's Windows tray app (in "folder") with no window, only its icon, on its own (it keeps running after Panelyze closes). "settings" are added to its environment.
    """
    subprocess.Popen(
        # "hidden": without it, Ollama's app opens its chat window too (its own switch, as on the Mac, see "open_ollama").
        [os.path.join(folder or OLLAMA_FOLDER, TRAY_APP), "hidden"],
        env=get_ollama_environment(settings),
        # In its own folder, not Panelyze's: it keeps running after Panelyze closes, and a program's folder can't be deleted or replaced on Windows while another one runs in it (seen 2026-12-06: the app's build couldn't replace its folder).
        cwd=folder or OLLAMA_FOLDER,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.DETACHED_PROCESS,  # pyright: ignore[reportAttributeAccessIssue]
        close_fds=True,
    )


def wait_for_ollama(wait_seconds, is_cancelled=lambda: False):
    """
    Whether Ollama answers within "wait_seconds" (it takes a few seconds to start).
    """
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline and not is_cancelled():
        if is_ollama_answering():
            return True
        time.sleep(0.5)
    return False


def make_ollama_use_the_graphics_card(report=print):
    """
    Before Translate uses Ollama: on a Windows PC with built-in graphics and a graphics card that Ollama runs through Vulkan, makes sure Ollama loads its models on the card (see the top of this file). Does nothing elsewhere, when Ollama already uses it, or once it was restarted in this session; when Ollama isn't the usual Windows tray app, it's only said what to set. "report" says what was done.
    """
    global _restarted
    if sys.platform != "win32" or _restarted:
        return
    gpus = list_vulkan_gpus()
    number = get_graphics_card_number(gpus)
    if number is None:
        return
    name, value = gpus[number][0], str(number)
    running_with = get_ollama_setting()
    # Without the setting, Ollama's "device 0" is Vulkan's first, which is right when that's the card.
    if running_with is None or not uses_vulkan(name) or (running_with or "0") == value:
        return
    if not os.path.exists(os.path.join(OLLAMA_FOLDER, TRAY_APP)):
        report(
            f"To run its models on the GPU ({name}), Ollama needs the setting {SETTING}={value} (it uses the built-in graphics otherwise, several times slower)."
        )
        return
    report(
        f"Restarting Ollama so it runs its models on the GPU ({name}), not the built-in graphics..."
    )
    _restarted = True
    if not restart_ollama(value):
        report(
            f"Ollama wasn't restarted on the GPU ({name}): it may be running some other way than the Ollama app. Start it with the setting {SETTING}={value}, or plug the screen into the GPU."
        )
