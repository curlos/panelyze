from typing import Any, cast

import flet as ft
import pytest
import requests

from panelyze import update_check
from tests.fake_gui import fake_event, get_all_controls

RELEASE_PAGE = "https://github.com/curlos/panelyze/releases/tag/v0.1.1"


class FakeResponse:
    def __init__(self, data, status_code=200):
        self.data = data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Not Found")

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


@pytest.fixture
def github(monkeypatch):
    """
    Sets what GitHub answers (a release, an error status, or an exception to raise), and keeps the requests made.
    """
    answer = {"response": None, "requests": []}

    def fake_get(url, **kwargs):
        answer["requests"].append((url, kwargs))
        if isinstance(answer["response"], Exception):
            raise answer["response"]
        return answer["response"]

    monkeypatch.setattr(update_check.requests, "get", fake_get)
    return answer


def release(tag):
    return FakeResponse({"tag_name": tag, "html_url": RELEASE_PAGE})


def test_a_newer_release_is_found_with_its_page(github):
    github["response"] = release("v0.1.1")
    assert update_check.get_newer_version("0.1.0") == ("0.1.1", RELEASE_PAGE)
    url, kwargs = github["requests"][0]
    assert url == "https://api.github.com/repos/curlos/panelyze/releases/latest"
    # Never waits long: it gives up after a few seconds.
    assert kwargs["timeout"] == 5


def test_the_same_or_an_older_release_is_not_news(github):
    github["response"] = release("v0.1.0")
    assert update_check.get_newer_version("0.1.0") is None
    github["response"] = release("v0.0.9")
    assert update_check.get_newer_version("0.1.0") is None


def test_versions_are_compared_as_numbers_not_text(github):
    # As text, "0.10.0" comes before "0.9.0".
    github["response"] = release("v0.10.0")
    assert update_check.get_newer_version("0.9.0") == ("0.10.0", RELEASE_PAGE)
    github["response"] = release("v0.9.0")
    assert update_check.get_newer_version("0.10.0") is None


def test_a_tag_without_the_v_works_too(github):
    github["response"] = release("0.2.0")
    assert update_check.get_newer_version("0.1.0") == ("0.2.0", RELEASE_PAGE)


def test_a_beta_published_as_a_full_release_counts_as_newer(github):
    # GitHub leaves out releases marked as pre-releases; one published as a full release is shown.
    github["response"] = release("v0.2.0b1")
    assert update_check.get_newer_version("0.1.0") == ("0.2.0b1", RELEASE_PAGE)
    assert update_check.get_newer_version("0.2.0") is None


@pytest.mark.parametrize(
    "response",
    [
        # Offline, or GitHub too slow.
        requests.ConnectionError("No internet"),
        requests.Timeout("Took too long"),
        # No published release yet (only a draft), or GitHub's limit reached.
        FakeResponse({"message": "Not Found"}, status_code=404),
        FakeResponse({"message": "API rate limit exceeded"}, status_code=403),
        # Something unexpected in the answer.
        FakeResponse(ValueError("Not JSON")),
        FakeResponse({"html_url": RELEASE_PAGE}),
        FakeResponse({"tag_name": "latest-build", "html_url": RELEASE_PAGE}),
        FakeResponse({"tag_name": None, "html_url": RELEASE_PAGE}),
        FakeResponse(["not", "a", "release"]),
        # requests raises a plain OSError when its certificate file is missing.
        OSError("Could not find a suitable TLS CA certificate bundle"),
    ],
)
def test_any_problem_shows_nothing_and_only_logs_it(github, capsys, response):
    github["response"] = response
    assert update_check.get_newer_version("0.1.0") is None
    assert "Couldn't check for a new version" in capsys.readouterr().out


def test_from_source_there_is_no_check_unless_a_version_is_pretended(
    make_gui, monkeypatch
):
    monkeypatch.delenv("PANELYZE_PRETEND_VERSION", raising=False)
    gui = make_gui()
    assert gui.get_version_to_check() is None
    monkeypatch.setenv("PANELYZE_PRETEND_VERSION", "0.0.9")
    assert gui.get_version_to_check() == "0.0.9"


def test_the_packaged_app_checks_its_own_version(make_gui, monkeypatch):
    import gui as gui_module

    monkeypatch.setattr(gui_module, "is_running_as_packaged_app", lambda: True)
    assert make_gui().get_version_to_check() == gui_module.APP_VERSION


def test_the_check_runs_in_the_background_with_that_version(monkeypatch):
    import gui as gui_module

    started = []

    class FakeThread:
        def __init__(self, target, args, daemon):
            started.append((target.__name__, args, daemon))

        def start(self):
            pass

    monkeypatch.setattr(gui_module.threading, "Thread", FakeThread)
    gui = gui_module.GUI.__new__(gui_module.GUI)
    monkeypatch.setattr(gui, "get_version_to_check", lambda: "0.1.0")
    gui.start_checking_for_new_version()
    assert started == [("check_for_new_version", ("0.1.0",), True)]
    started.clear()
    monkeypatch.setattr(gui, "get_version_to_check", lambda: None)
    gui.start_checking_for_new_version()
    assert started == []


def test_a_newer_version_shows_the_bar_until_later_is_clicked(make_gui, monkeypatch):
    monkeypatch.setattr(
        update_check, "get_newer_version", lambda current: ("0.1.1", RELEASE_PAGE)
    )
    gui = make_gui()
    # Hidden until the check finds something.
    assert not gui.new_version_slot.visible

    gui.check_for_new_version("0.1.0")
    assert gui.new_version_slot.visible
    controls = get_all_controls(gui.new_version_slot)
    assert [c.value for c in controls if isinstance(c, ft.Text)] == [
        "Panelyze 0.1.1 is available.",
        "You have 0.1.0.",
    ]
    download = next(c for c in controls if isinstance(c, ft.ElevatedButton))
    assert download.text == "See what's new and download"
    assert download.url == RELEASE_PAGE

    later = cast(Any, next(c for c in controls if isinstance(c, ft.TextButton)))
    later.on_click(fake_event())
    assert not gui.new_version_slot.visible


def test_the_bar_stays_when_switching_tabs(make_gui, monkeypatch):
    monkeypatch.setattr(
        update_check, "get_newer_version", lambda current: ("0.1.1", RELEASE_PAGE)
    )
    gui = make_gui()
    gui.check_for_new_version("0.1.0")
    bar = gui.new_version_slot.content
    gui.current_view = "Translate"
    gui.render_page_based_on_current_view()
    assert gui.new_version_slot.visible
    assert gui.new_version_slot.content is bar
    assert gui.new_version_slot in get_all_controls(gui.content_container)


def test_no_newer_version_shows_nothing(make_gui, monkeypatch):
    monkeypatch.setattr(update_check, "get_newer_version", lambda current: None)
    gui = make_gui()
    gui.check_for_new_version("0.1.0")
    assert not gui.new_version_slot.visible
