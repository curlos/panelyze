"""
A fake Flet page so the real GUI and its views can be built and driven in tests without opening a window. Click and change handlers are called directly, the same way a click would call them.
"""

import threading
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest


class FakeClientStorage:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value):
        self.values[key] = value

    def remove(self, key):
        self.values.pop(key, None)

    def contains_key(self, key):
        return key in self.values


def get_all_controls(control):
    """
    The control and every control inside it.
    """
    all_controls = [control]
    for child in control._get_children():
        all_controls.extend(get_all_controls(child))
    return all_controls


class FakePageControls(list):
    def clear(self):
        # Like a real Flet page: controls taken off the screen lose their link to the page ("control.page" becomes None).
        for control in self:
            for removed_control in get_all_controls(control):
                removed_control.page = None
        super().clear()


class FakePage:
    def __init__(self):
        self.client_storage = FakeClientStorage()
        self.overlay = []
        self.controls = FakePageControls()
        self.window = SimpleNamespace(height=900, width=1400)
        self.height = 900
        self.width = 1400
        self.web = False
        # Like a real Flet page: the space between what's added to it.
        self.spacing = 10
        # The dialog opened last (see "open").
        self.dialog = None
        # Like a real Flet page: every dialog opened, where Escape finds them ("close_dialog_on_escape").
        self._Page__offstage = SimpleNamespace(controls=[])
        # Like a real Flet page: the font files it knows by name.
        self.fonts = None

    def add(self, *controls):
        # Like a real Flet page: controls put on the screen get linked to the page.
        for control in controls:
            for added_control in get_all_controls(control):
                added_control.page = self
        self.controls.extend(controls)

    def update(self, *args):
        pass

    # Like a real Flet page: "open" shows a dialog and "close" hides it.
    def open(self, control):
        self.dialog = control
        control.open = True
        if control not in self._Page__offstage.controls:
            self._Page__offstage.controls.append(control)

    def close(self, control):
        control.open = False

    def run_thread(self, handler, *args):
        handler(*args)


def get_shown_text(text_control):
    """
    What an "ft.Text" shows: its value, or its pieces when it has a clickable link (see "set_text_with_links").
    """
    if text_control.spans:
        return "".join(span.text or "" for span in text_control.spans)
    return text_control.value or ""


def fake_event(data=None, path=None, control=None, files=None):
    return cast(
        Any, SimpleNamespace(data=data, path=path, control=control, files=files)
    )


def wait_for_thumbnails():
    """
    Wait until every input's thumbnails are loaded (they load in the background). A test calls it before deleting an input's files: on Windows a file can't be deleted while the thumbnails are reading it.
    """
    for thread in threading.enumerate():
        if thread.name == "input-preview":
            thread.join()


@pytest.fixture
def make_gui(monkeypatch):
    """
    Returns a function that builds the real GUI on a fake page. Slow or network setup (MangaDex languages, pip checks, TTS voice list) is replaced with small fake values.
    """
    # Controls that aren't on a real page can't be updated. In tests, updating is a no-op.
    monkeypatch.setattr(ft.Control, "update", lambda self, *args, **kwargs: None)
    # Leave pytest's own output capturing alone ("AppOutput" has its own tests).
    monkeypatch.setattr(
        "gui.show_all_output_in_app", lambda terminal_output_list_view: None
    )

    import gui

    # Never asks the real GitHub for a new version (test_update_check.py tests the check itself).
    monkeypatch.delenv("PANELYZE_PRETEND_VERSION", raising=False)
    monkeypatch.setattr(gui.GUI, "start_checking_for_new_version", lambda self: None)
    from panelyze.gui_classes import TextToSpeechAzure

    monkeypatch.setattr(
        TextToSpeechAzure.TextToSpeechAzure,
        "get_locale_voice_mapping",
        lambda self: {"en-US": {"en-US-AriaNeural": {}, "en-US-GuyNeural": {}}},
    )

    def build():
        page = FakePage()
        return gui.GUI(cast(ft.Page, page))

    return build


def get_boxes(table):
    """
    "Download everything" and "Delete everything"'s list ("get_ticked_table"): each row's box, after the "All" box at the top.
    """
    return [line.content.controls[0] for line in table.controls[1:]]


def get_all_box(table):
    return table.controls[0].content.controls[0]
