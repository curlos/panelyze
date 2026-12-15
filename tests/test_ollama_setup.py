"""
Starting Ollama when it's closed and installing it when it isn't (ollama_setup.py), with fakes only: no test starts, downloads or installs the real Ollama (conftest.py stops that too).
"""

import os
import subprocess
import threading
import time
from types import SimpleNamespace
from typing import Any, cast

import pytest

from panelyze import ollama_setup
from panelyze import storage
from panelyze.utils import DownloadCancelled

# The real functions (conftest.py swaps them for ones that refuse, in every test).
REAL_FIND_OLLAMA_APP = ollama_setup.find_ollama_app
REAL_OPEN_OLLAMA = ollama_setup.open_ollama
REAL_INSTALL_OLLAMA = ollama_setup.install_ollama
REAL_FIND_OLLAMA_COMMAND = ollama_setup.find_ollama_command


def test_ollama_is_found_where_its_installers_put_it(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(ollama_setup, "OLLAMA_FOLDER", str(tmp_path))
    # Not this computer's own Ollama, if it has one.
    monkeypatch.setattr(ollama_setup.shutil, "which", lambda name: None)
    assert REAL_FIND_OLLAMA_APP() is None
    (tmp_path / "ollama app.exe").write_text("")
    assert REAL_FIND_OLLAMA_APP() == str(tmp_path / "ollama app.exe")

    monkeypatch.setattr(ollama_setup.sys, "platform", "darwin")
    monkeypatch.setattr(
        ollama_setup, "MAC_APP_FOLDERS", [str(tmp_path / "A"), str(tmp_path / "B")]
    )
    assert REAL_FIND_OLLAMA_APP() is None
    os.makedirs(tmp_path / "B" / "Ollama.app")
    assert REAL_FIND_OLLAMA_APP() == str(tmp_path / "B" / "Ollama.app")

    monkeypatch.setattr(ollama_setup.sys, "platform", "linux")
    assert REAL_FIND_OLLAMA_APP() is None


def test_ollama_installed_elsewhere_is_found_too(monkeypatch, tmp_path):
    # Windows: the tray app next to an "ollama" command on the PATH, in another folder.
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(ollama_setup, "OLLAMA_FOLDER", str(tmp_path / "usual"))
    (tmp_path / "D").mkdir()
    (tmp_path / "D" / "ollama app.exe").write_text("")
    monkeypatch.setattr(
        ollama_setup.shutil, "which", lambda name: str(tmp_path / "D" / "ollama.exe")
    )
    assert REAL_FIND_OLLAMA_APP() == str(tmp_path / "D" / "ollama app.exe")

    # Mac: Homebrew's command, which an app opened from the Finder doesn't have on its PATH.
    monkeypatch.setattr(ollama_setup.sys, "platform", "darwin")
    monkeypatch.setattr(ollama_setup.shutil, "which", lambda name: None)
    homebrew = tmp_path / "homebrew" / "ollama"
    monkeypatch.setattr(ollama_setup, "MAC_COMMANDS", [str(homebrew)])
    assert REAL_FIND_OLLAMA_COMMAND() is None
    homebrew.parent.mkdir()
    homebrew.write_text("")
    assert REAL_FIND_OLLAMA_COMMAND() == str(homebrew)


def test_ollama_is_opened_like_at_login(monkeypatch):
    opened, ran = [], []
    monkeypatch.setattr(
        ollama_setup, "open_tray_app", lambda folder: opened.append(folder)
    )
    monkeypatch.setattr(
        ollama_setup.subprocess,
        "run",
        lambda command, **kwargs: ran.append((command, kwargs["env"])),
    )
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    REAL_OPEN_OLLAMA("C:/Ollama/ollama app.exe")
    assert opened == ["C:/Ollama"] and ran == []

    monkeypatch.setattr(ollama_setup.sys, "platform", "darwin")
    REAL_OPEN_OLLAMA("/Applications/Ollama.app")
    assert ran[0][0] == ["open", "-a", "/Applications/Ollama.app", "--args", "hidden"]
    # Panelyze's API keys stay out of Ollama.
    assert "GEMINI_API_KEY" not in ran[0][1]


def use_ollama(monkeypatch, answering, app, starts=True):
    """
    Ollama answering or not, installed ("app") or not, and whether opening it makes it answer.
    """
    opened = []
    monkeypatch.setattr(ollama_setup, "is_ollama_answering", lambda: answering)
    monkeypatch.setattr(ollama_setup, "find_ollama_app", lambda: app)
    monkeypatch.setattr(ollama_setup, "open_ollama", opened.append)
    monkeypatch.setattr(
        ollama_setup, "wait_for_ollama", lambda seconds, is_cancelled=None: starts
    )
    return opened


def test_a_running_ollama_is_left_alone(monkeypatch):
    opened = use_ollama(monkeypatch, True, "app")
    asked = []
    assert ollama_setup.make_sure_ollama_runs(ask=asked.append)
    assert opened == [] and asked == []


def test_a_closed_ollama_is_started_without_asking(monkeypatch):
    opened = use_ollama(monkeypatch, False, "C:/Ollama/ollama app.exe")
    said, asked = [], []
    assert ollama_setup.make_sure_ollama_runs(ask=asked.append, report=said.append)
    assert opened == ["C:/Ollama/ollama app.exe"] and asked == []
    assert said == ["Starting Ollama..."]

    # It doesn't answer: restarted once (on Windows, closing its tray app with everything it started).
    use_ollama(monkeypatch, False, "C:/Ollama/ollama app.exe", starts=False)
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(ollama_setup, "OLLAMA_FOLDER", "C:/Ollama")
    restarted = []
    monkeypatch.setattr(
        ollama_setup,
        "restart_ollama",
        lambda wait_seconds, folder: restarted.append(folder),
    )
    # Answers after the restart (the second wait).
    waits = iter([False, True])
    monkeypatch.setattr(
        ollama_setup, "wait_for_ollama", lambda seconds, is_cancelled=None: next(waits)
    )
    said.clear()
    assert ollama_setup.make_sure_ollama_runs(ask=asked.append, report=said.append)
    # From where it was found.
    assert restarted == ["C:/Ollama"] and asked == []
    assert said == ["Starting Ollama...", "Ollama didn't answer. Restarting it..."]

    # Cancel during the restart's wait: stopped at once, as a cancel.
    monkeypatch.setattr(
        ollama_setup, "wait_for_ollama", lambda seconds, is_cancelled=None: False
    )
    with pytest.raises(DownloadCancelled):
        ollama_setup.make_sure_ollama_runs(ask=asked.append, is_cancelled=lambda: True)
    assert asked == []

    # Still nothing: it's installed again over it, after a yes (Ollama's own update can break it), with the broken one closed first.
    closed = []
    monkeypatch.setattr(ollama_setup, "close_tray_app", lambda: closed.append(True))
    installed = []
    monkeypatch.setattr(
        ollama_setup,
        "install_ollama",
        lambda is_cancelled, report: installed.append(True),
    )
    assert not ollama_setup.make_sure_ollama_runs(ask=lambda question: False)
    assert installed == []
    questions = []
    assert ollama_setup.make_sure_ollama_runs(
        ask=lambda question: questions.append(question) or True
    )
    assert installed == [True] and "won't start" in questions[0]
    assert closed == [True]

    # One installed in another folder: never installed again (the installer would put a second one in the usual folder).
    use_ollama(monkeypatch, False, "D:/Tools/Ollama/ollama app.exe", starts=False)
    assert not ollama_setup.make_sure_ollama_runs(ask=lambda question: True)
    assert installed == [True]
    use_ollama(monkeypatch, False, "C:/Ollama/ollama app.exe", starts=False)

    # Not on a Mac (not tried there): the usual "isn't running" message is left to the caller.
    monkeypatch.setattr(ollama_setup.sys, "platform", "darwin")
    assert not ollama_setup.make_sure_ollama_runs(ask=lambda question: True)
    assert installed == [True]


def test_cancel_stops_the_wait_for_ollama(monkeypatch):
    # The real wait, with Cancel pressed: it stops at once, as a cancel (not "couldn't start").
    monkeypatch.setattr(ollama_setup, "is_ollama_answering", lambda: False)
    monkeypatch.setattr(
        ollama_setup, "find_ollama_app", lambda: "C:/Ollama/ollama app.exe"
    )
    monkeypatch.setattr(ollama_setup, "open_ollama", lambda app: None)
    from panelyze import ollama_gpu

    monkeypatch.setattr(ollama_gpu, "is_ollama_answering", lambda: False)
    started = time.monotonic()
    with pytest.raises(DownloadCancelled):
        ollama_setup.make_sure_ollama_runs(
            ask=lambda question: True, is_cancelled=lambda: True
        )
    assert time.monotonic() - started < 5


def test_ollama_is_installed_only_after_a_yes(monkeypatch):
    use_ollama(monkeypatch, False, None)
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    installed, questions = [], []
    monkeypatch.setattr(
        ollama_setup,
        "install_ollama",
        lambda is_cancelled, report: installed.append(True),
    )

    def ask(answer):
        def asked(question):
            questions.append(question)
            return answer

        return asked

    assert not ollama_setup.make_sure_ollama_runs(ask=ask(False))
    assert installed == []
    assert "Ollama isn't installed" in questions[0] and "1.95 GB" in questions[0]

    assert ollama_setup.make_sure_ollama_runs(ask=ask(True))
    assert installed == [True]

    # Ollama installed some other way (only its "ollama" command is found): never installed again.
    questions.clear()
    monkeypatch.setattr(
        ollama_setup, "find_ollama_command", lambda: "D:/Ollama/ollama.exe"
    )
    assert not ollama_setup.make_sure_ollama_runs(ask=ask(True))
    assert questions == [] and installed == [True]
    monkeypatch.setattr(ollama_setup, "find_ollama_command", lambda: None)

    # A system without Ollama's installers (Linux): not asked.
    monkeypatch.setattr(ollama_setup.sys, "platform", "linux")
    questions.clear()
    assert not ollama_setup.make_sure_ollama_runs(ask=ask(True))
    assert questions == [] and installed == [True]


# What the fake installer was run with (see "fake_install").
kwargs_seen = []


def fake_install(monkeypatch, tmp_path, signed=True, exit_code=0, cancel=False):
    """
    install_ollama on "Windows" with a fake download, signature check and installer. Returns what the installer was run with.
    """
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(ollama_setup.tempfile, "tempdir", str(tmp_path / "temp"))
    os.makedirs(tmp_path / "temp")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    def fake_download(url, path, name, is_cancelled):
        assert url == "https://ollama.com/download/OllamaSetup.exe"
        with open(path, "wb") as file:
            file.write(b"half")
        if cancel:
            raise DownloadCancelled("cancelled")

    ran = []
    monkeypatch.setattr(ollama_setup, "download_file", fake_download)
    monkeypatch.setattr(ollama_setup, "is_signed_by_ollama", lambda path: signed)

    def fake_run(command, **kwargs):
        ran.append(command)
        kwargs_seen.append(kwargs)
        if exit_code == "hangs":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return SimpleNamespace(returncode=exit_code)

    kwargs_seen.clear()
    monkeypatch.setattr(ollama_setup.subprocess, "run", fake_run)
    # The installer starts Ollama, which then answers.
    monkeypatch.setattr(ollama_setup, "is_ollama_answering", lambda: True)
    monkeypatch.setattr(
        ollama_setup, "wait_for_ollama", lambda seconds, is_cancelled=None: True
    )
    return ran


def test_installing_runs_ollamas_signed_installer_quietly(monkeypatch, tmp_path):
    ran = fake_install(monkeypatch, tmp_path)
    REAL_INSTALL_OLLAMA()

    assert len(ran) == 1
    assert ran[0][0].endswith("OllamaSetup.exe")
    assert ran[0][1:] == ["/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"]
    # It never waits forever, and the Ollama it starts doesn't get Panelyze's API keys.
    assert kwargs_seen[0]["timeout"] == ollama_setup.INSTALLER_SECONDS
    assert not any(name.endswith("_API_KEY") for name in kwargs_seen[0]["env"])
    # Ollama's app starts hidden after its installer, as its own install script makes it.
    assert (tmp_path / "local" / "Ollama" / "upgraded").exists()
    # The installer is deleted afterwards.
    assert os.listdir(tmp_path / "temp") == []


@pytest.mark.parametrize(
    "signed, exit_code, cancel, error",
    [
        (False, 0, False, "isn't signed by Ollama"),
        (True, 2, False, "stopped with code 2"),
        (True, "hangs", False, "didn't finish in 10 minutes"),
        (True, 0, True, None),
    ],
)
def test_a_bad_cancelled_or_failed_install_leaves_nothing_behind(
    monkeypatch, tmp_path, signed, exit_code, cancel, error
):
    ran = fake_install(monkeypatch, tmp_path, signed, exit_code, cancel)
    with pytest.raises(DownloadCancelled if cancel else RuntimeError, match=error):
        REAL_INSTALL_OLLAMA()
    # A download that isn't Ollama's, or a cancelled one, is never run; a failed installer ran once.
    assert len(ran) == (0 if not signed or cancel else 1)
    assert os.listdir(tmp_path / "temp") == []
    # Nor is Ollama told it was upgraded.
    assert not (tmp_path / "local" / "Ollama" / "upgraded").exists()


def test_installed_ollama_that_never_answers_says_so(monkeypatch, tmp_path):
    fake_install(monkeypatch, tmp_path)
    monkeypatch.setattr(ollama_setup, "is_ollama_answering", lambda: False)
    monkeypatch.setattr(
        ollama_setup, "wait_for_ollama", lambda seconds, is_cancelled=None: False
    )
    with pytest.raises(RuntimeError, match="didn't start"):
        REAL_INSTALL_OLLAMA()


@pytest.mark.parametrize(
    "output, signed",
    [
        ("Valid\nCN=Ollama Inc., O=Ollama Inc., L=Toronto, S=Ontario, C=CA", True),
        ("Valid\nCN=Someone, O=Not Ollama Inc., C=US", False),
        ("NotSigned\n", False),
        ("HashMismatch\nCN=Ollama Inc., O=Ollama Inc., C=CA", False),
    ],
)
def test_only_a_valid_signature_from_ollama_counts(monkeypatch, output, signed):
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    if not hasattr(ollama_setup.subprocess, "CREATE_NO_WINDOW"):
        monkeypatch.setattr(
            ollama_setup.subprocess, "CREATE_NO_WINDOW", 0, raising=False
        )
    monkeypatch.setattr(
        ollama_setup.subprocess,
        "run",
        lambda command, **kwargs: SimpleNamespace(stdout=output, returncode=0),
    )
    assert ollama_setup.is_signed_by_ollama("OllamaSetup.exe") is signed


def test_the_mac_app_goes_into_applications(monkeypatch, tmp_path):
    # Not tried on a real Mac yet: the unzip, signature check and move, with fakes.
    monkeypatch.setattr(ollama_setup.sys, "platform", "darwin")
    monkeypatch.setattr(ollama_setup.tempfile, "tempdir", str(tmp_path / "temp"))
    os.makedirs(tmp_path / "temp")
    monkeypatch.setattr(ollama_setup, "MAC_APP_FOLDERS", [str(tmp_path / "Apps")])

    def fake_run(command, **kwargs):
        if command[0] == "ditto":
            os.makedirs(os.path.join(command[-1], "Ollama.app"))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(
        ollama_setup,
        "download_file",
        lambda url, path, name, is_cancelled: open(path, "wb").close(),
    )
    opened = []
    monkeypatch.setattr(ollama_setup.subprocess, "run", fake_run)
    monkeypatch.setattr(ollama_setup, "is_signed_by_ollama", lambda path: True)
    monkeypatch.setattr(ollama_setup, "is_ollama_answering", lambda: False)
    monkeypatch.setattr(ollama_setup, "open_ollama", opened.append)
    monkeypatch.setattr(
        ollama_setup, "wait_for_ollama", lambda seconds, is_cancelled=None: True
    )
    monkeypatch.setattr(ollama_setup, "find_ollama_app", lambda: "/Apps/Ollama.app")
    REAL_INSTALL_OLLAMA()
    # Then opened, as Ollama's own install script does.
    assert opened == ["/Apps/Ollama.app"]

    assert (tmp_path / "Apps" / "Ollama.app").is_dir()
    assert os.listdir(tmp_path / "temp") == []


def test_storages_button_starts_or_installs_and_can_be_cancelled(monkeypatch):
    def runs(ask, is_cancelled, **kwargs):
        # Clicking "Install Ollama" was the yes; not to installing a broken one again (Translate asks that).
        assert ask(ollama_setup.get_install_question()) is True
        assert ask(ollama_setup.get_reinstall_question()) is False
        return True

    monkeypatch.setattr(ollama_setup, "make_sure_ollama_runs", runs)
    assert storage.start_or_install_ollama() is True

    def cancelled(**kwargs):
        raise DownloadCancelled("cancelled")

    monkeypatch.setattr(ollama_setup, "make_sure_ollama_runs", cancelled)
    assert storage.start_or_install_ollama() is False

    monkeypatch.setattr(ollama_setup, "make_sure_ollama_runs", lambda **kwargs: False)
    # Each computer has its own advice (GitHub's tests run on a Mac).
    monkeypatch.setattr(storage.sys, "platform", "win32")
    with pytest.raises(RuntimeError, match="install Ollama again from ollama.com"):
        storage.start_or_install_ollama()
    monkeypatch.setattr(storage.sys, "platform", "darwin")
    with pytest.raises(RuntimeError, match="Open it yourself"):
        storage.start_or_install_ollama()


def test_the_question_waits_for_an_answer(monkeypatch):
    import flet as ft

    from fake_gui import FakePage
    from panelyze.gui_classes.AskDialog import ask_and_wait

    page = FakePage()
    opened = []
    monkeypatch.setattr(page, "open", opened.append, raising=False)
    monkeypatch.setattr(page, "close", lambda dialog: None, raising=False)
    answers = []
    thread = threading.Thread(
        target=lambda: answers.append(
            ask_and_wait(page, "Install Ollama?", "Ollama isn't installed.", "Install")
        )
    )
    thread.start()
    deadline = time.monotonic() + 5
    while not opened and time.monotonic() < deadline:
        thread.join(0.01)
    assert opened, "the question was never shown"
    dialog = opened[0]
    install = next(
        button
        for button in dialog.actions
        if isinstance(button, ft.TextButton) and button.text == "Install"
    )
    assert install.on_click
    install.on_click(cast(Any, None))
    thread.join(5)
    assert answers == [True]

    # A job cancelled while the question is open: no.
    assert not ask_and_wait(
        page, "Install Ollama?", "Ollama isn't installed.", "Install", lambda: True
    )
    # Nobody answers (the window closed): no, after a while, instead of waiting forever.
    assert not ask_and_wait(
        page, "Install Ollama?", "Ollama isn't installed.", "Install", wait_seconds=0
    )


def test_translate_starts_or_installs_ollama_before_a_job(monkeypatch):
    from panelyze.gui_classes import TranslateView

    view = cast(Any, SimpleNamespace())
    calls = []

    def fake_runs(ask, report, is_cancelled):
        calls.append((ask, report, is_cancelled))
        # Cancel is "the download" meanwhile.
        assert view.is_downloading_model
        return True

    view.parent_gui = SimpleNamespace(page=SimpleNamespace(client_storage=None))
    view.cancel_event = threading.Event()
    view.is_downloading_model = False
    view.ask_to_install_ollama = object()
    view.report_ollama_gpu = object()
    view.download_model_if_needed = lambda: None
    monkeypatch.setattr(TranslateView, "make_sure_ollama_runs", fake_runs)
    monkeypatch.setattr(
        TranslateView,
        "get_translate_settings",
        lambda storage: {"engine": "ollama", "model": "automatic"},
    )
    monkeypatch.setattr(TranslateView, "check_free_space", lambda *args: None)
    monkeypatch.setattr(
        TranslateView, "make_ollama_use_the_graphics_card", lambda report: None
    )
    monkeypatch.setattr(TranslateView, "check_engine_ready", lambda settings: None)
    TranslateView.TranslateView.before_job(view)

    assert calls == [
        (view.ask_to_install_ollama, view.report_ollama_gpu, view.cancel_event.is_set)
    ]
    assert not view.is_downloading_model
