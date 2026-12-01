# The reader benchmark's table: for each reader and language, the share of words wrong (characters for Chinese, Korean and Japanese) and the seconds per box. Args: benchmarks_dir
# Each language folder has reference.json and one <reader>.json per reader (see read_crops.py and score_readers.py); the Magi or Hayai reading is magi/readings.json.
import json
import os
import re
import subprocess
import sys

folder = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
LANGUAGES = [
    "shachou-ch3-vi",
    "shachou-ch3-en",
    "shachou-ch3-es",
    "shachou-ch3-fr",
    "shachou-ch3-pt",
    "kininatteru-pl",
    "shachou-ch3-uk",
    "shachou-ch3-zh",
    "kaguya-ko",
    "shachou-ch3-ja",
]
BY_CHARACTERS = {"shachou-ch3-zh", "kaguya-ko", "shachou-ch3-ja"}
READERS = {
    "Magi (Hayai for ja)": "magi/readings.json",
    "PaddleOCR (PP-OCRv6)": "rapidocr.json",
    "EasyOCR": "easyocr.json",
    "Qwen3-VL 4B": "qwen3-vl-4b-instruct.json",
    "Qwen3-VL 2B": "qwen3-vl-2b-instruct.json",
    "Qwen3-VL 4B, page": "qwen-page.json",
    "Qwen3-VL 4B, grid": "grid-qwen3-vl-4b.json",
    "Qwen3-VL 2B, grid": "grid-qwen3-vl-2b.json",
    "Qwen3.5 4B": "qwen3.5-4b.json",
    "Qwen3.5 2B": "qwen3.5-2b.json",
    "GLM-OCR": "glm-ocr-latest.json",
    "Gemma 4 E4B": "gemma4-e4b.json",
    "MiniCPM-V 8B": "minicpm-v-8b.json",
    "Granite 3.2 Vision 2B": "granite3.2-vision-2b.json",
    "DeepSeek-OCR": "deepseek-ocr-3b-clean.json",
    "Windows OCR": "winocr.json",
}


def score(language, path):
    # Vietnamese's Qwen3-VL 4B run was the first one, named qwen.json.
    if language == "shachou-ch3-vi" and path == "qwen3-vl-4b-instruct.json":
        path = "qwen.json"
    full = os.path.join(folder, language, path)
    if not os.path.exists(full):
        return None
    arguments = [
        sys.executable,
        "-X",
        "utf8",
        os.path.join(here, "score_readers.py"),
        os.path.join(folder, language, "reference.json"),
        full,
    ]
    if language in BY_CHARACTERS:
        arguments.append("--chars")
    output = subprocess.run(
        arguments, capture_output=True, text=True, encoding="utf-8"
    ).stdout
    match = re.search(r"wrong \((\d+)%\)", output)
    return int(match.group(1)) if match else None


def seconds_per_box(language, path):
    timing = os.path.join(
        folder,
        language,
        path.replace(".json", "-time.json").replace("-clean-time", "-time"),
    )
    if not os.path.exists(timing):
        return None
    data = json.load(open(timing))
    return data["seconds"] / data["boxes"] if data.get("boxes") else None


short = [language.split("-")[-1] for language in LANGUAGES]
print("| Reader | " + " | ".join(short) + " | s per box |")
print("|---" * (len(LANGUAGES) + 2) + "|")
for name, path in READERS.items():
    scores = [score(language, path) for language in LANGUAGES]
    speeds = [
        speed
        for speed in (seconds_per_box(language, path) for language in LANGUAGES)
        if speed
    ]
    cells = ["–" if value is None else f"{value}%" for value in scores]
    speed = f"{sum(speeds) / len(speeds):.1f}" if speeds else "–"
    print(f"| {name} | " + " | ".join(cells) + f" | {speed} |")
