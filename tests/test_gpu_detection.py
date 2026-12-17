import ntpath
import os
import subprocess
import sys
from types import SimpleNamespace
from typing import Any, cast

import pytest

from panelyze import gpu_detection
from panelyze.gpu_detection import choose_pytorch_build, parse_gpu_list
from panelyze.gui_classes import Nord
from tests.fake_gui import get_shown_text


def amd(name):
    return {"name": name, "vendor": "amd"}


def nvidia(name):
    return {"name": name, "vendor": "nvidia"}


BUILT_IN_GRAPHICS = amd("AMD Radeon(TM) Graphics")


@pytest.mark.parametrize(
    "gpus, expected",
    [
        # The one tried for real: the built-in graphics next to it is skipped.
        ([BUILT_IN_GRAPHICS, amd("AMD Radeon RX 6700 XT")], ("amd", "gfx1031")),
        ([amd("AMD Radeon RX 7900 XTX")], ("amd", "gfx1100")),
        ([amd("AMD Radeon RX 9070 XT")], ("amd", "gfx1201")),
        ([amd("AMD Radeon RX 7600")], ("amd", "gfx1102")),
        ([amd("AMD Radeon RX 5700 XT")], ("amd", "gfx1010")),
        ([nvidia("NVIDIA GeForce RTX 4070")], ("nvidia", "cu126")),
        ([nvidia("NVIDIA GeForce GTX 1060 6GB")], ("nvidia", "cu126")),
        ([nvidia("NVIDIA GeForce RTX 5080")], ("nvidia", "cu130")),
        # NVIDIA comes first; AMD's built-in graphics is never chosen.
        ([BUILT_IN_GRAPHICS, nvidia("NVIDIA GeForce RTX 3060")], ("nvidia", "cu126")),
    ],
)
def test_a_supported_card_gets_its_pytorch(gpus, expected):
    build = choose_pytorch_build(gpus)

    assert build is not None
    assert (build["kind"], build.get("chip") or build.get("cuda")) == expected


@pytest.mark.parametrize(
    "gpus",
    [
        [],
        [BUILT_IN_GRAPHICS],
        [amd("Radeon RX 580 Series")],
        [amd("AMD Radeon RX 6800M")],
        [{"name": "Intel(R) Arc(TM) A770 Graphics", "vendor": "intel"}],
        [nvidia("NVIDIA GeForce GTX 760")],
    ],
)
def test_anything_else_keeps_the_processor(gpus):
    assert choose_pytorch_build(gpus) is None


def test_the_powershell_list_is_read_with_each_cards_maker():
    output = """[
        {"Name": "AMD Radeon RX 6700 XT", "PNPDeviceID": "PCI\\\\VEN_1002&DEV_73DF&SUBSYS_1"},
        {"Name": "NVIDIA GeForce RTX 4070", "PNPDeviceID": "PCI\\\\VEN_10DE&DEV_2786"},
        {"Name": "Microsoft Basic Display Adapter", "PNPDeviceID": "ROOT\\\\BASICDISPLAY\\\\0000"}
    ]"""

    assert parse_gpu_list(output) == [
        amd("AMD Radeon RX 6700 XT"),
        nvidia("NVIDIA GeForce RTX 4070"),
        {"name": "Microsoft Basic Display Adapter", "vendor": "other"},
    ]


def test_one_card_or_none_is_read_too():
    # PowerShell gives an object (not a list) for one card, and nothing for none.
    one = '{"Name": "AMD Radeon RX 6700 XT", "PNPDeviceID": "PCI\\\\VEN_1002&DEV_73DF"}'

    assert parse_gpu_list(one) == [amd("AMD Radeon RX 6700 XT")]
    assert parse_gpu_list("") == []
    assert parse_gpu_list("not json") == []


def test_no_list_when_powershell_fails(monkeypatch):
    monkeypatch.setattr(gpu_detection.sys, "platform", "win32")

    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("powershell", 30)

    monkeypatch.setattr(gpu_detection.subprocess, "run", fail)

    assert gpu_detection.list_gpus() == []


def test_no_list_on_a_mac(monkeypatch):
    monkeypatch.setattr(gpu_detection.sys, "platform", "darwin")

    assert gpu_detection.list_gpus() == []


def test_the_pip_arguments_pick_the_chip_or_cuda_version():
    amd_arguments = gpu_detection.get_pip_install_arguments(
        {"kind": "amd", "chip": "gfx1100"}
    )
    nvidia_arguments = gpu_detection.get_pip_install_arguments(
        {"kind": "nvidia", "cuda": "cu130"}
    )

    assert amd_arguments[1] == "https://nightly.repo.amd.com/rocm/whl-next/"
    assert amd_arguments[2].startswith("torch[device-gfx1100]==")
    assert amd_arguments[3].startswith("torchvision[device-gfx1100]==")
    assert nvidia_arguments == [
        "--index-url",
        "https://download.pytorch.org/whl/cu130",
        "torch==2.14.1",
        "torchvision==0.29.1",
    ]


def fake_gpu_pytorch_folder(tmp_path, monkeypatch):
    """
    The packaged Windows app on a PC with an RX 6700 XT, with "Use my GPU"'s folder in "tmp_path".
    """
    from panelyze import storage

    folder = tmp_path / "gpu-pytorch"
    monkeypatch.setattr(gpu_detection, "GPU_PYTORCH_FOLDER", str(folder))
    monkeypatch.setattr(storage.sys, "platform", "win32")
    monkeypatch.setattr(
        gpu_detection,
        "get_this_pcs_build",
        lambda: {"kind": "amd", "chip": "gfx1031", "gpu_name": "AMD Radeon RX 6700 XT"},
    )
    # The test PC's own CPU: this PC's estimate is what was measured.
    monkeypatch.setattr(
        gpu_detection,
        "get_cpu",
        lambda: {"name": "AMD Ryzen 5 7600", "cores": 6, "ghz": 3.801},
    )
    return folder


def test_storage_offers_the_gpu_pytorch_and_deletes_it_when_panelyze_starts_again(
    tmp_path, monkeypatch
):
    from panelyze import storage

    folder = fake_gpu_pytorch_folder(tmp_path, monkeypatch)

    (row,) = storage.get_gpu_pytorch_rows()
    assert row.status == storage.NOT_DOWNLOADED
    assert row.download and "RX 6700 XT" in row.description
    # What it takes once installed (3.9 GB as Storage counts it), the same number Storage shows then.
    assert row.download_size == 4_200_000_000

    (folder / "torch").mkdir(parents=True)
    (row,) = storage.get_gpu_pytorch_rows()
    assert row.status == storage.DOWNLOADED and row.can_delete

    # It may be in use, so Delete only marks it; it's gone the next time the app starts, before it's loaded.
    storage.delete_paths(row)
    assert (folder / "torch").is_dir()
    (row,) = storage.get_gpu_pytorch_rows()
    # Not "not downloaded" (or the panels model's "made from the full Magi model"): it says when it goes.
    assert row.status == storage.TO_BE_DELETED and not row.download

    monkeypatch.setattr(gpu_detection.sys, "platform", "win32")
    # A process the app started (the MangaDex downloader, ...) leaves it alone: the app may still be using it.
    assert not gpu_detection.use_gpu_pytorch_if_installed(str(folder), clean_up=False)
    assert (folder / "torch").is_dir()

    # Still used by another Panelyze window (Windows won't move it): left whole, and tried again next time.
    def in_use(*args):
        raise PermissionError("in use")

    with monkeypatch.context() as patch:
        patch.setattr(gpu_detection.os, "replace", in_use)
        assert not gpu_detection.use_gpu_pytorch_if_installed(str(folder))
    assert (folder / "torch").is_dir()
    assert os.path.exists(gpu_detection.get_remove_marker(str(folder)))

    assert not gpu_detection.use_gpu_pytorch_if_installed(str(folder))
    assert not folder.exists()
    assert not (tmp_path / "gpu-pytorch-deleting").exists()

    # A delete that stopped partway (a file still in use) is finished the next time the app starts.
    (tmp_path / "gpu-pytorch-deleting" / "torch").mkdir(parents=True)
    assert not gpu_detection.use_gpu_pytorch_if_installed(str(folder))
    assert not (tmp_path / "gpu-pytorch-deleting").exists()


def test_no_gpu_pytorch_row_without_a_supported_card_or_on_a_mac(tmp_path, monkeypatch):
    from panelyze import storage

    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    monkeypatch.setattr(gpu_detection, "get_this_pcs_build", lambda: None)
    assert storage.get_gpu_pytorch_rows() == []

    # A Mac's PyTorch already runs on its GPU.
    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    monkeypatch.setattr(storage.sys, "platform", "darwin")
    assert storage.get_gpu_pytorch_rows() == []


def test_from_source_the_gpu_pytorch_goes_in_its_own_folder_too(tmp_path, monkeypatch):
    from panelyze import storage

    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    monkeypatch.delattr(sys, "frozen", raising=False)
    downloading = tmp_path / "gpu-pytorch-downloading"
    monkeypatch.setattr(gpu_detection, "DOWNLOADING_FOLDER", str(downloading))

    # The same row as the packaged app's, with its Download button.
    (row,) = storage.get_gpu_pytorch_rows()
    assert row.status == storage.NOT_DOWNLOADED and row.download

    # The venv's pip, into the folder: the venv keeps its CPU PyTorch.
    class Pip:
        cancelled = False
        process = SimpleNamespace(returncode=0)
        commands = []

        def monitor_terminal_output(self, command):
            self.commands.append(command)
            (downloading / "torch").mkdir(parents=True)

    gpu_detection.download_gpu_pytorch(gpu_detection.get_this_pcs_build(), Pip())
    (command,) = Pip.commands
    assert command[:4] == [sys.executable, "-m", "pip", "install"]
    assert command[command.index("--target") + 1] == str(downloading)
    assert f"torch[device-gfx1031]=={gpu_detection.AMD_TORCH_VERSION}" in command

    # Then Delete, as in the packaged app.
    (row,) = storage.get_gpu_pytorch_rows()
    assert row.status == storage.DOWNLOADED and row.can_delete


def test_the_downloaded_torch_is_imported_and_the_apps_own_other_packages_kept(
    tmp_path,
):
    # In its own Python, so this one's torch isn't touched.
    folder = tmp_path / "gpu-pytorch"
    (folder / "torch").mkdir(parents=True)
    (folder / "torch" / "__init__.py").write_text("WHERE = 'gpu'\n")
    (folder / "torch" / "cuda.py").write_text("WHERE = 'gpu'\n")
    # pip puts torch's own needs there too: the app keeps its own copy of those.
    (folder / "jinja2").mkdir()
    (folder / "jinja2" / "__init__.py").write_text(
        "raise ImportError('not this one')\n"
    )
    script = f"""
import sys
from panelyze import gpu_detection
# Windows only while it runs: on a Mac (GitHub's tests), Python's own modules would look for Windows ones ("_winapi") if imported as Windows.
real_platform, sys.platform = sys.platform, "win32"
assert gpu_detection.use_gpu_pytorch_if_installed({str(folder)!r})
# Again (gui.py, then magi.py): still one finder.
assert gpu_detection.use_gpu_pytorch_if_installed({str(folder)!r})
sys.platform = real_platform
assert sum(isinstance(f, gpu_detection.GpuPytorchFinder) for f in sys.meta_path) == 1
import torch, torch.cuda, jinja2
print(torch.WHERE, torch.cuda.WHERE)
"""
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=120
    )

    assert result.stdout.split() == ["gpu", "gpu"], result.stderr


def test_a_failed_download_is_never_used(tmp_path, monkeypatch):
    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    downloading = tmp_path / "gpu-pytorch-downloading"
    monkeypatch.setattr(gpu_detection, "DOWNLOADING_FOLDER", str(downloading))

    class FailingPip:
        cancelled = False
        process = SimpleNamespace(returncode=1)

        def monitor_terminal_output(self, command):
            assert "install" in command
            assert str(downloading) in command
            (downloading / "torch").mkdir(parents=True)

    with pytest.raises(RuntimeError, match="keep using the CPU"):
        gpu_detection.download_gpu_pytorch(
            gpu_detection.get_this_pcs_build(), FailingPip()
        )

    assert not downloading.exists()
    assert not (tmp_path / "gpu-pytorch").exists()

    # Finished: only then is it moved to where the app looks for it.
    class WorkingPip(FailingPip):
        process = SimpleNamespace(returncode=0)

    gpu_detection.download_gpu_pytorch(gpu_detection.get_this_pcs_build(), WorkingPip())
    assert (tmp_path / "gpu-pytorch" / "torch").is_dir()
    assert not downloading.exists()


def test_the_packaged_app_runs_pips_build_scripts_like_python_would(tmp_path):
    # pip runs "python <script>.py ..." and shows it the packages it installed for the build through PYTHONPATH, which the packaged app ignores.
    build_packages = tmp_path / "overlay"
    build_packages.mkdir()
    (build_packages / "fake_setuptools.py").write_text("NAME = 'from the overlay'\n")
    # Like pip's own sitecustomize, it takes the app's folder (where PyInstaller keeps everything, even "glob") off sys.path.
    app_folder = tmp_path / "_internal"
    app_folder.mkdir()
    (app_folder / "fake_glob.py").write_text("")
    (build_packages / "sitecustomize.py").write_text(
        f"import sys\nsys.path.remove({str(app_folder)!r})\n"
    )
    script = tmp_path / "__pip-runner__.py"
    script.write_text(
        "import sys, fake_setuptools, fake_glob\nprint(fake_setuptools.NAME, sys.argv[1:])\n"
    )
    code = f"import sys; sys._MEIPASS = {str(app_folder)!r}; sys.path.append(sys._MEIPASS); from panelyze import gpu_detection; gpu_detection.run_python_script(sys.argv[1:])"

    # "-S": like the packaged app, Python doesn't run the sitecustomize by itself.
    result = subprocess.run(
        [sys.executable, "-S", "-c", code, str(script), "install", "setuptools"],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "PYTHONPATH": str(build_packages)},
    )

    assert result.stdout.strip() == "from the overlay ['install', 'setuptools']", (
        result.stderr
    )


def test_a_build_script_gets_pips_setuptools_not_the_apps(tmp_path):
    # The packaged app has already loaded its own cut-down setuptools (no "build_meta") when the build script runs: AMD's "rocm" failed to build with "No module named 'setuptools.build_meta'" (spec 72).
    build_packages = tmp_path / "overlay"
    (build_packages / "setuptools").mkdir(parents=True)
    (build_packages / "setuptools" / "__init__.py").write_text("")
    (build_packages / "setuptools" / "build_meta.py").write_text(
        "NAME = 'from the overlay'\n"
    )
    script = tmp_path / "__pip-runner__.py"
    script.write_text("import setuptools.build_meta as b\nprint(b.NAME)\n")
    already_loaded = "import types; sys.modules['setuptools'] = types.ModuleType('setuptools'); sys.modules['setuptools'].__path__ = []"
    code = f"import sys; {already_loaded}; from panelyze import gpu_detection; gpu_detection.run_python_script(sys.argv[1:])"

    result = subprocess.run(
        [sys.executable, "-S", "-c", code, str(script)],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "PYTHONPATH": str(build_packages)},
    )

    assert result.stdout.strip() == "from the overlay", result.stderr


def test_a_build_script_gets_pips_setuptools_even_after_the_real_one_and_its_shim(
    tmp_path,
):
    # Like the packaged app at startup (PyInstaller's "pyi_rth_setuptools"): the real setuptools loaded, with its distutils shim in sys.meta_path.
    build_packages = tmp_path / "overlay"
    (build_packages / "setuptools").mkdir(parents=True)
    (build_packages / "setuptools" / "__init__.py").write_text("")
    (build_packages / "setuptools" / "build_meta.py").write_text(
        "NAME = 'from the overlay'\n"
    )
    script = tmp_path / "__pip-runner__.py"
    script.write_text(
        "import sys, setuptools.build_meta as b\n"
        "print(b.NAME, any(type(f).__name__ == 'DistutilsMetaFinder' for f in sys.meta_path))\n"
    )
    # The venv's setuptools is loaded first; only then does pip's PYTHONPATH appear, as when pip starts the build.
    already_loaded = "import os, setuptools, _distutils_hack; _distutils_hack.add_shim(); assert 'overlay' not in setuptools.__file__"
    code = f"import sys; {already_loaded}; os.environ['PYTHONPATH'] = {str(build_packages)!r}; from panelyze import gpu_detection; gpu_detection.run_python_script(sys.argv[1:])"
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}

    result = subprocess.run(
        [sys.executable, "-c", code, str(script)],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )

    # Python 3.12 and newer keep setuptools' distutils shim (it can't be removed there, PEP 632); the app's 3.11 drops it.
    shim_left = "False" if sys.version_info < (3, 12) else "True"
    assert result.stdout.strip() == f"from the overlay {shim_left}", result.stderr


def record_started_jobs(gui, monkeypatch):
    """
    The jobs started (by name), without running them.
    """
    started = []
    monkeypatch.setattr(
        gui, "try_to_start_job", lambda name: started.append(name) or False
    )
    return started


def test_a_job_that_uses_pytorch_asks_about_the_gpu_pytorch_first(
    tmp_path, monkeypatch, make_gui
):
    from panelyze.gui_classes import ProgressPanel

    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    gui = make_gui()
    started = record_started_jobs(gui, monkeypatch)
    panels = gui.MagiPanelByPanelView.pick_input_output_directories_container

    # Nothing asked when the app opens: only when a job that would use it is started.
    assert gui.page.dialog is None
    panels.handle_submit(None)
    dialog = cast(Any, gui.page.dialog)
    assert dialog.open and started == []
    headline = dialog.content.controls[0]
    assert (
        get_shown_text(headline)
        == "Splitting into panels would be about 2.8× faster on your PC (our estimate)."
    )
    # The speed-up stands out in green, and the other jobs it speeds up are listed under it.
    assert headline.spans[1].text == "about 2.8× faster"
    assert headline.spans[1].style.color == Nord.GREEN
    assert (
        dialog.content.controls[1].value
        == 'It also speeds up the other AI steps: translating, the "Best" upscale and videos that read the text.'
    )

    # Escape, like its X, closes it without choosing: nothing starts, and it's asked again.
    gui.handle_keyboard_shortcut(
        SimpleNamespace(key="Escape", ctrl=False, meta=False, alt=False, shift=False)
    )
    assert not dialog.open and started == []
    panels.handle_submit(None)
    dialog = cast(Any, gui.page.dialog)
    assert dialog.open

    # "Use the CPU" starts the job, and it's never asked again: Status shows the yellow line instead.
    dialog.actions[0].on_click(None)
    assert not dialog.open and started == ["Split into Panels"]
    assert (
        ProgressPanel.gpu_tip
        == "Your GPU (AMD Radeon RX 6700 XT) would make this about 2.8× faster."
    )
    gui.page.dialog = None
    gui.TranslateView.pick_input_output_directories_container.handle_submit(None)
    assert gui.page.dialog is None and started[-1] == "Translate"


def test_download_when_asked_about_the_gpu_pytorch(tmp_path, monkeypatch, make_gui):
    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    gui = make_gui()
    started = record_started_jobs(gui, monkeypatch)
    downloads = []
    monkeypatch.setattr(
        gui.AppSettingsView.storage_section,
        "download",
        lambda row: downloads.append(row),
    )
    gui.page.client_storage.set("upscale_model", "best")
    view = gui.current_view
    gui.UpscaleImagesView.pick_input_output_directories_container.handle_submit(None)
    dialog = cast(Any, gui.page.dialog)
    assert "about 10× faster" in get_shown_text(dialog.content.controls[0])
    # Download starts it without leaving the tab (its progress and Cancel are in Status). The job doesn't start (the GPU PyTorch is used once Panelyze restarts).
    dialog.actions[1].on_click(None)
    assert not dialog.open and gui.current_view == view
    assert [row.name for row in downloads] == ["GPU PyTorch"] and started == []


def test_a_pipeline_lists_its_steps_that_use_pytorch(tmp_path, monkeypatch, make_gui):
    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    gui = make_gui()
    started = record_started_jobs(gui, monkeypatch)
    pipeline = gui.PipelineView
    monkeypatch.setattr(pipeline, "get_error_before_running", lambda steps: None)
    monkeypatch.setattr(
        pipeline,
        "get_selected_steps",
        lambda: ["Download", "Pages to Panels", "Translate"],
    )
    pipeline.handle_run_pipeline(None)
    dialog = cast(Any, gui.page.dialog)
    assert dialog.open and started == []
    assert get_shown_text(dialog.content.controls[0]).splitlines() == [
        "These steps would be faster on your PC (our estimate):",
        "• Splitting into panels: about 2.8× faster",
        f"• Translating: about {gpu_detection.JOB_BENCHMARKS['translate']['cpu_seconds'] / gpu_detection.JOB_BENCHMARKS['translate']['gpu_seconds']:.1f}× faster",
    ]
    # The table: what was measured for each step, and Download the same on both.
    table = dialog.content.controls[3]
    assert [row.cells[0].content.value for row in table.rows] == [
        "Splitting into panels",
        "Translating",
        "Downloading",
    ]
    assert [cell.content.value for cell in table.rows[0].cells] == [
        "Splitting into panels",
        "9s",
        "26s",
        "2.8×",
    ]


def test_no_question_when_the_gpu_pytorch_would_not_help(
    tmp_path, monkeypatch, make_gui
):
    folder = fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    gui = make_gui()
    started = record_started_jobs(gui, monkeypatch)

    # "Fast" is waifu2x, which uses any GPU already.
    gui.page.client_storage.set("upscale_model", "fast")
    gui.UpscaleImagesView.pick_input_output_directories_container.handle_submit(None)
    assert gui.page.dialog is None and started == ["Upscale"]

    # A video only uses PyTorch when it reads the text.
    for key in (
        "use_text_to_speech_azure",
        "use_reading_speed_wpm",
        "highlight_text_boxes_in_images",
    ):
        gui.page.client_storage.set(key, False)
    gui.ImagesToVideoView.pick_input_output_directories_container.handle_submit(None)
    assert gui.page.dialog is None and len(started) == 2

    # A Pipeline only asks when one of its steps uses PyTorch.
    pipeline = gui.PipelineView
    monkeypatch.setattr(pipeline, "get_error_before_running", lambda steps: None)
    monkeypatch.setattr(
        pipeline, "get_selected_steps", lambda: ["Download", "Upscale Images"]
    )
    pipeline.handle_run_pipeline(None)
    assert gui.page.dialog is None and len(started) == 3

    # A GPU that's hardly faster than this CPU: not worth a 3.9 GB download.
    monkeypatch.setattr(
        gpu_detection, "get_cpu", lambda: {"name": "Big CPU", "cores": 64, "ghz": 4.0}
    )
    gui.MagiPanelByPanelView.pick_input_output_directories_container.handle_submit(None)
    assert gui.page.dialog is None and len(started) == 4

    # Already downloaded, or no supported card: never asked.
    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    (folder / "torch").mkdir(parents=True)
    gui.MagiPanelByPanelView.pick_input_output_directories_container.handle_submit(None)
    assert gui.page.dialog is None and len(started) == 5
    monkeypatch.setattr(gpu_detection, "get_this_pcs_build", lambda: None)
    gui.TranslateView.pick_input_output_directories_container.handle_submit(None)
    assert gui.page.dialog is None and started[-1] == "Translate"


@pytest.mark.parametrize(
    "gpu_name, expected",
    [
        ("AMD Radeon RX 6700 XT", 13.2),
        ("NVIDIA GeForce RTX 4070 Ti", gpu_detection.GPU_TFLOPS["rtx 4070 ti"]),
        ("NVIDIA GeForce RTX 4070", gpu_detection.GPU_TFLOPS["rtx 4070"]),
        ("NVIDIA GeForce RTX 4070 Laptop GPU", None),
        ("Some Other Card", None),
    ],
)
def test_a_gpus_speed_on_paper(gpu_name, expected):
    assert gpu_detection.get_gpu_tflops(gpu_name) == expected


def test_the_estimate_scales_what_was_measured_by_this_pcs_gpu_and_cpu():
    measured = 26.0 / 9.3
    test_cpu = {"name": "AMD Ryzen 5 7600", "cores": 6, "ghz": 3.801}
    assert gpu_detection.estimate_speedup(
        "panels", "AMD Radeon RX 6700 XT", test_cpu
    ) == pytest.approx((measured, measured))
    # Half the CPU: twice as much faster on the GPU.
    half_cpu = {**test_cpu, "cores": 3}
    assert gpu_detection.estimate_speedup("panels", "AMD Radeon RX 6700 XT", half_cpu)[
        1
    ] == pytest.approx(measured * 2)
    # Kept between a quarter and 3 times what was measured.
    tiny_cpu = {**test_cpu, "cores": 1, "ghz": 1.0}
    assert gpu_detection.estimate_speedup("panels", "AMD Radeon RX 6700 XT", tiny_cpu)[
        1
    ] == pytest.approx(measured * 3)
    # No estimate for an unknown card or CPU.
    assert gpu_detection.estimate_speedup("panels", "Some Other Card", test_cpu) == (
        measured,
        None,
    )
    assert gpu_detection.estimate_speedup("panels", "AMD Radeon RX 6700 XT", None) == (
        measured,
        None,
    )


def test_restart_starts_panelyze_again_the_same_way(monkeypatch):
    import gui

    monkeypatch.setattr(gui.sys, "platform", "win32")
    monkeypatch.setattr(gui.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        gui.sys, "executable", r"C:\Program Files\Panelyze\Panelyze.exe"
    )
    command = gui.get_restart_command(1234)
    assert command[:3] == ["powershell", "-NoProfile", "-Command"]
    assert command[3].startswith("Wait-Process -Id 1234 ")
    assert (
        r"Start-Process -FilePath 'C:\Program Files\Panelyze\Panelyze.exe'"
        in command[3]
    )
    assert "-ArgumentList" not in command[3]
    # From source: pythonw (no console window) and gui.py, in double quotes too, since Start-Process doesn't quote a path with a space.
    monkeypatch.delattr(gui.sys, "frozen")
    monkeypatch.setattr(gui.sys, "argv", [r"C:\My Repos\it's\gui.py"])
    # A Windows path stays as it is on a Mac too (GitHub's tests), as on Windows.
    monkeypatch.setattr(gui.os.path, "abspath", ntpath.abspath)
    command = gui.get_restart_command(1234)
    assert r"""-ArgumentList '"C:\My Repos\it''s\gui.py"'""" in command[3]


def test_panelyze_restarts_by_itself_once_the_gpu_pytorch_is_downloaded(
    tmp_path, monkeypatch, make_gui
):
    from panelyze import storage

    import gui as gui_module

    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    gui = make_gui()
    panel = gui.terminal_output.progress_panel
    cancel_shown = []
    result = [True]

    def download():
        # Status has a Cancel while it downloads (cancelled: "download" returns False).
        cancel_shown.append(panel.cancel_button.visible)
        if not result[0]:
            panel.cancel_button.on_click(None)
        return result[0]

    cancelled = []
    monkeypatch.setattr(storage, "download_gpu_pytorch", download)
    monkeypatch.setattr(
        storage, "cancel_gpu_pytorch_download", lambda: cancelled.append(True)
    )
    row = storage.get_gpu_pytorch_rows()[0]
    started = []
    monkeypatch.setattr(
        gui_module.subprocess,
        "Popen",
        lambda command, **kwargs: started.append(command),
    )
    closed = []
    monkeypatch.setattr(
        gui.page.window, "close", lambda: closed.append(True), raising=False
    )

    gui.download_gpu_pytorch(row)
    assert cancel_shown == [True] and cancelled == []
    # No question: it starts again, then this one closes.
    assert len(started) == 1 and closed == [True]
    assert not panel.cancel_button.visible

    # A cancelled download doesn't restart it.
    result[0] = False
    gui.download_gpu_pytorch(row)
    assert cancelled == [True] and len(started) == 1


def test_deleting_the_gpu_pytorch_restarts_panelyze(tmp_path, monkeypatch, make_gui):
    from panelyze import storage

    import gui as gui_module

    folder = fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    (folder / "torch").mkdir(parents=True)
    gui = make_gui()
    section = gui.AppSettingsView.storage_section
    started = []
    monkeypatch.setattr(
        gui_module.subprocess,
        "Popen",
        lambda command, **kwargs: started.append(command),
    )
    monkeypatch.setattr(gui.page.window, "close", lambda: None, raising=False)

    # One "Delete and restart": marked, then Panelyze starts again, which deletes it.
    section.confirm_delete(storage.get_gpu_pytorch_rows()[0])
    dialog = cast(Any, gui.page.dialog)
    assert "restarts by itself" in get_dialog_text(dialog)
    assert [button.text for button in dialog.actions[1:]] == ["Delete and restart"]
    dialog.actions[1].on_click(None)
    assert os.path.exists(gpu_detection.get_remove_marker()) and len(started) == 1


def get_dialog_text(dialog):
    return "".join(span.text for span in dialog.content.spans)


def get_gpu_question_box(section):
    """
    The "Before a job, ask..." box under Settings → Storage's GPU PyTorch, or None.
    """
    from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
    from tests.fake_gui import get_all_controls

    section.render()
    boxes = [
        control
        for control in get_all_controls(section)
        if isinstance(control, WrappingCheckbox)
    ]
    return boxes[0] if boxes else None


def test_storage_can_ask_about_the_gpu_pytorch_again(tmp_path, monkeypatch, make_gui):
    from panelyze.gui_classes import GpuPytorchQuestion
    from tests.test_storage import open_storage, wait_for_refresh

    fake_gpu_pytorch_folder(tmp_path, monkeypatch)
    gui, section = open_storage(make_gui)
    started = record_started_jobs(gui, monkeypatch)
    panels = gui.MagiPanelByPanelView.pick_input_output_directories_container

    # Under the GPU PyTorch while it isn't downloaded, ticked: it's asked.
    box = get_gpu_question_box(section)
    assert box and box.value

    # "Use the CPU" unticks it.
    panels.handle_submit(None)
    cast(Any, gui.page.dialog).actions[0].on_click(None)
    assert started == ["Split into Panels"]
    box = get_gpu_question_box(section)
    assert box and not box.value

    # Ticking it again: asked again before the next job.
    gui.page.dialog = None
    box.handle_label_click(None)
    panels.handle_submit(None)
    assert cast(Any, gui.page.dialog).open and started == ["Split into Panels"]

    # Reset All Settings asks again too, as for a new user.
    gui.page.client_storage.set(GpuPytorchQuestion.USE_CPU_KEY, True)
    gui.reset_settings_to_default()
    assert not gui.page.client_storage.get(GpuPytorchQuestion.USE_CPU_KEY)
    # Storage counts its sizes again in the background first.
    wait_for_refresh(section)
    box = get_gpu_question_box(section)
    assert box and box.value

    # Once it's downloaded, the box isn't there.
    (tmp_path / "gpu-pytorch" / "torch").mkdir(parents=True)
    section.model_rows = storage_model_rows()
    assert get_gpu_question_box(section) is None


def storage_model_rows():
    from panelyze import storage

    return storage.get_model_rows()


def test_no_gpu_question_box_without_a_supported_card(make_gui):
    from tests.test_storage import open_storage

    # conftest.py: a PC without a supported card, so there's no GPU PyTorch row.
    _, section = open_storage(make_gui)
    assert get_gpu_question_box(section) is None
