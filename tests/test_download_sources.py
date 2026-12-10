from types import SimpleNamespace

import pytest
import requests

from panelyze import utils
from panelyze.utils import get_from_site


def fake_site(monkeypatch, answers):
    """
    "requests.get" gives each answer in turn: an exception is raised, a number is the status code. Returns the URLs asked for. Waiting between tries is skipped.
    """

    class Asked(list):
        waits: list

    asked = Asked()

    def fake_get(url, **kwargs):
        asked.append(url)
        answer = answers[min(len(asked), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(status_code=answer, close=lambda: None)

    monkeypatch.setattr(requests, "get", fake_get)
    waits = []
    monkeypatch.setattr(utils.time, "sleep", waits.append)
    asked.waits = waits
    return asked


def test_a_site_that_answers_is_asked_once(monkeypatch):
    asked = fake_site(monkeypatch, [200])
    assert get_from_site("MangaDex", "https://x").status_code == 200
    assert len(asked) == 1


def test_a_page_that_is_not_there_is_not_tried_again(monkeypatch):
    # A 404 is the site answering: the caller says what's wrong.
    asked = fake_site(monkeypatch, [404])
    assert get_from_site("MangaDex", "https://x").status_code == 404
    assert len(asked) == 1


@pytest.mark.parametrize(
    "failure", [requests.ConnectionError("refused"), 500, 503, 530]
)
def test_a_site_that_does_not_answer_is_tried_three_times_then_named(
    monkeypatch, failure
):
    asked = fake_site(monkeypatch, [failure])
    with pytest.raises(RuntimeError, match="^The Internet Archive isn't responding"):
        get_from_site("The Internet Archive", "https://x")
    assert len(asked) == 3
    assert asked.waits == [2, 4]


def test_a_site_that_comes_back_is_used(monkeypatch):
    asked = fake_site(monkeypatch, [requests.ConnectionError("refused"), 502, 200])
    assert get_from_site("MangaDex", "https://x").status_code == 200
    assert len(asked) == 3


def test_a_timeout_is_not_tried_again(monkeypatch):
    asked = fake_site(monkeypatch, [requests.ReadTimeout("slow")])
    with pytest.raises(RuntimeError, match="didn't answer in time"):
        get_from_site("The web page's site", "https://x")
    assert len(asked) == 1


def test_an_internet_archive_download_says_the_site_is_down(monkeypatch):
    from panelyze.download_from_internet_archive import (
        download_internet_archive_item,
    )

    fake_site(monkeypatch, [requests.ConnectionError("refused")])
    with pytest.raises(RuntimeError, match="The Internet Archive isn't responding"):
        download_internet_archive_item(
            "https://archive.org/details/hillman-pirates-comics-001"
        )


def test_a_web_page_download_says_the_site_is_down(monkeypatch):
    from panelyze.download_pages_from_url import download_pages_from_url

    fake_site(monkeypatch, [500])
    with pytest.raises(RuntimeError, match="The web page's site isn't responding"):
        download_pages_from_url("https://example.com/preview")
