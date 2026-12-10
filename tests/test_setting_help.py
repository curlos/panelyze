import os
from typing import Any, cast

import flet as ft
import pytest

from panelyze.gui_classes.DropdownTextOptions import DropdownTextOptions
from panelyze.gui_classes.SettingHelp import (
    SETTING_HELP,
    get_help_lines,
    split_label,
)
from panelyze.gui_classes.WrappingCheckbox import WrappingCheckbox
import panelyze.gui_classes.Nord as Nord
from tests.fake_gui import FakePage, get_all_controls
from tests.test_layout import TABS

ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")


def get_title(dialog):
    """A help dialog's title (before its X)."""
    return cast(Any, dialog).title.controls[0].value


def get_pill(row):
    """A help line's pill (after the checkbox, if the line has one)."""
    return next(c for c in cast(Any, row).controls if isinstance(c, ft.Container))


def get_pill_label(row):
    return cast(Any, get_pill(row)).content.value


def test_every_help_picture_is_in_the_app_assets():
    for help_info in SETTING_HELP.values():
        if help_info.get("image"):
            assert os.path.isfile(os.path.join(ASSETS, "help", help_info["image"]))
            # And where its pages are from.
            assert help_info.get("source")


def test_every_help_picture_is_as_wide_as_the_dialog():
    # A picture is never made bigger: a narrower one sits small in the middle of a box as tall as it would be at full width, with empty space above and below.
    from PIL import Image

    from panelyze.gui_classes.SettingHelp import HELP_DIALOG_WIDTH

    for help_info in SETTING_HELP.values():
        if help_info.get("image"):
            with Image.open(os.path.join(ASSETS, "help", help_info["image"])) as image:
                assert image.width >= HELP_DIALOG_WIDTH, help_info["image"]


def test_the_harder_settings_have_a_question_mark(make_gui):
    gui = make_gui()
    shown = set()
    for tab in TABS:
        gui.app_bar.change_view(tab)
        for control in get_all_controls(gui.view_element):
            # Every "?" that's on screen.
            if isinstance(control, ft.IconButton) and control.data in SETTING_HELP:
                shown.add(control.data)
            if isinstance(control, WrappingCheckbox):
                label, button = control.label_text.value, control.controls[-1]
            elif (
                isinstance(control, ft.Row)
                and control.controls
                and isinstance(control.controls[0], DropdownTextOptions)
            ):
                # A dropdown and the "?" next to it (see "with_description").
                label, button = control.controls[0].label, control.controls[-1]
            else:
                continue
            if not isinstance(button, ft.IconButton):
                continue
            # Its "?" explains this setting, not another one: the dialog's title and the label start the same.
            page = FakePage()
            cast(Any, button).on_click(cast(Any, type("Event", (), {"page": page})()))
            title = str(get_title(page.dialog)).lower()
            label = str(label).lower()
            assert label.startswith(title) or title.startswith(label)

    assert shown == set(SETTING_HELP)


def test_the_question_mark_opens_a_picture_and_a_few_lines():
    checkbox = WrappingCheckbox("Show full characters", help_key="show_full_characters")
    page = FakePage()
    button = cast(ft.IconButton, checkbox.controls[-1])
    event = cast(Any, type("Event", (), {"page": page})())

    cast(Any, button.on_click)(event)

    dialog = cast(Any, page.dialog)
    assert dialog.open
    # The picture (it opens full size when clicked), what it shows, where it's from, then the setting's lines.
    controls = dialog.content.controls
    picture = controls[0]
    image = cast(Any, picture.content).controls[0]
    assert image.src == "help/show-full-characters.webp"
    caption, source = controls[1].controls
    assert caption.spans[0].text == "In the picture: "
    assert source.value.startswith("From Kamisama Hajimemashita Ch. 2, page 19.")
    # Each choice is a row with its label as a pill: "Off" first (it's on the left in the picture), in red.
    rows = [c for c in controls if isinstance(c, ft.Row)]
    labels = [get_pill_label(row) for row in rows]
    assert labels == ["OFF", "ON", "Note", "Tip"]
    assert cast(Any, get_pill(rows[0])).bgcolor == Nord.RED_BUTTON
    # The empty checkbox before "OFF", like in the picture.
    assert cast(Any, rows[0].controls[0]).name == ft.Icons.CHECK_BOX_OUTLINE_BLANK

    # Full size: the help closes, and the picture alone can be zoomed. "Back" opens the help again.
    click = cast(Any, type("Event", (), {"page": page, "control": picture})())
    cast(Any, picture.on_click)(click)
    full_size = cast(Any, page.dialog)
    assert not dialog.open and full_size is not dialog
    assert isinstance(full_size.content, ft.InteractiveViewer)
    assert cast(Any, full_size.content.content).src == "help/show-full-characters.webp"
    # "Back" closes it, and its closing (like Escape's) opens the help again.
    full_size.actions[0].on_click(event)
    assert not full_size.open
    full_size.on_dismiss(event)
    dialog = cast(Any, page.dialog)
    assert dialog.open and get_title(dialog) == "Show full characters"

    # The X at the title's right closes it.
    dialog.title.controls[-1].on_click(event)
    assert not dialog.open

    # Escape on the full size picture closes only it: the help opens again, and only once even if Flet reports the closing twice.
    picture = dialog.content.controls[0]
    click = cast(Any, type("Event", (), {"page": page, "control": picture})())
    cast(Any, picture.on_click)(click)
    full_size = cast(Any, page.dialog)
    full_size.open = False
    full_size.on_dismiss(event)
    help_again = cast(Any, page.dialog)
    assert help_again.open and get_title(help_again) == "Show full characters"
    full_size.on_dismiss(event)
    assert page.dialog is help_again


def test_the_in_the_picture_line_goes_under_the_picture_and_off_comes_first():
    caption, controls = get_help_lines(SETTING_HELP["translate_keep_honorifics"])
    assert caption is not None and caption.startswith("In the picture: ")
    # What it does, a thin line, the "Options" header, then "Off" before "On", as in the picture.
    assert isinstance(controls[0], ft.Text) and isinstance(controls[1], ft.Divider)
    assert cast(Any, controls[2]).value == "Options"
    labels = [get_pill_label(row) for row in controls[3:]]
    assert labels == ["OFF", "ON"]
    # Every picture has its caption.
    for help_info in SETTING_HELP.values():
        if help_info.get("image"):
            assert get_help_lines(help_info)[0], help_info["title"]


@pytest.mark.parametrize(
    "line, label",
    [
        ("16:9 Landscape: the usual shape.", "16:9 Landscape"),
        (
            "On: with a fixed time per image, each panel...",
            "On",
        ),
        ("Right to left (Manga): the top right panel first.", "Right to left (Manga)"),
        ("For Japanese pages only. Honorifics are: -san, -chan.", None),
        (
            "Whether a chapter that was already split into panels is split again: x",
            None,
        ),
    ],
)
def test_a_short_label_before_a_colon_becomes_a_pill(line, label):
    assert split_label(line)[0] == label


def test_the_help_reads_intro_then_choices_off_first_then_notes_each_after_a_line():
    _, controls = get_help_lines(SETTING_HELP["show_full_characters"])
    kinds = [type(control).__name__ for control in controls]
    assert kinds == ["Text", "Divider", "Text", "Row", "Row", "Divider", "Row", "Row"]
    labels = [get_pill_label(controls[i]) for i in (3, 4, 6)]
    assert labels == ["OFF", "ON", "Note"]


def test_a_help_without_a_picture_has_no_caption_to_lose():
    for help_info in SETTING_HELP.values():
        if not help_info.get("image"):
            assert get_help_lines(help_info)[0] is None, help_info["title"]


def test_without_an_on_choice_no_looks_like_the_other_choices():
    # The .cbz help: "No", "Full quality" and "Small" are three choices, so "No" isn't red, in capitals or after a checkbox.
    _, controls = get_help_lines(SETTING_HELP["save_as_cbz"])
    rows = [c for c in controls if isinstance(c, ft.Row)]
    assert [get_pill_label(row) for row in rows][:3] == ["No", "Full quality", "Small"]
    assert cast(Any, get_pill(rows[0])).bgcolor != Nord.RED_BUTTON
    assert not any(isinstance(c, ft.Icon) for row in rows for c in row.controls)


def test_the_help_text_follows_the_copy_rules():
    for help_info in SETTING_HELP.values():
        # The first line says what the setting does: never a pill.
        assert split_label(help_info["text"][0])[0] is None, help_info["title"]
        # No line says which choice is the default (it only matters on the first run).
        for line in help_info["text"]:
            assert "default" not in line.lower(), line
