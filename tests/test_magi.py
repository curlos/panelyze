import os
from types import SimpleNamespace
from typing import Any, cast

import pytest
import torch
from tqdm import tqdm

from panelyze import magi as magi_module
from tests.fake_pages import drawn_page
from panelyze.magi import Magi, get_dialogue_for_each_panel


def test_magi_runs_on_the_mac_gpu_then_an_nvidia_or_amd_gpu_then_the_cpu(monkeypatch):
    def set_available(mps, cuda):
        monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)
        monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)

    set_gpus(monkeypatch, [(True, 40)])
    set_available(mps=True, cuda=True)
    assert get_device_now() == "mps"

    set_available(mps=False, cuda=True)
    assert get_device_now() == "cuda:0"

    set_available(mps=False, cuda=False)
    assert get_device_now() == "cpu"


def get_device_now():
    """
    "get_device" with the fakes set up just before (it's only worked out once per run), forgotten afterwards so other tests don't get a fake device.
    """
    magi_module.find_device_choice.cache_clear()
    device = magi_module.get_device()
    magi_module.find_device_choice.cache_clear()
    return device


def set_gpus(monkeypatch, gpus):
    """
    Fake GPUs, each as (does PyTorch run on it, compute units, and optionally its name).
    """
    monkeypatch.setattr(torch.cuda, "device_count", lambda: len(gpus))
    monkeypatch.setattr(
        torch.cuda,
        "get_device_name",
        lambda index=0: (gpus[index] + (f"GPU {index}",))[2],
    )
    monkeypatch.setattr(magi_module, "gpu_works", lambda index: gpus[index][0])
    monkeypatch.setattr(
        torch.cuda,
        "get_device_properties",
        lambda index: SimpleNamespace(multi_processor_count=gpus[index][1]),
    )


def test_the_most_powerful_gpu_that_works_is_used(monkeypatch):
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: False)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)

    # Like this PC: GPU 0 is the CPU's built-in graphics, which AMD's PyTorch can't run on, and GPU 1 is an RX 6700 XT.
    set_gpus(monkeypatch, [(False, 1), (True, 20)])
    assert get_device_now() == "cuda:1"

    # Built-in graphics that's more powerful than the graphics card (like a Ryzen AI Max) is used.
    set_gpus(monkeypatch, [(True, 40), (True, 20)])
    assert get_device_now() == "cuda:0"

    # No GPU works: the CPU.
    set_gpus(monkeypatch, [(False, 1)])
    assert get_device_now() == "cpu"


def test_settings_and_the_log_say_which_gpu_is_used_and_which_is_skipped(
    monkeypatch, capsys
):
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: False)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(
        magi_module, "get_cpu_name", lambda: "CPU (AMD Ryzen 5 7600 6-Core Processor)"
    )

    def sentence(gpus):
        set_gpus(monkeypatch, gpus)
        magi_module.find_device_choice.cache_clear()
        _, text, names = magi_module.get_device_choice()
        # The names, for Settings to show in color.
        assert all(name in text for name in names)
        magi_module.find_device_choice.cache_clear()
        return text

    # Like this PC.
    assert sentence(
        [(False, 1, "AMD Radeon(TM) Graphics"), (True, 20, "AMD Radeon RX 6700 XT")]
    ) == (
        "The AI models run on the GPU (AMD Radeon RX 6700 XT). Not used: the GPU (AMD Radeon(TM) Graphics), since PyTorch can't run on it."
    )
    # Printed too, so it's in the log.
    assert (
        "The AI models run on the GPU (AMD Radeon RX 6700 XT)."
        in capsys.readouterr().out
    )
    assert sentence(
        [(True, 40, "NVIDIA GeForce RTX 4090"), (True, 20, "NVIDIA GeForce RTX 3060")]
    ) == (
        "The AI models run on the GPU (NVIDIA GeForce RTX 4090) (the most powerful of the 2 GPUs)."
    )
    assert sentence(
        [
            (False, 1, "Intel(R) UHD Graphics"),
            (False, 1, "AMD Radeon(TM) Graphics"),
            (True, 20, "AMD Radeon RX 6700 XT"),
        ]
    ) == (
        "The AI models run on the GPU (AMD Radeon RX 6700 XT). Not used: the GPU (Intel(R) UHD Graphics), the GPU (AMD Radeon(TM) Graphics), since PyTorch can't run on them."
    )
    assert sentence([(False, 1, "AMD Radeon(TM) Graphics")]) == (
        "The AI models run on the CPU (AMD Ryzen 5 7600 6-Core Processor), which is slower: there's no GPU they can run on. Not used: the GPU (AMD Radeon(TM) Graphics), since PyTorch can't run on it."
    )
    # A supported card, but this PyTorch is the CPU one (it sees no GPU): says where to get the one for the card.
    monkeypatch.setattr(
        magi_module.gpu_detection,
        "get_this_pcs_build",
        lambda: {"kind": "amd", "chip": "gfx1031", "gpu_name": "AMD Radeon RX 6700 XT"},
    )
    # As if the GPU PyTorch isn't downloaded: on a PC where it is, importing gui.py or magi.py loads it in the tests too.
    monkeypatch.setattr(
        magi_module.sys,
        "meta_path",
        [
            finder
            for finder in magi_module.sys.meta_path
            if not isinstance(finder, magi_module.gpu_detection.GpuPytorchFinder)
        ],
    )
    # A GPU PyTorch that sees the card but can't run on it: "Not used", not "download it".
    assert "download" not in sentence([(False, 20, "AMD Radeon RX 6700 XT")])
    assert sentence([]) == (
        'The AI models run on the CPU (AMD Ryzen 5 7600 6-Core Processor), which is slower. Your GPU (AMD Radeon RX 6700 XT) can run them several times faster: download "GPU PyTorch" in Settings, under Storage.'
    )


def test_device_names_come_from_the_computer(monkeypatch):
    set_gpus(
        monkeypatch,
        [(True, 20, "AMD Radeon RX 6700 XT"), (True, 40, "NVIDIA GeForce RTX 4070")],
    )
    assert magi_module.get_device_name("cuda:1") == "GPU (NVIDIA GeForce RTX 4070)"
    assert (
        magi_module.get_device_name(torch.device("cuda"))
        == "GPU (AMD Radeon RX 6700 XT)"
    )

    # The CPU with its name, as Windows says it, or just "CPU" when it can't say.
    monkeypatch.setattr(magi_module.sys, "platform", "win32")
    monkeypatch.setattr(
        magi_module.gpu_detection,
        "get_cpu",
        lambda: {"name": "AMD Ryzen 5 7600 6-Core Processor", "cores": 6, "ghz": 3.8},
    )
    magi_module.get_cpu_name.cache_clear()
    assert (
        magi_module.get_device_name("cpu") == "CPU (AMD Ryzen 5 7600 6-Core Processor)"
    )
    monkeypatch.setattr(magi_module.gpu_detection, "get_cpu", lambda: None)
    magi_module.get_cpu_name.cache_clear()
    assert magi_module.get_device_name("cpu") == "CPU"
    magi_module.get_cpu_name.cache_clear()

    # On a Mac, the chip's name from macOS ("Apple M1"), or "Mac GPU" if it can't say.
    def fake_sysctl(command, **kwargs):
        assert command == ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"]
        return SimpleNamespace(stdout="Apple M1\n")

    magi_module.get_mac_chip_name.cache_clear()
    monkeypatch.setattr(magi_module.subprocess, "run", fake_sysctl)
    assert magi_module.get_device_name("mps") == "GPU (Apple M1)"
    magi_module.get_mac_chip_name.cache_clear()

    # An Intel Mac: macOS names the Intel CPU, not the GPU.
    monkeypatch.setattr(
        magi_module.subprocess,
        "run",
        lambda command, **kwargs: SimpleNamespace(
            stdout="Intel(R) Core(TM) i7-8559U CPU @ 2.70GHz"
        ),
    )
    assert magi_module.get_device_name("mps") == "Mac GPU"
    magi_module.get_mac_chip_name.cache_clear()

    def no_sysctl(command, **kwargs):
        raise FileNotFoundError("sysctl")

    monkeypatch.setattr(magi_module.subprocess, "run", no_sysctl)
    assert magi_module.get_device_name("mps") == "Mac GPU"
    magi_module.get_mac_chip_name.cache_clear()


def test_the_status_view_shows_where_magi_runs(monkeypatch):
    from panelyze.gui_classes import ProgressPanel

    reported = []
    monkeypatch.setattr(
        ProgressPanel, "report_progress", lambda **fields: reported.append(fields)
    )
    monkeypatch.setattr(
        magi_module,
        "get_device_name",
        lambda device: f"name of {torch.device(device).type}",
    )

    assert get_magi_with_model(FakeModel()).full_model is not None

    assert reported == [{"device": "name of mps"}]


def test_a_gpu_works_only_if_pytorch_can_run_on_it(monkeypatch):
    real_ones = torch.ones

    monkeypatch.setattr(torch, "ones", lambda *args, **kwargs: real_ones(1))
    assert magi_module.gpu_works(0)

    def fail(*args, **kwargs):
        raise RuntimeError("invalid kernel file")

    monkeypatch.setattr(torch, "ones", fail)
    assert not magi_module.gpu_works(0)


class FakeModel:
    """
    A stand-in for Magi's model: two pages, where the first has dialogue, a sound effect, then more dialogue.
    """

    def __init__(self, device="mps", fail_on_gpu=False):
        self.device = torch.device(device)
        self.fail_on_gpu = fail_on_gpu
        self.boxes_read = []

    def to(self, device):
        self.device = torch.device(device)
        return self

    def predict_detections_and_associations(self, pages, **thresholds):
        if self.fail_on_gpu and self.device.type != "cpu":
            raise RuntimeError("MPS backend out of memory")

        # "page 1" has text. Any other page has none.
        return [
            {
                "texts": [[0, 0, 1, 1], [1, 1, 2, 2], [2, 2, 3, 3]],
                "is_essential_text": [True, False, True],
            }
            if page == "page 1"
            else {"texts": [], "is_essential_text": []}
            for page in pages
        ]

    def predict_ocr(self, pages, boxes, **kwargs):
        self.boxes_read.append(boxes)
        return [
            [f"line {index + 1}" for index in range(len(page_boxes))]
            for page_boxes in boxes
        ]


def get_magi_with_model(model):
    magi = Magi()
    magi._full_model = model
    return magi


def test_only_the_dialogue_is_read_and_the_lists_stay_lined_up():
    model = FakeModel()
    pages = ["page 1", "page 2"]

    results = get_magi_with_model(model).get_per_page_results(pages)

    # The sound effect box is never read.
    assert model.boxes_read == [[[[0, 0, 1, 1], [2, 2, 3, 3]]]]
    # One entry for each text box, with "" for the sound effect, so it still lines up with "texts".
    assert results[0]["ocr"] == ["line 1", "", "line 2"]
    assert results[1]["ocr"] == []


def test_the_text_used_for_the_video_is_only_the_dialogue():
    from panelyze.SpeechTextParser import SpeechTextParser

    results = get_magi_with_model(FakeModel()).get_per_page_results(["page 1"])

    assert SpeechTextParser().get_essential_text_list_from_magi_data(results) == [
        ["line 1", "line 2"]
    ]


def test_if_the_gpu_fails_magi_runs_again_on_the_cpu_and_stays_there(capsys):
    model = FakeModel(fail_on_gpu=True)
    magi = get_magi_with_model(model)

    results = magi.get_per_page_results(["page 1"])

    assert results[0]["ocr"] == ["line 1", "", "line 2"]
    assert magi._full_model is not None and magi._full_model.device.type == "cpu"
    assert "Running it on the CPU instead" in capsys.readouterr().out


def test_a_failure_on_the_cpu_is_not_hidden():
    class BrokenModel(FakeModel):
        def predict_detections_and_associations(self, pages, **thresholds):
            raise RuntimeError("broken")

    with pytest.raises(RuntimeError, match="broken"):
        get_magi_with_model(BrokenModel(device="cpu")).get_per_page_results(["page 1"])


def test_finding_panels_also_falls_back_to_the_cpu(monkeypatch):
    magi = Magi()
    magi._panels_model = cast(
        Any,
        SimpleNamespace(
            device=torch.device("mps"),
            to=lambda device: SimpleNamespace(device=torch.device(device)),
        ),
    )
    attempts = []

    def find_panels(pages, reading_direction="rtl"):
        assert magi._panels_model is not None
        attempts.append(magi._panels_model.device.type)
        if magi._panels_model.device.type != "cpu":
            raise RuntimeError("MPS backend out of memory")
        return [{"panels": []}]

    monkeypatch.setattr(magi, "find_panels", find_panels)

    assert magi.predict_panels(["page 1"]) == [{"panels": []}]
    assert attempts == ["mps", "cpu"]


# Two panels side by side: the right one is read first (manga).
RIGHT_PANEL = [50, 0, 100, 100]
LEFT_PANEL = [0, 0, 50, 100]


def make_page_text(*lines):
    """
    Each line is (text box, text, is dialogue), in the page's reading order.
    """
    return {
        "texts": [box for box, _, _ in lines],
        "ocr": [text for _, text, _ in lines],
        "is_essential_text": [is_dialogue for _, _, is_dialogue in lines],
    }


def test_each_line_goes_to_the_panel_it_is_in_and_keeps_the_reading_order():
    page_text = make_page_text(
        ([60, 10, 90, 30], "First, in the right panel.", True),
        ([10, 10, 40, 30], "Then the left panel.", True),
        ([60, 50, 90, 70], "BOOM", False),
        ([60, 70, 90, 90], "Back in the right panel?", True),
    )

    assert get_dialogue_for_each_panel(page_text, [RIGHT_PANEL, LEFT_PANEL]) == [
        ["First, in the right panel.", "Back in the right panel?"],
        ["Then the left panel."],
    ]


def test_a_bubble_across_two_panels_goes_to_the_one_it_covers_most():
    page_text = make_page_text(([40, 10, 90, 30], "Mostly on the right.", True))

    assert get_dialogue_for_each_panel(page_text, [RIGHT_PANEL, LEFT_PANEL]) == [
        ["Mostly on the right."],
        [],
    ]


def test_a_bubble_outside_every_panel_goes_to_the_closest_one():
    page_text = make_page_text(([10, 120, 30, 140], "Below the left panel.", True))

    assert get_dialogue_for_each_panel(page_text, [RIGHT_PANEL, LEFT_PANEL]) == [
        [],
        ["Below the left panel."],
    ]


def test_panel_by_panel_saves_the_text_for_each_saved_panel_in_order(
    tmp_path, monkeypatch
):
    import json

    magi = Magi()
    pages = [drawn_page() for _ in range(2)]
    # The middle panel on page 1 is outside the page, so it's skipped and isn't saved.
    panels = [
        {"panels": [RIGHT_PANEL, [200, 200, 300, 300], LEFT_PANEL]},
        {"panels": [[0, 0, 100, 100]]},
    ]
    page_text = [
        make_page_text(
            ([10, 10, 40, 30], "Left.", True), ([60, 10, 90, 30], "Right.", True)
        ),
        make_page_text(([10, 10, 40, 30], "Page two.", True)),
    ]
    monkeypatch.setattr(
        magi, "predict_panels", lambda chapter_pages, reading_direction: panels
    )
    monkeypatch.setattr(magi, "get_per_page_results", lambda chapter_pages: page_text)

    magi.get_panels_using_local_cpu(pages, "Series/Ch 1", str(tmp_path), read_text=True)

    chapter = tmp_path / "Series" / "Ch 1"
    assert sorted(os.listdir(chapter)) == [
        "panel-text.json",
        "panel_1.png",
        "panel_2.png",
        "panel_3.png",
    ]
    assert json.loads((chapter / "panel-text.json").read_text()) == [
        ["Right."],
        ["Left."],
        ["Page two."],
    ]


def test_panel_by_panel_that_reads_the_text_shows_the_text_stages_too(
    tmp_path, monkeypatch
):
    import panelyze.gui_classes.ProgressPanel as progress_module

    reported = []
    monkeypatch.setattr(
        progress_module, "report_progress", lambda **fields: reported.append(fields)
    )
    magi = Magi()
    monkeypatch.setattr(
        magi,
        "predict_panels",
        lambda chapter_pages, reading_direction: [{"panels": [LEFT_PANEL]}],
    )
    monkeypatch.setattr(
        magi,
        "get_per_page_results",
        lambda chapter_pages: [make_page_text(([10, 10, 40, 30], "Hi.", True))],
    )

    magi.get_panels_using_local_cpu(
        [drawn_page()], "Series/Ch 1", str(tmp_path), read_text=True
    )

    # The same names Images to Video shows, so a Pipeline's video step ticks them right away.
    assert reported[0]["stages"] == (
        "Finding the panels",
        "Saving the panels",
        "Finding the text",
        "Reading the text",
    )


def test_panel_by_panel_does_not_read_the_text_unless_asked(tmp_path, monkeypatch):

    magi = Magi()
    monkeypatch.setattr(
        magi,
        "predict_panels",
        lambda chapter_pages, reading_direction: [{"panels": [LEFT_PANEL]}],
    )
    monkeypatch.setattr(
        magi,
        "get_per_page_results",
        lambda chapter_pages: pytest.fail("the text shouldn't be read"),
    )

    magi.get_panels_using_local_cpu([drawn_page()], "Series/Ch 1", str(tmp_path))

    chapter = tmp_path / "Series" / "Ch 1"
    assert os.listdir(chapter) == ["panel_1.png"]


def test_finding_and_reading_the_text_shows_its_progress(monkeypatch):
    import panelyze.gui_classes.ProgressPanel as progress_panel

    reports = []
    monkeypatch.setattr(
        progress_panel, "report_progress", lambda **fields: reports.append(fields)
    )

    get_magi_with_model(FakeModel()).get_per_page_results(["page 1", "page 2"])

    # Where Magi runs is also shown (see "test_the_status_view_shows_where_magi_runs").
    assert [report for report in reports if "device" not in report] == [
        {
            "stage": "Finding the text",
            "pages_done": 0,
            "pages_total": 2,
            "unit": "images",
            "detail": None,
        },
        {"pages_done": 1},
        {"pages_done": 2},
        {
            "stage": "Reading the text",
            "pages_done": 0,
            "pages_total": 2,
            "unit": "text boxes",
            "detail": None,
        },
        {"pages_done": 2},
    ]


def test_the_text_is_read_in_parts_of_exactly_one_batch_of_lines(monkeypatch):
    monkeypatch.setattr(magi_module, "READ_TEXT_BATCH_SIZE", 3)
    model = FakeModel()
    magi = get_magi_with_model(model)
    boxes_on_each_page = [[[0, 0, 1, 1]] * 2, [[0, 0, 1, 1]] * 2, [], [[0, 0, 1, 1]]]

    text = magi.read_text_in_parts(
        ["p1", "p2", "p3", "p4"], boxes_on_each_page, lambda **fields: None, tqdm
    )

    # Exactly 3 lines at a time, so page 2's lines are split between the two parts.
    assert [sum(map(len, part)) for part in model.boxes_read] == [3, 2]
    assert [len(page_text) for page_text in text] == [2, 2, 0, 1]


def test_a_failed_magi_download_says_where_the_model_comes_from(monkeypatch):
    from magi_model.modelling_magiv2 import Magiv2Model

    def no_internet(*args, **kwargs):
        raise OSError(
            "We couldn't connect to 'https://huggingface.co' to load this model"
        )

    monkeypatch.setattr(Magiv2Model, "from_pretrained", no_internet)
    # Plenty of space, whatever this computer has (the download is checked against it first).
    from panelyze import utils
    from types import SimpleNamespace

    monkeypatch.setattr(
        utils.shutil, "disk_usage", lambda path: SimpleNamespace(free=10**13)
    )

    with pytest.raises(OSError, match="check your internet connection") as error:
        magi_module.load_full_magi_model()

    assert magi_module.MAGI_MODEL_PAGE_URL in str(error.value)
