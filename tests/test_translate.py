import json
import os
from types import SimpleNamespace
from typing import Any, cast

import numpy
import pytest
from PIL import Image, ImageDraw, ImageFont

from panelyze import api_keys, translate
from panelyze.gui_classes.PipelineView import (
    PIPELINE_STEPS,
    get_settings_review,
    get_step_output_directory,
)
from panelyze.gui_classes.TranslateView import get_translate_settings
from tests.fake_gui import get_all_controls
from panelyze.utils import READING_DIRECTION_FILE_NAME, DownloadCancelled

SETTINGS = {
    "engine": "ollama",
    "model": "qwen3-vl:8b-instruct",
    "api_key": "",
    "target_language": "english",
    "keep_honorifics": True,
    "font": "Bubble Sans",
    "send_page_image": True,
}


def make_bubble_page(text_box=(160, 120, 200, 260)):
    """
    A grey page with one black-outlined speech bubble, and black "text" strokes inside it. (A light area over a quarter of the page counts as background, not a bubble.)
    """
    page = Image.new("RGB", (800, 600), (150, 150, 150))
    draw = ImageDraw.Draw(page)
    draw.ellipse((60, 60, 340, 340), fill="white", outline="black", width=4)
    # Letter-sized marks in columns, like vertical Japanese text.
    x0, y0, x1, y1 = text_box
    for x in range(x0 + 4, x1 - 8, 14):
        for y in range(y0 + 4, y1 - 12, 16):
            draw.rectangle((x, y, x + 9, y + 11), fill="black")
    return page


def settings_view_hint(gui):
    return gui.TranslateView.pick_input_output_directories_container.settings_container.model_dropdown.helper_text


def get_dark_pixels(page, area=None):
    pixels = numpy.asarray(page.convert("L"))
    if area:
        left, top, right, bottom = [int(value) for value in area]
        pixels = pixels[top:bottom, left:right]
    return int((pixels < 100).sum())


def test_every_line_number_is_required_in_the_answer():
    schema = translate.get_translation_schema(3)
    assert schema["properties"]["lines"]["required"] == ["1", "2", "3"]
    assert schema["properties"]["lines"]["additionalProperties"] is False


def test_the_translation_comes_back_in_the_order_of_the_lines(monkeypatch):
    sent = {}

    def fake_llm(settings, system_prompt, request_text, image, schema):
        sent.update(system_prompt=system_prompt, request_text=request_text, image=image)
        # "2" is answered empty (e.g. a sound effect), "3" is missing.
        return json.dumps(
            {
                "lines": {"1": " Hello! ", "2": ""},
                "new_glossary": [
                    {"name": "トウフ", "translation": "Tofu", "note": "boy"}
                ],
            }
        )

    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    texts, glossary = translate.translate_page(
        SETTINGS,
        make_bubble_page(),
        [(1, 1, 5, 5), (6, 6, 9, 9), (10, 10, 20, 20)],
        ["こんにちは", "ドン", "え"],
        None,
        [],
    )

    assert texts == ["Hello!", "", ""]
    assert glossary[0]["translation"] == "Tofu"
    assert "1: こんにちは\n2: ドン\n3: え" in sent["request_text"]
    assert sent["image"] is not None


def test_the_image_setting_sends_no_image(monkeypatch):
    images = []
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda settings, system_prompt, request_text, image, schema: (
            images.append(image) or '{"lines": {"1": "Hi"}, "new_glossary": []}'
        ),
    )

    translate.translate_page(
        {**SETTINGS, "send_page_image": False},
        make_bubble_page(),
        [(1, 1, 5, 5)],
        ["やあ"],
        None,
        [],
    )

    assert images == [None]


def test_a_pure_translation_model_gets_one_line_at_a_time_with_the_lines_before_it(
    monkeypatch,
):
    asked = []

    def fake_line(model, target_language, line, earlier_lines):
        asked.append((line, list(earlier_lines)))
        return {"やあ": "Hey.", "ド": "Doh"}[line]

    monkeypatch.setattr(translate, "ask_ollama_line", fake_line)
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda *args: pytest.fail(
            "a pure translation model never gets the page request"
        ),
    )
    previous_page = [
        {"source": "おはよう", "text": "Morning."},
        {"source": "ゴゴ", "text": ""},
    ]

    texts, glossary = translate.translate_page(
        {**SETTINGS, "model": translate.PLAMO_8B},
        make_bubble_page(),
        [(1, 1, 5, 5)] * 3,
        ["やあ", "...", "ド"],
        previous_page,
        [],
    )

    # "…" has no letters, so it isn't sent at all.
    assert (texts, glossary) == (["Hey.", "", "Doh"], [])
    assert asked == [
        ("やあ", [("おはよう", "Morning.")]),
        ("ド", [("おはよう", "Morning."), ("やあ", "Hey.")]),
    ]


def test_plamo_and_translategemma_get_their_own_prompt_formats(monkeypatch):
    import requests

    sent = []

    def fake_post(url, json, timeout):
        sent.append((url, json))
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"response": " Hey. ", "message": {"content": "Hola."}},
        )

    monkeypatch.setattr(requests, "post", fake_post)

    assert (
        translate.ask_ollama_line(
            translate.PLAMO_2B, "english", "やあ", [("おはよう", "Morning.")]
        )
        == "Hey."
    )
    assert (
        translate.ask_ollama_line("translategemma:4b", "spanish", "Hi.", []) == "Hola."
    )

    (plamo_url, plamo), (gemma_url, gemma) = sent
    assert plamo_url.endswith("/api/generate") and plamo["raw"]
    assert plamo["prompt"].endswith(
        "<|plamo:tag|>input<|plamo:msg|>やあ<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>en<|plamo:msg|>"
    )
    assert (
        "おはよう<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>en<|plamo:msg|>Morning."
        in plamo["prompt"]
    )
    assert gemma_url.endswith("/api/chat")
    # The page's language isn't named: it scored the same without it.
    assert gemma["messages"][0]["content"].startswith(
        "You are a professional Spanish (es) translator."
    )
    assert gemma["messages"][0]["content"].endswith(
        "Please translate the following text into Spanish:\n\n\nHi."
    )


def test_each_model_offers_only_the_languages_it_knows(monkeypatch):
    import requests

    monkeypatch.setattr(
        requests,
        "get",
        lambda *args, **kwargs: SimpleNamespace(
            json=lambda: {"models": [{"name": translate.PLAMO_8B}]}
        ),
    )
    settings = {**SETTINGS, "model": translate.PLAMO_8B}

    translate.check_engine_ready(settings)
    translate.check_engine_ready({**settings, "target_language": "french"})
    with pytest.raises(RuntimeError, match="doesn't know Portuguese"):
        translate.check_engine_ready({**settings, "target_language": "portuguese"})
    assert translate.is_pair_supported("translategemma:12b", "turkish")
    assert not translate.is_pair_supported("ministral-3:8b", "polish")
    # Japanese is only read, never written: no font draws it.
    assert "japanese" not in translate.TARGET_LANGUAGES
    assert translate.LANGUAGE_CODES["french"] == "fr"
    # A typo in a model's list would silently grey it out.
    assert all(
        set(info.get("languages", ())) <= set(translate.LANGUAGES)
        for info in translate.OLLAMA_MODELS.values()
    )


def test_long_words_are_split_with_the_language_s_dictionary_where_pyphen_has_one():
    hyphenator = translate.get_hyphenator("german")
    assert hyphenator and hyphenator.inserted("Freundschaft") == "Freund-schaft"
    assert translate.get_hyphenator("english") is not None
    # No Finnish dictionary: the font shrinks instead.
    assert translate.get_hyphenator("finnish") is None


def test_the_reading_models_are_moved_off_the_graphics_card_before_they_are_dropped():
    moved = []
    magi = SimpleNamespace(_full_model=SimpleNamespace(to=moved.append))
    translate.free_reading_models(magi)
    assert moved == ["cpu"] and magi._full_model is None


def test_automatic_picks_plamo_only_for_japanese_pages_into_english(monkeypatch):
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    monkeypatch.setattr(translate, "list_installed_ollama_models", lambda: {})
    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 100)
    automatic = {**SETTINGS, "model": translate.AUTOMATIC}
    assert translate.get_default_model("ollama") == translate.AUTOMATIC
    assert translate.get_page_model(automatic, is_japanese=True) == translate.PLAMO_8B
    # It can't see the page to fix how other languages were read.
    assert (
        translate.get_page_model(automatic, is_japanese=False) == "translategemma:12b"
    )
    # PLaMo knows French, but was only tested into English.
    assert (
        translate.get_page_model(
            {**automatic, "target_language": "french"}, is_japanese=True
        )
        == "translategemma:12b"
    )
    assert translate.get_models_used(automatic) == [
        translate.PLAMO_8B,
        "translategemma:12b",
    ]
    assert translate.get_models_used({**automatic, "target_language": "french"}) == [
        "translategemma:12b"
    ]
    assert translate.get_model_name(translate.AUTOMATIC) == "Automatic (best quality)"
    assert (
        translate.get_automatic_models_text(translate.AUTOMATIC)
        == "PLaMo 3 Translate 8B for Japanese pages, TranslateGemma 12B for the rest"
    )
    assert (
        translate.get_automatic_models_text(translate.AUTOMATIC, "french")
        == "TranslateGemma 12B for every page"
    )
    # The faster Automatic uses the 8 GB picks even on a 16 GB computer.
    faster = {**SETTINGS, "model": translate.AUTOMATIC_FASTER}
    assert translate.get_models_used(faster) == [
        translate.PLAMO_2B,
        "qwen3-vl:4b-instruct",
    ]
    assert translate.get_models_used({**faster, "target_language": "french"}) == [
        "qwen3-vl:4b-instruct"
    ]
    assert translate.get_model_name(translate.AUTOMATIC_FASTER) == "Automatic (fast)"
    assert (
        translate.get_automatic_models_text(translate.AUTOMATIC_FASTER)
        == "PLaMo 3 Translate 2B for Japanese pages, Qwen3-VL 4B for the rest"
    )
    # A model picked by hand translates every page.
    picked = {**SETTINGS, "model": "ministral-3:8b"}
    assert (
        translate.get_page_model(picked, is_japanese=True)
        == translate.get_page_model(picked, is_japanese=False)
        == "ministral-3:8b"
    )
    assert translate.get_models_used(picked) == ["ministral-3:8b"]


def test_a_letter_the_picked_font_lacks_is_drawn_in_bubble_sans():
    comic_neue = os.path.join(
        translate.FONTS_FOLDER, translate.FONTS["Comic Neue Bold"]
    )
    assert translate.get_font_for_text(comic_neue, "CAFÉ!…") == comic_neue
    # Comic Neue has no Turkish "Ğ".
    assert translate.get_font_for_text(comic_neue, "DAĞ") == os.path.join(
        translate.FONTS_FOLDER, translate.FONTS["Bubble Sans"]
    )


def test_a_model_is_only_downloaded_with_room_to_spare_and_can_be_removed(monkeypatch):
    import requests

    assert "needs 10.1 GB" in (
        translate.get_room_for_model_error("translategemma:12b", 9.5) or ""
    )
    assert translate.get_room_for_model_error("translategemma:12b", 10.2) is None

    progress = []
    parts = [
        b'{"status": "pulling manifest"}',
        b'{"status": "pulling a", "digest": "a", "total": 2000000000, "completed": 1000000000}',
        b"",
        b'{"status": "pulling b", "digest": "b", "total": 1000000000, "completed": 1000000000}',
        b'{"status": "success"}',
    ]

    class FakeResponse:
        status_code = 200
        text = ""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def raise_for_status(self):
            pass

        def iter_lines(self):
            return iter(parts)

    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 100)
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: FakeResponse())
    assert translate.download_ollama_model(
        "translategemma:4b", report=lambda done, total: progress.append((done, total))
    )
    assert progress == [(1, 2), (2, 3)]
    # Cancelled: it stops reading, and says it didn't finish.
    assert (
        translate.download_ollama_model("translategemma:4b", is_cancelled=lambda: True)
        is False
    )

    parts[1:] = [b'{"error": "pull model manifest: file does not exist"}']
    with pytest.raises(RuntimeError, match="couldn't download"):
        translate.download_ollama_model("translategemma:4b")

    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 1)
    with pytest.raises(RuntimeError, match="Not enough free disk space"):
        translate.download_ollama_model("translategemma:4b")

    deleted = []
    monkeypatch.setattr(
        requests,
        "delete",
        lambda url, json, timeout: deleted.append(json) or FakeResponse(),
    )
    translate.delete_ollama_model("translategemma:4b")
    assert deleted == [{"model": "translategemma:4b"}]


def test_the_honorifics_setting_reaches_the_prompt():
    assert "Keep Japanese honorifics" in translate.get_system_prompt("english", True)
    assert "instead of honorifics" in translate.get_system_prompt("english", False)
    # The page's language isn't named (it didn't help, and a wrong one hurt).
    assert translate.get_system_prompt("spanish", True).startswith(
        "You translate manga pages into Spanish"
    )
    assert "Japanese text" not in translate.get_system_prompt("english", True)


def test_honorifics_are_only_kept_on_japanese_pages(monkeypatch):
    prompts = []
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda settings, system_prompt, *args: (
            prompts.append(system_prompt)
            or '{"lines": {"1": "Hi"}, "new_glossary": []}'
        ),
    )

    for is_japanese in (True, False):
        translate.translate_page(
            {**SETTINGS, "is_japanese": is_japanese},
            make_bubble_page(),
            [(1, 1, 5, 5)],
            ["Hola"],
            None,
            [],
        )

    assert (
        "Keep Japanese honorifics" in prompts[0]
        and "instead of honorifics" in prompts[1]
    )


def test_the_glossary_and_the_previous_page_are_sent_with_the_page():
    request = translate.get_page_request(
        ["おはよう"],
        [{"source": "社長", "text": "Boss"}, {"source": "ドン", "text": ""}],
        [{"name": "石墨", "translation": "Ishizumi", "note": "man, calm"}],
    )

    assert "石墨: Ishizumi (man, calm)" in request
    assert "社長 -> Boss" in request
    assert "ドン" not in request
    assert request.endswith("This page:\n1: おはよう")


def test_a_box_found_twice_becomes_one_box_around_both():
    boxes, bubbles = translate.remove_repeated_boxes(
        [(10, 10, 50, 100), (12, 5, 48, 110), (200, 200, 220, 220)], [3, 3, None]
    )
    assert boxes == [(10, 5, 50, 110), (200, 200, 220, 220)]
    assert bubbles == [3, None]


def test_the_same_text_found_in_its_bubble_and_on_the_art_is_lettered_once():
    # Like Dragon Tofu ch. 24 page 04: one bubble read twice (with one OCR slip), plus a different line next to it.
    on_art, in_bubble, other = (
        ((490, 471, 639, 730), (490, 471, 639, 730), None),
        ((498, 487, 650, 615), (498, 487, 650, 615), 7),
        ((221, 605, 261, 737), (221, 605, 261, 737), 8),
    )

    lines, sources = translate.remove_repeated_lines(
        [on_art, in_bubble, other],
        [
            "チャンホと大刀のギルドが優勝とは驚いたな",
            "チャンボと大刀のギルドが優勝とは驚いたな",
            "僕たちが3位とれたのもね",
        ],
    )

    assert lines == [in_bubble, other]
    assert sources == [
        "チャンボと大刀のギルドが優勝とは驚いたな",
        "僕たちが3位とれたのもね",
    ]


def test_a_translation_still_in_japanese_counts_as_empty(monkeypatch):
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda *args: json.dumps(
            {
                "lines": {
                    "1": "ド.",
                    "2": "Chanbo-kun!",
                    "3": "Thanks, Tanaka (田中).",
                },
                "new_glossary": [],
            }
        ),
    )
    texts, _ = translate.translate_page(
        SETTINGS,
        make_bubble_page(),
        [(1, 1, 5, 5)] * 3,
        ["ド", "チャンボくん!", "ありがとう田中"],
        None,
        [],
    )
    # Only the Japanese is dropped, and a line with no letters left is empty.
    assert texts == ["", "Chanbo-kun!", "Thanks, Tanaka ()."]


def test_a_bubble_inside_a_sound_effects_box_stays_its_own_line_and_text_on_the_art_that_overlaps_is_joined():
    # Like Shachou ch. 3 page 2: a big sound effect's box drawn around a speech bubble's box.
    sound_effect, in_bubble, overlapping_caption = (
        (100, 100, 700, 400),
        (200, 200, 300, 350),
        (600, 120, 800, 300),
    )

    boxes, bubbles = translate.remove_repeated_boxes(
        [sound_effect, in_bubble, overlapping_caption], [None, 5, None]
    )

    assert boxes == [(100, 100, 800, 400), in_bubble]
    assert bubbles == [None, 5]


def test_boxes_next_to_each_other_in_one_bubble_become_one_line():
    groups = translate.group_by_bubble(
        [
            (100, 100, 120, 130),
            (100, 135, 120, 200),
            (300, 100, 320, 200),
            (100, 300, 120, 320),
        ],
        [7, 7, 7, None],
    )

    assert groups == [
        ((100, 100, 120, 200), 7),
        ((300, 100, 320, 200), 7),
        ((100, 300, 120, 320), None),
    ]


def test_a_line_is_read_from_all_the_text_in_its_bubble_not_only_magis_box():
    # Magi's box covers only the bottom of the text (like "終了" at the end of a caption).
    page = make_bubble_page()
    lines = translate.get_lines(page, [(160, 220, 200, 260)])

    assert len(lines) == 1
    text_box, magi_box, bubble = lines[0]
    assert magi_box == (160, 220, 200, 260) and bubble is not None
    x0, y0, x1, y1 = text_box
    assert y0 <= 125 and x0 <= 164 and x1 >= 196


def test_a_line_not_in_japanese_stays_in_magis_box():
    # A burst bubble with no outline has speed lines the growing above takes for letters, and Magi's boxes fit Latin text well (a Spanish chapter: ¡VOLVIÓ A SUBIR! grew 13 times, over a face).
    [(text_box, magi_box, _)] = translate.get_lines(
        make_bubble_page(), [(160, 220, 200, 260)], stay_in_box=True
    )

    x0, y0, x1, y1 = text_box
    assert y0 >= 200 and x0 >= 150 and x1 <= 210 and y1 <= 270

    # Erasing keeps to it too: the marks above Magi's box stay.
    page = make_bubble_page()
    above = (140, 110, 260, 190)
    before = get_dark_pixels(page, above)
    light_areas = translate.get_light_areas(page)
    translate.erase_in_bubble(
        page,
        light_areas,
        translate.get_bubble(light_areas, magi_box),
        magi_box,
        [magi_box],
        stay_in_box=True,
    )
    assert before > 0 and get_dark_pixels(page, above) == before


def test_a_bubble_is_erased_inside_but_keeps_its_outline():
    page = make_bubble_page()
    box = (160, 120, 200, 260)
    light_areas = translate.get_light_areas(page)
    bubble = translate.get_bubble(light_areas, box)
    outline_before = get_dark_pixels(page, (50, 50, 350, 70))

    color, areas = translate.erase_in_bubble(page, light_areas, bubble, box, [box])

    assert bubble is not None
    assert color == (255, 255, 255)
    # The text's area (inside the curve of the outline) is clean.
    assert get_dark_pixels(page, (140, 110, 260, 270)) == 0
    assert get_dark_pixels(page, (50, 50, 350, 70)) == outline_before
    # The lettering areas are inside the bubble, and some are wider than the tall, narrow text box.
    for left, top, right, bottom in areas:
        assert 60 < left and right < 340 and 60 < top and bottom < 340
    assert max(right - left for left, _, right, _ in areas) > box[2] - box[0]


def test_a_drawing_on_a_plain_white_panel_is_not_taken_for_text():
    # A white panel (under a quarter of the page) with a character drawn in it, and narration with no bubble.
    page = Image.new("RGB", (1000, 1000), (150, 150, 150))
    draw = ImageDraw.Draw(page)
    draw.rectangle((50, 50, 450, 450), fill="white", outline="black", width=4)
    draw.ellipse((200, 150, 420, 420), outline="black", width=6)
    draw.line((230, 300, 390, 300), fill="black", width=4)
    for y in range(90, 230, 16):
        draw.rectangle((90, y, 99, y + 11), fill="black")
    box = (86, 86, 104, 230)
    drawing_before = get_dark_pixels(page, (190, 140, 430, 430))

    [(text_box, magi_box, bubble)] = translate.get_lines(page, [box])
    translate.erase_in_bubble(
        page, translate.get_light_areas(page), bubble, magi_box, [magi_box]
    )

    assert bubble is not None
    assert text_box[2] < 150 and text_box[3] < 260
    assert get_dark_pixels(page, (190, 140, 430, 430)) == drawing_before
    assert get_dark_pixels(page, (86, 86, 104, 230)) == 0


def test_two_bubbles_that_touch_each_keep_the_other_ones_text():
    # Two bubbles joined into one light area, with a line of text in each.
    page = Image.new("RGB", (1000, 800), (150, 150, 150))
    draw = ImageDraw.Draw(page)
    draw.ellipse((100, 100, 400, 400), fill="white", outline="black", width=4)
    draw.ellipse((360, 100, 660, 400), fill="white", outline="black", width=4)
    # An opening through both outlines where they cross, like two bubbles drawn as one.
    draw.rectangle((350, 220, 410, 280), fill="white")
    for x0 in (230, 490):
        for y in range(180, 320, 16):
            draw.rectangle((x0, y, x0 + 9, y + 11), fill="black")
    left_box, right_box = (226, 176, 244, 320), (486, 176, 504, 320)
    light_areas = translate.get_light_areas(page)
    bubble = translate.get_bubble(light_areas, left_box)
    assert bubble == translate.get_bubble(light_areas, right_box)

    _, areas = translate.erase_in_bubble(
        page, light_areas, bubble, left_box, [left_box, right_box]
    )

    assert get_dark_pixels(page, left_box) == 0
    assert get_dark_pixels(page, right_box) > 0
    assert all(area[2] < 400 for area in areas)


def test_box_numbers_stay_on_the_image_for_a_box_at_the_top():
    image = translate.get_numbered_page_image(
        Image.new("RGB", (800, 600), "white"), [(0, 0, 40, 100)]
    )
    red = numpy.asarray(image)[:30, :40]
    assert ((red[..., 0] > 200) & (red[..., 1] < 80)).sum() > 100


def test_the_text_only_prompt_doesnt_talk_about_the_image():
    prompt = translate.get_system_prompt("english", True, has_image=False)
    assert (
        "image" not in prompt and "picture" not in prompt and "red number" not in prompt
    )
    assert "Check the picture" in translate.get_system_prompt(
        "english", True, has_image=True
    )


def test_ollama_gets_the_schema_with_thinking_off_and_retries_for_models_without_thinking(
    monkeypatch,
):
    import requests

    bodies = []

    def fake_post(url, json, timeout):
        bodies.append(dict(json))
        if "think" in json:
            return SimpleNamespace(
                status_code=400, text='"qwen" does not support thinking'
            )
        return SimpleNamespace(
            status_code=200,
            ok=True,
            text="",
            raise_for_status=lambda: None,
            json=lambda: {"message": {"content": "{}"}},
        )

    monkeypatch.setattr(requests, "post", fake_post)
    image = Image.new("RGB", (10, 10))
    schema = translate.get_translation_schema(1)

    assert translate.ask_ollama("qwen", "system", "request", image, schema) == "{}"
    assert bodies[0]["think"] is False and bodies[0]["format"] == schema
    assert bodies[0]["messages"][1]["images"]
    assert "think" not in bodies[1]


def test_a_model_stuck_repeating_itself_is_asked_again_with_a_penalty_on_repeats(
    monkeypatch,
):
    import requests

    penalties, limits, answers = [], [], []
    stuck = SimpleNamespace(
        status_code=500,
        ok=False,
        text='{"error":"prediction aborted, token repeat limit reached"}',
    )
    # Repeating whole words ("Technology, Technology, …"): Ollama only stops at the answer's limit.
    ran_out = SimpleNamespace(
        status_code=200,
        ok=True,
        text="",
        raise_for_status=lambda: None,
        json=lambda: {
            "done_reason": "length",
            "message": {"content": '{"lines": {"1": "Technology, Technology'},
        },
    )
    fine = SimpleNamespace(
        status_code=200,
        ok=True,
        text="",
        raise_for_status=lambda: None,
        json=lambda: {"done_reason": "stop", "message": {"content": "{}"}},
    )
    schema = translate.get_translation_schema(2)

    def fake_post(url, json, timeout):
        penalties.append(json["options"].get("repeat_penalty"))
        limits.append(json["options"]["num_predict"])
        return answers.pop(0)

    monkeypatch.setattr(requests, "post", fake_post)
    answers[:] = [stuck, fine]
    assert (
        translate.ask_ollama("ministral-3:8b", "system", "request", None, schema)
        == "{}"
    )
    assert penalties == [None, 1.1]
    # The answer is capped by the number of lines, so a stuck model stops in seconds.
    assert limits == [460, 460]
    answers[:] = [ran_out, fine]
    assert (
        translate.ask_ollama("translategemma:12b", "system", "request", None, schema)
        == "{}"
    )
    assert penalties[-2:] == [None, 1.1]
    # Stuck both times: a plain message instead of "500 Server Error" or "wasn't valid".
    for second in (stuck, ran_out):
        answers[:] = [stuck, second]
        with pytest.raises(RuntimeError, match="Ministral 3 8B kept repeating itself"):
            translate.ask_ollama("ministral-3:8b", "system", "request", None, schema)


@pytest.mark.parametrize(
    "model, answer",
    [
        (translate.PLAMO_8B, {"response": " Boom. "}),
        ("translategemma:4b", {"message": {"content": " Boom. "}}),
    ],
)
def test_a_line_by_line_model_stuck_repeating_itself_is_asked_again_then_the_line_is_left_alone(
    monkeypatch, model, answer
):
    # PLaMo 8B on a long ドドドドド… sound effect: the whole job used to stop with "500 Server Error".
    import requests

    penalties, answers = [], []
    stuck = SimpleNamespace(
        status_code=500,
        text='{"error":"prediction aborted, token repeat limit reached"}',
    )
    fine = SimpleNamespace(
        status_code=200, text="", raise_for_status=lambda: None, json=lambda: answer
    )

    def fake_post(url, json, timeout):
        penalties.append(json["options"].get("repeat_penalty"))
        return answers.pop(0)

    monkeypatch.setattr(requests, "post", fake_post)
    answers[:] = [stuck, fine]
    assert translate.ask_ollama_line(model, "english", "ドドド", []) == "Boom."
    assert penalties == [None, 1.1]
    answers[:] = [stuck, stuck]
    assert translate.ask_ollama_line(model, "english", "ドドド", []) == ""
    assert penalties[-2:] == [None, 1.1]

    # Any other server error still stops the job.
    def other_error():
        raise requests.HTTPError("500 Server Error")

    answers[:] = [
        SimpleNamespace(
            status_code=500, text="out of memory", raise_for_status=other_error
        )
    ]
    with pytest.raises(requests.HTTPError):
        translate.ask_ollama_line(model, "english", "ドドド", [])


def test_claude_and_chatgpt_are_asked_for_json_and_a_refusal_is_explained(monkeypatch):
    import anthropic
    import openai

    claude_calls, openai_calls = [], []

    class FakeClaude:
        def __init__(self, api_key, max_retries):
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            claude_calls.append(kwargs)
            return SimpleNamespace(
                stop_reason="end_turn",
                content=[SimpleNamespace(type="text", text="{}")],
            )

    class FakeOpenAI:
        def __init__(self, api_key, base_url, max_retries):
            openai_calls.append(base_url)
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            openai_calls.append(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content=None, refusal="no"))
                ]
            )

    monkeypatch.setattr(anthropic, "Anthropic", FakeClaude)
    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    schema = translate.get_translation_schema(1)

    assert (
        translate.ask_claude(
            "claude-opus-5-5",
            "key",
            "system",
            "request",
            Image.new("RGB", (10, 10)),
            schema,
        )
        == "{}"
    )
    assert claude_calls[0]["output_config"]["format"] == {
        "type": "json_schema",
        "schema": schema,
    }
    assert (
        claude_calls[0]["fallbacks"] == "default"
        and claude_calls[0]["messages"][0]["content"][0]["type"] == "image"
    )

    with pytest.raises(RuntimeError, match="Gemini declined"):
        translate.ask_openai_compatible(
            "gemini", "gemini-3.8-flash", "key", "system", "request", None, schema
        )
    assert openai_calls[0] == translate.OPENAI_BASE_URLS["gemini"]
    assert openai_calls[1]["response_format"]["json_schema"]["strict"] is True
    assert openai_calls[1]["reasoning_effort"] == "low"
    # ChatGPT gets no thinking setting (left out of the request).
    with pytest.raises(RuntimeError, match="ChatGPT declined"):
        translate.ask_openai_compatible(
            "chatgpt", "gpt-6-sol", "key", "system", "request", None, schema
        )
    assert openai_calls[3]["reasoning_effort"] is openai.omit


def test_text_on_a_flat_background_is_filled_and_text_on_artwork_goes_to_lama(
    monkeypatch,
):
    painted = []
    monkeypatch.setattr(
        translate, "paint_over_with_lama", lambda page, box: painted.append(box)
    )

    flat = Image.new("RGB", (200, 200), (20, 20, 20))
    ImageDraw.Draw(flat).line((90, 90, 110, 110), fill="white", width=4)
    color, _ = translate.erase_box(flat, (85, 85, 115, 115))
    assert color == (20, 20, 20)
    assert flat.getpixel((100, 100)) == (20, 20, 20)

    artwork = Image.fromarray(
        numpy.random.default_rng(0).integers(0, 255, (200, 200, 3), dtype=numpy.uint8)
    )
    color, _ = translate.erase_box(artwork, (85, 85, 115, 115))
    assert color is None
    assert painted == [(85, 85, 115, 115)]


def make_captions_page():
    """
    Two caption boxes side by side on a white page, both open at the top to the page's white margin (so neither is a closed bubble), each with a column of "text". The right one ends in "…" dots below Magi's box.
    """
    page = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(page)
    draw.rectangle((0, 300, 599, 399), fill=(120, 120, 120))
    for left in (100, 230):
        draw.line((left, 50, left, 300), fill="black", width=3)
        draw.line((left + 110, 50, left + 110, 300), fill="black", width=3)
        draw.line((left, 300, left + 110, 300), fill="black", width=3)
    for x0 in (145, 270):
        for y in range(80, 180, 24):
            draw.rectangle((x0, y, x0 + 19, y + 19), fill="black")
    for y in (203, 209):
        draw.rectangle((278, y, 281, y + 3), fill="black")
    return page


def test_a_captions_dots_below_magis_box_are_erased_but_not_the_caption_next_to_it():
    page = make_captions_page()
    left_text_before = get_dark_pixels(page, (140, 75, 170, 200))

    color, [area] = translate.erase_box(page, (266, 76, 294, 200))

    assert color == (255, 255, 255)
    assert get_dark_pixels(page, (266, 76, 294, 240)) == 0
    assert get_dark_pixels(page, (140, 75, 170, 200)) == left_text_before
    # The lettering area grows over the caption's white but stops before its borders.
    assert 232 < area[0] < 266 and 294 < area[2] < 340 and area[3] < 300


def test_lettering_picks_the_area_its_text_fits_biggest_in():
    page = Image.new("RGB", (600, 400), "white")
    tall, wide = (20, 20, 60, 380), (200, 100, 580, 200)

    translate.fit_and_draw_text(
        page,
        [tall, wide],
        "Your report is late!",
        os.path.join(translate.FONTS_FOLDER, translate.FONTS["Bubble Sans"]),
        (255, 255, 255),
    )

    assert get_dark_pixels(page, tall) == 0
    assert get_dark_pixels(page, wide) > 0


def test_lettering_stays_inside_its_area_and_shrinks_to_fit():
    page = Image.new("RGB", (400, 400), "white")
    area = (100, 100, 200, 160)
    font_path = os.path.join(translate.FONTS_FOLDER, translate.FONTS["Bubble Sans"])

    translate.fit_and_draw_text(
        page,
        [area],
        "This is a long line that has to shrink a lot to fit in here",
        font_path,
        (255, 255, 255),
    )

    assert get_dark_pixels(page, area) > 0
    assert get_dark_pixels(page) == get_dark_pixels(page, area)


def test_every_font_is_bundled_with_its_license():
    from panelyze.gui_classes import Nord

    # Translate's lettering fonts, plus the app's own font (see "APP_FONT_FILE" in Nord.py), which is in the same folder.
    font_files = [*translate.FONTS.values(), os.path.basename(Nord.APP_FONT_FILE)]
    for font_file in font_files:
        assert os.path.exists(os.path.join(translate.FONTS_FOLDER, font_file))
    licenses = [
        name for name in os.listdir(translate.FONTS_FOLDER) if name.startswith("OFL")
    ]
    assert len(licenses) == len(font_files)


class FakeMagi:
    def __init__(self, boxes, boxes_at_magis_threshold=None):
        self.boxes = boxes
        # Optionally other boxes at Magi's own threshold (0.3), so a test can tell which pages were looked at again.
        self.boxes_at_magis_threshold = boxes_at_magis_threshold or boxes
        self.calls = []

    def find_text_boxes(self, pages, text_detection_threshold=0.3):
        self.threshold = text_detection_threshold
        self.calls.append((text_detection_threshold, len(pages)))
        boxes = (
            self.boxes_at_magis_threshold
            if text_detection_threshold == 0.3
            else self.boxes
        )
        return [{"texts": boxes, "panels": []} for _ in pages]

    def run_with_cpu_fallback(self, model_attribute, run):
        return run()


def make_chapter(folder, page_count=2):
    os.makedirs(folder, exist_ok=True)
    for number in range(page_count):
        make_bubble_page().save(os.path.join(folder, f"{number:02}.png"))
    with open(os.path.join(folder, READING_DIRECTION_FILE_NAME), "w") as file:
        file.write("rtl")
    return sorted(name for name in os.listdir(folder) if name.endswith(".png"))


def run_translate_chapter(
    monkeypatch,
    tmp_path,
    chapter,
    answers,
    cancel_after=None,
    settings=SETTINGS,
    gpu_share=None,
    report_progress=lambda **fields: None,
    text_read="おはよう",
):
    from panelyze import magi

    requests = []
    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: gpu_share)
    # Magi's box covers only the bottom of the text, so the line's box comes from the bubble.
    monkeypatch.setattr(magi, "get_magi", lambda: FakeMagi([[160.2, 200, 200, 260]]))
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [[text_read] for _ in pages]
    )

    def fake_llm(settings, system_prompt, request_text, image, schema):
        requests.append(request_text)
        if cancel_after is not None and len(requests) > cancel_after:
            raise AssertionError("asked after cancelling")
        return json.dumps(answers.pop(0))

    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    input_folder = str(tmp_path / "in" / "Tofu" / chapter)
    names = make_chapter(input_folder)
    output_folder = str(tmp_path / "out" / "Tofu" / chapter)
    cancelled = iter([False] * (cancel_after or 99) + [True] * 99)

    def raise_if_cancelled():
        if next(cancelled):
            raise RuntimeError("cancelled")

    translate.translate_chapter(
        input_folder,
        names,
        output_folder,
        settings,
        report_progress=report_progress,
        raise_if_cancelled=raise_if_cancelled,
    )
    return output_folder, requests


def test_the_picked_font_is_the_one_the_pages_are_lettered_in(monkeypatch, tmp_path):
    # Every line is lettered in the font "get_font_for_text" hands back, so recording it shows which font file the pages used.
    used = []
    real_get_font_for_text = translate.get_font_for_text

    def recording_get_font_for_text(font_path, text):
        used.append(real_get_font_for_text(font_path, text))
        return used[-1]

    monkeypatch.setattr(translate, "get_font_for_text", recording_get_font_for_text)
    morning = {"lines": {"1": "Morning."}, "new_glossary": []}
    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "1",
        [morning, morning],
        settings={**SETTINGS, "font": "Bangers"},
    )
    bangers = os.path.join(translate.FONTS_FOLDER, translate.FONTS["Bangers"])
    # Bangers draws every letter of "Morning.", so Bubble Sans isn't needed as the fallback.
    assert used == [bangers, bangers]

    # A saved font that's no longer offered (renamed or removed) falls back to Bubble Sans.
    used.clear()
    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "2",
        [morning, morning],
        settings={**SETTINGS, "font": "Gone"},
    )
    bubble_sans = os.path.join(translate.FONTS_FOLDER, translate.FONTS["Bubble Sans"])
    assert used == [bubble_sans, bubble_sans]


def test_a_chapter_is_translated_saved_and_its_glossary_kept_for_the_next_chapter(
    monkeypatch, tmp_path
):
    answers = [
        {
            "lines": {"1": "Morning."},
            "new_glossary": [
                {"name": "石墨", "translation": "Ishizumi", "note": "man"}
            ],
        },
        {"lines": {"1": "Morning!"}, "new_glossary": []},
    ]
    # The glossary is only kept for the cloud translators (see the Ollama test below).
    gemini = {
        **SETTINGS,
        "engine": "gemini",
        "model": "gemini-3.8-flash",
        "api_key": "key",
    }
    output_folder, requests = run_translate_chapter(
        monkeypatch, tmp_path, "Ch 1", answers, settings=gemini
    )

    saved = json.load(
        open(
            os.path.join(output_folder, translate.TRANSLATION_FILE_NAME),
            encoding="utf-8",
        )
    )
    assert [page["lines"][0]["text"] for page in saved["pages"]] == [
        "Morning.",
        "Morning!",
    ]
    assert saved["pages"][0]["lines"][0]["box"][1] < 130
    assert sorted(os.listdir(output_folder)) == [
        "00.png",
        "01.png",
        READING_DIRECTION_FILE_NAME,
        translate.TRANSLATION_FILE_NAME,
    ]
    # The second page is sent with the first one's translation.
    assert "おはよう -> Morning." in requests[1]
    # The Japanese marks are gone (they filled about half the box) and the English is lettered in.
    text_area = (160, 120, 200, 260)
    translated_page = Image.open(os.path.join(output_folder, "00.png"))
    assert (
        0
        < get_dark_pixels(translated_page, text_area)
        < get_dark_pixels(make_bubble_page(), text_area) / 2
    )
    glossary_path = tmp_path / "out" / "Tofu" / translate.GLOSSARY_FILE_NAME
    assert json.load(open(glossary_path, encoding="utf-8"))[0]["name"] == "石墨"

    # The next chapter of the series gets the glossary.
    _, requests = run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 2",
        [{"lines": {"1": "Hi"}, "new_glossary": []}] * 2,
        settings=gemini,
    )
    assert "石墨: Ishizumi" in requests[0]


def test_a_local_model_neither_gets_nor_fills_the_glossary(monkeypatch, tmp_path):
    # Local models mostly added wrong names, and the glossary didn't make them better (benchmarks/translate.md).
    answers = [
        {
            "lines": {"1": "Morning."},
            "new_glossary": [{"name": "石墨", "translation": "Stone", "note": "man"}],
        }
    ] * 2
    run_translate_chapter(monkeypatch, tmp_path, "Ch 1", answers)
    assert not (tmp_path / "out" / "Tofu" / translate.GLOSSARY_FILE_NAME).exists()
    (tmp_path / "out" / "Tofu" / translate.GLOSSARY_FILE_NAME).write_text(
        '[{"name": "石墨", "translation": "Ishizumi", "note": "man"}]', encoding="utf-8"
    )
    _, requests = run_translate_chapter(
        monkeypatch, tmp_path, "Ch 2", [{"lines": {"1": "Hi"}, "new_glossary": []}] * 2
    )
    assert "Glossary" not in requests[0]


def test_translating_again_reuses_the_saved_lines_without_asking_the_llm(
    monkeypatch, tmp_path
):
    output_folder, _ = run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        [{"lines": {"1": "Morning."}, "new_glossary": []}] * 2,
    )
    # A line fixed by hand is kept.
    path = os.path.join(output_folder, translate.TRANSLATION_FILE_NAME)
    saved = json.load(open(path, encoding="utf-8"))
    saved["pages"][0]["lines"][0]["text"] = "Good morning."
    json.dump(saved, open(path, "w", encoding="utf-8"))

    _, requests = run_translate_chapter(monkeypatch, tmp_path, "Ch 1", [])

    assert requests == []
    assert (
        json.load(open(path, encoding="utf-8"))["pages"][0]["lines"][0]["text"]
        == "Good morning."
    )


def test_a_sound_effect_left_alone_is_still_lettered_once_fixed_by_hand(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(translate, "is_left_alone", lambda *args: True)
    output_folder, _ = run_translate_chapter(
        monkeypatch, tmp_path, "Ch 1", [{"lines": {"1": "Doh"}, "new_glossary": []}] * 2
    )
    path = os.path.join(output_folder, translate.TRANSLATION_FILE_NAME)
    saved = json.load(open(path, encoding="utf-8"))
    assert saved["pages"][0]["lines"][0]["text"] == ""

    saved["pages"][0]["lines"][0]["text"] = "Rumble"
    json.dump(saved, open(path, "w", encoding="utf-8"))
    run_translate_chapter(monkeypatch, tmp_path, "Ch 1", [])

    assert (
        json.load(open(path, encoding="utf-8"))["pages"][0]["lines"][0]["text"]
        == "Rumble"
    )


def test_a_translation_that_says_what_the_page_already_says_keeps_its_lettering(
    monkeypatch, tmp_path
):
    assert translate.is_unchanged("YUICHI'S ROOM", "Yuichi's room.")
    assert translate.is_unchanged("!?", "!?") and translate.is_unchanged("……", "")
    # Full-width letters, common on Japanese pages.
    assert translate.is_unchanged("ＯＫ！", "OK!")
    assert not translate.is_unchanged("おはよう", "Morning.")
    assert not translate.is_unchanged("habitation de Yuichi", "Yuichi's room")

    # An English sign on a Japanese page, given back as it is: the page is saved exactly as it was (nothing erased, nothing lettered), and the line is still saved.
    monkeypatch.setattr(
        translate, "find_japanese_pages", lambda pages, boxes: [True for _ in pages]
    )
    output_folder, _ = run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        [{"lines": {"1": "Yuichi's room."}, "new_glossary": []}] * 2,
        text_read="YUICHI'S ROOM",
    )
    original = numpy.asarray(Image.open(tmp_path / "in" / "Tofu" / "Ch 1" / "00.png"))
    saved = numpy.asarray(Image.open(os.path.join(output_folder, "00.png")))
    assert (original == saved).all()
    translation = json.load(
        open(
            os.path.join(output_folder, translate.TRANSLATION_FILE_NAME),
            encoding="utf-8",
        )
    )
    assert translation["pages"][0]["lines"][0]["text"] == "Yuichi's room."


def test_the_status_says_when_ollama_runs_on_the_built_in_graphics(
    monkeypatch, tmp_path
):
    # Ollama says "100% GPU" for the built-in graphics too: its log is what tells (see ollama_gpu.py).
    monkeypatch.setattr(
        translate, "get_ollama_built_in_graphics", lambda: "AMD Radeon(TM) Graphics"
    )
    details = []
    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        [{"lines": {"1": "Morning."}, "new_glossary": []}] * 2,
        report_progress=lambda **fields: details.append(fields.get("detail")),
    )

    warnings = [
        detail for detail in details if detail and "built-in graphics" in detail
    ]
    assert len(warnings) == 1 and "AMD Radeon(TM) Graphics" in warnings[0]


def test_cancel_stops_between_pages_and_keeps_the_pages_done(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="cancelled"):
        run_translate_chapter(
            monkeypatch,
            tmp_path,
            "Ch 1",
            [{"lines": {"1": "Hi"}, "new_glossary": []}] * 2,
            cancel_after=1,
        )

    saved = json.load(
        open(
            tmp_path / "out" / "Tofu" / "Ch 1" / translate.TRANSLATION_FILE_NAME,
            encoding="utf-8",
        )
    )
    assert [page["file"] for page in saved["pages"]] == ["00.png"]


def test_a_translation_into_another_language_is_made_again(monkeypatch, tmp_path):
    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        [{"lines": {"1": "Morning."}, "new_glossary": []}] * 2,
    )

    _, requests = run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        [{"lines": {"1": "Buenos días."}, "new_glossary": []}] * 2,
        settings={**SETTINGS, "target_language": "spanish"},
    )

    assert len(requests) == 2


def test_a_single_chapter_keeps_its_glossary_next_to_it(monkeypatch, tmp_path):
    from panelyze.gui_classes import TranslateView as translate_view_module

    calls = []
    monkeypatch.setattr(
        translate_view_module,
        "translate_chapter",
        lambda *args, **kwargs: calls.append(kwargs["glossary_folder"]) or [],
    )
    view = SimpleNamespace(
        settings=SETTINGS,
        skipped_pages=[],
        raise_if_cancelled=lambda: None,
        save_comic_file=lambda *args, **kwargs: None,
        parent_gui=SimpleNamespace(page=SimpleNamespace(client_storage={})),
    )
    process = translate_view_module.TranslateView.process_image_folder
    # A stand-in for the tab, with only what "process_image_folder" uses.
    view = cast(Any, view)

    # A series folder was picked: the glossary is shared by its chapters.
    process(
        view,
        str(tmp_path / "Tofu" / "Ch 1"),
        [],
        str(tmp_path / "Tofu"),
        str(tmp_path / "out"),
    )
    # Only a chapter was picked: it gets its own.
    process(
        view, str(tmp_path / "Ch 1"), [], str(tmp_path / "Ch 1"), str(tmp_path / "out")
    )

    assert calls == [str(tmp_path / "out" / "Tofu"), str(tmp_path / "out" / "Ch 1")]


def test_ollama_problems_are_explained_before_any_work(monkeypatch):
    import requests

    def not_running(*args, **kwargs):
        raise requests.ConnectionError()

    monkeypatch.setattr(requests, "get", not_running)
    with pytest.raises(RuntimeError, match="Ollama isn't running"):
        translate.check_engine_ready(SETTINGS)

    monkeypatch.setattr(
        requests,
        "get",
        lambda *args, **kwargs: SimpleNamespace(
            json=lambda: {"models": [{"name": "qwen3:8b"}]}
        ),
    )
    with pytest.raises(
        RuntimeError, match=r"isn't downloaded yet.*Manage Ollama models"
    ):
        translate.check_engine_ready(SETTINGS)
    translate.check_engine_ready({**SETTINGS, "model": "qwen3:8b"})

    with pytest.raises(RuntimeError, match="not on this computer"):
        translate.check_engine_ready({**SETTINGS, "model": "gemma4:cloud"})


def test_a_missing_api_key_is_explained(monkeypatch):
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        translate.check_engine_ready(
            {**SETTINGS, "engine": "gemini", "model": "gemini-3.8-flash", "api_key": ""}
        )

    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    assert translate.get_api_key("claude", "") == "from-env"
    assert translate.get_api_key("claude", "typed") == "typed"
    assert translate.get_api_key("ollama", "") == ""


def test_the_tab_settings_use_each_translators_own_model_and_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(translate, "utils_load_dotenv", lambda: None)
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    # Ollama's default picks a model for each page by its language.
    assert get_translate_settings({})["model"] == translate.AUTOMATIC
    assert "source_language" not in get_translate_settings({})

    # The key is in the system's password store (here the fake one, see conftest.py).
    api_keys.save_api_key("chatgpt", "key")
    storage = {
        "translate_engine": "chatgpt",
        "translate_models": {"ollama": "qwen3:8b"},
        "translate_send_page_image": False,
    }
    settings = get_translate_settings(storage)

    assert (settings["model"], settings["api_key"], settings["send_page_image"]) == (
        "gpt-6-sol",
        "key",
        False,
    )


def test_translate_is_the_pipeline_step_right_after_the_download(monkeypatch):
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    assert PIPELINE_STEPS[:3] == ["Download", "Translate", "Pages to Panels"]
    assert get_step_output_directory("/out", "Translate") == os.path.join(
        "/out", "2-translated"
    )
    assert get_step_output_directory("/out", "Images to Video") == os.path.join(
        "/out", "5-videos"
    )
    assert get_settings_review({}, ["Translate"]) == [
        (
            "Translate",
            "Into English, Ollama (free, runs on this computer): Automatic (best quality), using PLaMo 3 Translate 8B for Japanese pages, TranslateGemma 12B for the rest",
        )
    ]


def test_a_model_too_big_for_the_memory_is_flagged_and_unknown_memory_counts_as_fitting(
    monkeypatch,
):
    assert translate.is_too_big(6.0, 8)
    assert not translate.is_too_big(6.0, 16)
    assert not translate.is_too_big(9.1, 16)
    assert translate.is_too_big(17.0, 16)
    assert not translate.is_too_big(17.0, None)

    def no_sysconf(name):
        raise AttributeError(name)

    # The Mac and Linux way of reading it (Windows has its own, checked on the Windows PC: 31.1 GB).
    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setattr(os, "sysconf", no_sysconf, raising=False)
    assert translate.get_ram_gb() is None


def test_ollama_says_how_much_of_the_model_is_on_the_graphics_card(monkeypatch):
    import requests

    loaded = {
        "models": [
            {"name": "big:latest", "model": "big:latest", "size": 20, "size_vram": 10}
        ]
    }
    monkeypatch.setattr(
        requests, "get", lambda url, timeout: SimpleNamespace(json=lambda: loaded)
    )
    assert translate.get_ollama_gpu_share("big") == 0.5
    assert translate.get_ollama_gpu_share("other") is None


def test_a_model_partly_on_the_processor_gets_a_warning_once(monkeypatch, tmp_path):
    details = []
    answers = [{"lines": {"1": "Morning."}, "new_glossary": []}] * 2

    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        answers,
        gpu_share=0.4,
        report_progress=lambda **fields: details.append(fields.get("detail")),
    )

    warnings = [
        detail for detail in details if detail and "40% of it fits on the GPU" in detail
    ]
    assert len(warnings) == 1


def test_the_status_view_shows_translate_s_stages_and_the_model_s_name(
    monkeypatch, tmp_path
):
    reported = []
    answers = [{"lines": {"1": "Morning."}, "new_glossary": []}] * 2

    settings = {**SETTINGS, "model": "translategemma:12b"}
    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        answers,
        settings=settings,
        report_progress=lambda **fields: reported.append(fields),
    )

    assert reported[0]["stages"] == (
        "Finding the text",
        "Reading the text",
        "Translating",
    )
    assert [fields["stage"] for fields in reported if "stage" in fields] == [
        "Finding the text",
        "Reading the text",
        "Translating",
    ]
    # Its name, not its Ollama ID.
    translating = next(fields for fields in reported if "model" in fields)
    assert (
        translating["model"] == "TranslateGemma 12B"
        and translating["detail"] == "Translating with TranslateGemma 12B"
    )


def test_each_line_says_how_many_letters_fit():
    request = translate.get_page_request(
        ["おはよう", "ひっ!"], None, [], letters_that_fit=[40, 6]
    )

    assert request.endswith(
        "This page:\n1 (~40 letters): おはよう\n2 (~6 letters): ひっ!"
    )
    assert "how many letters fit" in translate.get_system_prompt("english", True)


def test_a_white_background_the_text_is_written_on_joins_the_text_on_the_art_but_a_small_bubble_keeps_it():
    # Like Shachou ch. 3 page 3: a caption on the art next to text Magi found in a big white panel background, and a small bubble with text spilling out of it.
    on_art, in_background = (100, 100, 200, 300), (150, 100, 400, 300)
    sizes = {7: 500_000, 8: 20_000}

    boxes, bubbles = translate.remove_repeated_boxes(
        [on_art, in_background, (420, 100, 450, 200)],
        [None, 7, 7],
        lambda bubble, box: 0.1,
        sizes.get,
    )
    assert boxes == [(100, 100, 400, 300), (420, 100, 450, 200)]
    assert bubbles == [None, None]

    boxes, bubbles = translate.remove_repeated_boxes(
        [(100, 100, 180, 220), (120, 110, 180, 210)],
        [None, 8],
        lambda bubble, box: 0.4,
        sizes.get,
    )
    assert boxes == [(100, 100, 180, 220)]
    assert bubbles == [8]


def test_long_words_are_split_at_syllables_to_fit():
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = ImageFont.truetype(
        os.path.join(translate.FONTS_FOLDER, translate.FONTS["Bubble Sans"]), 20
    )
    import pyphen

    hyphenator = pyphen.Pyphen(lang="en_US", left=3, right=3)
    width = draw.textlength("THE PROBLEM", font=font)

    lines = translate.wrap_text(
        draw, "THE PROBLEM IS INTERPERSONAL RELATIONSHIPS", font, width, hyphenator
    )

    assert any(line.endswith("-") for line in lines)
    assert all(draw.textlength(line, font=font) <= width for line in lines)
    assert (
        "".join(
            line.rstrip("-") if line.endswith("-") else line + " " for line in lines
        ).split()
        == "THE PROBLEM IS INTERPERSONAL RELATIONSHIPS".split()
    )


def test_a_big_sound_effect_on_the_art_is_skipped_but_not_dialogue_or_a_flat_caption():
    artwork = numpy.random.default_rng(0).integers(
        0, 255, (2000, 1400, 3), dtype=numpy.uint8
    )
    white = numpy.full((2000, 1400, 3), 255, dtype=numpy.uint8)

    assert translate.is_big_text_on_art(artwork, (100, 100, 700, 400), "ゴゴゴゴ")
    assert not translate.is_big_text_on_art(
        artwork, (100, 100, 250, 400), "めちゃくちゃ裏目に出てる"
    )
    assert not translate.is_big_text_on_art(white, (100, 100, 700, 400), "ゴゴゴゴ")


def test_lone_marks_on_the_art_and_a_huge_sound_effect_on_a_white_wall_are_left_alone_but_never_dialogue():
    # Like Dragon Tofu ch. 24 (1133 pixels tall): ッ and "…" on the art, ウオオオオオ on a white wall that counts as a light area.
    page = numpy.full((1133, 800, 3), 255, dtype=numpy.uint8)
    bubble = 7

    assert translate.is_left_alone(page, (484, 191, 517, 229), "ッ", None)
    assert translate.is_left_alone(page, (538, 875, 569, 925), "...", None)
    assert translate.is_left_alone(page, (199, 1, 776, 293), "ウオオオオオ", bubble)
    assert not translate.is_left_alone(
        page, (100, 100, 250, 300), "いちいち気を遣われたら", None
    )
    # The biggest dialogue in the tests (6% of the page's height), a lone "?" and a short shout in a bubble.
    assert not translate.is_left_alone(
        page,
        (202, 761, 483, 1140),
        "今年のレースは最後までハラハラどきどきでした!",
        bubble,
    )
    assert not translate.is_left_alone(page, (584, 1048, 625, 1082), "?", bubble)
    assert not translate.is_left_alone(
        page, (566, 488, 677, 677), "負け犬...だまれ", bubble
    )


def test_a_huge_title_on_a_white_margin_is_left_alone_but_not_the_chapter_title_under_it():
    # Dragon Ball ch. 93's cover (2400 pixels tall): the logo's box reached over Goku's hair, which erasing it as a flat caption wiped out.
    page = numpy.full((2400, 1560, 3), 255, dtype=numpy.uint8)

    assert translate.is_left_alone(page, (135, 60, 1451, 529), "Dragon Ball", None)
    assert not translate.is_left_alone(
        page, (107, 2219, 937, 2320), "Chapter 93: Goku's charge", None
    )


def test_text_on_the_art_stays_in_its_panel():
    panels = [(0, 0, 500, 500), (520, 0, 1000, 500)]

    assert translate.clip_to_panel((400, 100, 560, 200), panels) == (400, 100, 500, 200)
    assert translate.clip_to_panel((400, 600, 560, 700), panels) == (400, 600, 560, 700)


def test_text_on_the_art_never_erases_a_bubble_inside_it(monkeypatch, tmp_path):
    # A big box on the art (e.g. a sound effect) drawn around a speech bubble: the art is painted over, the bubble is put back.
    from panelyze import magi

    page = Image.fromarray(
        numpy.random.default_rng(0).integers(0, 150, (600, 800, 3), dtype=numpy.uint8)
    )
    draw = ImageDraw.Draw(page)
    draw.ellipse((300, 200, 500, 400), fill="white", outline="black", width=4)
    for y in range(240, 360, 16):
        draw.rectangle((395, y, 405, y + 11), fill="black")
    folder = tmp_path / "in"
    folder.mkdir()
    page.save(folder / "00.png")
    bubble_before = numpy.asarray(page)[250:350, 350:450].copy()

    monkeypatch.setattr(
        magi, "get_magi", lambda: FakeMagi([[100, 100, 700, 500], [390, 236, 410, 362]])
    )
    # Many letters, so it isn't skipped as a big sound effect.
    monkeypatch.setattr(
        translate,
        "read_japanese",
        lambda pages, boxes: [["ゴ" * 1000, "あ"] for _ in pages],
    )
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda *args: json.dumps(
            {"lines": {"1": "Rumble", "2": ""}, "new_glossary": []}
        ),
    )
    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: None)
    monkeypatch.setattr(
        translate,
        "paint_over_with_lama",
        lambda page, box: ImageDraw.Draw(page).rectangle(box, fill=(255, 0, 0)),
    )

    translate.translate_chapter(
        str(folder), ["00.png"], str(tmp_path / "out"), SETTINGS
    )

    result = numpy.asarray(Image.open(tmp_path / "out" / "00.png").convert("RGB"))
    assert (result[150, 150] == (255, 0, 0)).all()
    assert (result[250:350, 350:450] == bubble_before).all()


def test_dialogue_always_ends_with_punctuation():
    assert translate.end_with_punctuation("Good morning") == "Good morning."
    assert (
        translate.end_with_punctuation("'That person' also said")
        == "'That person' also said."
    )
    assert (
        translate.end_with_punctuation('"Just do one thing at a time"')
        == '"Just do one thing at a time."'
    )
    assert translate.end_with_punctuation("Ah!") == "Ah!"
    assert (
        translate.end_with_punctuation("Section Chief Kenichi Ishizumi (37)")
        == "Section Chief Kenichi Ishizumi (37)"
    )
    assert translate.end_with_punctuation("") == ""


def test_lines_in_speech_bubbles_are_marked_in_the_request():
    request = translate.get_page_request(
        ["挨拶だ", "ゴゴゴ"],
        None,
        [],
        letters_that_fit=[20, 10],
        in_bubble=[True, False],
        reminder="Lines 1 were left empty.",
    )

    assert "1 (speech bubble, ~20 letters): 挨拶だ\n2 (~10 letters): ゴゴゴ" in request
    assert request.endswith("Lines 1 were left empty.")


def test_a_bubble_line_left_empty_is_asked_for_again_and_ends_with_a_period(
    monkeypatch, tmp_path
):
    answers = [
        {"lines": {"1": ""}, "new_glossary": []},
        {"lines": {"1": "Greetings"}, "new_glossary": []},
        {"lines": {"1": "Morning!"}, "new_glossary": []},
    ]

    output_folder, requests = run_translate_chapter(
        monkeypatch, tmp_path, "Ch 1", answers
    )

    saved = json.load(
        open(
            os.path.join(output_folder, translate.TRANSLATION_FILE_NAME),
            encoding="utf-8",
        )
    )
    assert [page["lines"][0]["text"] for page in saved["pages"]] == [
        "Greetings.",
        "Morning!",
    ]
    assert "were left empty" in requests[1]


# The real check of a cloud key, which conftest.py turns off for every other test.
REAL_CHECK_CLOUD_KEY = translate.check_cloud_key


def make_api_error(kind, status, body):
    """
    An openai or anthropic error as the service gives it (the shapes the real services answered with).
    """
    import httpx

    response = httpx.Response(
        status, request=httpx.Request("POST", "https://example.com"), json=body
    )
    return kind(f"Error code: {status}", response=cast(Any, response), body=body)


def get_cloud_errors():
    import anthropic
    import openai

    claude_body = {"type": "error", "error": {"type": "authentication_error"}}
    return {
        # Google answers a wrong key with 400, and says why only in the answer.
        "gemini wrong key": (
            "gemini",
            make_api_error(
                openai.BadRequestError,
                400,
                [{"error": {"code": 400, "message": "Please pass a valid API key"}}],
            ),
            "The Gemini API key isn't valid: check it in Translate's settings.",
        ),
        "gemini no such model": (
            "gemini",
            make_api_error(openai.NotFoundError, 404, None),
            "Gemini has no model called model-x that this key can use.",
        ),
        "chatgpt wrong key": (
            "chatgpt",
            make_api_error(openai.AuthenticationError, 401, None),
            "The ChatGPT API key isn't valid: check it in Translate's settings.",
        ),
        "claude wrong key": (
            "claude",
            make_api_error(anthropic.AuthenticationError, 401, claude_body),
            "The Claude API key isn't valid: check it in Translate's settings.",
        ),
        "claude no such model": (
            "claude",
            make_api_error(anthropic.NotFoundError, 404, claude_body),
            "Claude has no model called model-x that this key can use.",
        ),
        "claude refused": (
            "claude",
            make_api_error(anthropic.PermissionDeniedError, 403, claude_body),
            "Claude refused the API key",
        ),
        "no connection": (
            "chatgpt",
            openai.APIConnectionError(request=cast(Any, None)),
            "Couldn't reach ChatGPT: check the internet connection.",
        ),
    }


@pytest.mark.parametrize("case", list(get_cloud_errors()))
def test_a_cloud_error_no_page_can_get_past_stops_with_a_plain_message(
    monkeypatch, case
):
    engine, error, message = get_cloud_errors()[case]

    def fake_ask(*args):
        raise error

    monkeypatch.setattr(translate, "ask_claude", fake_ask)
    monkeypatch.setattr(translate, "ask_openai_compatible", fake_ask)
    settings = {**SETTINGS, "engine": engine, "model": "model-x", "api_key": "k"}
    with pytest.raises(translate.TranslatorUnavailable) as stopped:
        translate.ask_llm(settings, "system", "request", None, {})
    assert str(stopped.value).startswith(message)
    # It stops the job instead of failing page after page.
    assert translate.is_translator_gone(stopped.value)


def test_any_other_cloud_error_fails_only_that_page(monkeypatch):
    import openai

    other = make_api_error(openai.BadRequestError, 400, {"error": "bad image"})

    def fake_ask(*args):
        raise other

    monkeypatch.setattr(translate, "ask_openai_compatible", fake_ask)
    settings = {**SETTINGS, "engine": "gemini", "model": "m", "api_key": "k"}
    with pytest.raises(openai.BadRequestError):
        translate.ask_llm(settings, "system", "request", None, {})
    assert not translate.is_translator_gone(other)


def test_the_key_and_model_are_checked_before_any_page_is_read(monkeypatch):
    import requests

    monkeypatch.setattr(translate, "check_cloud_key", REAL_CHECK_CLOUD_KEY)
    settings = {**SETTINGS, "engine": "chatgpt", "model": "gpt-6-sol", "api_key": "k"}

    monkeypatch.setattr(
        translate, "fetch_models", lambda engine, api_key: ["gpt-6-sol", "gpt-6.2-sol"]
    )
    translate.check_engine_ready(settings)

    # A model the key can't use.
    with pytest.raises(
        translate.TranslatorUnavailable, match="ChatGPT has no model called gpt-9"
    ):
        translate.check_engine_ready({**settings, "model": "gpt-9"})

    # A wrong key, said before Magi and Hayai read the whole chapter.
    def wrong_key(engine, api_key):
        raise get_cloud_errors()["chatgpt wrong key"][1]

    monkeypatch.setattr(translate, "fetch_models", wrong_key)
    with pytest.raises(translate.TranslatorUnavailable, match="key isn't valid"):
        translate.check_engine_ready(settings)

    # Gemini's model list answers a wrong key with "400 API key not valid", through "requests".
    def gemini_wrong_key(engine, api_key):
        response = requests.Response()
        response.status_code = 400
        response._content = (
            b'{"error": {"message": "API key not valid. Please pass a valid API key."}}'
        )
        raise requests.HTTPError("400 Client Error", response=response)

    monkeypatch.setattr(translate, "fetch_models", gemini_wrong_key)
    with pytest.raises(
        translate.TranslatorUnavailable, match="The Gemini API key isn't valid"
    ):
        translate.check_engine_ready({**settings, "engine": "gemini"})

    # Offline: said plainly.
    def offline(engine, api_key):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(translate, "fetch_models", offline)
    with pytest.raises(translate.TranslatorUnavailable, match="Couldn't reach ChatGPT"):
        translate.check_engine_ready(settings)

    # An answer in a shape that changed: not a reason to stop (the first page finds out).
    def changed(engine, api_key):
        raise KeyError("models")

    monkeypatch.setattr(translate, "fetch_models", changed)
    translate.check_engine_ready(settings)


def test_an_openai_account_without_credit_stops_at_once(monkeypatch):
    import httpx
    import openai

    waits = []
    monkeypatch.setattr(translate.time, "sleep", waits.append)
    no_credit = openai.RateLimitError(
        "429",
        response=cast(
            Any,
            httpx.Response(429, request=httpx.Request("POST", "https://example.com")),
        ),
        body={"code": "insufficient_quota"},
    )

    def fake_ask(*args):
        raise no_credit

    monkeypatch.setattr(translate, "ask_openai_compatible", fake_ask)
    settings = {**SETTINGS, "engine": "chatgpt", "model": "gpt-6-sol", "api_key": "k"}
    with pytest.raises(translate.TranslatorUnavailable, match="no credit left"):
        translate.ask_llm(settings, "system", "request", None, {})
    # Not waited out like a per-minute limit.
    assert waits == []


def test_claude_says_when_its_answer_is_empty_and_lists_no_old_models(monkeypatch):
    import anthropic

    class FakeClaude:
        def __init__(self, api_key, max_retries=None, timeout=None):
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))
            self.models = SimpleNamespace(
                list=lambda limit: [
                    SimpleNamespace(id=id)
                    for id in ("claude-sonnet-5-5", "claude-3-haiku-20240307")
                ]
            )

        def create(self, **kwargs):
            return SimpleNamespace(stop_reason="max_tokens", content=[])

    monkeypatch.setattr(anthropic, "Anthropic", FakeClaude)
    with pytest.raises(RuntimeError, match="empty or cut off .max_tokens."):
        translate.ask_claude("claude-sonnet-5-5", "key", "system", "request", None, {})
    assert translate.list_models("claude", "key") == ["claude-sonnet-5-5"]


def test_a_per_minute_limit_is_waited_out_and_a_daily_limit_stops(monkeypatch):
    import httpx
    import openai

    waits = []
    monkeypatch.setattr(translate.time, "sleep", waits.append)
    too_many = openai.RateLimitError(
        "429",
        # The openai package's own httpx is a newer one (httpx2), with the same Response.
        response=cast(
            Any,
            httpx.Response(429, request=httpx.Request("POST", "https://example.com")),
        ),
        body=None,
    )
    answers = iter([too_many, too_many, '{"lines": {}}'])

    def fake_ask(*args):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(translate, "ask_openai_compatible", fake_ask)
    settings = {
        **SETTINGS,
        "engine": "gemini",
        "model": "gemini-3.6-flash",
        "api_key": "key",
    }

    assert translate.ask_llm(settings, "system", "request", None, {}) == '{"lines": {}}'
    assert waits == [20, 40]

    answers = iter([too_many] * 4)
    with pytest.raises(
        RuntimeError,
        match="usage limit for gemini-3.6-flash .free accounts have a daily limit",
    ):
        translate.ask_llm(settings, "system", "request", None, {})


def test_gemini_lists_only_the_text_models_the_key_can_use_newest_first(monkeypatch):
    import requests

    asked = []
    models = {
        "models": [
            {
                "name": "models/gemini-3.6-flash",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.8-flash",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.8-flash-tts",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-robotics-er-2-preview",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-nano-banana-2.1",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-2.0-flash",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/text-embedding-004",
                "supportedGenerationMethods": ["embedContent"],
            },
        ]
    }

    def fake_get(url, params=None, headers=None, timeout=None):
        asked.append(url)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: models)

    monkeypatch.setattr(requests, "get", fake_get)

    assert translate.list_models("gemini", "key") == [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
    ]
    assert translate.list_models("gemini", "") == []
    assert len(asked) == 1


def test_chatgpt_lists_only_the_models_that_can_translate(monkeypatch):
    import openai

    ids = ["gpt-6-sol", "gpt-live-1", "gpt-6.2-sol-healthcare", "gpt-6-sol-tts"]
    ids += ["gpt-6.2-sol", "whisper-2"]

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.models = SimpleNamespace(
                list=lambda: [SimpleNamespace(id=id) for id in ids]
            )

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)

    assert translate.list_models("chatgpt", "key") == ["gpt-6.2-sol", "gpt-6-sol"]


def test_a_wrong_key_or_no_connection_gives_an_empty_list(monkeypatch):
    import requests

    def offline(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", offline)

    assert translate.list_models("gemini", "key") == []
    assert translate.list_models("ollama") == []


REAL_GET_OLLAMA_CAPABILITIES = translate.get_ollama_capabilities


def test_ollama_says_which_models_can_see_images(monkeypatch):
    import requests

    asked = []

    def fake_post(url, json=None, timeout=None):
        asked.append((url, json))
        return SimpleNamespace(json=lambda: {"capabilities": ["completion", "vision"]})

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(translate, "known_capabilities", {})
    assert REAL_GET_OLLAMA_CAPABILITIES("qwen3.5:4b") == ["completion", "vision"]
    # Asked once: the next page doesn't wait for Ollama again.
    assert REAL_GET_OLLAMA_CAPABILITIES("qwen3.5:4b") == ["completion", "vision"]
    assert asked == [(f"{translate.OLLAMA_URL}/api/show", {"model": "qwen3.5:4b"})]

    def offline(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "post", offline)
    # Ollama closed: "can't say", and asked again later (not remembered).
    assert REAL_GET_OLLAMA_CAPABILITIES("some-other-model") is None
    assert "some-other-model" not in translate.known_capabilities


@pytest.mark.parametrize(
    "engine, model, capabilities, can_see",
    [
        ("claude", "claude-sonnet-5-5", None, True),
        ("ollama", translate.AUTOMATIC, None, True),
        ("ollama", translate.PLAMO_8B, ["completion", "vision"], False),
        ("ollama", "qwen3-vl:4b-instruct", ["completion"], True),
        # Installed models Panelyze doesn't suggest: as Ollama says.
        ("ollama", "some-text-model", ["completion", "tools"], False),
        ("ollama", "some-vision-model", ["completion", "vision"], True),
        # Ollama can't say: sent as before.
        ("ollama", "some-model", None, True),
    ],
)
def test_only_models_that_can_see_get_the_page_image(
    monkeypatch, engine, model, capabilities, can_see
):
    monkeypatch.setattr(
        translate, "get_ollama_capabilities", lambda model: capabilities
    )
    assert translate.can_see_images(engine, model) is can_see


def test_a_text_only_model_is_never_sent_the_page_image(monkeypatch):
    sent_images = []

    def fake_llm(settings, system_prompt, request_text, image, schema):
        sent_images.append(image)
        prompts.append(system_prompt)
        return json.dumps({"lines": {"1": "Morning."}, "new_glossary": []})

    prompts = []
    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    page = Image.new("RGB", (300, 300), "white")
    for capabilities in (["completion"], ["completion", "vision"]):
        monkeypatch.setattr(
            translate,
            "get_ollama_capabilities",
            lambda model, capabilities=capabilities: capabilities,
        )
        translate.translate_page(
            {**SETTINGS, "model": "some-installed-model"},
            page,
            [(10, 10, 100, 100)],
            ["おはよう"],
            None,
            [],
        )
    # Ollama would refuse it ("model does not support multimodal requests"): the page is translated from its text.
    assert sent_images[0] is None and sent_images[1] is not None
    # Nor told about red numbers on a picture it doesn't get.
    assert "red number" not in prompts[0] and "red number" in prompts[1]


def test_the_page_image_checkbox_shows_only_for_models_that_can_see(monkeypatch):
    import flet as ft
    from fake_gui import FakePage
    from panelyze.gui_classes import SettingsTranslate

    monkeypatch.setattr(ft.Control, "update", lambda self, *args, **kwargs: None)
    monkeypatch.setattr(
        translate, "get_ollama_capabilities", lambda model: ["completion"]
    )
    page = FakePage()
    page.client_storage.set("translate_engine", "ollama")
    settings = SettingsTranslate.SettingsTranslate(page)
    checkbox = settings.send_page_image_checkbox

    # Automatic: shown, saying only the models that can see get it.
    assert checkbox.visible and "models that can see it" in str(
        checkbox.label_text.value
    )
    for model, shown in (
        (translate.PLAMO_8B, False),
        ("qwen3-vl:4b-instruct", True),
        ("some-text-model", False),
    ):
        settings.save_model(model)
        settings.update_visibility()
        assert checkbox.visible is shown
    assert (
        checkbox.label_text.value == "Send the page image (better translations, slower)"
    )


def test_the_model_is_picked_from_a_list_with_no_box_to_type_in(monkeypatch):
    import flet as ft
    from fake_gui import FakePage
    from panelyze.gui_classes import SettingsTranslate

    monkeypatch.setattr(ft.Control, "update", lambda self, *args, **kwargs: None)
    monkeypatch.setattr(
        SettingsTranslate,
        "list_models",
        lambda engine, api_key="": (
            ["gemini-3.8-flash", "gemini-3.6-flash"] if api_key else []
        ),
    )
    # No key in a ".env" file or the environment either.
    monkeypatch.setattr(translate, "utils_load_dotenv", lambda: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    page = FakePage()
    page.client_storage.set("translate_engine", "gemini")
    settings = SettingsTranslate.SettingsTranslate(page)

    assert not any(
        isinstance(control, ft.TextField) and control.label == "Model"
        for control in settings.inner_content
    )
    # No key yet: only the default model, and a hint.
    assert [option.key for option in settings.model_dropdown.options or []] == [
        translate.DEFAULT_MODELS["gemini"]
    ]
    assert "API key" in (settings.model_dropdown.helper_text or "")

    settings.save_api_key("key")
    settings.refresh_models()
    assert [option.key for option in settings.model_dropdown.options or []][-2:] == [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
    ]

    settings.handle_model_picked(SimpleNamespace(data="gemini-3.6-flash"))
    assert page.client_storage.get("translate_models") == {"gemini": "gemini-3.6-flash"}


def test_there_is_no_from_language_and_honorifics_are_always_offered(monkeypatch):
    import flet as ft
    from fake_gui import FakePage
    from panelyze.gui_classes import SettingsTranslate

    monkeypatch.setattr(ft.Control, "update", lambda self, *args, **kwargs: None)
    settings = SettingsTranslate.SettingsTranslate(FakePage())

    # Each page's language is found when it's read; only the target is picked.
    labels = [getattr(control, "label", None) for control in settings.inner_content]
    assert "From" not in labels and labels[0] == "To"
    label = next(
        control.value
        for control in get_all_controls(settings.honorifics_checkbox)
        if hasattr(control, "value") and isinstance(control.value, str)
    )
    assert (
        settings.honorifics_checkbox.visible is not False
        and "on Japanese pages" in label
    )


@pytest.mark.parametrize("color", [(255, 255, 255), None])
def test_lettering_never_runs_past_its_area_however_narrow(color):
    font_path = os.path.join(translate.FONTS_FOLDER, translate.FONTS["Bubble Sans"])
    for width in range(30, 200, 10):
        page = Image.new("RGB", (400, 400), (128, 128, 128))
        area = (100, 100, 100 + width, 260)

        translate.fit_and_draw_text(
            page,
            [area],
            "The problem is interpersonal relationships.",
            font_path,
            color,
        )

        changed = (numpy.asarray(page) != 128).any(axis=2)
        left, top, right, bottom = area
        changed[top:bottom, left:right] = False
        assert not changed.any(), f"text ran past a {width} px wide area"


def test_ollama_models_are_recommended_for_the_languages_and_can_be_downloaded_and_removed_from_the_settings(
    make_gui, monkeypatch
):
    import flet as ft
    from panelyze.gui_classes import Nord, SettingsTranslate

    installed = {translate.PLAMO_8B: 5.3, "llama3:8b": 4.7}
    monkeypatch.setattr(
        SettingsTranslate, "list_installed_ollama_models", lambda: dict(installed)
    )
    monkeypatch.setattr(SettingsTranslate, "get_ram_gb", lambda: 16)
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    monkeypatch.setattr(SettingsTranslate, "get_free_disk_gb", lambda: 50)
    gui = make_gui()
    settings = (
        gui.TranslateView.pick_input_output_directories_container.settings_container
    )

    options = {option.key: option for option in settings.model_dropdown.options}
    assert [key for key in options if key.startswith("heading")] == [
        "heading-recommended",
        "heading-other-models",
        "heading-other",
    ]
    assert (
        options["heading-recommended"].disabled
        and options["heading-recommended"].text
        == "RECOMMENDED FOR TRANSLATING INTO ENGLISH"
    )
    # The name and the RAM it's made for, in grey (download sizes are in "Manage Ollama models"). A greyed-out one says why.
    assert (
        options[translate.PLAMO_2B].text == "PLaMo 3 Translate 2B (8 GB RAM)"
        and not options[translate.PLAMO_2B].disabled
    )
    assert [
        (span.text, span.style.color)
        for span in options[translate.PLAMO_2B].content.spans
    ] == [("PLaMo 3 Translate 2B", Nord.TEXT), (" (8 GB RAM)", Nord.TEXT_MUTED)]
    # Automatic's quality and the RAM of the models it picks here are in grey, like a model's RAM. The picked one looks like the others, as in every other list.
    assert options[translate.AUTOMATIC].text == "Automatic (best quality, 16 GB RAM)"
    assert [
        (span.text, span.style.color)
        for span in options[translate.AUTOMATIC].content.spans
    ] == [("Automatic", Nord.TEXT), (" (best quality, 16 GB RAM)", Nord.TEXT_MUTED)]
    assert options[translate.AUTOMATIC_FASTER].text == "Automatic (fast, 8 GB RAM)"
    assert [
        (span.text, span.style.color)
        for span in options[translate.AUTOMATIC_FASTER].content.spans
    ] == [("Automatic", Nord.TEXT), (" (fast, 8 GB RAM)", Nord.TEXT_MUTED)]
    assert options[translate.PLAMO_8B].text == "PLaMo 3 Translate 8B (16 GB RAM)"
    assert options["translategemma:27b"].disabled
    assert (
        options["translategemma:27b"].text
        == "TranslateGemma 27B (too big for this computer's 16 GB of RAM)"
    )
    assert options["llama3:8b"].text == "llama3:8b"
    # Recommended: Automatic, then the models it picks from (for Japanese pages and the rest, for a 16 GB and an 8 GB computer). Then the others best first by the tests, the ones too big for this computer at the bottom.
    keys = list(options)
    assert keys[
        keys.index("heading-recommended") + 1 : keys.index("heading-other-models")
    ] == [
        translate.AUTOMATIC,
        translate.AUTOMATIC_FASTER,
        translate.PLAMO_8B,
        translate.PLAMO_2B,
        "translategemma:12b",
        "qwen3-vl:4b-instruct",
    ]
    assert keys[
        keys.index("heading-other-models") + 1 : keys.index("heading-other")
    ] == [
        "ministral-3:14b",
        "ministral-3:8b",
        "translategemma:4b",
        translate.PLAMO_31B,
        "translategemma:27b",
    ]
    # Its name stays short; the grey line under the list says which models it uses.
    assert settings.model_dropdown.helper_text.startswith(
        "PLaMo 3 Translate 8B for Japanese pages, TranslateGemma 12B for the rest."
    )
    settings.handle_model_picked(SimpleNamespace(data="llama3:8b"))
    # Another model picked: the line under the list says Automatic is usually better.
    assert (
        settings.model_dropdown.helper_text
        == "For translating into English, Automatic is usually better.\nDownloaded with Ollama outside Panelyze, so it hasn't been tested here."
    )
    # A recommended one: what it's good and bad at.
    settings.handle_model_picked(SimpleNamespace(data=translate.PLAMO_8B))
    assert (
        settings.model_dropdown.helper_text
        == translate.OLLAMA_MODELS[translate.PLAMO_8B]["about"]
    )

    # PLaMo doesn't know Portuguese.
    settings.handle_target_language_change(SimpleNamespace(data="portuguese"))
    assert "ollama" not in settings.page.client_storage.get("translate_models")
    plamo = next(
        option
        for option in settings.model_dropdown.options
        if option.key == translate.PLAMO_8B
    )
    assert plamo.disabled and "doesn't know Portuguese" in plamo.text
    # A picked PLaMo is dropped for another language, so Automatic is used again: into Portuguese, the models that see the page; PLaMo goes to the bottom.
    assert settings.model_dropdown.value == translate.AUTOMATIC
    keys = [option.key for option in settings.model_dropdown.options]
    assert keys[
        keys.index("heading-recommended") + 1 : keys.index("heading-other-models")
    ] == [
        translate.AUTOMATIC,
        translate.AUTOMATIC_FASTER,
        "translategemma:12b",
        "qwen3-vl:4b-instruct",
    ]
    assert keys[
        keys.index("heading-other-models") + 1 : keys.index("heading-other")
    ] == [
        "ministral-3:14b",
        "ministral-3:8b",
        "translategemma:4b",
        "translategemma:27b",
        translate.PLAMO_31B,
        translate.PLAMO_8B,
        translate.PLAMO_2B,
    ]
    assert plamo.content.color == Nord.TEXT_MUTED

    settings.refresh_manage_models()
    texts = [
        control.value
        for control in get_all_controls(settings.manage_models_list)
        if isinstance(control, ft.Text)
    ]
    # The models Automatic uses (into Portuguese, only TranslateGemma 12B) are highlighted.
    selected = [
        control
        for control in get_all_controls(settings.manage_models_list)
        if isinstance(control, ft.Text) and control.color == Nord.ACCENT
    ]
    assert [control.value for control in selected] == [
        "TranslateGemma 12B · 8.10 GB on disk"
    ]
    assert "Downloaded · selected" not in texts and "Not downloaded · selected" in texts
    assert (
        "For 8 GB RAM or more" in texts
        and "Other downloaded models" in texts
        and "50.0 GB free" in (texts[0] or "")
        and "show up here too" in (texts[0] or "")
    )

    # Uninstall asks to be sure first (Cancel keeps it), then removes it.
    removed = []
    monkeypatch.setattr(
        SettingsTranslate,
        "delete_ollama_model",
        lambda model: removed.append(model) or installed.pop(model),
    )
    settings.ask_to_uninstall("llama3:8b")
    dialog = settings.page.dialog
    assert (
        dialog.title.value == "Remove llama3:8b?"
        and dialog.content.value
        == "This frees 4.70 GB of disk space. Using it again means downloading it again."
    )
    cancel, remove = dialog.actions
    cancel.on_click(None)
    assert removed == [] and not dialog.open
    settings.ask_to_uninstall("llama3:8b")
    settings.page.dialog.actions[1].on_click(None)
    assert removed == ["llama3:8b"] and not settings.page.dialog.open
    assert (
        gui.terminal_output.progress_panel.title
        == "Removed llama3:8b. 4.70 GB of disk space freed."
    )
    assert not gui.is_job_running

    # Downloading shows its progress in the Status view.
    seen = []

    def fake_download(model, report, is_cancelled):
        report(4.0, 8.1)
        seen.append(
            (
                gui.terminal_output.progress_panel.pages_done,
                gui.terminal_output.progress_panel.pages_total,
                gui.terminal_output.progress_panel.unit,
            )
        )
        installed[model] = 8.1
        return True

    monkeypatch.setattr(translate, "download_ollama_model", fake_download)
    settings.download_model("translategemma:12b")
    assert seen == [(4.0, 8.1, "GB")]
    assert "Downloaded TranslateGemma 12B" in gui.terminal_output.progress_panel.title
    assert not next(
        option.disabled
        for option in settings.model_dropdown.options
        if option.key == "translategemma:12b"
    )


def test_the_model_manager_still_works_after_switching_translators_and_says_when_ollama_isnt_running(
    make_gui, monkeypatch
):
    import flet as ft
    from panelyze.gui_classes import SettingsTranslate

    gui = make_gui()
    settings = (
        gui.TranslateView.pick_input_output_directories_container.settings_container
    )
    tile = settings.manage_models

    settings.handle_engine_change(SimpleNamespace(data="gemini"))
    assert (
        settings.manage_models is tile
        and not tile.visible
        and tile in settings.inner_content
    )
    settings.handle_engine_change(SimpleNamespace(data="ollama"))
    assert tile.visible

    from panelyze import ollama_setup

    monkeypatch.setattr(SettingsTranslate, "list_installed_ollama_models", lambda: None)
    # Installed but closed: a button starts it.
    monkeypatch.setattr(ollama_setup, "find_ollama_app", lambda: "ollama app.exe")
    settings.refresh_manage_models()
    texts = [
        str(getattr(control, "value", None) or getattr(control, "text", None))
        for control in settings.manage_models_list.controls
    ]
    assert "Ollama isn't running" in texts[0] and texts[1] == "Start Ollama"
    # Not installed: a button installs it, with its size.
    monkeypatch.setattr(ollama_setup, "find_ollama_app", lambda: None)
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    settings.refresh_manage_models()
    texts = [
        str(getattr(control, "value", None) or getattr(control, "text", None))
        for control in settings.manage_models_list.controls
    ]
    assert "Ollama isn't installed" in texts[0]
    assert texts[1] == "Install Ollama (1.95 GB)"

    # While a download runs: a Cancel button at the top, the other buttons off.
    monkeypatch.setattr(SettingsTranslate, "list_installed_ollama_models", lambda: {})
    seen = {}

    def fake_download(model, report, is_cancelled):
        buttons = [
            control
            for control in get_all_controls(settings.manage_models_list)
            if isinstance(control, ft.TextButton)
        ]
        seen["cancel"] = buttons[0].text
        seen["others_off"] = all(button.disabled for button in buttons[1:])
        cast(Any, buttons[0].on_click)(None)
        return not is_cancelled()

    monkeypatch.setattr(translate, "download_ollama_model", fake_download)
    settings.download_model("translategemma:4b")
    assert seen == {"cancel": "Cancel the download", "others_off": True}
    assert "cancelled" in gui.terminal_output.progress_panel.title
    assert not any(
        isinstance(control, ft.TextButton) and control.text == "Cancel the download"
        for control in get_all_controls(settings.manage_models_list)
    )


@pytest.mark.parametrize("hayai_reads, threshold", [("おはよう", 0.1), ("Hola", 0.3)])
def test_magi_looks_harder_for_japanese_text_than_for_english_or_spanish(
    monkeypatch, tmp_path, hayai_reads, threshold
):
    from panelyze import magi

    fake_magi = FakeMagi([[160.2, 200, 200, 260]])
    monkeypatch.setattr(magi, "get_magi", lambda: fake_magi)
    # What Hayai reads tells the page's language: a page not in Japanese is looked at again with Magi's own threshold.
    monkeypatch.setattr(
        translate,
        "read_japanese",
        lambda pages, boxes: [
            [hayai_reads] if page_boxes else [] for page_boxes in boxes
        ],
    )
    monkeypatch.setattr(
        translate,
        "read_latin",
        lambda magi, pages, boxes: [
            ["Hola"] if page_boxes else [] for page_boxes in boxes
        ],
    )
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda *args: json.dumps({"lines": {"1": "Hi."}, "new_glossary": []}),
    )
    folder = str(tmp_path / "in")

    translate.translate_chapter(
        folder, make_chapter(folder), str(tmp_path / "out"), SETTINGS
    )

    assert fake_magi.threshold == threshold


def test_a_chapter_mixing_languages_is_read_and_translated_page_by_page(
    monkeypatch, tmp_path, capsys
):
    from panelyze import magi

    # At 0.3 the box is elsewhere (on the grey art), so the boxes saved show which threshold each page got.
    fake_magi = FakeMagi([[160.2, 200, 200, 260]], [[500, 400, 560, 440]])
    monkeypatch.setattr(magi, "get_magi", lambda: fake_magi)
    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: None)
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    # Page 00 is in Japanese, page 01 in Spanish: Hayai reads both, but only one is Japanese.
    monkeypatch.setattr(
        translate,
        "read_japanese",
        lambda pages, boxes: [
            [text] if page_boxes else []
            for text, page_boxes in zip(["おはよう", "Hola"], boxes)
        ],
    )
    latin_read = []
    monkeypatch.setattr(
        translate,
        "read_latin",
        lambda magi, pages, boxes: (
            latin_read.append([len(page_boxes) for page_boxes in boxes])
            or [["Hola"] if page_boxes else [] for page_boxes in boxes]
        ),
    )
    asked = []
    monkeypatch.setattr(
        translate,
        "ask_ollama_line",
        lambda model, target, line, earlier: asked.append((model, line)) or "Morning.",
    )
    monkeypatch.setattr(
        translate,
        "ask_llm",
        lambda settings, *args: (
            asked.append((settings["model"], args[1]))
            or json.dumps({"lines": {"1": "Hello."}, "new_glossary": []})
        ),
    )
    folder = str(tmp_path / "in")
    output = str(tmp_path / "out")

    translate.translate_chapter(
        folder, make_chapter(folder), output, {**SETTINGS, "model": translate.AUTOMATIC}
    )

    # Only the Spanish page goes to Magi's reader; PLaMo gets the Japanese page, TranslateGemma 12B the Spanish one.
    assert latin_read == [[0, 1]]
    assert (
        asked[0] == (translate.PLAMO_8B, "おはよう")
        and asked[1][0] == "translategemma:12b"
        and "Hola" in asked[1][1]
    )
    printed = capsys.readouterr().out
    assert (
        "PLaMo 3 Translate 8B translates the Japanese pages: 00" in printed
        and "TranslateGemma 12B translates the pages not in Japanese: 01" in printed
    )
    with open(os.path.join(output, "translation.json"), encoding="utf-8") as file:
        saved = json.load(file)
    assert saved["model"] == translate.AUTOMATIC and "from" not in saved
    assert [page["model"] for page in saved["pages"]] == [
        translate.PLAMO_8B,
        "translategemma:12b",
    ]
    # Every page looked at with 0.1, then only the Spanish page again with 0.3, which keeps those boxes; the Japanese page keeps its own.
    assert fake_magi.calls == [(0.1, 2), (0.3, 1)]
    assert saved["pages"][1]["lines"][0]["box"] == [500, 400, 560, 440]
    assert saved["pages"][0]["lines"][0]["box"] != [500, 400, 560, 440]


def test_a_page_is_japanese_when_enough_of_what_hayai_reads_is_japanese(monkeypatch):
    readings = [
        ["ソウル・アノマリー", "SOUL ANOMALY"],
        ["ES SOBRE LA SEÑORITA", "カッド"],
        ["!!", "..."],
        [],
    ]
    monkeypatch.setattr(translate, "read_japanese", lambda pages, boxes: readings)

    # A title page with an English logo is still Japanese; a Spanish page with a Japanese sound effect isn't; marks only, or nothing read, aren't.
    assert translate.find_japanese_pages([None] * 4, [[(0, 0, 9, 9)]] * 3 + [[]]) == [
        True,
        False,
        False,
        False,
    ]


def test_spaces_go_between_japanese_characters_but_stay_between_english_words():
    assert translate.clean_japanese("白 優奈 (主人公の妹)") == "白優奈(主人公の妹)"
    assert translate.clean_japanese("ＹＵＩＣＨＩ'S ROOM ") == "YUICHI'S ROOM"


def test_magis_reader_stuck_repeating_a_word_keeps_it_once_and_only_what_fits():
    # A Spanish bubble (Kyou kara Tsukaeru Isekai Ren'ai Manual ch. 21 p. 12) came back like this, dozens of times.
    read = "The National Institute of Health and Technology and Technology, Technology, and Technology, Technology, Technology, Technology,"
    assert (
        translate.clean_latin(read, 999)
        == "The National Institute of Health and Technology,"
    )
    # Real repeats are kept, and a box keeps no more than it can hold.
    assert (
        translate.clean_latin("HA HA HA HA HA HA HA!", 999) == "HA HA HA HA HA HA HA!"
    )
    assert translate.clean_latin("No no no no no no!", 999) == "No no no no no no!"
    assert translate.clean_latin("ABCDEFGHIJ", 4) == "ABCD"


def test_the_reader_stuck_repeating_itself_is_cut_to_three_and_to_what_fits(
    monkeypatch,
):
    # A giant ドン!! across a One Piece panel came back from Hayai as 256 ド.
    assert translate.clean_japanese("ド" * 256) == "ドドド"
    # Real lines with repeats are kept.
    assert translate.clean_japanese("アハハハハハハハ!!!") == "アハハハハハハハ!!!"

    asked = []

    def fake_ocr(crops, processor, max_new_tokens, **kwargs):
        asked.append(max_new_tokens)
        return ["ア" * 500 for _ in crops]

    import torch

    monkeypatch.setattr(
        translate,
        "get_hayai",
        lambda: (SimpleNamespace(device=torch.device("cpu"), ocr=fake_ocr), None),
    )
    page = Image.new("RGB", (1000, 2000), "white")
    # A 40×40 box on a 1000×2000 page fits about 16 letters of the smallest size (1% of the shorter side = 10 px), or 32 half-width ones.
    [[text]] = translate.read_japanese([page], [[(0, 0, 40, 40)]])
    assert asked == [33] and text == "アアア"
    # A tall webtoon strip: its letters are sized from its width, not its height.
    assert translate.get_most_letters((0, 0, 40, 40), (1000, 20000)) == 33


@pytest.mark.parametrize(
    "device, expected",
    [("cuda:1", ["default GPU cuda:1", "read", "default GPU back"]), ("cpu", ["read"])],
)
def test_hayai_reads_with_its_own_gpu_as_the_default(monkeypatch, device, expected):
    # Like the Windows PC: GPU 0 is the built-in graphics and Hayai is on GPU 1. Its speed-ups use the default GPU, so that must be GPU 1 while it reads (loading it does the same, through the same "as_default_gpu").
    import contextlib
    import torch

    calls = []

    @contextlib.contextmanager
    def fake_default_gpu(gpu):
        calls.append(f"default GPU {gpu}")
        yield
        calls.append("default GPU back")

    monkeypatch.setattr(torch.cuda, "device", fake_default_gpu)
    model = SimpleNamespace(
        device=torch.device(device),
        ocr=lambda crops, *args, **kwargs: (
            calls.append("read") or ["おはよう"] * len(crops)
        ),
    )
    monkeypatch.setattr(translate, "get_hayai", lambda: (model, None))

    assert translate.read_japanese(
        [Image.new("RGB", (100, 100), "white")], [[(10, 10, 50, 50)]]
    ) == [["おはよう"]]
    assert calls == expected


@pytest.mark.parametrize(
    "ram_gb, japanese_pages, model",
    [
        (16, True, "hf.co/pfnet/plamo-3-translate-8b-GGUF:Q4_K_M"),
        (16, False, "translategemma:12b"),
        (64, False, "translategemma:12b"),
        (8, True, "hf.co/pfnet/plamo-3-translate-2b-GGUF:Q4_K_M"),
        (8, False, "qwen3-vl:4b-instruct"),
        (None, True, "hf.co/pfnet/plamo-3-translate-8b-GGUF:Q4_K_M"),
    ],
)
def test_automatic_picks_the_best_model_that_fits_the_computer(
    monkeypatch, ram_gb, japanese_pages, model
):
    monkeypatch.setattr(translate, "get_ram_gb", lambda: ram_gb)
    assert translate.get_automatic_model("english", japanese_pages) == model


def test_the_cloud_translators_default_models():
    assert translate.get_default_model("claude") == "claude-sonnet-5-5"
    assert translate.get_default_model("chatgpt") == "gpt-6-sol"
    assert translate.get_default_model("gemini") == "gemini-3.8-flash"


def test_automatic_skips_a_model_without_room_to_download_unless_its_already_downloaded(
    monkeypatch,
):
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    # 6 GB free: no room for TranslateGemma 12B (8.1 + 2 GB), so the best 8 GB pick (Ministral is never picked).
    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 6)
    assert (
        translate.get_automatic_model("english", japanese_pages=False)
        == "qwen3-vl:4b-instruct"
    )
    monkeypatch.setattr(
        translate, "list_installed_ollama_models", lambda: {"translategemma:12b": 8.1}
    )
    assert (
        translate.get_automatic_model("english", japanese_pages=False)
        == "translategemma:12b"
    )


def test_ministral_is_never_picked_and_with_nothing_that_can_run_the_smallest_is(
    monkeypatch,
):
    # 13 GB of memory: TranslateGemma 12B is too big, Ministral 8B would fit, but the spec's 8 GB pick is Qwen3-VL 4B.
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 13)
    assert (
        translate.get_automatic_model("english", japanese_pages=False)
        == "qwen3-vl:4b-instruct"
    )
    # No room for any download: Japanese pages into English get the smallest, PLaMo 2B (1.8 GB).
    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: 1)
    assert (
        translate.get_automatic_model("english", japanese_pages=True)
        == translate.PLAMO_2B
    )


def test_translate_downloads_a_missing_model_first_and_cancel_stops_it(
    make_gui, monkeypatch
):
    from panelyze.gui_classes import TranslateView

    gui = make_gui()
    view = gui.TranslateView
    view.settings = {"engine": "ollama", "model": "translategemma:12b"}
    downloads, seen = [], []

    def fake_download(model, report, is_cancelled):
        report(2.0, 8.1)
        panel = gui.terminal_output.progress_panel
        seen.append(
            (
                panel.pages_done,
                panel.pages_total,
                panel.unit,
                panel.detail,
                view.get_cancel_message(),
            )
        )
        downloads.append(model)
        return not is_cancelled()

    monkeypatch.setattr(TranslateView, "download_ollama_model", fake_download)
    monkeypatch.setattr(TranslateView, "list_installed_ollama_models", lambda: {})
    view.download_model_if_needed()
    assert downloads == ["translategemma:12b"]
    assert seen == [
        (
            2.0,
            8.1,
            "GB",
            "Downloading TranslateGemma 12B before translating",
            "Stopping the download...",
        )
    ]
    assert view.get_cancel_message() == view.cancel_message

    # Cancel stops it, with a message.
    view.cancel_event.set()
    with pytest.raises(
        DownloadCancelled, match="Stopped the download of TranslateGemma 12B"
    ):
        view.download_model_if_needed()
    view.cancel_event.clear()

    # Already downloaded, or another translator: nothing to download.
    monkeypatch.setattr(
        TranslateView,
        "list_installed_ollama_models",
        lambda: {"translategemma:12b": 8.1},
    )
    view.download_model_if_needed()
    view.settings = {"engine": "gemini", "model": "gemini-3.8-flash"}
    view.download_model_if_needed()
    assert len(downloads) == 2


def test_automatic_downloads_both_its_models_each_picked_with_the_space_left(
    make_gui, monkeypatch
):
    from panelyze.gui_classes import TranslateView

    gui = make_gui()
    view = gui.TranslateView
    view.settings = {
        "engine": "ollama",
        "model": translate.AUTOMATIC,
        "target_language": "english",
    }
    installed, downloads = {}, []
    free_gb = [15]

    def fake_download(model, report, is_cancelled):
        downloads.append(model)
        installed[model] = translate.get_model_size_gb(model)
        free_gb[0] -= installed[model]
        return True

    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    monkeypatch.setattr(translate, "get_free_disk_gb", lambda: free_gb[0])
    monkeypatch.setattr(
        translate, "list_installed_ollama_models", lambda: dict(installed)
    )
    monkeypatch.setattr(
        TranslateView, "list_installed_ollama_models", lambda: dict(installed)
    )
    monkeypatch.setattr(TranslateView, "download_ollama_model", fake_download)

    view.download_model_if_needed()

    # 15 GB free fits PLaMo 8B (5.3 + 2), but then not TranslateGemma 12B (8.1 + 2 > 9.7): Automatic picks Qwen3-VL 4B for the other pages instead.
    assert downloads == [translate.PLAMO_8B, "qwen3-vl:4b-instruct"]
    assert translate.get_models_used(view.settings) == [
        translate.PLAMO_8B,
        "qwen3-vl:4b-instruct",
    ]


def test_removing_a_suggested_model_names_it_like_the_list_does(make_gui, monkeypatch):
    from panelyze.gui_classes import SettingsTranslate

    monkeypatch.setattr(
        SettingsTranslate,
        "list_installed_ollama_models",
        lambda: {translate.PLAMO_8B: 5.3},
    )
    monkeypatch.setattr(SettingsTranslate, "delete_ollama_model", lambda model: None)
    gui = make_gui()
    settings = (
        gui.TranslateView.pick_input_output_directories_container.settings_container
    )

    settings.ask_to_uninstall(translate.PLAMO_8B)
    assert settings.page.dialog.title.value == "Remove PLaMo 3 Translate 8B?"
    settings.page.dialog.actions[1].on_click(None)

    assert (
        gui.terminal_output.progress_panel.title
        == "Removed PLaMo 3 Translate 8B. 5.30 GB of disk space freed."
    )


def test_each_font_is_shown_in_itself_with_a_sample_line_in_the_picked_font(make_gui):
    gui = make_gui()
    settings = (
        gui.TranslateView.pick_input_output_directories_container.settings_container
    )
    font_dropdown = next(
        control
        for control in get_all_controls(settings)
        if getattr(control, "label", None) == "Font"
    )

    assert [
        (option.key, option.content.font_family) for option in font_dropdown.options
    ] == [(font, font) for font in translate.FONTS]
    # The app's own font (Inter) is kept next to Translate's fonts, and the theme uses it.
    from panelyze.gui_classes import Nord

    assert gui.page.fonts[Nord.APP_FONT] == Nord.APP_FONT_FILE
    assert gui.page.theme.font_family == Nord.APP_FONT
    assert "Bubble Sans" in gui.page.fonts
    # Flet finds the bundled font files in the "assets" folder.
    assert all(
        os.path.exists(os.path.join(translate.FONTS_FOLDER, os.path.basename(path)))
        for path in gui.page.fonts.values()
    )
    assert (
        settings.font_sample.value == "HELLO, WORLD!"
        and settings.font_sample.font_family == "Bubble Sans"
    )

    settings.handle_font_picked(SimpleNamespace(data="Bangers"))
    assert settings.font_sample.font_family == "Bangers"
    assert settings.page.client_storage.get("translate_font") == "Bangers"


def test_a_bubble_shaped_like_an_8_is_lettered_in_one_of_its_halves_not_on_the_join():
    # Two round halves joined by a narrow neck (Shanks's bubble in One Piece ch. 1 was lettered one letter a line on the neck).
    rows, columns = numpy.mgrid[0:200, 0:80]
    mask = (
        ((rows - 50) ** 2 + (columns - 40) ** 2 < 38**2)
        | ((rows - 150) ** 2 + (columns - 40) ** 2 < 40**2)
        | ((abs(columns - 40) < 8) & (rows > 80) & (rows < 120))
    )

    rectangles = translate.get_inside_rectangles(mask, (10, 10, 70, 190))

    # The bottom half is a little deeper, so the text goes there, at a readable size.
    left, top, right, bottom = max(
        rectangles,
        key=lambda rectangle: (
            (rectangle[2] - rectangle[0]) * (rectangle[3] - rectangle[1])
        ),
    )
    assert top > 110 and right - left > 40 and bottom - top > 40


def test_words_in_kanji_are_translated_however_big_but_sound_effects_logos_and_names_are_left_alone(
    monkeypatch,
):
    # Everything here is drawn big: the size alone would make each one a sound effect.
    monkeypatch.setattr(translate, "get_letter_size", lambda box, source: 500)
    monkeypatch.setattr(translate, "get_flat_color", lambda page_array, box: None)
    page = numpy.zeros((1000, 700, 3), dtype=numpy.uint8)
    in_bubble, on_art = 1, None

    # One Piece: big lettering in a bubble, and narration on the art of a small panel.
    assert not translate.is_left_alone(page, (0, 0, 10, 10), "“筋肉風船”!!!", in_bubble)
    assert not translate.is_left_alone(
        page, (0, 0, 10, 10), "武装色で皮膚を固めて...!!", on_art
    )
    # Sound effects, a short title or the author's name, and Dragon Tofu p. 8's line whose area leaks into a face (one kanji).
    assert translate.is_left_alone(page, (0, 0, 10, 10), "ウオオオオオ", in_bubble)
    assert translate.is_left_alone(page, (0, 0, 10, 10), "ドドーン!", on_art)
    assert translate.is_left_alone(page, (0, 0, 10, 10), "尾田栄一郎", on_art)
    assert translate.is_left_alone(
        page, (0, 0, 10, 10), "やっぱり彼なのね...", in_bubble
    )
    # Repeated kanji are a mark, and "!!" or "…" don't make a title a sentence.
    assert translate.is_left_alone(page, (0, 0, 10, 10), "死死死", in_bubble)
    assert translate.is_left_alone(page, (0, 0, 10, 10), "社長と酒と星!!", on_art)


def test_the_best_models_are_plamo_for_japanese_pages_into_english_and_page_readers_otherwise():
    assert (
        translate.get_best_models("english", japanese_pages=True)[0]
        == translate.PLAMO_8B
    )
    assert translate.PLAMO_2B in translate.get_best_models(
        "english", japanese_pages=True
    )
    # PLaMo reads Spanish, but it can't see the page to fix the reader's mistakes, so it's never picked for other pages.
    assert translate.get_best_models("english", japanese_pages=False) == [
        "translategemma:12b",
        "qwen3-vl:4b-instruct",
        "translategemma:4b",
    ]
    # Into other languages, PLaMo was never tested.
    assert translate.PLAMO_8B not in translate.get_best_models(
        "french", japanese_pages=True
    )


def test_on_an_8_gb_computer_the_8_gb_recommendation_comes_first(make_gui, monkeypatch):
    from panelyze.gui_classes import SettingsTranslate

    monkeypatch.setattr(SettingsTranslate, "list_installed_ollama_models", lambda: {})
    monkeypatch.setattr(SettingsTranslate, "get_ram_gb", lambda: 8)
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 8)
    monkeypatch.setattr(SettingsTranslate, "get_free_disk_gb", lambda: 50)
    gui = make_gui()
    options = gui.TranslateView.pick_input_output_directories_container.settings_container.model_dropdown.options
    keys = [option.key for option in options]

    assert keys[
        keys.index("heading-recommended") + 1 : keys.index("heading-other-models")
    ] == [
        translate.AUTOMATIC,
        translate.PLAMO_2B,
        "qwen3-vl:4b-instruct",
        translate.PLAMO_8B,
        "translategemma:12b",
    ]
    plamo_8b = options[keys.index(translate.PLAMO_8B)]
    assert (
        plamo_8b.disabled
        and plamo_8b.text
        == "PLaMo 3 Translate 8B (too big for this computer's 8 GB of RAM)"
    )
    # Automatic uses the 8 GB picks here, so there is no separate faster one.
    assert settings_view_hint(gui).startswith(
        "PLaMo 3 Translate 2B for Japanese pages, Qwen3-VL 4B for the rest."
    )
    # The other models that fit come first.
    assert keys[keys.index("heading-other-models") + 1] == "translategemma:4b"


def test_both_model_orders_list_every_suggested_model_once():
    # A model missing from an order would never be shown in the Model list.
    for order in (
        translate.MODEL_ORDER_JAPANESE_TO_ENGLISH,
        translate.MODEL_ORDER_OTHER_PAIRS,
    ):
        assert sorted(order) == sorted(translate.OLLAMA_MODELS)


def test_changing_the_language_switches_back_to_automatic(make_gui, monkeypatch):
    from panelyze.gui_classes import Nord, SettingsTranslate

    monkeypatch.setattr(SettingsTranslate, "list_installed_ollama_models", lambda: {})
    monkeypatch.setattr(SettingsTranslate, "get_ram_gb", lambda: 16)
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 16)
    monkeypatch.setattr(SettingsTranslate, "get_free_disk_gb", lambda: 50)
    gui = make_gui()
    settings = (
        gui.TranslateView.pick_input_output_directories_container.settings_container
    )
    settings.handle_model_picked(SimpleNamespace(data=translate.PLAMO_8B))

    # PLaMo knows Croatian, but was only tested into English: Automatic is used again.
    settings.handle_target_language_change(SimpleNamespace(data="croatian"))
    assert settings.model_dropdown.value == translate.AUTOMATIC
    # A model picked after that stays until the language changes again.
    settings.handle_model_picked(SimpleNamespace(data="qwen3-vl:4b-instruct"))
    settings.refresh_models()
    assert settings.model_dropdown.value == "qwen3-vl:4b-instruct"
    settings.handle_target_language_change(SimpleNamespace(data="german"))
    assert settings.model_dropdown.value == translate.AUTOMATIC
    # The faster Automatic picks again for each language, so it stays.
    settings.handle_model_picked(SimpleNamespace(data=translate.AUTOMATIC_FASTER))
    settings.handle_target_language_change(SimpleNamespace(data="french"))
    assert settings.model_dropdown.value == translate.AUTOMATIC_FASTER
    assert settings.model_dropdown.helper_text.startswith("Qwen3-VL 4B for every page.")
    settings.refresh_manage_models()
    selected = [
        control.value
        for control in get_all_controls(settings.manage_models_list)
        if getattr(control, "color", None) == Nord.ACCENT
        and isinstance(control.value, str)
    ]
    assert selected == ["Qwen3-VL 4B · 3.30 GB on disk"]
    # Picked, it keeps its name even where it's no longer offered (here the RAM now reads 8 GB, so both Automatics pick the same).
    monkeypatch.setattr(translate, "get_ram_gb", lambda: 8)
    settings.refresh_models()
    faster = next(
        option
        for option in settings.model_dropdown.options
        if option.key == translate.AUTOMATIC_FASTER
    )
    assert faster.text == "Automatic (fast, 8 GB RAM)"
    best = next(
        option
        for option in settings.model_dropdown.options
        if option.key == translate.AUTOMATIC
    )
    assert best.text == "Automatic (best quality, 8 GB RAM)"
    # A cloud translator's model doesn't depend on the language, so it's kept.
    settings.page.client_storage.set(
        "translate_models", {"claude": "claude-sonnet-5-5"}
    )
    settings.handle_target_language_change(SimpleNamespace(data="english"))
    assert settings.page.client_storage.get("translate_models") == {
        "claude": "claude-sonnet-5-5"
    }


def test_the_to_list_is_in_alphabetical_order():
    assert list(translate.TARGET_LANGUAGES.values()) == sorted(
        translate.TARGET_LANGUAGES.values()
    )
    assert "japanese" not in translate.TARGET_LANGUAGES


def test_a_page_that_cant_be_translated_is_kept_as_it_was_and_the_chapter_goes_on(
    monkeypatch, tmp_path
):
    from panelyze import magi

    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: None)
    monkeypatch.setattr(magi, "get_magi", lambda: FakeMagi([[160.2, 200, 200, 260]]))
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [["おはよう"] for _ in pages]
    )
    answers = []

    def fake_llm(settings, system_prompt, request_text, image, schema):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer)

    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    fine = {"lines": {"1": "Morning."}, "new_glossary": []}
    input_folder = str(tmp_path / "in" / "Ch 1")
    names = make_chapter(input_folder, page_count=4)

    # Page 2 gets stuck: it's kept as it was, and the others are translated.
    answers[:] = [
        fine,
        RuntimeError("TranslateGemma 12B kept repeating itself on this page."),
        fine,
        fine,
    ]
    output_folder = str(tmp_path / "out" / "Ch 1")
    assert translate.translate_chapter(
        input_folder, names, output_folder, SETTINGS
    ) == ["01.png"]
    assert numpy.array_equal(
        numpy.asarray(Image.open(os.path.join(output_folder, "01.png"))),
        numpy.asarray(Image.open(os.path.join(input_folder, "01.png"))),
    )
    # It isn't saved in translation.json, so translating again retries it.
    with open(
        os.path.join(output_folder, "translation.json"), encoding="utf-8"
    ) as file:
        assert [page["file"] for page in json.load(file)["pages"]] == [
            "00.png",
            "02.png",
            "03.png",
        ]
    # Nor is an earlier run's translation of a page skipped now (its text was read differently, so it wasn't reused).
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [["こんにちは"] for _ in pages]
    )
    answers[:] = [RuntimeError("not valid"), fine, fine, fine]
    assert translate.translate_chapter(
        input_folder, names, output_folder, SETTINGS
    ) == ["00.png"]
    with open(
        os.path.join(output_folder, "translation.json"), encoding="utf-8"
    ) as file:
        assert [page["file"] for page in json.load(file)["pages"]] == [
            "01.png",
            "02.png",
            "03.png",
        ]
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [["おはよう"] for _ in pages]
    )

    # The translator can't be used any more (the daily limit): the job stops at once.
    answers[:] = [
        translate.TranslatorUnavailable("Gemini says you've reached your usage limit")
    ]
    with pytest.raises(translate.TranslatorUnavailable):
        translate.translate_chapter(
            input_folder, names, str(tmp_path / "out" / "Ch 2"), SETTINGS
        )
    # Several pages in a row failing means something bigger is wrong: the job stops too.
    answers[:] = [RuntimeError("not valid")] * translate.MAX_FAILED_PAGES_IN_A_ROW
    with pytest.raises(RuntimeError, match="not valid"):
        translate.translate_chapter(
            input_folder, names, str(tmp_path / "out" / "Ch 3"), SETTINGS
        )
    # But not when a page in between was translated.
    answers[:] = [
        RuntimeError("not valid"),
        RuntimeError("not valid"),
        fine,
        RuntimeError("not valid"),
    ]
    assert translate.translate_chapter(
        input_folder, names, str(tmp_path / "out" / "Ch 4"), SETTINGS
    ) == ["00.png", "01.png", "03.png"]


@pytest.mark.parametrize(
    "error",
    [
        __import__("requests").ConnectionError("Ollama isn't running"),
        __import__("requests").ConnectTimeout("no connection"),
        ConnectionResetError("closed"),
        type("APITimeoutError", (type("APIConnectionError", (Exception,), {}),), {})(
            "timed out"
        ),
        type("AuthenticationError", (Exception,), {})("wrong API key"),
        type("PermissionDeniedError", (Exception,), {})("no access"),
        type("NotFoundError", (Exception,), {})("no such model"),
    ],
)
def test_the_job_stops_at_once_when_the_translator_cant_be_reached(
    monkeypatch, tmp_path, error
):
    from panelyze import magi

    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: None)
    monkeypatch.setattr(magi, "get_magi", lambda: FakeMagi([[160.2, 200, 200, 260]]))
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [["おはよう"] for _ in pages]
    )
    answers = [{"lines": {"1": ""}, "new_glossary": []}, error]

    def fake_llm(settings, system_prompt, request_text, image, schema):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer)

    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    input_folder = str(tmp_path / "in" / "Ch 1")
    names = make_chapter(input_folder, page_count=2)

    # The first answer leaves the bubble empty, so it's asked again, and that fails: on the first ask or the second, the job stops.
    with pytest.raises(type(error)):
        translate.translate_chapter(
            input_folder, names, str(tmp_path / "out"), SETTINGS
        )
    answers[:] = [error]
    with pytest.raises(type(error)):
        translate.translate_chapter(
            input_folder, names, str(tmp_path / "out 2"), SETTINGS
        )


def test_a_slow_or_failed_answer_only_skips_its_page():
    import requests

    # Ollama's 10-minute wait ran out, or it answered with an error: the next page may work.
    assert not translate.is_translator_gone(requests.ReadTimeout("read timed out"))
    assert not translate.is_translator_gone(requests.HTTPError("500 Server Error"))
    assert not translate.is_translator_gone(FileNotFoundError("no such file"))


def test_a_failed_second_ask_for_an_empty_bubble_keeps_the_first_answer(
    monkeypatch, tmp_path
):
    from panelyze import magi

    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: None)
    monkeypatch.setattr(magi, "get_magi", lambda: FakeMagi([[160.2, 200, 200, 260]]))
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [["おはよう"] for _ in pages]
    )
    answers = [{"lines": {"1": ""}, "new_glossary": []}, ValueError("not valid JSON")]

    def fake_llm(settings, system_prompt, request_text, image, schema):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer)

    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    input_folder = str(tmp_path / "in" / "Ch 1")
    names = make_chapter(input_folder, page_count=1)

    assert (
        translate.translate_chapter(
            input_folder, names, str(tmp_path / "out"), SETTINGS
        )
        == []
    )
    assert answers == []


def test_the_finished_line_says_which_pages_were_kept_as_they_were():
    from panelyze.gui_classes.TranslateView import TranslateView

    # A stand-in for the tab, with only what "get_finished_text" uses.
    view = cast(
        Any,
        SimpleNamespace(
            finished_text=TranslateView.finished_text,
            skipped_pages=["Ch 21/12.png"],
            kept_chapters=[],
        ),
    )
    assert (
        TranslateView.get_finished_text(view, 1)
        == "Translation finished, but 1 page couldn't be translated and was kept as it was (Ch 21/12.png): Translate again to retry them. The reason is in the Log."
    )
    view.skipped_pages = []
    assert TranslateView.get_finished_text(view, 1) == "Translation finished!"

    # With a cloud translator, the whole job's tokens and estimated cost.
    translate.count_tokens("claude", "claude-sonnet-5-5", 120_000, 5_000)
    assert TranslateView.get_finished_text(view, 1) == (
        "Translation finished! Used 125,000 tokens (120,000 sent, 5,000 answered), about $0.29"
        " (an estimate: your account's usage page has the exact amount)."
    )
    view.skipped_pages = ["Ch 21/12.png"]
    assert TranslateView.get_finished_text(view, 1).endswith(
        "The reason is in the Log. Used 125,000 tokens (120,000 sent, 5,000 answered), about $0.29"
        " (an estimate: your account's usage page has the exact amount)."
    )


def test_the_tokens_and_cost_are_added_up_from_each_answer():
    # Claude Sonnet: $2 sent, $10 answered per million tokens.
    translate.count_tokens("claude", "claude-sonnet-5-5", 4_000, 200)
    translate.count_tokens("claude", "claude-sonnet-5-5", 4_400, 300)
    assert (
        translate.get_usage_text()
        == "8,900 tokens (8,400 sent, 500 answered), about $0.02"
    )

    translate.reset_cloud_usage()
    assert translate.get_usage_text() == ""
    translate.count_tokens("gemini", "gemini-3.8-flash", 1_900, 150)
    assert (
        translate.get_usage_text()
        == "2,050 tokens (1,900 sent, 150 answered), under $0.01 (free on Gemini's free tier)"
    )

    # A model whose price isn't known: its tokens, without a made-up price.
    translate.reset_cloud_usage()
    translate.count_tokens("chatgpt", "gpt-6.2-sol", 3_000, 400)
    assert (
        translate.get_usage_text()
        == "3,400 tokens (3,000 sent, 400 answered), at a price Panelyze doesn't know for this model"
    )


def test_gemini_costs_twice_as_much_from_2027():
    import datetime

    assert translate.get_price("gemini-3.8-flash", datetime.date(2026, 12, 31)) == (
        0.75,
        3.75,
    )
    assert translate.get_price("gemini-3.8-flash", datetime.date(2027, 1, 1)) == (
        1.5,
        7.5,
    )
    assert translate.get_price("claude-sonnet-5-5", datetime.date(2027, 6, 1)) == (
        2,
        10,
    )
    assert translate.get_price("some-new-model") is None
    # A dated name is the same model; a longer name is another one.
    assert translate.get_price("claude-opus-5-5-20261001") == (4, 20)
    assert translate.get_price("gpt-6-sol-mini") is None


def test_each_cloud_answer_counts_its_tokens_with_the_thinking(monkeypatch):
    import anthropic
    import openai

    class FakeClaude:
        def __init__(self, api_key, max_retries):
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            return SimpleNamespace(
                stop_reason="end_turn",
                model="claude-sonnet-5-5",
                usage=SimpleNamespace(
                    input_tokens=4_000,
                    cache_read_input_tokens=400,
                    cache_creation_input_tokens=None,
                    output_tokens=250,
                ),
                content=[SimpleNamespace(type="text", text="{}")],
            )

    class FakeOpenAI:
        def __init__(self, api_key, base_url, max_retries):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            # Gemini leaves its thinking out of "completion_tokens", but not out of the total.
            return SimpleNamespace(
                usage=SimpleNamespace(
                    prompt_tokens=1_900, completion_tokens=150, total_tokens=2_900
                ),
                choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))],
            )

    monkeypatch.setattr(anthropic, "Anthropic", FakeClaude)
    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)

    translate.ask_claude("claude-sonnet-5-5", "key", "system", "request", None, {})
    assert (translate.cloud_usage["sent"], translate.cloud_usage["answered"]) == (
        4_400,
        250,
    )
    translate.ask_openai_compatible(
        "gemini", "gemini-3.8-flash", "key", "system", "request", None, {}
    )
    assert (translate.cloud_usage["sent"], translate.cloud_usage["answered"]) == (
        6_300,
        1_250,
    )

    # Opus answered a page Sonnet declined, with a date in its name: Opus's price ($4 / $20).
    translate.reset_cloud_usage()
    monkeypatch.setattr(
        FakeClaude,
        "create",
        lambda self, **kwargs: SimpleNamespace(
            stop_reason="end_turn",
            model="claude-opus-5-5-20261001",
            usage=SimpleNamespace(input_tokens=1_000_000, output_tokens=0),
            content=[SimpleNamespace(type="text", text="{}")],
        ),
    )
    translate.ask_claude("claude-sonnet-5-5", "key", "system", "request", None, {})
    assert translate.cloud_usage["cost"] == 4

    # An answer without counts is used all the same, and counts nothing.
    translate.reset_cloud_usage()
    monkeypatch.setattr(
        FakeOpenAI,
        "create",
        lambda self, **kwargs: SimpleNamespace(
            usage=None,
            choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))],
        ),
    )
    assert (
        translate.ask_openai_compatible(
            "chatgpt", "gpt-6-sol", "key", "system", "request", None, {}
        )
        == "{}"
    )
    assert translate.get_usage_text() == ""


def test_the_status_line_shows_the_tokens_and_cost_so_far_after_every_page(
    monkeypatch, tmp_path
):
    reported = []
    asked = []

    def fake_llm(settings, system_prompt, request_text, image, schema):
        # Each answer is paid for as it comes, even one that can't be used.
        translate.count_tokens("claude", "claude-sonnet-5-5", 5_000, 300)
        asked.append(request_text)
        if len(asked) == 1:
            raise RuntimeError("the answer was cut off")
        return json.dumps({"lines": {"1": "Morning."}, "new_glossary": []})

    monkeypatch.setattr(translate, "get_ollama_gpu_share", lambda model: None)
    from panelyze import magi

    monkeypatch.setattr(magi, "get_magi", lambda: FakeMagi([[160.2, 200, 200, 260]]))
    monkeypatch.setattr(
        translate, "read_japanese", lambda pages, boxes: [["おはよう"] for _ in pages]
    )
    monkeypatch.setattr(translate, "ask_llm", fake_llm)
    input_folder = str(tmp_path / "in" / "Tofu" / "Ch 1")
    names = make_chapter(input_folder)
    skipped = translate.translate_chapter(
        input_folder,
        names,
        str(tmp_path / "out" / "Tofu" / "Ch 1"),
        {**SETTINGS, "engine": "claude", "model": "claude-sonnet-5-5"},
        report_progress=lambda **fields: reported.append(fields),
    )

    so_far = [fields for fields in reported if "so far" in fields.get("detail", "")]
    assert [fields["pages_done"] for fields in so_far] == list(range(1, len(names) + 1))
    # The first page failed and was kept as it was, but its tokens were paid for.
    assert skipped == names[:1]
    assert so_far[0]["detail"] == (
        "Translating with claude-sonnet-5-5 · so far 5,300 tokens (5,000 sent, 300 answered), about $0.01"
    )
    assert so_far[-1]["detail"].startswith(
        f"Translating with claude-sonnet-5-5 · so far {5_300 * len(asked):,} tokens"
    )


def test_ollama_shows_no_tokens_or_cost(monkeypatch, tmp_path):
    reported = []
    answers = [{"lines": {"1": "Morning."}, "new_glossary": []} for _ in range(10)]
    run_translate_chapter(
        monkeypatch,
        tmp_path,
        "Ch 1",
        answers,
        report_progress=lambda **fields: reported.append(fields),
    )
    assert reported and not any(
        "so far" in str(fields.get("detail", "")) for fields in reported
    )


def test_hayai_reads_on_the_processor_if_the_graphics_card_fails(monkeypatch, capsys):
    import contextlib
    import torch

    monkeypatch.setattr(torch.cuda, "device", lambda gpu: contextlib.nullcontext())

    class FakeHayai:
        def __init__(self, device):
            self.device = torch.device(device)

        def to(self, device):
            return FakeHayai(device)

        def ocr(self, crops, *args, **kwargs):
            if self.device.type == "cuda":
                raise RuntimeError("HIP out of memory")
            return ["おはよう"] * len(crops)

    monkeypatch.setattr(translate, "_hayai", (FakeHayai("cuda:1"), None))
    assert translate.read_japanese(
        [Image.new("RGB", (100, 100), "white")], [[(10, 10, 50, 50)]]
    ) == [["おはよう"]]
    # It stays on the processor from then on.
    assert translate._hayai and translate._hayai[0].device.type == "cpu"
    assert "Reading on the CPU instead" in capsys.readouterr().out


# Kept before conftest.py swaps it for a fake in every test.
REAL_LIST_INSTALLED_OLLAMA_MODELS = translate.list_installed_ollama_models


def test_ollama_not_running_is_remembered_for_a_second(monkeypatch):
    import requests

    asked = []

    def refused(url, timeout):
        asked.append(url)
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(requests, "get", refused)
    now = [1000.0]
    monkeypatch.setattr(translate.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(translate, "ollama_not_running_until", 0.0)

    # Picking Ollama in Translate asks 7 times; only the first waits for Ollama.
    for _ in range(7):
        assert REAL_LIST_INSTALLED_OLLAMA_MODELS() is None
    assert len(asked) == 1

    now[0] += 1.1
    assert REAL_LIST_INSTALLED_OLLAMA_MODELS() is None
    assert len(asked) == 2

    # Once Ollama answers (just started), it's asked again at once.
    from panelyze import ollama_gpu

    monkeypatch.setattr(
        requests,
        "get",
        lambda url, timeout: SimpleNamespace(
            ok=True, json=lambda: {"models": [{"name": "plamo", "size": 5e9}]}
        ),
    )
    assert ollama_gpu.is_ollama_answering()
    assert REAL_LIST_INSTALLED_OLLAMA_MODELS() == {"plamo": 5.0}


def test_translate_s_models_are_unloaded_when_a_translation_ends(make_gui, monkeypatch):
    # Ollama would keep a model in memory (up to 13 GB) for 5 minutes after the last page: it's freed as soon as the job ends, finished or not.
    from panelyze.gui_classes import TranslateView as translate_view_module
    from panelyze.gui_classes.JobView import JobView

    gui = make_gui()
    view = gui.TranslateView
    unloaded = []
    monkeypatch.setattr(translate_view_module, "unload_ollama_models", unloaded.append)
    # Hayai OCR and LaMa are freed after every job, whichever translator it used.
    freed = []
    monkeypatch.setattr(
        translate_view_module, "free_translate_models", lambda: freed.append(True)
    )

    def fake_job(self, input_directory, output_directory, only_folders=()):
        # Freed after each job, not before.
        freed_before_each_job.append(len(freed))
        self.settings = {**SETTINGS, "engine": next(engines)}
        return False

    monkeypatch.setattr(JobView, "start_job", fake_job)
    engines = iter(("ollama", "claude"))
    freed_before_each_job = []
    view.start_job("in", "out")
    view.start_job("in", "out")

    assert unloaded == [["qwen3-vl:8b-instruct"]]
    assert len(freed) == 2
    assert freed_before_each_job == [0, 1]


def test_hayai_and_lama_are_freed_after_a_translation(monkeypatch):
    moved = []
    hayai = SimpleNamespace(to=moved.append)
    monkeypatch.setattr(translate, "_hayai", (hayai, "processor"))
    monkeypatch.setattr(translate, "_lama", "lama")

    translate.free_translate_models()

    assert translate._hayai is None
    assert translate._lama is None
    # Off the graphics card first, or its memory stays taken there.
    assert moved == ["cpu"]


def test_unloading_stops_at_once_when_ollama_isn_t_running(monkeypatch):
    import requests

    posts = []

    def fake_post(url, json, timeout):
        posts.append(json["model"])
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(requests, "post", fake_post)

    translate.unload_ollama_models(["a", "b"])

    assert posts == ["a"]


def test_unloading_asks_ollama_to_free_each_model_even_if_one_fails(
    monkeypatch,
):
    import requests

    posts = []

    def fake_post(url, json, timeout):
        posts.append((url, json))
        if json["model"] == "a":
            raise requests.ReadTimeout("Ollama answered too slowly")

    monkeypatch.setattr(requests, "post", fake_post)

    translate.unload_ollama_models(["a", "b"])

    assert posts == [
        (f"{translate.OLLAMA_URL}/api/generate", {"model": "a", "keep_alive": 0}),
        (f"{translate.OLLAMA_URL}/api/generate", {"model": "b", "keep_alive": 0}),
    ]


@pytest.mark.parametrize(
    "ram_gb, expected",
    [
        # Too little for most free models: the cloud translators are suggested.
        (
            4,
            "4 GB of RAM, so the free models may not run. Gemini (which has a free tier), ChatGPT or Claude can translate instead",
        ),
        # An 8 GB computer reports a bit less: it's still 8 GB, enough for the 8 GB models.
        (7.8, "8 GB of RAM, so it may be slow."),
        (12, "12 GB of RAM, so it may be slow."),
        (32, ""),
    ],
)
def test_a_computer_with_little_ram_is_told_about_the_cloud_translators(
    make_gui, monkeypatch, ram_gb, expected
):
    from panelyze.gui_classes import SettingsTranslate

    monkeypatch.setattr(SettingsTranslate, "get_ram_gb", lambda: ram_gb)
    settings = make_gui().TranslateView.pick_input_output_directories_container.settings_container

    description = settings.get_engine_descriptions()["ollama"]
    assert expected in description and bool(description) is bool(expected)
