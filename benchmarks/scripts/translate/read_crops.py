# Read the text box crops saved by run_reader.py (reader "magi") with another reader, timing it. Args: run_dir reader out_json [language]
#   reader:
#     "ollama:<model>": a vision model through Ollama, one call per box (qwen3-vl:4b-instruct, qwen3-vl:2b-instruct, deepseek-ocr:3b, MedAIBase/PaddleOCR-VL:0.9b).
#     "qwen-page": Qwen3-VL 4B, one call per page: the page with its boxes numbered in red, answering one text per box.
#     "rapidocr": PaddleOCR's models on ONNX, CPU. PP-OCRv6 (Chinese, Japanese and ~50 Latin-script languages) unless "language" is korean, cyrillic, arabic or thai (their PP-OCRv5 models).
#     "easyocr": EasyOCR on the CPU, with "language" as EasyOCR's codes joined by "+" (default "vi+en").
#     "grid:<model>": a vision model through Ollama, up to 9 boxes in one call: the crops side by side in one image, each with a big red number, answering one text per number.
#     "winocr": Windows' own OCR (Windows.Media.Ocr), with "language" as a Windows language tag (default "en-US"; only the languages whose Windows language pack is installed).
# With PARALLEL=<n> in the environment, the Ollama readers send n requests at once (Ollama answers several at a time on one model).
# The answer is a list of pages, each a list of texts in the boxes' order: what run_reader.py and score_readers.py take.
# PaddleOCR and EasyOCR aren't in the app's venv: run them with a throwaway venv that has "rapidocr onnxruntime" or "easyocr".
import base64
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

run_dir, reader, out_json = sys.argv[1:4]
language = sys.argv[4] if len(sys.argv) > 4 else ""
boxes = json.load(open(os.path.join(run_dir, "boxes.json"), encoding="utf-8"))
# Each reader's own way of being asked (the OCR models were trained on one fixed prompt).
PROMPTS = {
    "deepseek-ocr:3b": "Free OCR.",
    "MedAIBase/PaddleOCR-VL:0.9b": "OCR:",
    "glm-ocr:latest": "Text Recognition:",
}
COPY_PROMPT = "Copy the text in this image exactly as it is written, in its own language, with every accent mark. Don't translate it. Answer with the text only, on one line."


def ask_ollama(model, prompt, image_path, schema=None, num_predict=200):
    import requests

    body = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [
                    base64.b64encode(open(image_path, "rb").read()).decode("ascii")
                ],
            }
        ],
        "stream": False,
        "options": {"temperature": 0, "num_predict": num_predict},
    }
    if schema:
        body["format"] = schema
    # Models with a thinking mode would think first, and the thinking used up the answer's length (Gemma 4 answered "" for most boxes).
    if model.startswith(("qwen", "gemma")):
        body["think"] = False
    response = requests.post("http://localhost:11434/api/chat", json=body, timeout=600)
    if not response.ok:
        # Ollama stops a model stuck repeating itself with a 500 ("repeat limit"): like the app, try once more with a small penalty on repeats, then give up on this box only.
        print("retrying after", response.status_code, response.text[:100], flush=True)
        body["options"]["repeat_penalty"] = 1.1
        response = requests.post(
            "http://localhost:11434/api/chat", json=body, timeout=600
        )
        if not response.ok:
            print("gave up on this box:", response.status_code, flush=True)
            return ""
    return response.json()["message"]["content"].strip()


read_page = None


def join_lines(lines):
    """
    The text of an OCR's lines ((corner points, text) pairs) in reading order: vertical columns (taller than wide, as in Chinese and Japanese manga) right to left, lines across top to bottom, then left to right.
    """

    def size(points):
        xs, ys = [point[0] for point in points], [point[1] for point in points]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

    vertical = [line for line in lines if size(line[0])[3] > 1.5 * size(line[0])[2]]
    if len(vertical) > len(lines) / 2:
        ordered = sorted(
            lines, key=lambda line: (-round(size(line[0])[0] / 10), size(line[0])[1])
        )
    else:
        ordered = sorted(
            lines, key=lambda line: (round(size(line[0])[1] / 10), size(line[0])[0])
        )
    return " ".join(text for _, text in ordered)


if reader.startswith("ollama:"):
    model = reader.split(":", 1)[1]

    def read(path):
        # One line, like the other readers (the OCR models answer line by line).
        return " ".join(
            ask_ollama(model, PROMPTS.get(model, COPY_PROMPT), path).split()
        )
elif reader == "qwen-page":
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    from PIL import Image
    from panelyze import translate

    def read_page(index, page):
        if not page["boxes"]:
            return []
        image = translate.get_numbered_page_image(
            Image.open(os.path.join(run_dir, "..", "pages", page["page"])).convert(
                "RGB"
            ),
            page["boxes"],
        )
        path = os.path.join(run_dir, f"numbered-{index:02}.jpg")
        image.save(path, quality=90)
        schema = translate.get_translation_schema(len(page["boxes"]))
        schema["properties"].pop("new_glossary")
        schema["required"].remove("new_glossary")
        prompt = (
            f"Each text box on this manga page has a red number (1 to {len(page['boxes'])}). For each number, copy the text inside that box exactly as written, "
            'in its own language and script, with every accent mark. Don\'t translate. Join its lines with spaces. Answer in JSON: {"lines": {"1": "...", ...}}.'
        )
        answer = ask_ollama(
            "qwen3-vl:4b-instruct",
            prompt,
            path,
            schema,
            num_predict=500 + 250 * len(page["boxes"]),
        )
        try:
            lines = json.loads(answer)["lines"]
        except (ValueError, KeyError):
            # Cut off or not JSON: the page counts as not read (every box wrong), so the run goes on.
            print("couldn't read the answer for page", index, answer[-100:], flush=True)
            lines = {}
        return [
            " ".join(lines.get(str(number), "").split())
            for number in range(1, len(page["boxes"]) + 1)
        ]
elif reader.startswith("grid:"):
    from PIL import Image, ImageDraw, ImageFont

    grid_model = reader.split(":", 1)[1]
    GRID_SIZE, CELL, LABEL = 9, 360, 48

    def read_grid(paths, tag):
        # The crops in a 3-wide grid, each shrunk to fit its cell (never enlarged), with its number in a red label on its left.
        columns = min(3, len(paths))
        rows = (len(paths) + columns - 1) // columns
        image = Image.new("RGB", (columns * (CELL + LABEL), rows * CELL), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("arialbd.ttf", 32)
        for number, path in enumerate(paths, start=1):
            crop = Image.open(path).convert("RGB")
            crop.thumbnail((CELL - 8, CELL - 8))
            x, y = (
                ((number - 1) % columns) * (CELL + LABEL),
                ((number - 1) // columns) * CELL,
            )
            draw.rectangle((x, y, x + LABEL - 4, y + LABEL - 4), fill="red")
            draw.text(
                (x + (LABEL - 4) // 2, y + (LABEL - 4) // 2),
                str(number),
                font=font,
                fill="white",
                anchor="mm",
            )
            image.paste(crop, (x + LABEL, y + 4))
            draw.rectangle(
                (x + LABEL - 1, y + 3, x + LABEL + crop.width, y + 4 + crop.height),
                outline="red",
                width=2,
            )
        grid_path = os.path.join(run_dir, f"grid-{tag}.jpg")
        image.save(grid_path, quality=92)
        numbers = [str(number) for number in range(1, len(paths) + 1)]
        schema = {
            "type": "object",
            "properties": {
                "lines": {
                    "type": "object",
                    "properties": {number: {"type": "string"} for number in numbers},
                    "required": numbers,
                }
            },
            "required": ["lines"],
        }
        prompt = (
            f"This image has {len(paths)} pictures from a manga, each with a red number on its left (1 to {len(paths)}). For each number, copy the text in that picture exactly as written, "
            'in its own language and script, with every accent mark. Don\'t translate. Join its lines with spaces. Answer in JSON: {"lines": {"1": "...", ...}}.'
        )
        answer = ask_ollama(
            grid_model, prompt, grid_path, schema, num_predict=500 + 250 * len(paths)
        )
        try:
            lines = json.loads(answer)["lines"]
        except (ValueError, KeyError):
            print("couldn't read the answer for", tag, answer[-100:], flush=True)
            lines = {}
        return [" ".join(lines.get(number, "").split()) for number in numbers]

    def read_page(index, page):
        paths = [
            os.path.join(run_dir, "crops", f"{index:02}-{number:02}.png")
            for number in range(len(page["boxes"]))
        ]
        groups = [
            paths[start : start + GRID_SIZE]
            for start in range(0, len(paths), GRID_SIZE)
        ]
        return [
            text
            for group_number, group in enumerate(groups)
            for text in read_grid(group, f"{index:02}-{group_number}")
        ]
elif reader == "winocr":
    import asyncio
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage import FileAccessMode, StorageFile

    engine = OcrEngine.try_create_from_language(Language(language or "en-US"))
    if engine is None:
        raise SystemExit(
            f"Windows has no OCR for {language}: its language pack isn't installed"
        )

    async def recognize(path):
        file = await StorageFile.get_file_from_path_async(os.path.abspath(path))
        stream = await file.open_async(FileAccessMode.READ)
        bitmap = await (
            await BitmapDecoder.create_async(stream)
        ).get_software_bitmap_async()
        result = await engine.recognize_async(bitmap)
        return " ".join(line.text for line in result.lines)

    def read(path):
        return asyncio.run(recognize(path))
elif reader == "rapidocr":
    from rapidocr import RapidOCR, LangRec, ModelType, OCRVersion

    if language:
        engine = RapidOCR(
            params={
                "Rec.lang_type": LangRec(language),
                "Rec.ocr_version": OCRVersion.PPOCRV5,
                "Rec.model_type": ModelType.MOBILE,
            }
        )
    else:
        # Its default, PP-OCRv6: one model for Chinese, Japanese, English, Vietnamese and ~50 other Latin-script languages, so the page's language isn't needed.
        engine = RapidOCR()

    def read(path):
        result = engine(path)
        if not result.txts:
            return ""
        return join_lines(list(zip(result.boxes, result.txts)))
elif reader == "easyocr":
    import easyocr

    engine = easyocr.Reader((language or "vi+en").split("+"), gpu=False, verbose=False)

    def read(path):
        return join_lines([(points, text) for points, text, _ in engine.readtext(path)])
else:
    raise SystemExit(f"unknown reader {reader}")

parallel = int(os.environ.get("PARALLEL", "1"))
started = time.time()
with ThreadPoolExecutor(parallel) as pool:
    if read_page:
        texts = list(pool.map(read_page, range(len(boxes)), boxes))
    else:
        paths = [
            [
                os.path.join(run_dir, "crops", f"{index:02}-{number:02}.png")
                for number in range(len(page["boxes"]))
            ]
            for index, page in enumerate(boxes)
        ]
        flat = list(
            pool.map(read, [path for page_paths in paths for path in page_paths])
        )
        texts, start = [], 0
        for page_paths in paths:
            texts.append(flat[start : start + len(page_paths)])
            start += len(page_paths)
for index, page_texts in enumerate(texts):
    print(index, page_texts, flush=True)
seconds = round(time.time() - started, 1)
json.dump(texts, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(reader, "read", sum(len(page) for page in texts), "boxes in", seconds, "s")
json.dump(
    {"reader": reader, "seconds": seconds, "boxes": sum(len(page) for page in texts)},
    open(out_json.replace(".json", "-time.json"), "w"),
)
