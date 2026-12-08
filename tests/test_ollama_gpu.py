import sys

import pytest

from panelyze import ollama_gpu

# The real check, before conftest.py turns it off for every test.
from panelyze.translate import (
    get_ollama_built_in_graphics as real_built_in_graphics_check,
)

BUILT_IN = ("AMD Radeon(TM) Graphics", True, False, 512 * 2**20)
CARD = ("AMD Radeon RX 6700 XT", False, True, 12 * 2**30)
SMALL_CARD = ("NVIDIA GeForce GTX 1650", False, True, 4 * 2**30)


@pytest.mark.parametrize(
    ("gpus", "number"),
    [
        # The screen on the motherboard: the built-in graphics first, the card is 1.
        ([BUILT_IN, CARD], 1),
        # The screen on the card: it's 0.
        ([CARD, BUILT_IN], 0),
        # Two cards: the one with the most memory.
        ([BUILT_IN, SMALL_CARD, CARD], 2),
        # One GPU, or no built-in graphics: Ollama already picks right, nothing to set.
        ([CARD], None),
        ([BUILT_IN], None),
        ([SMALL_CARD, CARD], None),
        ([], None),
    ],
)
def test_the_graphics_card_is_picked_only_next_to_built_in_graphics(gpus, number):
    assert ollama_gpu.get_graphics_card_number(gpus) == number


def write_log(tmp_path, monkeypatch, text):
    log = tmp_path / "server.log"
    log.write_text(text, encoding="utf-8")
    monkeypatch.setattr(ollama_gpu, "OLLAMA_LOG", str(log))


def test_ollamas_setting_and_device_are_read_from_its_last_start(tmp_path, monkeypatch):
    # Real lines from Ollama 0.40.19's server.log.
    write_log(
        tmp_path,
        monkeypatch,
        'msg="server config" env="map[CUDA_VISIBLE_DEVICES: GGML_VK_VISIBLE_DEVICES: GPU_DEVICE_ORDINAL:]"\n'
        "llama_prepare_model_devices: using device Vulkan0 (AMD Radeon(TM) Graphics) (unknown id) - 15393 MiB free\n"
        'msg="server config" env="map[CUDA_VISIBLE_DEVICES: GGML_VK_VISIBLE_DEVICES:1 GPU_DEVICE_ORDINAL:]"\n'
        "llama_prepare_model_devices: using device Vulkan0 (AMD Radeon RX 6700 XT) (unknown id) - 11474 MiB free\n",
    )

    assert ollama_gpu.get_ollama_setting() == "1"
    assert ollama_gpu.get_ollama_device() == "AMD Radeon RX 6700 XT"

    write_log(
        tmp_path,
        monkeypatch,
        'msg="server config" env="map[GGML_VK_VISIBLE_DEVICES: GPU_DEVICE_ORDINAL:]"\n'
        "using device Vulkan0 (AMD Radeon(TM) Graphics) (unknown id) - 15393 MiB free\n",
    )
    assert ollama_gpu.get_ollama_setting() == ""
    assert ollama_gpu.get_ollama_device() == "AMD Radeon(TM) Graphics"

    monkeypatch.setattr(ollama_gpu, "OLLAMA_LOG", str(tmp_path / "gone.log"))
    assert ollama_gpu.get_ollama_setting() is None
    assert ollama_gpu.get_ollama_device() is None


def fake_windows(monkeypatch, tmp_path, gpus, running_with, vulkan=True, tray_app=True):
    """
    A Windows PC with "gpus", whose Ollama was started with "running_with" and runs the card through Vulkan or not: what's restarted is recorded instead of done.
    """
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ollama_gpu, "_restarted", False)
    monkeypatch.setattr(ollama_gpu, "list_vulkan_gpus", lambda: gpus)
    monkeypatch.setattr(ollama_gpu, "get_ollama_setting", lambda: running_with)
    monkeypatch.setattr(ollama_gpu, "uses_vulkan", lambda name: vulkan)
    folder = tmp_path / "Ollama"
    folder.mkdir()
    if tray_app:
        (folder / "ollama app.exe").write_bytes(b"")
    monkeypatch.setattr(ollama_gpu, "OLLAMA_FOLDER", str(folder))
    restarted = []
    monkeypatch.setattr(
        ollama_gpu, "restart_ollama", lambda value: restarted.append(value) or True
    )
    return restarted


def test_ollama_is_restarted_on_the_card_when_it_would_use_the_built_in_graphics(
    monkeypatch, tmp_path
):
    restarted = fake_windows(monkeypatch, tmp_path, [BUILT_IN, CARD], running_with="")
    said = []

    ollama_gpu.make_ollama_use_the_graphics_card(report=said.append)

    assert restarted == ["1"]
    assert said == [
        "Restarting Ollama so it runs its models on the GPU (AMD Radeon RX 6700 XT), not the built-in graphics..."
    ]
    # Once per session: if it didn't help, Ollama isn't closed again before every job.
    ollama_gpu.make_ollama_use_the_graphics_card(report=said.append)
    assert restarted == ["1"]


def test_the_screen_moved_to_the_card_changes_the_number_again(monkeypatch, tmp_path):
    # Started with 1 while the screen was on the motherboard; now the card is 0.
    restarted = fake_windows(monkeypatch, tmp_path, [CARD, BUILT_IN], running_with="1")

    ollama_gpu.make_ollama_use_the_graphics_card(report=lambda text: None)

    assert restarted == ["0"]


@pytest.mark.parametrize(
    ("gpus", "running_with", "vulkan"),
    [
        # Already started with the card's number.
        ([BUILT_IN, CARD], "1", True),
        # The screen on the card and no setting: Ollama's "device 0" is the card already.
        ([CARD, BUILT_IN], "", True),
        # An NVIDIA card (CUDA) or an AMD card on ROCm: Ollama doesn't go through Vulkan's order.
        ([BUILT_IN, CARD], "", False),
        # No log: Ollama never ran, or isn't the Windows app.
        ([BUILT_IN, CARD], None, True),
        # One GPU, or no Vulkan at all.
        ([CARD], "", True),
        ([], "", True),
    ],
)
def test_nothing_is_changed_when_ollama_already_picks_right(
    monkeypatch, tmp_path, gpus, running_with, vulkan
):
    restarted = fake_windows(monkeypatch, tmp_path, gpus, running_with, vulkan)
    said = []

    ollama_gpu.make_ollama_use_the_graphics_card(report=said.append)

    assert restarted == [] and said == []


def test_an_ollama_without_the_usual_tray_app_is_only_told_what_to_set(
    monkeypatch, tmp_path
):
    restarted = fake_windows(
        monkeypatch, tmp_path, [BUILT_IN, CARD], "", tray_app=False
    )
    said = []

    ollama_gpu.make_ollama_use_the_graphics_card(report=said.append)

    assert restarted == []
    assert "GGML_VK_VISIBLE_DEVICES=1" in said[0]


def test_a_failed_restart_says_what_to_do(monkeypatch, tmp_path):
    fake_windows(monkeypatch, tmp_path, [BUILT_IN, CARD], "")
    monkeypatch.setattr(ollama_gpu, "restart_ollama", lambda value: False)
    said = []

    ollama_gpu.make_ollama_use_the_graphics_card(report=said.append)

    assert "plug the screen into the GPU" in said[-1]


def test_restarting_closes_only_the_tray_app_and_never_another_ollama(
    monkeypatch, tmp_path
):
    ran, started = [], []
    monkeypatch.setattr(
        ollama_gpu.subprocess, "run", lambda command, **kwargs: ran.append(command)
    )
    monkeypatch.setattr(
        ollama_gpu.subprocess,
        "Popen",
        lambda command, **kwargs: (
            started.append((command, kwargs["env"].get("GGML_VK_VISIBLE_DEVICES")))
            or envs.append(kwargs["env"])
            or folders.append(kwargs["cwd"])
        ),
    )
    envs, folders = [], []
    # Panelyze's API keys and its own graphics card choice stay out of Ollama.
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    monkeypatch.setenv("HIP_VISIBLE_DEVICES", "1")
    monkeypatch.setattr(ollama_gpu.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(ollama_gpu, "OLLAMA_FOLDER", str(tmp_path))
    if not hasattr(ollama_gpu.subprocess, "CREATE_NO_WINDOW"):
        monkeypatch.setattr(ollama_gpu.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
        monkeypatch.setattr(ollama_gpu.subprocess, "DETACHED_PROCESS", 0, raising=False)

    # The tray app's tree is closed, nothing answers, it's started again with the setting, and answers.
    answers = iter([False, True])
    monkeypatch.setattr(ollama_gpu, "is_ollama_answering", lambda: next(answers))
    assert ollama_gpu.restart_ollama("1")
    assert ran == [["taskkill", "/F", "/T", "/IM", "ollama app.exe"]]
    # "hidden": only its tray icon, not its chat window.
    assert started == [([str(tmp_path / "ollama app.exe"), "hidden"], "1")]
    # Run in its own folder, so Panelyze's can still be deleted or replaced while Ollama runs.
    assert folders == [str(tmp_path)]
    assert "GEMINI_API_KEY" not in envs[0] and "HIP_VISIBLE_DEVICES" not in envs[0]

    # Without a value (just restarting it): the setting isn't set, and it's opened from the folder it was found in.
    started.clear()
    envs.clear()
    answers = iter([False, True])
    monkeypatch.setattr(ollama_gpu, "is_ollama_answering", lambda: next(answers))
    assert ollama_gpu.restart_ollama(folder=str(tmp_path / "elsewhere"))
    assert started[0][0] == [str(tmp_path / "elsewhere" / "ollama app.exe"), "hidden"]
    assert "GGML_VK_VISIBLE_DEVICES" not in envs[0]

    # Another Ollama still answers (a service, "ollama serve" in a terminal): left alone, nothing started.
    started.clear()
    monkeypatch.setattr(ollama_gpu, "is_ollama_answering", lambda: True)
    assert not ollama_gpu.restart_ollama("1")
    assert started == []


def test_only_the_last_start_of_ollama_counts(tmp_path, monkeypatch):
    write_log(
        tmp_path,
        monkeypatch,
        'msg="server config" env="map[GGML_VK_VISIBLE_DEVICES:1 X:]"\n'
        'msg="inference compute" id=0 filter_id=1 library=Vulkan name=Vulkan0 description="AMD Radeon RX 6700 XT" type=discrete\n'
        'msg="server config" env="map[GGML_VK_VISIBLE_DEVICES: X:]"\n'
        'msg="inference compute" id=0 library=CUDA name=CUDA0 description="NVIDIA GeForce RTX 4070" type=discrete\n',
    )

    assert ollama_gpu.get_ollama_setting() == ""
    assert not ollama_gpu.uses_vulkan("AMD Radeon RX 6700 XT")
    assert ollama_gpu.get_ollama_device() is None


def test_a_mac_is_left_alone(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(
        ollama_gpu,
        "list_vulkan_gpus",
        lambda: pytest.fail("looked for Vulkan on a Mac"),
    )

    ollama_gpu.make_ollama_use_the_graphics_card(
        report=lambda text: pytest.fail("said something on a Mac")
    )


def test_translate_says_when_ollama_still_ended_up_on_the_built_in_graphics(
    monkeypatch,
):
    real = real_built_in_graphics_check
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ollama_gpu, "list_vulkan_gpus", lambda: [BUILT_IN, CARD])
    monkeypatch.setattr(
        ollama_gpu, "get_ollama_device", lambda: "AMD Radeon(TM) Graphics"
    )
    assert real() == "AMD Radeon(TM) Graphics"

    monkeypatch.setattr(
        ollama_gpu, "get_ollama_device", lambda: "AMD Radeon RX 6700 XT"
    )
    assert real() is None
    # Built-in graphics only (a laptop without a card): nothing better to use, nothing to say.
    monkeypatch.setattr(ollama_gpu, "list_vulkan_gpus", lambda: [BUILT_IN])
    monkeypatch.setattr(
        ollama_gpu, "get_ollama_device", lambda: "AMD Radeon(TM) Graphics"
    )
    assert real() is None


@pytest.mark.skipif(
    sys.platform != "win32", reason="Vulkan is listed through Windows' own vulkan-1.dll"
)
def test_vulkan_lists_this_pcs_gpus_without_crashing():
    # Whatever this PC has (none on a PC without Vulkan): each one named, with its type and memory.
    for name, is_built_in, is_card, memory in ollama_gpu.list_vulkan_gpus():
        assert name and isinstance(memory, int) and not (is_built_in and is_card)


@pytest.mark.parametrize(("engine", "fixed"), [("ollama", True), ("gemini", False)])
def test_translate_fixes_ollamas_gpu_before_using_it_and_only_for_ollama(
    make_gui, monkeypatch, engine, fixed
):
    from panelyze.gui_classes import TranslateView

    calls = []
    monkeypatch.setattr(
        TranslateView,
        "make_sure_ollama_runs",
        lambda ask, report, is_cancelled: calls.append("started") or True,
    )
    monkeypatch.setattr(
        TranslateView,
        "make_ollama_use_the_graphics_card",
        lambda report: calls.append("fixed"),
    )
    monkeypatch.setattr(
        TranslateView.TranslateView,
        "download_model_if_needed",
        lambda self: calls.append("downloaded"),
    )
    monkeypatch.setattr(
        TranslateView, "check_engine_ready", lambda settings: calls.append("checked")
    )
    gui = make_gui()
    gui.page.client_storage.set("translate_engine", engine)

    gui.TranslateView.before_job()

    # Ollama started (or installed) first, then put on the graphics card, before the model is downloaded or loaded.
    assert calls == (["started", "fixed"] if fixed else []) + ["downloaded", "checked"]
