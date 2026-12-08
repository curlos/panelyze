"""
"Download everything" (Settings → Storage, and asked once when a new user opens the app): every model the tabs need, in one go, instead of a wait at each tab (spec 32).
"""

import threading
from typing import Any, cast

from panelyze import ollama_setup
from panelyze import storage
from panelyze import translate
from panelyze.storage import StorageRow
from tests.fake_gui import get_all_box, get_boxes
from tests.test_storage import get_buttons, open_storage


def new_pc(monkeypatch, ram_gb=16):
    """
    A PC where nothing is downloaded yet (the Hugging Face cache and the app's folders are empty, see "keep_storage_in_tmp_path"), with Ollama installed but closed. No supported GPU (see "no_supported_gpu_for_the_gpu_pytorch").
    """
    monkeypatch.setattr(translate, "list_installed_ollama_models", lambda: None)
    monkeypatch.setattr(translate, "get_ram_gb", lambda: ram_gb)
    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 500)
    monkeypatch.setattr(ollama_setup, "is_ollama_installed", lambda: True)
    monkeypatch.setattr(
        ollama_setup, "find_ollama_app", lambda: "C:/Ollama/ollama app.exe"
    )


def get_names(rows):
    return [row.name for row in rows]


THE_REST = [
    "Magi (full model)",
    "Hayai OCR",
    "LaMa",
    "MangaJaNai (7 models)",
    "IllustrationJaNai",
    "Emotion English DistilRoBERTa",
]


def test_everything_the_tabs_need_with_the_translators_picked_for_this_pc(
    monkeypatch,
):
    # 16 GB: Automatic's picks for Japanese pages and the rest. Listed in Settings → Storage's order, with Ollama and its models after Translate's reading models.
    new_pc(monkeypatch)
    rows, any_downloaded = storage.get_everything_rows()
    assert get_names(rows) == [
        *THE_REST[:3],
        "Ollama",
        "PLaMo 3 Translate 8B",
        "TranslateGemma 12B",
        *THE_REST[3:],
    ]
    # Downloaded with Ollama last (the likeliest to fail, which stops the rest), started before its models.
    assert get_names(storage.get_download_order(rows)) == [
        *THE_REST,
        "Ollama",
        "PLaMo 3 Translate 8B",
        "TranslateGemma 12B",
    ]
    assert not any_downloaded
    assert rows[0].used_for == "Translate, Images to Video"

    # 8 GB: the smaller ones.
    new_pc(monkeypatch, ram_gb=8)
    rows, _ = storage.get_everything_rows()
    assert get_names(storage.get_download_order(rows))[-2:] == [
        "PLaMo 3 Translate 2B",
        "Qwen3-VL 4B",
    ]

    # What's there already isn't downloaded again: Ollama running with one of the models.
    monkeypatch.setattr(
        translate, "list_installed_ollama_models", lambda: {translate.PLAMO_2B: 1.8}
    )
    monkeypatch.setattr(ollama_setup, "find_ollama_uninstaller", lambda: None)
    rows, any_downloaded = storage.get_everything_rows()
    assert "Ollama" not in get_names(rows)
    assert "PLaMo 3 Translate 2B" not in get_names(rows) and any_downloaded


def test_it_downloads_everything_listed(make_gui, monkeypatch):
    new_pc(monkeypatch)
    gui = make_gui()
    section = gui.AppSettingsView.storage_section
    downloaded = []
    monkeypatch.setattr(section, "download_rows", lambda rows: downloaded.append(rows))
    # Nothing is asked when the app opens: only from Settings → Storage's button.
    assert gui.page.dialog is None

    section.ask_to_download_everything()
    download = cast(Any, gui.page.dialog).actions[1]
    assert download.text.startswith("Download everything (")
    download.on_click(None)
    assert get_names(downloaded[0])[:6] == THE_REST


def test_unticked_rows_are_left_out(make_gui, monkeypatch):
    new_pc(monkeypatch)
    gui = make_gui()
    section = gui.AppSettingsView.storage_section
    downloaded = []
    monkeypatch.setattr(section, "download_rows", lambda rows: downloaded.append(rows))
    section.ask_to_download_everything()
    dialog = cast(Any, gui.page.dialog)
    table, note = dialog.content.controls[1:3]
    download = dialog.actions[1]
    ollama_names = ["Ollama", "PLaMo 3 Translate 8B", "TranslateGemma 12B"]
    names = [*THE_REST[:3], *ollama_names, *THE_REST[3:]]
    count = len(names)
    everything = note.value
    assert len(get_boxes(table)) == count and all(box.value for box in get_boxes(table))

    def untick(name):
        get_boxes(table)[names.index(name)].on_change(None)

    # Unticking a row in the middle: the total and the button follow.
    untick("LaMa")
    assert not get_boxes(table)[names.index("LaMa")].value and note.value != everything
    assert download.text.startswith(f"Download {count - 1} of {count} (")

    # The header's box: all ticked again, then none (nothing to download), then all.
    get_all_box(table).on_change(None)
    assert all(box.value for box in get_boxes(table)) and note.value == everything
    assert download.text.startswith("Download everything (")
    get_all_box(table).on_change(None)
    assert download.disabled and download.text == "Nothing ticked"
    get_all_box(table).on_change(None)
    assert not download.disabled

    # Ollama's models download through Ollama: unticking it unticks them, and ticking one ticks it again.
    def get_ollama_boxes():
        return [get_boxes(table)[names.index(name)].value for name in ollama_names]

    untick("Ollama")
    assert not any(get_ollama_boxes())
    untick("TranslateGemma 12B")
    assert get_ollama_boxes() == [True, False, True]

    # Only the ticked ones are downloaded, Ollama's after the rest.
    untick("LaMa")
    download.on_click(None)
    assert get_names(downloaded[0]) == [
        name
        for name in [*THE_REST, *ollama_names]
        if name not in ("LaMa", "PLaMo 3 Translate 8B")
    ]


def test_storage_has_the_button(make_gui, monkeypatch):
    new_pc(monkeypatch)
    _, section = open_storage(make_gui)
    asked = threading.Event()
    monkeypatch.setattr(section, "ask_to_download_everything", asked.set)
    (button,) = get_buttons(section, "Download everything")
    cast(Any, button).on_click(None)
    assert asked.wait(5)


def test_everything_downloads_as_one_job_that_cancel_stops(make_gui, monkeypatch):
    gui = make_gui()
    section = gui.AppSettingsView.storage_section
    panel = gui.terminal_output.progress_panel
    done = []

    def download(name, cancel=False, total=3):
        def run():
            done.append(name)
            # Status says which one of how many, with its Cancel.
            assert panel.title == f"Downloading {name}... ({len(done)} of {total})"
            assert panel.cancel_button.visible
            if cancel:
                panel.cancel_button.on_click(None)
            return True

        return run

    rows = [
        StorageRow(name="Magi", download=download("Magi")),
        StorageRow(name="LaMa", download=download("LaMa", cancel=True)),
        StorageRow(name="Emotion", download=download("Emotion")),
    ]
    # Cancel during one that can't be stopped half-way: it stops once that one is done.
    section.download_rows(rows)
    assert done == ["Magi", "LaMa"] and not gui.is_job_running
    assert "then stopped" in panel.title

    # The GPU PyTorch comes last, then Panelyze restarts by itself to use it.
    monkeypatch.setattr(storage, "download_gpu_pytorch", lambda: True)
    restarted = []
    monkeypatch.setattr(gui, "restart", lambda: restarted.append(True))
    done.clear()
    section.download_rows(
        [
            StorageRow(name="Magi", download=download("Magi", total=2)),
            StorageRow(name="GPU PyTorch", download=storage.download_gpu_pytorch),
        ]
    )
    assert done == ["Magi"] and restarted == [True]

    # Cancel clicked just as it finished: it's downloaded, so it restarts anyway (as Status says).
    def cancel_then_finish():
        panel.cancel_button.on_click(None)
        return True

    monkeypatch.setattr(storage, "download_gpu_pytorch", cancel_then_finish)
    section.download_rows(
        [
            StorageRow(
                name="GPU PyTorch",
                download=storage.download_gpu_pytorch,
                cancel=lambda: None,
            )
        ]
    )
    assert restarted == [True, True]


def test_whats_downloaded_already_is_shown_as_done(make_gui, monkeypatch):
    gui = make_gui()
    section = gui.AppSettingsView.storage_section
    downloaded = []
    monkeypatch.setattr(section, "download_rows", lambda rows: downloaded.append(rows))

    def get_rows(lama_status):
        return [
            StorageRow(
                name="Magi (full model)",
                status=storage.NOT_DOWNLOADED,
                download=lambda: True,
                download_size=1_000_000_000,
            ),
            StorageRow(
                name="LaMa",
                status=lama_status,
                download=lambda: True,
                download_size=200_000_000,
            ),
        ]

    # LaMa is there: its box is ticked but off, it says so, and it isn't counted or downloaded again.
    section.ask_to_download_everything(get_rows(storage.DOWNLOADED))
    dialog = cast(Any, gui.page.dialog)
    table = dialog.content.controls[1]
    magi_box, lama_box = get_boxes(table)
    assert lama_box.value and lama_box.disabled and not magi_box.disabled
    lama_line = table.controls[2].content.controls
    assert lama_line[2].content.value == "Downloaded"
    download = dialog.actions[1]
    assert download.text == "Download everything (1.00 GB)"
    # The header's box: none, then all again, never LaMa.
    get_all_box(table).on_change(None)
    assert download.text == "Nothing ticked" and lama_box.value
    get_all_box(table).on_change(None)
    download.on_click(None)
    assert get_names(downloaded[0]) == ["Magi (full model)"]

    # Everything there: the list still shows, with nothing to download.
    rows = get_rows(storage.DOWNLOADED)
    rows[0].status = storage.DOWNLOADED
    section.ask_to_download_everything(rows)
    dialog = cast(Any, gui.page.dialog)
    assert dialog.actions[1].disabled
    assert dialog.actions[1].text == "Everything is downloaded"
    assert dialog.actions[0].text == "Close"
