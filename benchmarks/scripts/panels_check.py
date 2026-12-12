"""
Specs 49, 28 and 35 C: run Pages to Panels on test chapters and check every line of text.

  python benchmarks/scripts/panels_check.py run <label> [chapter folders...]
      Runs the real Pages to Panels code ("get_panels_using_local_cpu") with "Show full characters" off and on (and "Skip text outside panels" with SKIP_SIDE_TEXT=1), and saves each page's panels and text boxes in <checks>/data/<label>/. With no folders, every chapter in the spec's Downloads folder.
  python benchmarks/scripts/panels_check.py order <label> [chapter folders...]
      The full model's text order (Images to Video, the Pipeline's text), for spec 35 C, in <checks>/order/<label>/.
  python benchmarks/scripts/panels_check.py compare <before> <after>
      A table of lost / cut / repeated text per chapter, and before | after sheets of every changed page in <checks>/49/<before> vs <after>/.
  python benchmarks/scripts/panels_check.py compare-order <before> <after>
      Sheets of every panel whose text order changed, in <checks>/35c/.
  python benchmarks/scripts/panels_check.py settings <label> [chapter folders...]
      Spec 64: "Show full characters", "Hide repeated text" and "Keep speech bubbles with their speaker" (all off, the speaker setting on, and all on), against "main"'s panels. A table of lines missing, erased and moved per chapter, in <checks>/64/<label>/.
  python benchmarks/scripts/panels_check.py lost <before> <after> [off|on]
      A table of what's lost per chapter (lines in no image or cut, characters mostly in no image), and a sheet of every page where something is still lost, in <checks>/lost/.

<checks> is "checks" in the spec's own output folder (see "get_dev_output_folder").
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import numpy
from PIL import Image, ImageDraw, ImageFont

from panelyze.default_settings import DEV_OUTPUT_FOLDER
from panelyze.magi import (
    Magi,
    get_overlap_area,
    LOST_CHARACTER_MIN_SIZE,
    get_panel_crop_box,
    get_share_covered,
    get_text_problems,
)
from panelyze.utils import list_images

CHECKS = os.path.join(DEV_OUTPUT_FOLDER, "checks")
# Spec 64: the lines "Keep speech bubbles with their speaker" moved, and whether it was right.
SPEAKER_MOVES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "speaker-moves.json"
)
DOWNLOADS = os.path.join(DEV_OUTPUT_FOLDER, "Downloads")
SETTINGS = {"off": False, "on": True}
COLORS = [
    "#e6194b",
    "#3cb44b",
    "#4363d8",
    "#f58231",
    "#911eb4",
    "#42d4f4",
    "#f032e6",
    "#9a6324",
]
try:
    FONT = ImageFont.truetype("arial.ttf", 34)
except OSError:
    FONT = ImageFont.load_default(size=34)


def get_chapter_folders(folders):
    if folders:
        return folders
    return sorted(
        root
        for root, _, files in os.walk(DOWNLOADS)
        if any(
            name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) for name in files
        )
    )


def get_page_name(path):
    """
    The page's file name without its extension (e.g. "04" for "04.png"), so a sheet matches the page in the chapter's folder.
    """
    return os.path.splitext(os.path.basename(path))[0]


def get_chapter_name(folder):
    return os.path.relpath(folder, DOWNLOADS).replace(os.sep, " - ")


def to_list(value):
    if hasattr(value, "tolist"):
        return value.tolist()
    if isinstance(value, (list, tuple)):
        return [to_list(item) for item in value]
    return value


def run(label, folders):
    magi = Magi()
    # SKIP_SIDE_TEXT=1 runs with "Skip text outside panels" on.
    magi.skip_side_text = os.environ.get("SKIP_SIDE_TEXT") == "1"
    for folder in get_chapter_folders(folders):
        name = get_chapter_name(folder)
        pages = magi.get_chapter_pages_image_numpy_array(folder)
        for setting, show_full_characters in SETTINGS.items():
            # ONLY=on (or off) runs one setting.
            if os.environ.get("ONLY", setting) != setting:
                continue
            magi.show_full_characters = show_full_characters
            started = time.time()
            results = magi.get_panels_using_local_cpu(
                pages,
                os.path.join(label, setting, name),
                os.path.join(CHECKS, "panels"),
                chapter_input_directory=folder,
                reading_direction="auto",
            )
            seconds = time.time() - started
            save_json(
                os.path.join(CHECKS, "data", label, f"{name}__{setting}.json"),
                {
                    "folder": folder,
                    "seconds": seconds,
                    "pages": [
                        {key: to_list(value) for key, value in result.items()}
                        for result in results
                    ],
                },
            )
            print(f"{name} ({setting}): {len(results)} pages, {seconds:.1f} s")


def order(label, folders):
    magi = Magi()
    for folder in get_chapter_folders(folders):
        name = get_chapter_name(folder)
        pages = magi.get_chapter_pages_image_numpy_array(folder)
        if pages and pages[0].shape[0] > 2.5 * pages[0].shape[1]:
            continue  # A webtoon: Images to Video reads it from the panels.
        results = magi.find_text_boxes(pages)
        save_json(
            os.path.join(CHECKS, "order", label, f"{name}.json"),
            {
                "folder": folder,
                "pages": [
                    {"panels": to_list(r["panels"]), "texts": to_list(r["texts"])}
                    for r in results
                ],
            },
        )
        print(f"{name}: text order saved")


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file)


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def get_crop_boxes(panels, page_size):
    width, height = page_size
    page = numpy.zeros((height, width, 1))
    return [box for box in (get_panel_crop_box(panel, page) for panel in panels) if box]


def get_problems(page_result, page_size):
    """
    "get_text_problems" for each dialogue text box on the page ("" for the others). Every text box if the results don't say which are dialogue.
    """
    texts = page_result.get("texts") or []
    flags = page_result.get("is_essential_text") or [True] * len(texts)
    page = numpy.zeros((page_size[1], page_size[0], 1))
    problems = iter(
        get_text_problems(
            get_crop_boxes(page_result["panels"], page_size),
            # Only the part on the page counts, as in the app (see "get_boxes_on_page").
            [
                get_panel_crop_box(text, page) or text
                for text, flag in zip(texts, flags)
                if flag
            ],
        )
    )
    return [next(problems) if flag else "" for flag in flags]


def count_problems(pages, sizes):
    counts = {"lost": 0, "cut": 0, "twice": 0}
    for page_result, size in zip(pages, sizes):
        for problem in get_problems(page_result, size):
            if problem:
                counts[problem] += 1
    return counts


def get_page_sizes(folder):
    sizes = []
    for path in list_images(folder):
        with Image.open(path) as image:
            sizes.append(image.size)
    return sizes


def draw_page(image, page_result, title):
    image = image.convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    problems = get_problems(page_result, image.size)
    for text, problem in zip(page_result.get("texts") or [], problems):
        fill = {
            "lost": (255, 0, 0, 110),
            "cut": (255, 140, 0, 110),
            "twice": (160, 0, 255, 110),
        }.get(problem)
        draw.rectangle(text, outline=(255, 0, 0, 200), width=2, fill=fill)
    used_spots = []
    for number, panel in enumerate(get_crop_boxes(page_result["panels"], image.size)):
        color = COLORS[number % len(COLORS)]
        draw.rectangle(panel, outline=color, width=6)
        # Two images can start at the same corner: move the number down so
        # the later one doesn't hide the earlier one.
        x, y = panel[0], panel[1]
        while any(abs(x - ux) < 46 and abs(y - uy) < 42 for ux, uy in used_spots):
            y += 42
        used_spots.append((x, y))
        draw.rectangle([x, y, x + 46, y + 42], fill=color)
        draw.text((x + 8, y + 2), str(number + 1), fill="white", font=FONT)
    summary = ", ".join(
        f"{problems.count(p)} {p}"
        for p in ("lost", "cut", "twice")
        if problems.count(p)
    )
    return add_title(
        image,
        f"{title}: {len(page_result['panels'])} panels"
        + (f", {summary}" if summary else ""),
    )


def add_title(image, title, height=60):
    titled = Image.new("RGB", (image.width, image.height + height), "white")
    titled.paste(image, (0, height))
    ImageDraw.Draw(titled).text((10, 10), title, fill="black", font=FONT)
    return titled


def side_by_side(images, gap=24):
    height = max(image.height for image in images)
    sheet = Image.new(
        "RGB", (sum(i.width for i in images) + gap * (len(images) - 1), height), "white"
    )
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width + gap
    return sheet


def save_sheet(sheet, path, max_height=1600):
    if sheet.height > max_height:
        sheet = sheet.resize(
            (round(sheet.width * max_height / sheet.height), max_height), Image.LANCZOS
        )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sheet.save(path)


def draw_strip_part(strip, panels, region, title):
    """
    The part "region" of a webtoon strip, with the panels in it numbered as the saved images are.
    """
    image = strip.crop(region)
    draw = ImageDraw.Draw(image)
    for number, panel in enumerate(panels):
        if get_overlap_area(panel, region) == 0:
            continue
        box = [
            panel[0] - region[0],
            panel[1] - region[1],
            panel[2] - region[0],
            panel[3] - region[1],
        ]
        color = COLORS[number % len(COLORS)]
        draw.rectangle(box, outline=color, width=6)
        draw.rectangle([box[0], box[1], box[0] + 80, box[1] + 42], fill=color)
        draw.text((box[0] + 6, box[1] + 2), str(number + 1), fill="white", font=FONT)
    return add_title(image, title)


def draw_webtoon_changes(before, after, name, setting):
    """
    Spec 28: for every image of a webtoon that's new (a joined panel, or a piece left as its own image), the part of the strip around it, before | after, in <checks>/28/.
    """
    from panelyze.magi import join_webtoon_strip

    before_panels, after_panels = (
        before["pages"][0]["panels"],
        after["pages"][0]["panels"],
    )
    pages = [
        numpy.asarray(Image.open(path).convert("RGB"))
        for path in list_images(after["folder"])
    ]
    strip = Image.fromarray(join_webtoon_strip(pages))
    for number, panel in enumerate(after_panels):
        if panel in before_panels:
            continue
        region = list(panel)
        for other in before_panels:
            if get_overlap_area(other, panel) > 0:
                region = [
                    min(region[0], other[0]),
                    min(region[1], other[1]),
                    max(region[2], other[2]),
                    max(region[3], other[3]),
                ]
        region = [
            0,
            max(0, int(region[1]) - 40),
            strip.width,
            min(strip.height, int(region[3]) + 40),
        ]
        sheet = side_by_side(
            [
                draw_strip_part(strip, before_panels, region, "Before"),
                draw_strip_part(strip, after_panels, region, "After"),
            ]
        )
        save_sheet(
            sheet,
            os.path.join(CHECKS, "28", name, setting, f"image_{number + 1:03d}.png"),
        )


def compare(before_label, after_label):
    before_folder = os.path.join(CHECKS, "data", before_label)
    after_folder = os.path.join(CHECKS, "data", after_label)
    rows = []
    for file_name in sorted(os.listdir(after_folder)):
        if not os.path.exists(os.path.join(before_folder, file_name)):
            continue
        before, after = (
            load_json(os.path.join(before_folder, file_name)),
            load_json(os.path.join(after_folder, file_name)),
        )
        name, setting = file_name[: -len(".json")].rsplit("__", 1)
        sizes = get_page_sizes(after["folder"])
        # The "before" run didn't say which text is dialogue; the text boxes are the same, so the "after" run's flags are used.
        for b, a in zip(before["pages"], after["pages"]):
            if "is_essential_text" not in b and b.get("texts") == a.get("texts"):
                b["is_essential_text"] = a.get("is_essential_text")
        is_webtoon = len(after["pages"]) == 1 and len(sizes) > 1
        changed = [
            index
            for index, (b, a) in enumerate(zip(before["pages"], after["pages"]))
            if b["panels"] != a["panels"]
        ]
        if not is_webtoon:
            images = list_images(after["folder"])
            for index in changed:
                with Image.open(images[index]) as page:
                    sheet = side_by_side(
                        [
                            draw_page(
                                page, before["pages"][index], f"Before ({setting})"
                            ),
                            draw_page(
                                page, after["pages"][index], f"After ({setting})"
                            ),
                        ]
                    )
                save_sheet(
                    sheet,
                    os.path.join(
                        CHECKS,
                        "49",
                        f"{before_label} vs {after_label}",
                        name,
                        f"page_{get_page_name(images[index])}_{setting}.png",
                    ),
                )
            before_counts = count_problems(before["pages"], sizes)
            after_counts = count_problems(after["pages"], sizes)
        else:
            draw_webtoon_changes(before, after, name, setting)
            before_counts = after_counts = {"lost": "-", "cut": "-", "twice": "-"}
        rows.append(
            (
                name,
                setting,
                sum(len(p["panels"]) for p in before["pages"]),
                sum(len(p["panels"]) for p in after["pages"]),
                len(changed),
                *(
                    f"{before_counts[k]} → {after_counts[k]}"
                    for k in ("lost", "cut", "twice")
                ),
                f"{before['seconds']:.1f} → {after['seconds']:.1f}",
            )
        )
    header = (
        "Chapter",
        "Setting",
        "Panels before",
        "Panels after",
        "Pages changed",
        "Lost",
        "Cut",
        "Twice (not next to each other)",
        "Seconds",
    )
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    table = "\n".join(lines)
    print(table)
    os.makedirs(os.path.join(CHECKS, "49"), exist_ok=True)
    with open(
        os.path.join(CHECKS, "49", f"counts {before_label} vs {after_label}.md"),
        "w",
        encoding="utf-8",
    ) as file:
        file.write(table + "\n")


def draw_text_order(image, panel, texts, title, margin=20):
    crop = [
        max(0, int(panel[0]) - margin),
        max(0, int(panel[1]) - margin),
        min(image.width, int(panel[2]) + margin),
        min(image.height, int(panel[3]) + margin),
    ]
    image = image.crop(crop).convert("RGB")
    draw = ImageDraw.Draw(image)
    for number, text in enumerate(texts):
        box = [
            text[0] - crop[0],
            text[1] - crop[1],
            text[2] - crop[0],
            text[3] - crop[1],
        ]
        draw.rectangle(box, outline="red", width=3)
        draw.rectangle([box[0], box[1], box[0] + 40, box[1] + 40], fill="red")
        draw.text((box[0] + 8, box[1] + 1), str(number + 1), fill="white", font=FONT)
    return add_title(image, title)


def get_texts_by_panel(page_result):
    """
    The texts of each panel, in the saved order (the panel each text overlaps most, like Magi's own "get_text_to_panel_mapping").
    """
    panels = page_result["panels"]
    texts_by_panel = [[] for _ in panels]
    for text in page_result["texts"]:
        if panels:
            overlaps = [get_overlap_area(text, panel) for panel in panels]
            texts_by_panel[overlaps.index(max(overlaps))].append(text)
    return texts_by_panel


def compare_order(before_label, after_label):
    before_folder = os.path.join(CHECKS, "order", before_label)
    after_folder = os.path.join(CHECKS, "order", after_label)
    changed_total = 0
    for file_name in sorted(os.listdir(after_folder)):
        if not os.path.exists(os.path.join(before_folder, file_name)):
            continue
        before, after = (
            load_json(os.path.join(before_folder, file_name)),
            load_json(os.path.join(after_folder, file_name)),
        )
        images = list_images(after["folder"])
        name = file_name[: -len(".json")]
        for page_index, (b, a) in enumerate(zip(before["pages"], after["pages"])):
            if b["panels"] != a["panels"]:
                print(f"{name} page {page_index + 1}: panels differ, skipped")
                continue
            for panel_index, (old, new) in enumerate(
                zip(get_texts_by_panel(b), get_texts_by_panel(a))
            ):
                if old == new:
                    continue
                changed_total += 1
                with Image.open(images[page_index]) as page:
                    panel = b["panels"][panel_index]
                    sheet = side_by_side(
                        [
                            draw_text_order(page, panel, old, "Before"),
                            draw_text_order(page, panel, new, "After"),
                        ]
                    )
                save_sheet(
                    sheet,
                    os.path.join(
                        CHECKS,
                        "35c",
                        name,
                        f"page_{get_page_name(images[page_index])}_panel_{panel_index + 1}.png",
                    ),
                    max_height=1200,
                )
    print(f"{changed_total} panels with a different text order")


def draw_links(label, setting="off"):
    """
    Spec 28: each page with a line from each text to its speaker (green, dialogue; gray, not) and to its tail (blue), in <checks>/links/.
    """
    folder = os.path.join(CHECKS, "data", label)
    for file_name in sorted(os.listdir(folder)):
        if not file_name.endswith(f"__{setting}.json"):
            continue
        data = load_json(os.path.join(folder, file_name))
        name = file_name[: -len(f"__{setting}.json")]
        images = list_images(data["folder"])
        if len(data["pages"]) != len(images):
            continue  # A webtoon strip.
        for path, page_result in zip(images, data["pages"]):
            with Image.open(path) as page:
                image = page.convert("RGB")
            draw = ImageDraw.Draw(image)
            for character in page_result.get("characters") or []:
                draw.rectangle(character, outline="#3cb44b", width=2)
            for text, speaker, tail, dialogue in zip(
                page_result["texts"],
                page_result.get("speakers") or [],
                page_result.get("tails") or [],
                page_result.get("is_essential_text") or [],
            ):
                draw.rectangle(text, outline="red" if dialogue else "gray", width=3)
                center = ((text[0] + text[2]) / 2, (text[1] + text[3]) / 2)
                if speaker:
                    draw.line(
                        [
                            center,
                            (
                                (speaker[0] + speaker[2]) / 2,
                                (speaker[1] + speaker[3]) / 2,
                            ),
                        ],
                        fill="#00a000" if dialogue else "gray",
                        width=4,
                    )
                if tail:
                    draw.rectangle(tail, outline="blue", width=3)
                    draw.line(
                        [center, ((tail[0] + tail[2]) / 2, (tail[1] + tail[3]) / 2)],
                        fill="blue",
                        width=2,
                    )
            save_sheet(
                image,
                os.path.join(CHECKS, "links", name, f"page_{get_page_name(path)}.png"),
                max_height=1200,
            )


def get_lost_characters(page_result, page_size, characters):
    """
    The characters (Magi's boxes, not specks) that the panel images together show less than half of, as "show_lost_content" counts them.
    """
    panels = get_crop_boxes(page_result["panels"], page_size)
    return [
        character
        for character in get_crop_boxes(characters, page_size)
        if min(character[2] - character[0], character[3] - character[1])
        >= LOST_CHARACTER_MIN_SIZE * page_size[0]
        and get_share_covered(character, panels) < 0.5
    ]


def lost(before_label, after_label, setting="off"):
    """
    What's lost before and after, per chapter: dialogue in no image or cut, characters mostly in no image, and the panel count. Every page where something is still lost after gets a before | after sheet in <checks>/lost/, with the lost lines in red and the lost characters in orange.
    """
    rows = []
    totals = [0] * 6
    for file_name in sorted(os.listdir(os.path.join(CHECKS, "data", after_label))):
        if not file_name.endswith(f"__{setting}.json"):
            continue
        before_path = os.path.join(CHECKS, "data", before_label, file_name)
        if not os.path.exists(before_path):
            continue
        before = load_json(before_path)
        after = load_json(os.path.join(CHECKS, "data", after_label, file_name))
        sizes = get_page_sizes(after["folder"])
        if len(after["pages"]) == 1 and len(sizes) > 1:
            continue  # A webtoon: one strip, nothing to lose between panels.
        name = file_name[: -len(f"__{setting}.json")]
        images = list_images(after["folder"])
        counts = {"before": [0, 0, 0], "after": [0, 0, 0]}
        for index, (b, a) in enumerate(zip(before["pages"], after["pages"])):
            # The old code didn't save which text is dialogue or the characters; Magi's boxes are the same, so the new run's are used.
            b.setdefault("is_essential_text", a.get("is_essential_text"))
            characters = a.get("characters") or []
            for label, page in (("before", b), ("after", a)):
                problems = get_problems(page, sizes[index])
                lost_characters = get_lost_characters(page, sizes[index], characters)
                counts[label][0] += problems.count("lost")
                counts[label][1] += problems.count("cut")
                counts[label][2] += len(lost_characters)
            problems = get_problems(a, sizes[index])
            lost_characters = get_lost_characters(a, sizes[index], characters)
            if "lost" in problems or "cut" in problems or lost_characters:
                sides = []
                with Image.open(images[index]) as page:
                    for title, page_result in (("Before", b), ("After", a)):
                        image = draw_page(page, page_result, title).convert("RGBA")
                        # Lost characters: filled orange and labeled, so they don't look like a panel's border.
                        overlay = Image.new("RGBA", image.size)
                        draw = ImageDraw.Draw(overlay)
                        for character in get_lost_characters(
                            page_result, sizes[index], characters
                        ):
                            box = [
                                character[0],
                                character[1] + 60,
                                character[2],
                                character[3] + 60,
                            ]
                            draw.rectangle(box, fill=(255, 140, 0, 90))
                            draw.text(
                                (box[0] + 6, box[1] + 6),
                                "LOST CHARACTER",
                                fill=(0, 0, 0, 255),
                                stroke_width=3,
                                stroke_fill=(255, 140, 0, 255),
                                font_size=28,
                            )
                        image = Image.alpha_composite(image, overlay).convert("RGB")
                        sides.append(image)
                save_sheet(
                    side_by_side(sides),
                    os.path.join(
                        CHECKS, "lost", name, f"page_{get_page_name(images[index])}.png"
                    ),
                    max_height=1200,
                )
        panels = [sum(len(p["panels"]) for p in x["pages"]) for x in (before, after)]
        values = [*counts["before"], *counts["after"]]
        totals = [total + value for total, value in zip(totals, values)]
        rows.append(
            f"| {name} | {len(sizes)} | {panels[0]} → {panels[1]} | "
            + " | ".join(f"{values[k]} → {values[k + 3]}" for k in range(3))
            + " |"
        )
    rows.append(
        "| **Total** | | | "
        + " | ".join(f"**{totals[k]} → {totals[k + 3]}**" for k in range(3))
        + " |"
    )
    table = "\n".join(
        [
            f'"Show full characters" {setting}.',
            "",
            "| Chapter | Pages | Panels | Lines in no image | Lines cut | Characters mostly in no image |",
            "|---|---|---|---|---|---|",
            *rows,
        ]
    )
    print(table)
    os.makedirs(os.path.join(CHECKS, "lost"), exist_ok=True)
    with open(
        os.path.join(CHECKS, "lost", f"lost {setting}.md"), "w", encoding="utf-8"
    ) as file:
        file.write(table + "\n")


def get_main_magi_module():
    """
    "main"'s own magi.py (from git, not this worktree's), so the panels can be compared with how they are today. Its "__file__" is this worktree's magi.py, so it finds the same model folder.
    """
    import subprocess
    import types

    import panelyze.magi

    source = subprocess.run(
        ["git", "show", "main:panelyze/magi.py"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))) or ".",
    ).stdout
    module = types.ModuleType("magi_main")
    module.__file__ = panelyze.magi.__file__
    sys.modules["magi_main"] = module
    exec(compile(source, "magi_main.py", "exec"), module.__dict__)
    return module


def settings(label, folders):
    """
    Spec 64: "Show full characters", "Hide repeated text" and "Keep speech bubbles with their speaker" on each chapter: all off, the speaker setting on (the repeats are counted there), and all on. Magi looks at each chapter once for "main"'s code and once for this one's, and no panel is saved. Counts per chapter, in <checks>/64/<label>/counts.json and counts.md; the pages to look at are in "notes". The lines moved to their speaker are compared with the ones checked by eye ("benchmarks/speaker-moves.json": "right" is whether Magi had the right speaker, null if not checked yet).
    """
    import copy

    from panelyze.magi import (
        get_boxes_on_page,
        get_crop_boxes_and_flags,
        get_hidden_texts,
        get_line_panels,
        get_page_with_texts_blanked,
        get_text_home,
    )

    def find_once(magi):
        find, found = magi.predict_panels, {}

        def predict_panels(pages, direction="rtl"):
            # A webtoon's panels depend on "Show full characters".
            key = (direction, direction == "webtoon" and magi.show_full_characters)
            if key not in found:
                found[key] = find(pages, direction)
            return copy.deepcopy(found[key])

        magi.predict_panels = predict_panels
        magi.save_cropped_panels = lambda *args, **kwargs: None
        return found

    magi = Magi()
    main_magi = get_main_magi_module().Magi()
    main_magi._panels_model = magi.panels_model
    found, main_found = find_once(magi), find_once(main_magi)
    magi.hide_repeated_text = True
    rows, moves = [], []
    for folder in get_chapter_folders(folders):
        pages = magi.get_chapter_pages_image_numpy_array(folder)
        found.clear()
        main_found.clear()

        def run_with(
            runner,
            full_characters=False,
            with_speaker=False,
            pages=pages,
            folder=folder,
        ):
            runner.show_full_characters = full_characters
            runner.bubbles_with_speaker = with_speaker
            return runner.get_panels_using_local_cpu(
                pages,
                label,
                os.path.join(CHECKS, "panels"),
                chapter_input_directory=folder,
                reading_direction="auto",
                group_by_page=True,
            )

        before = run_with(main_magi)
        results = {
            "off": run_with(magi),
            "speaker": run_with(magi, with_speaker=True),
            "all": run_with(magi, full_characters=True, with_speaker=True),
        }
        row = dict.fromkeys(
            (
                "pages",
                "lines",
                "pages that differ from main with everything off",
                "lines missing",
                "kept lines touched",
                "other lines moved",
                "repeats erased",
                "repeats left on the art",
                "lines moved to their speaker",
                "characters given an image",
                "panels grown for a character",
            ),
            0,
        )
        row = {"chapter": get_chapter_name(folder), **row, "notes": []}
        row["pages"] = len(pages)
        row["pages that differ from main with everything off"] = sum(
            to_list(a["panels"]) != to_list(b["panels"])
            for a, b in zip(before, results["off"])
        )
        for number, page in enumerate(pages if len(before) == len(pages) else []):
            off = results["off"][number]
            if off.get("is_essential_text") is None:
                continue
            lines = get_boxes_on_page(
                [t for t, f in zip(off["texts"], off["is_essential_text"]) if f], page
            )
            row["lines"] += len(lines)
            off_boxes, _ = get_crop_boxes_and_flags(page, off)
            for setting in ("speaker", "all"):
                result = results[setting][number]
                boxes, own = get_crop_boxes_and_flags(page, result)
                moved = [line for line, _ in result["speaker_lines"]]
                # One list per image that can be cut, like "boxes".
                hidden_lines = get_hidden_texts(
                    boxes,
                    get_boxes_on_page(
                        [
                            t
                            for t, f in zip(
                                result["texts"], result["is_essential_text"]
                            )
                            if f
                        ],
                        page,
                    ),
                    own,
                    get_line_panels(result),
                )
                # The panels that aren't a character's own, as with the settings off.
                panels = [i for i, is_own in enumerate(own) if not is_own]
                if setting == "speaker":
                    row["lines moved to their speaker"] += len(moved)
                    row["notes"] += [f"p{number + 1}: {line} moved" for line in moved]
                    moves += [(row["chapter"], number + 1, tuple(m)) for m in moved]
                else:
                    speaker_boxes, _ = get_crop_boxes_and_flags(
                        page, results["speaker"][number]
                    )
                    row["characters given an image"] += sum(own)
                    row["panels grown for a character"] += sum(
                        boxes[i] != box for i, box in zip(panels, speaker_boxes)
                    )
                blanked = []
                for hidden_here in hidden_lines:
                    image, left = page, 0
                    if hidden_here:
                        image, left = get_page_with_texts_blanked(
                            page, hidden_here, get_boxes_on_page(result["texts"], page)
                        )
                    blanked.append(image)
                    if setting == "speaker":
                        row["repeats erased"] += len(hidden_here) - left
                        row["repeats left on the art"] += left
                for line in lines:
                    home = get_text_home(line, boxes, own, get_line_panels(result))
                    home_before = get_text_home(line, off_boxes)
                    if home is None:
                        row["lines missing"] += home_before is not None
                        continue
                    x0, y0, x1, y1 = line
                    # A few specks of paper next to the letters may turn pure white.
                    change = numpy.abs(
                        blanked[home][y0:y1, x0:x1].astype(int) - page[y0:y1, x0:x1]
                    )
                    if change.max(initial=0) > 8:
                        row["kept lines touched"] += 1
                        row["notes"].append(f"p{number + 1}: {line} touched")
                    if line not in moved and (
                        home not in panels or panels.index(home) != home_before
                    ):
                        row["other lines moved"] += 1
                        row["notes"].append(f"p{number + 1}: {line} in another panel")
        rows.append(row)
        print(row, flush=True)
        save_json(os.path.join(CHECKS, "64", label, "counts.json"), rows)
    chapters = {row["chapter"] for row in rows}
    checked = {
        (move["chapter"], move["page"], tuple(move["line"])): move["right"]
        for move in load_json(SPEAKER_MOVES)
        if move["chapter"] in chapters
    }
    print("Lines moved that weren't before:", sorted(set(moves) - set(checked)))
    print("Lines that don't move anymore:", sorted(set(checked) - set(moves)))
    answers = [checked.get(move) for move in moves]
    print(f"Right speaker: {answers.count(True)}, wrong: {answers.count(False)}")
    columns = [name for name in rows[0] if name != "notes"]
    table = "\n".join(
        [
            "| " + " | ".join(columns) + " |",
            "|" + "---|" * len(columns),
            *(
                "| " + " | ".join(str(row[name]) for name in columns) + " |"
                for row in rows
            ),
        ]
    )
    print(table)
    with open(
        os.path.join(CHECKS, "64", label, "counts.md"), "w", encoding="utf-8"
    ) as file:
        file.write(table + "\n")


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    if command == "run":
        run(arguments[0], arguments[1:])
    elif command == "order":
        order(arguments[0], arguments[1:])
    elif command == "compare":
        compare(*arguments)
    elif command == "links":
        draw_links(*arguments)
    elif command == "compare-order":
        compare_order(*arguments)
    elif command == "lost":
        lost(*arguments)
    elif command == "settings":
        settings(arguments[0], arguments[1:])
    else:
        sys.exit(__doc__)
