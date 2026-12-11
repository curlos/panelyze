"""
The API keys are kept in the system's password store, never in the settings file (spec 57, see "api_keys.py"). The store is the fake one from conftest.py.
"""

from typing import Any, cast

import pytest
import requests

from panelyze import api_keys, translate
from panelyze.TextToSpeech import TextToSpeech
from tests.fake_gui import FakeClientStorage


def test_a_saved_key_is_in_the_store_and_read_back_after_a_restart(key_store):
    assert api_keys.save_api_key("gemini", "g-key")
    assert key_store.passwords == {("Panelyze.Gemini", "api_key"): "g-key"}

    # A new run reads it from the store.
    api_keys.keys_this_run.clear()
    assert api_keys.read_saved_api_key("gemini") == "g-key"
    assert translate.get_api_key("gemini") == "g-key"


def test_an_emptied_key_is_deleted_and_deleting_none_is_fine(key_store):
    api_keys.save_api_key("claude", "c-key")
    assert api_keys.save_api_key("claude", "")
    assert key_store.passwords == {}
    assert api_keys.save_api_key("claude", "")


def test_a_key_given_comes_first_then_the_store_then_the_env_file(monkeypatch):
    monkeypatch.setattr(translate, "utils_load_dotenv", lambda: None)
    monkeypatch.setenv("OPENAI_API_KEY", "from-env")
    assert translate.get_api_key("chatgpt") == "from-env"

    api_keys.save_api_key("chatgpt", "saved")
    assert translate.get_api_key("chatgpt") == "saved"
    assert translate.get_api_key("chatgpt", "given") == "given"


def test_the_store_is_read_once_a_run(key_store, monkeypatch):
    key_store.set_password("Panelyze.Gemini", "api_key", "g-key")
    reads = []
    get_password = key_store.get_password
    monkeypatch.setattr(
        key_store,
        "get_password",
        lambda *args: reads.append(args) or get_password(*args),
    )

    for _ in range(3):
        assert api_keys.read_saved_api_key("gemini") == "g-key"
    # Ollama has no key, so the store isn't asked.
    assert api_keys.read_saved_api_key("ollama") == ""
    assert len(reads) == 1


def test_when_the_store_cant_be_used_the_key_is_kept_for_this_run_only(
    key_store, monkeypatch
):
    def locked(*args):
        raise RuntimeError("the keychain is locked")

    monkeypatch.setattr(key_store, "set_password", locked)
    monkeypatch.setattr(key_store, "get_password", locked)

    assert not api_keys.save_api_key("gemini", "g-key")
    assert api_keys.read_saved_api_key("gemini") == "g-key"

    api_keys.keys_this_run.clear()
    assert api_keys.read_saved_api_key("gemini") == ""


def test_azure_uses_the_saved_key():
    api_keys.save_api_key("azure", "a-key")
    tts = TextToSpeech(FakeClientStorage())

    assert tts.get_setting("azure_subscription_key", None) is None
    with pytest.raises(RuntimeError, match="region"):
        tts.generate_azure_audio_for_text("Hello", "unused.mp3")


def test_a_failed_gemini_request_never_shows_the_key(monkeypatch):
    """
    A failed request's error says the address it went to, and the log file keeps the error: the key mustn't be in it.
    """
    key = "AIza-secret-key"
    sent = {}

    def get(url, params=None, headers=None, timeout=None):
        sent["headers"] = headers
        prepared = requests.Request("GET", url, params=params).prepare()
        response = requests.Response()
        response.status_code = 400
        response.url = prepared.url or url
        response.raise_for_status()

    monkeypatch.setattr(requests, "get", get)

    with pytest.raises(requests.HTTPError) as error:
        translate.fetch_models("gemini", key)

    assert key not in str(error.value)
    assert sent["headers"] == {"x-goog-api-key": key}


def test_reset_all_settings_keeps_the_keys(make_gui):
    gui = make_gui()
    api_keys.save_api_key("gemini", "g-key")
    gui.page.client_storage.set("azure_region", "eastus")
    gui.page.client_storage.set("translate_engine", "gemini")

    gui.reset_settings_to_default()

    assert api_keys.read_saved_api_key("gemini") == "g-key"
    assert gui.page.client_storage.get("azure_region") == "eastus"
    # The settings are still reset.
    assert gui.page.client_storage.get("translate_engine") == "ollama"


def test_the_app_deletes_old_keys_from_the_settings_when_it_starts(
    make_gui, key_store, monkeypatch
):
    from tests import fake_gui

    class PageWithAnOldKey(fake_gui.FakePage):
        def __init__(self):
            super().__init__()
            self.client_storage.set("translate_api_keys", {"chatgpt": "o-key"})
            self.client_storage.set("azure_subscription_key", "a-key")

    monkeypatch.setattr(fake_gui, "FakePage", PageWithAnOldKey)

    gui = make_gui()

    assert gui.page.client_storage.get("translate_api_keys") is None
    assert gui.page.client_storage.get("azure_subscription_key") is None
    # Not moved: they're typed again.
    assert key_store.passwords == {}


def get_translate_settings_on_a_page(monkeypatch, engine):
    import flet as ft
    from panelyze.gui_classes.SettingsTranslate import SettingsTranslate
    from tests.fake_gui import FakePage

    monkeypatch.setattr(ft.Control, "update", lambda self, *args, **kwargs: None)
    page = FakePage()
    page.client_storage.set("translate_engine", engine)
    return SettingsTranslate(page)


def test_a_typed_key_is_used_at_once_and_saved_when_the_field_is_left(
    key_store, monkeypatch
):
    from tests.fake_gui import fake_event

    key_store.set_password("Panelyze.Claude", "api_key", "c-key")
    settings = get_translate_settings_on_a_page(monkeypatch, "gemini")
    field: Any = settings.api_key_textfield

    field.on_change(fake_event(data=" g-key "))
    # Typing only keeps it in memory: the store isn't asked on every key.
    assert ("Panelyze.Gemini", "api_key") not in key_store.passwords
    assert translate.get_api_key("gemini") == "g-key"

    field.value = "g-key"
    field.on_blur(fake_event())
    assert key_store.passwords[("Panelyze.Gemini", "api_key")] == "g-key"

    # Leaving it again without a change doesn't save it again.
    monkeypatch.setattr(key_store, "set_password", lambda *args: pytest.fail())
    field.on_blur(fake_event())

    # Another translator shows its own saved key.
    settings.handle_engine_change(fake_event(data="claude"))
    assert field.value == "c-key"


def test_a_key_that_couldnt_be_saved_says_so_and_never_goes_in_the_settings(
    key_store, monkeypatch
):
    from tests.fake_gui import fake_event

    def locked(*args):
        raise RuntimeError("the keychain is locked")

    monkeypatch.setattr(key_store, "set_password", locked)
    settings = get_translate_settings_on_a_page(monkeypatch, "gemini")
    field: Any = settings.api_key_textfield

    field.on_change(fake_event(data="g-key"))
    field.on_submit(fake_event())

    assert field.error_text == api_keys.STORE_FAILED_TEXT
    assert translate.get_api_key("gemini") == "g-key"
    assert "g-key" not in str(cast(Any, settings.page).client_storage.values)


def test_the_azure_key_is_read_only_once_azure_is_picked_and_saved_when_left(
    make_gui, key_store, monkeypatch
):
    from tests.fake_gui import fake_event
    from tests.test_gui import find_control

    key_store.set_password("Panelyze.Azure", "api_key", "a-key")
    reads = []
    get_password = key_store.get_password
    monkeypatch.setattr(
        key_store,
        "get_password",
        lambda *args: reads.append(args) or get_password(*args),
    )
    gui = make_gui()
    tts_section = find_control(
        gui.ImagesToVideoView, lambda c: hasattr(c, "azure_key_textfield")
    )
    field: Any = tts_section.azure_key_textfield
    # Edge, the default voice, needs no key.
    assert not field.value and not reads

    tts_section.handle_tts_engine_change(fake_event(data="azure"))
    assert field.value == "a-key"

    field.on_change(fake_event(data="new-key"))
    field.on_blur(fake_event())
    assert key_store.passwords[("Panelyze.Azure", "api_key")] == "new-key"


def test_a_typed_key_is_saved_when_a_job_starts(make_gui, key_store):
    gui = make_gui()
    api_keys.remember_api_key("gemini", "g-key")

    assert gui.try_to_start_job("Translate")
    gui.set_job_running(False)

    assert key_store.passwords[("Panelyze.Gemini", "api_key")] == "g-key"
