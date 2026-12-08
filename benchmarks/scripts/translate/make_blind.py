# Numbered page images + line list for a blind reference. Args: repo chapter_dir translation.json out_dir
import sys
import json
import os

sys.path.insert(0, sys.argv[1])
from panelyze import translate
from PIL import Image

chapter, saved, out = sys.argv[2], json.load(open(sys.argv[3])), sys.argv[4]
lines = {}
for p in saved["pages"]:
    page = Image.open(os.path.join(chapter, p["file"])).convert("RGB")
    translate.get_numbered_page_image(page, [line["box"] for line in p["lines"]]).save(
        os.path.join(out, p["file"].rsplit(".", 1)[0] + "-numbered.png")
    )
    lines[p["file"]] = [line["source"] for line in p["lines"]]
json.dump(
    lines, open(os.path.join(out, "lines.json"), "w"), ensure_ascii=False, indent=1
)
