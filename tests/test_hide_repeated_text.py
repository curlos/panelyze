"""
Spec 64: "Hide repeated text" (each dialogue line stays in the first image read that shows it whole, and is blanked out in every other image it reaches into) and "Keep speech bubbles with their speaker".
"""

import json
import os

import numpy
from PIL import Image, ImageDraw

from panelyze.magi import (
    Magi,
    get_dialogue_for_each_panel,
    get_hidden_texts,
    get_page_with_texts_blanked,
    get_share_inside,
    get_text_home,
    show_lost_content,
)

# Like Shachou Vol. 3 Ch. 17 page 00 with "Show full characters" on: the top panel (1), the woman whole in a tall image (2) and a smaller panel below (3).
TOP = [0, 0, 600, 600]
WOMAN = [550, 0, 900, 1500]
BELOW = [0, 900, 900, 1200]
PANELS = [TOP, WOMAN, BELOW]
# "IF I MAY SAY SO…": whole in the top panel, its right end cut in the woman's image.
IF_I_MAY = [400, 300, 580, 500]
# "YES, WITHOUT HIM…": whole in the woman's image and in the panel below.
YES_WITHOUT_HIM = [600, 950, 700, 1100]
# Cut in two images, whole in none.
CUT_EVERYWHERE = [500, 550, 700, 650]
# Only in the panel below.
ONLY_BELOW = [100, 950, 200, 1100]


def test_a_line_cut_at_an_images_edge_is_hidden_there():
    hidden = get_hidden_texts(PANELS, [IF_I_MAY])
    assert hidden == [[], [IF_I_MAY], []]


def test_a_line_whole_in_two_images_stays_in_the_first_one_read():
    hidden = get_hidden_texts(PANELS, [YES_WITHOUT_HIM])
    assert hidden == [[], [], [YES_WITHOUT_HIM]]
    # Ouran ch. 2 page 34: "I don't mind…" is whole in the panel of the question and in a smaller one read later. It stays where it's read right after the question, even if Magi says its speaker is in the later one (only a bubble its speaker's panel grew for goes with its speaker).
    question, later = [227, 0, 512, 705], [228, 625, 394, 1100]
    line = [292, 626, 359, 664]
    assert get_hidden_texts([question, later], [line]) == [[], [line]]


def test_a_line_stays_in_its_own_panel_rather_than_a_full_characters_image():
    # Shachou Vol. 3 Ch. 17 page 13: the woman's tall image (2) is smaller than the wide panel (3) that holds her line.
    narrow = [0, 0, 200, 1000]
    wide = [0, 500, 1000, 1000]
    line = [50, 600, 150, 700]
    assert get_hidden_texts([narrow, wide], [line]) == [[], [line]]
    assert get_hidden_texts([narrow, wide], [line], [True, False]) == [[line], []]
    # Shown whole only in her image, it stays there.
    assert get_hidden_texts([narrow, [500, 0, 1000, 400]], [line], [True, False]) == [
        [],
        [],
    ]


def test_a_line_whole_in_no_image_and_a_line_in_one_image_are_never_hidden():
    assert get_hidden_texts(PANELS, [CUT_EVERYWHERE, ONLY_BELOW]) == [[], [], []]


def test_the_voice_reads_a_line_in_the_image_that_keeps_it():
    page_result = {
        "texts": [IF_I_MAY, YES_WITHOUT_HIM, ONLY_BELOW],
        "ocr": ["If I may", "Yes, without him", "Only below"],
        "is_essential_text": [True, True, True],
    }
    # Today's rule: the image it overlaps the most, the first one on a tie (the woman's).
    assert get_dialogue_for_each_panel(page_result, PANELS) == [
        ["If I may"],
        ["Yes, without him"],
        ["Only below"],
    ]
    assert get_dialogue_for_each_panel(page_result, PANELS, True) == [
        ["If I may"],
        ["Yes, without him"],
        ["Only below"],
    ]


def get_page():
    """
    A white page with a speech bubble (black outline) holding 4 "letters", and a "line" of letters on gray art.
    """
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 20, 200, 140), outline="black", width=3)
    for x in (70, 90, 110, 130):
        draw.rectangle((x, 70, x + 8, 86), fill="black")
    for x in (260, 280, 300):
        draw.rectangle((x, 210, x + 8, 226), fill="black")
    page = numpy.asarray(image).copy()
    # Art: random screentone, not one flat color.
    art = numpy.random.default_rng(0).integers(0, 256, (130, 170, 1)).repeat(3, 2)
    page[160:290, 220:390] = numpy.where(page[160:290, 220:390] == 0, 0, art)
    return page


BUBBLE_TEXT = [66, 66, 142, 90]
ART_TEXT = [256, 206, 312, 230]


def test_a_line_in_a_bubble_is_erased_and_the_outline_stays():
    page = get_page()
    blanked, left = get_page_with_texts_blanked(
        page, [BUBBLE_TEXT], [BUBBLE_TEXT, ART_TEXT]
    )
    assert left == 0
    assert (blanked[66:90, 66:142] == 255).all()
    # The bubble's outline and the art are unchanged.
    assert (blanked[18:24, 100:120] == page[18:24, 100:120]).all()
    assert (blanked[160:300, 220:400] == page[160:300, 220:400]).all()
    # The page itself isn't changed.
    assert (page[70:86, 70:78] == 0).all()


def test_a_caption_box_drawn_tight_around_its_text_is_emptied():
    # Girls' Last Tour ch. 2 page 1: the box's border is a few pixels from the letters, on screentone.
    page = numpy.zeros((300, 300, 3), numpy.uint8)
    page[::2, ::2] = 255
    image = Image.fromarray(page)
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 100, 160, 140), fill="white", outline="black", width=3)
    for x in (108, 124, 140):
        draw.rectangle((x, 110, x + 8, 128), fill="black")
    page = numpy.asarray(image)
    blanked, left = get_page_with_texts_blanked(page, [[106, 108, 150, 130]], [])
    assert left == 0
    assert (blanked[106:132, 106:152] == 255).all()
    # The border and the screentone around it stay.
    assert (blanked[98:104, 98:164] == page[98:104, 98:164]).all()


def test_a_line_on_the_art_is_left_as_it_is():
    page = get_page()
    blanked, left = get_page_with_texts_blanked(page, [ART_TEXT], [ART_TEXT])
    assert left == 1
    assert (blanked == page).all()


def save_panels(tmp_path, hide, is_dialogue=True):
    magi = Magi()
    magi.hide_repeated_text = hide
    # The bubble is whole in image 1 and cut by image 2's left edge.
    magi.save_cropped_panels(
        get_page(),
        {
            "panels": [[0, 0, 220, 160], [100, 0, 400, 300]],
            "texts": [BUBBLE_TEXT],
            "is_essential_text": [is_dialogue],
        },
        str(tmp_path),
    )
    return [
        numpy.asarray(Image.open(tmp_path / f"panel_{n}.png").convert("RGB"))
        for n in (1, 2)
    ]


def test_save_cropped_panels_blanks_a_repeated_line_only_where_it_repeats(tmp_path):
    first, second = save_panels(tmp_path, hide=True)
    # Image 1 keeps its line; in image 2 (from x = 100) its cut end is erased.
    assert (first[70:86, 70:78] == 0).all()
    assert (second[66:90, 0:42] == 255).all()


def test_nothing_is_blanked_with_the_setting_off_or_for_a_sound_effect(tmp_path):
    for hide, is_dialogue in ((False, True), (True, False)):
        _, second = save_panels(tmp_path, hide, is_dialogue)
        assert (second[70:86, 30:38] == 0).all()


def test_a_line_sticking_out_of_the_page_is_read_where_it_is_kept():
    # The voice cuts the box to the page, as the hiding does: whole in both images, it's kept in the panel, not the full character's image (1). Uncut, it'd be whole in neither and go to the first one it overlaps.
    big, small = [0, 0, 600, 600], [0, 0, 300, 300]
    page_result = {
        "texts": [[50, -20, 150, 100]],
        "ocr": ["At the top"],
        "is_essential_text": [True],
    }
    page = numpy.zeros((1000, 1000, 3), numpy.uint8)
    assert get_hidden_texts([big, small], [[50, 0, 150, 100]], [True, False]) == [
        [[50, 0, 150, 100]],
        [],
    ]
    assert get_dialogue_for_each_panel(
        page_result, [big, small], True, [True, False], page=page
    ) == [[], ["At the top"]]


def test_a_kept_line_in_the_same_bubble_as_a_hidden_one_stays():
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 399, 299), fill=(90, 90, 90))
    draw.ellipse((20, 20, 380, 180), fill="white", outline="black", width=3)
    for x in (70, 90, 110, 250, 270, 290):
        draw.rectangle((x, 90, x + 8, 106), fill="black")
    page = numpy.asarray(image)
    hidden_line, kept_line = [66, 86, 122, 110], [246, 86, 302, 110]
    blanked, _ = get_page_with_texts_blanked(
        page, [hidden_line], [hidden_line, kept_line]
    )
    assert (blanked[86:110, 66:122] == 255).all()
    assert (blanked[80:120, 230:320] == page[80:120, 230:320]).all()


def test_a_panel_that_cant_be_cut_keeps_the_others_in_line():
    magi = Magi()
    magi.hide_repeated_text = True
    hidden = magi.get_hidden_texts_for_page(
        get_page(),
        {
            # The second is outside the 400 x 300 page.
            "panels": [[0, 0, 220, 160], [500, 400, 600, 500], [100, 0, 400, 300]],
            "texts": [BUBBLE_TEXT],
            "is_essential_text": [True],
        },
    )
    assert hidden == [[], [], [BUBBLE_TEXT]]


def test_with_the_setting_off_the_image_is_the_page_as_it_is(tmp_path):
    _, second = save_panels(tmp_path, hide=False)
    assert (second == get_page()[0:300, 100:400]).all()


def test_a_line_on_light_screentone_is_left_as_it_is():
    # Shachou ch. 4 page 2: "READ 7:22" on a phone screen's light screentone. Its white is one light area, so it looks like a bubble, but erasing "letters" there wipes the tone's dots far around the line.
    page = numpy.full((400, 400, 3), 90, numpy.uint8)
    page[100:250, 100:250] = 255
    page[100:250:4, 100:250:4] = 0
    page[160:176, 160:200:12] = 0
    line = [158, 158, 202, 178]
    blanked, left = get_page_with_texts_blanked(page, [line], [line])
    assert left == 1
    assert (blanked == page).all()


# Like Shachou ch. 19 page 5's bottom row: Ishizumi's panel on the right, the boss's on the left. Her "Oddly enough…" is whole in his panel and cut by hers, its tail pointing at her.
BOSS_PANEL, ISHIZUMI_PANEL = [0, 500, 400, 900], [340, 500, 1000, 900]
BOSS, ODDLY_ENOUGH, TAIL = (
    [20, 520, 380, 880],
    [350, 600, 500, 680],
    [360, 680, 390, 710],
)


def get_bottom_row(
    speaker=BOSS,
    tail=TAIL,
    bubbles_with_speaker=True,
    texts=(),
    boss_panel=BOSS_PANEL,
    full_characters=False,
):
    """
    "texts" come before her line, with no speaker.
    """
    page = numpy.zeros((1000, 1000, 3), numpy.uint8)
    return show_lost_content(
        {
            "panels": [ISHIZUMI_PANEL, boss_panel],
            "texts": [*texts, ODDLY_ENOUGH],
            "is_essential_text": [True] * (len(texts) + 1),
            "speakers": [None] * len(texts) + [speaker],
            "tails": [None] * len(texts) + [tail],
            "characters": [BOSS],
        },
        page,
        full_characters=full_characters,
        bubbles_with_speaker=bubbles_with_speaker,
    )[0]


def test_a_bubble_grows_its_speakers_panel_and_stays_there():
    # A text off the page, before hers, doesn't change whose line is whose.
    for texts in ([], [[1005, 10, 1040, 50]]):
        result = get_bottom_row(texts=texts)

        # 12 px of space after the words ("TEXT_MARGIN"), so they don't touch the edge.
        assert result["panels"] == [ISHIZUMI_PANEL, [0, 500, 512, 900]]
        # Whole in both now; it's read with the boss, and blanked in Ishizumi's panel.
        assert get_hidden_texts(
            result["panels"], [ODDLY_ENOUGH], None, result["speaker_lines"]
        ) == [[ODDLY_ENOUGH], []]


def test_a_bubble_already_whole_in_a_panel_with_its_speaker_moves_nowhere():
    # Like Sasayaku You ni Koi wo Utau ch. 57 page 1: the tall first panel cuts the line, and the last one shows it whole with its speaker.
    tall, last = [400, 0, 1000, 1000], [0, 600, 700, 1000]
    speaker, tail, line = (
        [450, 650, 650, 990],
        [410, 700, 440, 720],
        [380, 640, 440, 690],
    )

    result = show_lost_content(
        {
            "panels": [tall, last],
            "texts": [line],
            "is_essential_text": [True],
            "speakers": [speaker],
            "tails": [tail],
        },
        numpy.zeros((1000, 1000, 3), numpy.uint8),
        bubbles_with_speaker=True,
    )[0]

    assert result["panels"] == [tall, last]
    assert result["speaker_lines"] == []


def test_the_voice_reads_a_bubble_where_its_speakers_panel_shows_it():
    result = get_bottom_row()
    # What Magi's full model gives: no speakers, and slightly different boxes.
    read = {
        "texts": [[352, 598, 503, 683]],
        "ocr": ["Oddly enough..."],
        "is_essential_text": [True],
    }

    assert get_dialogue_for_each_panel(
        read, result["panels"], True, line_panels=result["speaker_lines"]
    ) == [[], ["Oddly enough..."]]


def test_a_speakers_panel_with_no_room_for_space_grows_to_the_words():
    # 12 px more would cut the line beside hers.
    beside = [505, 600, 560, 680]
    result = get_bottom_row(texts=[beside])

    assert result["panels"] == [ISHIZUMI_PANEL, [0, 500, 500, 900]]


def test_a_speakers_panel_doesnt_grow_over_another_panels_line():
    # The boss's panel, read first here, would show Ishizumi's own line whole too, and it would be read there.
    his = [420, 720, 480, 760]
    page = numpy.zeros((1000, 1000, 3), numpy.uint8)
    page_result = {
        "panels": [BOSS_PANEL, ISHIZUMI_PANEL],
        "texts": [his, ODDLY_ENOUGH],
        "is_essential_text": [True, True],
        "speakers": [None, BOSS],
        "tails": [None, TAIL],
    }

    result = show_lost_content(page_result, page, "ltr", bubbles_with_speaker=True)[0]

    assert result["panels"] == [BOSS_PANEL, ISHIZUMI_PANEL]
    assert result["speaker_lines"] == []


def test_with_every_setting_on_each_line_is_kept_in_one_image():
    result = get_bottom_row(
        texts=[[700, 600, 800, 680]],
        boss_panel=[60, 500, 400, 900],
        full_characters=True,
    )
    lines = [[700, 600, 800, 680], ODDLY_ENOUGH]

    hidden = get_hidden_texts(
        result["panels"],
        lines,
        result["full_character_panels"],
        result["speaker_lines"],
    )

    for line in lines:
        kept = [
            panel
            for panel, hidden_here in zip(result["panels"], hidden)
            if get_share_inside(line, panel) > 0 and line not in hidden_here
        ]
        assert len(kept) == 1 and get_share_inside(line, kept[0]) == 1


def test_the_same_words_in_a_short_and_a_long_box_are_never_erased_everywhere():
    # Each box has its own home; erasing one would erase the other's words.
    first, second = [0, 0, 330, 300], [180, 0, 600, 300]
    short, long = [216, 106, 290, 160], [216, 106, 374, 160]

    assert get_hidden_texts([first, second], [short, long]) == [[], []]


def test_with_keep_bubbles_with_their_speaker_off_the_bubble_stays_where_it_is_first_read():
    result = get_bottom_row(bubbles_with_speaker=False)

    assert result["panels"] == [ISHIZUMI_PANEL, BOSS_PANEL]
    assert result["speaker_lines"] == []
    assert get_hidden_texts(result["panels"], [ODDLY_ENOUGH]) == [[], [ODDLY_ENOUGH]]


def test_a_bubble_without_both_speaker_and_tail_stays_where_it_is():
    assert get_bottom_row(tail=None)["panels"] == [ISHIZUMI_PANEL, BOSS_PANEL]
    assert get_bottom_row(speaker=None)["panels"] == [ISHIZUMI_PANEL, BOSS_PANEL]


def test_with_hide_repeated_text_off_the_voice_still_follows_the_other_settings():
    result = get_bottom_row()
    read = {"texts": [ODDLY_ENOUGH], "ocr": ["Oddly"], "is_essential_text": [True]}

    assert get_dialogue_for_each_panel(
        read, result["panels"], False, line_panels=result["speaker_lines"]
    ) == [[], ["Oddly"]]
    # With every setting off, as before: the panel it overlaps the most.
    assert get_dialogue_for_each_panel(read, result["panels"], False) == [
        ["Oddly"],
        [],
    ]


def test_the_pipelines_text_file_reads_each_line_in_the_image_that_shows_it(
    tmp_path, monkeypatch
):
    # The panels as "show_lost_content" left them, and the text Magi's full model read on the page.
    panels = get_bottom_row()
    read = {
        "texts": [[352, 598, 503, 683]],
        "ocr": ["Oddly enough..."],
        "is_essential_text": [True],
    }
    magi = Magi()
    magi.hide_repeated_text = True
    monkeypatch.setattr(magi, "get_per_page_results", lambda pages: [read])
    page = numpy.zeros((1000, 1000, 3), numpy.uint8)

    magi.save_panel_text([page], [panels], str(tmp_path), "rtl")

    saved = [name for name in os.listdir(tmp_path) if name.endswith(".json")]
    with open(tmp_path / saved[0], encoding="utf-8") as file:
        assert json.load(file) == [[], ["Oddly enough..."]]


def test_the_voice_reads_a_line_where_the_panels_own_box_keeps_it():
    # The full model's box sticks out of the small image; the panels model's box, which decides what's erased, is whole in it.
    small, big = [0, 0, 500, 500], [0, 0, 1000, 1000]
    panels_box, read_box = [400, 100, 495, 200], [400, 100, 520, 200]
    read = {"texts": [read_box], "ocr": ["Hi"], "is_essential_text": [True]}

    assert get_hidden_texts([small, big], [panels_box]) == [[], [panels_box]]
    assert get_dialogue_for_each_panel(
        read, [small, big], True, panel_lines=[panels_box]
    ) == [["Hi"], []]


def test_a_kept_line_follows_its_panel_after_it_grows_again():
    # The newest box given for a line wins, and an image a character's own image can be its panel too.
    line = [700, 100, 800, 200]
    first, grown_over, regrown = (
        [600, 0, 1000, 500],
        [0, 0, 1000, 600],
        [200, 0, 1000, 1000],
    )
    panels = [grown_over, regrown]

    assert get_text_home(line, panels, None, [(line, first), (line, regrown)]) == 1
    assert get_text_home(line, panels, [False, True], [(line, regrown)]) == 1
