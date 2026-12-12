import numpy
import pytest

from panelyze.magi import (
    bring_back_lost_panels,
    get_gray_page,
    get_grown_panels,
    get_line_panels,
    get_share_inside,
    get_text_home,
    get_text_problems,
    show_lost_content,
)
from magi_model.utils import sort_panels

# Shachou to Sake to Hoshi ch. 1 page 04 (1127 x 1600), as Magi's fast model sees it (spec 49).
# The 3 panels Magi keeps: the top row, the bottom panel and the middle left.
KEPT = [[85, 93, 938, 453], [88, 992, 1019, 1505], [87, 472, 526, 967]]
# The ones it leaves out, best score first: the building (top right), the middle and bottom together (a panel found twice), and the boss grabbing the junior.
BUILDING = [818, 99, 1032, 453]
MIDDLE_AND_BOTTOM = [73, 470, 1031, 1504]
BOSS = [395, 472, 1033, 1511]
DROPPED = [BUILDING, MIDDLE_AND_BOTTOM, BOSS]
# Each text box, and whether it's dialogue.
TEXTS = [
    ([306, 1061, 425, 1098], True),  # "BOSS!"
    ([124, 265, 249, 397], True),
    ([651, 144, 721, 215], True),
    ([130, 506, 229, 614], True),
    ([130, 111, 249, 232], True),
    ([236, 500, 330, 597], True),
    ([908, 499, 1025, 716], True),  # "IF YOU DON'T WANT TO BE HERE," (lost)
    ([617, 492, 777, 643], True),  # "THEN STAY AT HOME!" (lost)
    ([432, 722, 510, 866], True),  # "EEEK!"
    ([276, 253, 343, 286], True),
    ([167, 1378, 206, 1454], True),
    ([157, 872, 227, 903], True),
    ([257, 764, 322, 793], True),
    ([780, 114, 863, 330], True),  # "AT WHAT POINT..."
    ([866, 399, 963, 434], False),  # The "Izutsu Printing" sign
    ([700, 1065, 1020, 1296], False),  # "BAM!"
    ([431, 1137, 714, 1483], False),
]
TEXT_BOXES = [box for box, _ in TEXTS]
IS_DIALOGUE = [is_dialogue for _, is_dialogue in TEXTS]
DIALOGUE = [box for box, is_dialogue in TEXTS if is_dialogue]
CHARACTERS = [
    [385, 510, 716, 1496],
    [261, 107, 728, 449],
    [247, 706, 281, 771],
    [102, 655, 221, 946],
    [623, 574, 1027, 1503],
    [105, 1030, 463, 1499],
    [276, 702, 321, 773],
    [274, 561, 538, 959],
    [94, 1067, 185, 1495],
    [960, 943, 1024, 1240],
]


def get_page_04_panels(show_full_characters):
    """
    The panels as "find_panels" makes them: brought back, in reading order, grown.
    """
    panels, _ = bring_back_lost_panels(KEPT, DROPPED, TEXT_BOXES, IS_DIALOGUE)
    panels = [panels[index] for index in sort_panels(panels)]
    return get_grown_panels(
        panels, TEXT_BOXES, CHARACTERS, None if show_full_characters else 0.3
    )


def test_the_boss_panel_and_the_building_come_back():
    panels, brought_back = bring_back_lost_panels(
        KEPT, DROPPED, TEXT_BOXES, IS_DIALOGUE
    )

    assert brought_back == 2
    boss, building = panels[3], panels[4]
    # The boss panel holds her 2 lines, but not "BOSS!" or "EEEK!", which are in other panels.
    assert get_share_inside(TEXT_BOXES[6], boss) == 1
    assert get_share_inside(TEXT_BOXES[7], boss) == 1
    assert get_share_inside(TEXT_BOXES[0], boss) == 0
    assert get_share_inside(TEXT_BOXES[8], boss) == 0
    # The building is its own panel, and the top row no longer reaches into it, without cutting "AT WHAT POINT...".
    assert building[2] == BUILDING[2]
    assert panels[0][2] <= building[0]
    assert get_share_inside(TEXT_BOXES[13], panels[0]) == 1


def test_a_panel_found_twice_does_not_come_back():
    panels, _ = bring_back_lost_panels(KEPT, DROPPED, TEXT_BOXES, IS_DIALOGUE)

    assert MIDDLE_AND_BOTTOM not in panels
    assert len(panels) == 5


def test_every_line_is_in_one_panel_whole():
    panels = get_page_04_panels(False)

    assert get_text_problems(panels, DIALOGUE) == [""] * len(DIALOGUE)


def test_show_full_characters_never_loses_or_cuts_a_line():
    # It may show a line twice to show a whole character, but every line is still shown whole somewhere.
    panels = get_page_04_panels(True)

    assert not {"lost", "cut"} & set(get_text_problems(panels, DIALOGUE))


def test_nothing_comes_back_when_nothing_is_lost():
    # The same page with the boss panel and the building already kept: only the box found twice (the middle and bottom together) is left out.
    kept = [*KEPT, BUILDING, BOSS]

    panels, brought_back = bring_back_lost_panels(
        kept, [MIDDLE_AND_BOTTOM], DIALOGUE, [True] * len(DIALOGUE)
    )

    assert brought_back == 0
    assert panels == kept


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ([10, 150, 20, 160], "lost"),  # In no panel.
        ([90, 10, 120, 20], "cut"),  # Two thirds in the first panel, not whole in any.
        ([10, 10, 20, 20], ""),  # Whole in one panel.
    ],
)
def test_text_problems(text, problem):
    panels = [[0, 0, 110, 100], [200, 0, 300, 100]]

    assert get_text_problems(panels, [text]) == [problem]


def test_a_line_in_two_panels_next_to_each_other_is_fine_but_not_apart():
    line = [40, 40, 60, 60]
    # Panels 1 and 2 (next to each other) both hold it whole.
    assert get_text_problems(
        [[0, 0, 100, 100], [30, 30, 70, 70], [500, 0, 600, 100]], [line]
    ) == [""]
    # Panels 1 and 3 hold it, with panel 2 between them.
    assert get_text_problems(
        [[0, 0, 100, 100], [500, 0, 600, 100], [30, 30, 70, 70]], [line]
    ) == ["twice"]


def test_a_lost_panel_with_a_small_inset_comes_back():
    # A big panel Magi left out, with a small panel (an inset) inside it that it kept.
    inset = [600, 100, 800, 300]
    big_panel = [0, 0, 1000, 1000]

    panels, brought_back = bring_back_lost_panels([inset], [big_panel], [], [])

    assert brought_back == 1


def test_a_bigger_copy_of_a_kept_panel_does_not_come_back():
    panels, brought_back = bring_back_lost_panels(
        [[0, 0, 100, 100]], [[0, 0, 100, 160]], [], []
    )

    assert brought_back == 0


# A 1000 x 1000 page with two panels side by side: the right one first (manga order).
PAGE = numpy.zeros((1000, 1000, 3), numpy.uint8)
RIGHT, LEFT = [520, 0, 1000, 400], [0, 0, 480, 400]


def get_shown(
    texts=(),
    characters=(),
    maybe_panels=(),
    panels=(RIGHT, LEFT),
    direction="rtl",
    page=PAGE,
):
    return show_lost_content(
        {
            "panels": [list(panel) for panel in panels],
            "texts": list(texts),
            "is_essential_text": [True] * len(texts),
            "characters": list(characters),
            "maybe_panels": list(maybe_panels),
        },
        page,
        direction,
    )


def test_a_box_magi_barely_saw_is_added_for_a_lost_line():
    # Like Kingdom ch. 827 page 14's "WHAT?!": a small panel below, scored under 0.2.
    small_panel = [0, 500, 300, 800]
    whole_page = [0, 0, 1000, 1000]

    result, shown = get_shown(
        texts=[[100, 550, 200, 600]], maybe_panels=[whole_page, small_panel]
    )

    # The smallest box holding it, not the whole page; read after the row above it.
    assert result["panels"] == [RIGHT, LEFT, small_panel]
    assert shown == [1, 0, 0]


def test_the_nearest_panel_grows_for_text_in_the_gap_below_it():
    # Like Gachiakuta ch. 174 page 12: a caption under a panel, between rows.
    caption = [600, 420, 800, 450]

    result, shown = get_shown(texts=[caption])

    assert result["panels"] == [[520, 0, 1000, 462], LEFT]
    assert shown == [1, 0, 0]


def test_a_line_that_cant_join_a_panel_gets_its_own_image():
    # Where 4 small panels meet: growing any of them to hold the line would take most of the ones beside it.
    panels = [
        [520, 380, 620, 480],
        [380, 380, 480, 480],
        [520, 520, 620, 620],
        [380, 520, 480, 620],
    ]
    line = [430, 430, 570, 570]

    result, shown = get_shown(texts=[line], panels=panels)

    assert [395, 395, 605, 605] in result["panels"]
    assert all(panel in result["panels"] for panel in panels)
    assert shown == [1, 0, 0]


def test_a_farther_panel_grows_for_a_line_when_the_nearest_cant():
    # Like Gachiakuta ch. 174 page 12: a caption between rows, nearest to a small panel that can't grow without taking the one beside it.
    big, small, beside = (
        [0, 0, 1000, 400],
        [400, 470, 600, 1000],
        [600, 470, 1000, 1000],
    )
    caption = [420, 440, 900, 460]

    result, shown = get_shown(texts=[caption], panels=[big, small, beside])

    assert result["panels"][0] == [0, 0, 1000, 472]
    assert shown == [1, 0, 0]


def test_a_lost_character_is_shown_but_not_a_speck():
    character = [100, 600, 300, 900]
    speck = [700, 960, 720, 980]

    result, shown = get_shown(
        characters=[character, speck], panels=[RIGHT, LEFT, [0, 420, 1000, 560]]
    )

    assert any(get_share_inside(character, panel) >= 0.5 for panel in result["panels"])
    assert not any(get_share_inside(speck, panel) >= 0.5 for panel in result["panels"])
    assert shown == [0, 1, 0]


def test_nothing_changes_when_nothing_is_lost():
    result, shown = get_shown(
        texts=[[600, 100, 700, 150]], characters=[[50, 50, 300, 350]]
    )

    assert result["panels"] == [RIGHT, LEFT]
    assert shown == [0, 0, 0]


def test_a_character_drawn_across_panels_is_not_added_again():
    # Like the two people standing across every row in Shachou ch. 40 page 17: each panel shows a part of them, together most of them.
    result, shown = get_shown(
        characters=[[200, 100, 800, 900]],
        panels=[[520, 0, 1000, 1000], [0, 0, 480, 1000]],
    )

    assert result["panels"] == [[520, 0, 1000, 1000], [0, 0, 480, 1000]]
    assert shown == [0, 0, 0]


def test_a_page_with_no_panel_is_shown_whole():
    # Like an afterword: Magi found no panel, only lines. One image of the page, not one small image per line.
    result, shown = get_shown(
        texts=[[100, 100, 400, 150], [100, 600, 400, 650]], panels=[]
    )

    assert result["panels"] == [[0, 0, 1000, 1000]]
    assert shown == [2, 0, 0]


def test_a_line_sticking_out_past_the_page_edge_counts_only_on_the_page():
    # Magi's box for it starts 3 px above the page; the image can't, and needn't, go further.
    result, shown = get_shown(texts=[[100, -3, 200, 27]], panels=[[0, 0, 1000, 1000]])

    assert result["panels"] == [[0, 0, 1000, 1000]]
    assert shown == [0, 0, 0]


def test_a_new_image_goes_between_the_panels_it_is_read_between():
    # Comics order: the top row left to right, then a strip Magi barely saw, then the bottom panel.
    left, right, bottom = [0, 0, 480, 400], [520, 0, 1000, 400], [0, 600, 1000, 1000]
    strip = [0, 420, 1000, 580]

    result, _ = get_shown(
        texts=[[600, 450, 700, 500]],
        maybe_panels=[strip],
        panels=[left, right, bottom],
        direction="ltr",
    )

    assert result["panels"] == [left, right, strip, bottom]


def test_an_empty_box_never_comes_back():
    panels, brought_back = bring_back_lost_panels(
        [[0, 0, 100, 100]], [[50, 50, 50, 150]], [], []
    )

    assert brought_back == 0


# The same page drawn all over: thin black lines every 4 pixels, like ink lines or screentone.
DRAWN_PAGE = numpy.full((1000, 1000, 3), 255, numpy.uint8)
DRAWN_PAGE[:, ::4] = 0


def test_drawing_in_a_box_magi_barely_saw_grows_the_nearest_image():
    # Like Fullmetal Alchemist ch. 2 page 18: Magi's weak box for a panel reaches further down than the image (30% more of it).
    result, shown = get_shown(maybe_panels=[[520, 0, 1000, 520]], page=DRAWN_PAGE)

    assert result["panels"] == [[520, 0, 1000, 520], LEFT]
    assert shown == [0, 0, 1]


def test_blank_paper_in_no_image_is_not_drawing():
    result, shown = get_shown(maybe_panels=[[520, 0, 1000, 700]])

    assert result["panels"] == [RIGHT, LEFT]
    assert shown == [0, 0, 0]


def test_a_sliver_along_an_image_edge_is_not_drawing():
    # Like Hunter x Hunter ch. 3 page 16: Magi's weak box is a few pixels wider than the image, and that edge is the panel's border.
    strip = [620, 0, 700, 400]

    result, shown = get_shown(
        maybe_panels=[[612, 0, 708, 400]], panels=[strip, LEFT], page=DRAWN_PAGE
    )

    assert result["panels"] == [strip, LEFT]
    assert shown == [0, 0, 0]


def test_a_farther_image_grows_when_the_nearest_cant():
    # Like Kimi ni Todoke ch. 2 page 41: hair at the right edge, beside 3 stacked images. Growing the top or bottom one to reach it would take most of the middle one.
    top, middle, bottom = [339, 0, 756, 407], [335, 400, 677, 642], [336, 635, 798, 844]

    result, shown = get_shown(
        maybe_panels=[[763, 416, 800, 616]],
        panels=[top, middle, bottom],
        page=DRAWN_PAGE,
    )

    assert result["panels"] == [top, [335, 400, 798, 642], bottom]
    assert shown == [0, 0, 1]


def test_an_image_that_already_cuts_a_line_can_still_grow():
    # Like Skip Beat! ch. 2 page 1: the image already cuts a line that's shown whole in another image. Growing it doesn't cut that line any more, so it grows instead of the missing drawing getting a tiny image of its own.
    line = [440, 200, 560, 250]
    bubble = [430, 190, 570, 260]

    result, shown = get_shown(
        texts=[line],
        maybe_panels=[[520, 0, 1000, 560]],
        panels=[RIGHT, bubble, LEFT],
        page=DRAWN_PAGE,
    )

    assert result["panels"] == [[520, 0, 1000, 560], bubble, LEFT]
    assert shown == [0, 0, 1]


def test_drawing_never_gets_an_image_that_shows_a_line_again():
    # Like Horimiya ch. 2 page 11: the drawing can't join any image, and an image of its own would show a line that's already shown.
    bottom = [0, 750, 1000, 1000]
    line = [150, 250, 250, 300]

    result, shown = get_shown(
        texts=[line],
        maybe_panels=[[100, 200, 900, 700]],
        panels=[RIGHT, LEFT, bottom],
        page=DRAWN_PAGE,
    )

    assert result["panels"] == [RIGHT, LEFT, bottom]
    assert shown == [0, 0, 0]


def test_missing_drawing_twice_an_image_s_size_gets_its_own_image():
    # Like Ashita no Joe ch. 2 page 15: a small panel under another that Magi only boxed together with its neighbours. Only the missing part is shown, as its own image, not joined to the panel above.
    above, beside = [0, 0, 480, 300], [520, 0, 1000, 1000]

    result, shown = get_shown(
        maybe_panels=[[0, 0, 480, 1000]],
        panels=[beside, above],
        page=DRAWN_PAGE,
    )

    assert result["panels"][:2] == [beside, above]
    assert len(result["panels"]) == 3
    assert result["panels"][2][1] >= 300 and result["panels"][2][2] <= 520
    assert shown == [0, 0, 1]


def test_drawing_s_own_image_never_cuts_a_text():
    # Like the credits on Shimeji Simulation ch. 2 page 10: text that isn't dialogue, reaching past the missing drawing.
    above, beside = [0, 0, 480, 300], [520, 0, 1000, 1000]
    credits = [300, 900, 700, 950]

    result, shown = show_lost_content(
        {
            "panels": [beside, above],
            "texts": [credits],
            "is_essential_text": [False],
            "maybe_panels": [[0, 0, 480, 1000]],
        },
        DRAWN_PAGE,
    )

    assert len(result["panels"]) == 3
    assert get_share_inside(credits, result["panels"][2]) == 1
    assert shown == [0, 0, 1]


def test_a_box_magi_barely_saw_that_cuts_a_line_is_widened_to_hold_it():
    # Like Trigun ch. 2 page 21: the small bottom-right panel cut a bubble of the big panel by a few pixels, so the big panel grew over it instead.
    top_right, big = [720, 0, 1000, 500], [0, 0, 750, 1000]
    lost, very_well = [850, 600, 950, 700], [690, 800, 745, 860]

    result, shown = get_shown(
        texts=[lost, very_well],
        maybe_panels=[[720, 520, 1000, 1000]],
        panels=[top_right, big],
    )

    assert result["panels"] == [top_right, [690, 520, 1000, 1000], big]
    assert shown == [1, 0, 0]


def test_a_face_in_the_gap_between_images_is_shown():
    # Like Ouran ch. 2 page 33: a boy's mouth and neck between two images, one above the other.
    # Under 10% of its box, which is enough for a character (not for a box Magi barely saw).
    below = [520, 460, 1000, 1000]

    result, shown = get_shown(
        characters=[[520, 380, 1000, 1000]],
        panels=[RIGHT, LEFT, below],
        page=DRAWN_PAGE,
    )

    assert result["panels"] == [[520, 0, 1000, 460], LEFT, below]
    assert shown == [0, 0, 1]


def test_a_character_s_feet_in_no_image_are_shown_too():
    result, shown = get_shown(
        characters=[[520, 0, 1000, 1000]],
        panels=[[520, 0, 1000, 600], LEFT],
        page=DRAWN_PAGE,
    )

    # Too big for the image above to grow over (more than half its size): an image of its own.
    assert result["panels"][:2] == [[520, 0, 1000, 600], LEFT]
    assert get_share_inside([520, 600, 1000, 1000], result["panels"][2]) > 0.95
    assert shown == [0, 0, 1]


def test_a_title_right_above_an_image_is_shown_but_not_a_page_number():
    # Like Tomo-chan wa Onnanoko's strip titles: text that isn't dialogue, just above the first panel.
    title, page_number = [600, 20, 900, 50], [480, 960, 520, 990]
    right = [520, 60, 1000, 400]

    result, shown = show_lost_content(
        {
            "panels": [right, LEFT],
            "texts": [title, page_number],
            "is_essential_text": [False, False],
        },
        PAGE,
    )

    assert get_share_inside(title, result["panels"][0]) == 1
    assert result["panels"][1] == LEFT
    assert not any(get_share_inside(page_number, p) > 0 for p in result["panels"])
    assert shown == [0, 0, 0]


def test_skip_side_text_drops_side_strips_and_side_lines_but_not_bubbles_or_titles():
    # Like Tonikaku Kawaii ch. 2 page 1: Magi's image of the blurb down the right margin, with "Skip text outside panels" on.
    top, bottom = [20, 60, 940, 480], [20, 500, 940, 1000]
    blurb = [950, 60, 995, 1000]
    side_line, bubble = [945, 300, 1000, 400], [450, 482, 550, 498]
    title = [300, 20, 600, 50]

    result, shown = show_lost_content(
        {
            "panels": [blurb, top, bottom],
            "texts": [side_line, bubble, title],
            "is_essential_text": [True, True, True],
            # Magi's weak box over the blurb: its text is drawing, which mustn't bring the blurb back.
            "maybe_panels": [blurb],
        },
        DRAWN_PAGE,
        skip_side_text=True,
    )

    panels = result["panels"]
    assert blurb not in panels
    assert not any(get_share_inside(side_line, p) > 0.5 for p in panels)
    # The bubble between the two images and the title above them are still shown.
    assert any(get_share_inside(bubble, p) == 1 for p in panels)
    assert any(get_share_inside(title, p) == 1 for p in panels)
    # The bubble and the title, which Magi calls dialogue here.
    assert shown == [2, 0, 0]


def test_skip_side_text_keeps_two_panels_side_by_side():
    result, _ = show_lost_content(
        {"panels": [RIGHT, LEFT], "texts": [], "is_essential_text": []},
        PAGE,
        skip_side_text=True,
    )

    assert result["panels"] == [RIGHT, LEFT]


def test_full_characters_adds_her_own_image_and_changes_no_other_image():
    # A girl standing across two wide panels, about half in each: the panels stay as without the setting (each line read in its own panel), and she gets an extra image of her own.
    middle, bottom = [0, 300, 1000, 600], [0, 620, 1000, 1000]
    girl = [650, 350, 950, 990]

    plain, _ = get_shown(characters=[girl], panels=[RIGHT, LEFT, middle, bottom])

    result = show_lost_content(
        {"panels": [RIGHT, LEFT, middle, bottom], "characters": [girl]},
        PAGE,
        full_characters=True,
    )[0]
    panels = result["panels"]
    own = [g for g in panels if get_share_inside(girl, g) == 1]
    assert len(own) == 1
    assert [panel for panel in panels if panel is not own[0]] == plain["panels"]
    # Only her image is flagged as made for "Show full characters" ("Hide repeated text" keeps lines in the others).
    assert result["full_character_panels"] == [panel is own[0] for panel in panels]
    # Read after the row above her, before the bottom image.
    assert panels.index(own[0]) < panels.index(bottom)
    # Without the setting, nothing changes: she's more than half shown.
    assert plain["panels"] == [RIGHT, LEFT, middle, bottom]


def test_full_characters_grows_a_panel_her_own_image_would_mostly_repeat():
    # Like Mieruko-chan ch. 39 page 34: most of her own image would be the middle panel again. It grows to show her whole instead, even taking more of the bottom panel than any other growth may (the user's call: no near-copy).
    top, middle, bottom = [0, 0, 1000, 300], [0, 320, 1000, 800], [0, 820, 1000, 1000]
    girl = [400, 250, 600, 900]

    result = show_lost_content(
        {"panels": [top, middle, bottom], "characters": [girl]},
        PAGE,
        full_characters=True,
    )[0]

    assert result["panels"] == [top, [0, 250, 1000, 900], bottom]
    assert not any(result["full_character_panels"])


def test_full_characters_grows_a_small_panel_her_own_image_would_hold():
    # Like Kamisama Hajimemashita ch. 2 page 19: her face is a small panel of its own, and her image would show it again. That panel grows to show all of her instead (the user's call: no near-copy).
    middle, face, bottom = (
        [0, 300, 1000, 500],
        [700, 320, 900, 480],
        [0, 520, 1000, 1000],
    )
    girl = [650, 320, 950, 990]

    result = show_lost_content(
        {"panels": [RIGHT, LEFT, middle, face, bottom], "characters": [girl]},
        PAGE,
        full_characters=True,
    )[0]

    assert result["panels"] == [RIGHT, LEFT, middle, girl, bottom]
    assert not any(result["full_character_panels"])


def test_full_characters_grows_the_panel_of_a_character_only_cut_at_its_edge():
    # Holyland ch. 2 page 18's girl, the top of her head cut (95% in her panel): her panel grows to show her whole, instead of a near copy of it as an image of her own.
    character = [600, 100, 800, 430]

    result = show_lost_content(
        {"panels": [RIGHT, LEFT], "characters": [character]},
        PAGE,
        full_characters=True,
    )[0]

    assert result["panels"] == [[520, 0, 1000, 430], LEFT]
    assert result["full_character_panels"] == [False, False]


def test_full_characters_grows_her_panel_over_a_line_that_stays_where_it_is_read():
    # Grown, her panel shows the line below whole and comes first, but the line is still read in its own panel (the user's call: no extra image, and the copy is blanked).
    character = [600, 100, 800, 430]
    line = [700, 405, 760, 425]
    below = [520, 405, 1000, 900]

    result = show_lost_content(
        {
            "panels": [RIGHT, LEFT, below],
            "characters": [character],
            "texts": [line],
            "is_essential_text": [True],
        },
        PAGE,
        full_characters=True,
    )[0]

    assert result["panels"] == [[520, 0, 1000, 430], LEFT, below]
    assert not any(result["full_character_panels"])
    assert get_text_home(line, result["panels"], None, get_line_panels(result)) == 2
    assert get_text_home(line, result["panels"]) == 0


def test_a_box_around_kept_panels_does_not_come_back_for_a_lost_line():
    # Trigun ch. 2 page 21: Magi's box around the big panel and the top right one (92% inside them) held 2 lost lines from the small bottom-right panel. The last step shows them with that small panel instead.
    big, top_right, left = [278, 0, 1264, 1056], [1237, 0, 1442, 558], [3, 0, 278, 1070]
    lost = [1384, 641, 1443, 686]

    panels, brought_back = bring_back_lost_panels(
        [big, top_right, left], [[280, 8, 1455, 1067]], [lost], [True]
    )

    assert brought_back == 0
    assert panels == [big, top_right, left]


def test_full_characters_gives_someone_found_twice_one_image():
    # Like Chainsaw Man ch. 3 page 4: Magi's small box of him comes first, and a bigger one holds his legs too.
    small, big = [450, 100, 750, 700], [440, 100, 760, 900]

    result = show_lost_content(
        {"panels": [RIGHT, LEFT, [0, 420, 1000, 1000]], "characters": [small, big]},
        PAGE,
        full_characters=True,
    )[0]

    assert result["full_character_panels"].count(True) == 1
    assert any(get_share_inside(big, panel) == 1 for panel in result["panels"])


def test_full_characters_shows_someone_nearly_whole_in_an_own_image_once():
    # Like Shachou ch. 1 page 5: someone nearly whole in another one's own image is shown by it; grown for him, it was no longer known as an own image, and lines were read in it.
    her, him = [400, 100, 800, 900], [500, 200, 825, 890]

    result = show_lost_content(
        {"panels": [RIGHT, LEFT, [0, 420, 1000, 1000]], "characters": [her, him]},
        PAGE,
        full_characters=True,
    )[0]

    own = [p for p, f in zip(result["panels"], result["full_character_panels"]) if f]
    assert own == [[388, 88, 812, 912]]
    assert len(result["panels"]) == 4


def test_full_characters_joins_two_people_side_by_side_in_one_image():
    # Like Shachou ch. 1 page 5's "BAM!": his own image would mostly repeat hers, so hers grows to hold both.
    her, him = [400, 100, 800, 900], [300, 200, 700, 890]

    result = show_lost_content(
        {"panels": [RIGHT, LEFT, [0, 420, 1000, 1000]], "characters": [her, him]},
        PAGE,
        full_characters=True,
    )[0]

    assert result["full_character_panels"] == [False, True, False, False]
    assert result["panels"][1] == [288, 88, 812, 912]


def test_full_characters_never_takes_away_a_line_beside_her():
    # A line at the right edge, outside the girl's own image, stays in the bottom image.
    middle, face, bottom = (
        [0, 300, 1000, 500],
        [700, 320, 900, 480],
        [0, 520, 1000, 1000],
    )
    line = [975, 600, 998, 700]

    panels = show_lost_content(
        {
            "panels": [RIGHT, LEFT, middle, face, bottom],
            "characters": [[600, 320, 960, 990]],
            "texts": [line],
            "is_essential_text": [True],
        },
        PAGE,
        full_characters=True,
    )[0]["panels"]

    assert bottom in panels
    assert get_text_problems(panels, [line]) == [""]


def test_a_box_around_kept_panels_but_mostly_in_none_comes_back_for_a_lost_line():
    # Ouran ch. 2 page 33: Magi's box around the top right panel and the afterword is only 53% inside them; the rest is the panel with the lost line, which comes back cut down to it.
    top_right, afterword = [450, 3, 694, 595], [63, 101, 224, 1059]
    lost = [293, 132, 380, 169]

    panels, brought_back = bring_back_lost_panels(
        [top_right, afterword], [[62, -4, 688, 719]], [lost], [True]
    )

    assert brought_back == 1
    assert panels[2] == [224, -4, 450, 719]


def test_skip_side_text_leaves_a_character_in_the_margin_out_too():
    # A small drawing in a side blurb, like Yotsuba to!'s: with the blurb's image dropped, no image grows across the margin for it.
    top, bottom = [20, 60, 940, 480], [20, 500, 940, 1000]
    blurb = [950, 60, 995, 1000]

    result, shown = show_lost_content(
        {"panels": [blurb, top, bottom], "characters": [[950, 100, 995, 160]]},
        DRAWN_PAGE,
        skip_side_text=True,
    )

    assert result["panels"] == [top, bottom]
    assert shown == [0, 0, 0]


def test_magi_sees_the_page_in_gray():
    page = numpy.zeros((4, 6, 3), numpy.uint8)
    page[..., 0] = 200  # Red

    gray = get_gray_page(page)

    assert gray.shape == page.shape
    assert (gray[..., 0] == gray[..., 1]).all() and (gray[..., 1] == gray[..., 2]).all()
    assert gray[0, 0, 0] == 60  # 0.299 x 200, as Pillow converts to gray.
