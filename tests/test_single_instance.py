"""
Only one Panelyze window at a time: opening it again brings the open one to the front (spec 32, see single_instance.py).
"""

import socket
import threading

from panelyze import single_instance


def get_free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_a_second_panelyze_brings_the_first_to_the_front(monkeypatch):
    port = get_free_port()
    shown = threading.Event()
    monkeypatch.setattr(single_instance, "on_show", shown.set)
    # The first one opens.
    assert single_instance.claim(port)
    # The second one finds it, asks it to come to the front, and should close.
    assert not single_instance.claim(port)
    assert shown.wait(5)
    # Again later: the first one still answers.
    shown.clear()
    assert not single_instance.claim(port)
    assert shown.wait(5)


def test_answers_while_the_window_is_still_starting(monkeypatch):
    # No window yet to bring forward: still "here", so the second one closes (the first one shows itself when it's ready).
    port = get_free_port()
    monkeypatch.setattr(single_instance, "on_show", None)
    assert single_instance.claim(port)
    assert not single_instance.claim(port)


def test_a_port_some_other_program_has_doesnt_stop_panelyze():
    port = get_free_port()
    with socket.socket() as other:
        other.bind(("127.0.0.1", port))
        other.listen()
        # It doesn't answer like Panelyze: this one opens, as before.
        assert single_instance.claim(port)


def test_each_repo_folder_has_its_own_port():
    # From source, the main repo and each worktree (like their output folders); the packaged app has one.
    ports = {
        single_instance.get_port(key)
        for key in [
            "Panelyze",
            "C:/Panelyze/panelyze-main",
            "C:/Panelyze/32-windows-app",
        ]
    }
    assert len(ports) == 3
    assert all(49152 <= port < 65536 for port in ports)


def test_from_source_the_port_follows_the_repo_folder(monkeypatch):
    monkeypatch.setattr(
        single_instance, "DEV_OUTPUT_FOLDER", "C:/Panelyze/32-windows-app"
    )
    assert single_instance.get_port() == single_instance.get_port(
        "C:/Panelyze/32-windows-app"
    )


def test_something_else_knocking_doesnt_stop_the_answers(monkeypatch):
    port = get_free_port()
    shown = threading.Event()
    monkeypatch.setattr(single_instance, "on_show", shown.set)
    assert single_instance.claim(port)
    # Some other program connects and says something else: no answer, nothing brought forward.
    with socket.create_connection(("127.0.0.1", port), timeout=5) as other:
        other.sendall(b"GET / HTTP/1.1\r\n\r\n")
        assert other.recv(100) == b""
    assert not shown.is_set()
    # The next Panelyze still gets its answer.
    assert not single_instance.claim(port)
    assert shown.wait(5)


def test_once_the_window_closes_panelyze_can_open_again(monkeypatch):
    port = get_free_port()
    monkeypatch.setattr(single_instance, "on_show", None)
    assert single_instance.claim(port)
    single_instance.release()
    assert single_instance.claim(port)
    single_instance.release()
