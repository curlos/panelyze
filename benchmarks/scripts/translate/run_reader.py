# Translate a chapter with a chosen reader for the pages that aren't Japanese, timing the reading and the translator. Args: repo chapter_dir out_dir model target reader [--read-only]
#   "--read-only": stop once the text is read (only the crops, boxes and readings are saved; nothing is translated), with every page read as not Japanese.
#   "--read-only --japanese": the same, but every page is read as Japanese, as the app does (its lower threshold, the text grown past Magi's box, Hayai): with reader "magi", Hayai's texts are saved as the readings.
#   reader "magi": the app's own reader (Magi's). Also saves every box it reads as a crop in out_dir/crops/ and the boxes in out_dir/boxes.json, for the other readers.
#   reader "<file>.json": the texts another reader read from those crops (see read_crops.py), used instead of Magi's.
import json
import os
import sys
import time

sys.path.insert(0, sys.argv[1])
from panelyze import translate
from panelyze.utils import list_images

chapter, out, model, target, reader = sys.argv[2:7]
read_only = "--read-only" in sys.argv[7:]
japanese = "--japanese" in sys.argv[7:]
# "--not-japanese": every page read as not Japanese also when translating (Chinese pages, which would count as Japanese and go to Hayai).
not_japanese = "--not-japanese" in sys.argv[7:]
names = [os.path.basename(path) for path in list_images(chapter)]
settings = {
    "engine": "ollama",
    "model": model,
    "target_language": target,
    "keep_honorifics": True,
    "font": "Bubble Sans",
    "send_page_image": True,
    "api_key": "",
}
if not read_only:
    translate.check_engine_ready(settings)
os.makedirs(out, exist_ok=True)

original_read_latin = translate.read_latin
reading_time = []


def read_latin(magi, pages, boxes_on_each_page, read=None):
    started = time.time()
    if reader == "magi":
        texts = (read or original_read_latin)(magi, pages, boxes_on_each_page)
        os.makedirs(os.path.join(out, "crops"), exist_ok=True)
        boxes = []
        for index, (page, page_boxes) in enumerate(zip(pages, boxes_on_each_page)):
            for number, box in enumerate(page_boxes):
                x0, y0, x1, y1 = box
                # A small margin, so letters touching Magi's box aren't cut.
                page.crop(
                    (
                        max(0, x0 - 6),
                        max(0, y0 - 6),
                        min(page.width, x1 + 6),
                        min(page.height, y1 + 6),
                    )
                ).save(os.path.join(out, "crops", f"{index:02}-{number:02}.png"))
            boxes.append(
                {
                    "page": names[index],
                    "boxes": [list(map(int, box)) for box in page_boxes],
                }
            )
        json.dump(
            boxes,
            open(os.path.join(out, "boxes.json"), "w", encoding="utf-8"),
            ensure_ascii=False,
            indent=1,
        )
        json.dump(
            texts,
            open(os.path.join(out, "readings.json"), "w", encoding="utf-8"),
            ensure_ascii=False,
            indent=1,
        )
    else:
        # The other reader's texts, page by page, in the same box order.
        texts = json.load(open(reader, encoding="utf-8"))
        assert [len(page_texts) for page_texts in texts] == [
            len(page_boxes) for page_boxes in boxes_on_each_page
        ], "the boxes changed since the crops were saved"
    reading_time.append(round(time.time() - started, 1))
    if read_only:
        print("reading (s)", reading_time)
        raise SystemExit(0)
    return texts


translate.read_latin = read_latin
if japanese:
    # Every page as Japanese: Hayai reads every box, and its crops and texts are saved like Magi's.
    original_read_japanese = translate.read_japanese
    translate.find_japanese_pages = lambda pages, boxes_on_each_page: (
        [True] * len(pages)
    )
    translate.read_japanese = lambda pages, boxes_on_each_page: read_latin(
        None,
        pages,
        boxes_on_each_page,
        lambda magi, pages, boxes: original_read_japanese(pages, boxes),
    )
elif read_only or not_japanese:
    # Every box gets a crop for the other readers, also on Chinese pages (which would count as Japanese and go to Hayai).
    translate.find_japanese_pages = lambda pages, boxes_on_each_page: (
        [False] * len(pages)
    )
llm_times = []
original_translate_page = translate.translate_page


def timed(*args, **kwargs):
    started = time.time()
    result = original_translate_page(*args, **kwargs)
    llm_times.append(round(time.time() - started, 1))
    return result


translate.translate_page = timed
started = time.time()
translate.translate_chapter(chapter, names, out, settings)
print(
    "reading (s)",
    reading_time,
    "LLM per page (s)",
    llm_times,
    "total (s)",
    round(time.time() - started),
)
json.dump(
    {"reading_s": reading_time, "llm_s_per_page": llm_times},
    open(os.path.join(out, "times.json"), "w"),
    indent=1,
)
