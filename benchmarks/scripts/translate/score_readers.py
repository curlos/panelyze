# Count each reader's wrong words against a reference reading. Args: reference_json reader_json [reader_json ...] [--chars]
#   "--chars": count wrong characters instead of words (Chinese and Korean, where a word isn't split by spaces the same way).
# The reference is {"06": [texts of page 06's boxes], ..., "unsure": [...]} (page numbers as in the crops' names); a reader's file is a list of pages, each a list of texts.
# Words are compared without capitals and punctuation, with words split over two lines joined, two ways: with the accent marks (what the translator gets), and without them (letters only).
# Japanese sound effects and boxes with two columns (left out of the reference's "unsure" crops) are skipped.
import json
import re
import sys
import unicodedata


def words(text, keep_accents=True):
    # A word split over two lines ("ASOM- BRADOS", "real-mente") counts as the whole word, whether the reader kept the split or joined it (on both sides, so a real hyphenated word like "Presi-chan" is compared fairly too).
    text = re.sub(r"(\w)-\s*(\w)", r"\1\2", text)
    text = unicodedata.normalize(
        "NFC", text.lower().replace("đ", "d" if not keep_accents else "đ")
    )
    if not keep_accents:
        text = "".join(
            character
            for character in unicodedata.normalize("NFD", text)
            if unicodedata.category(character) != "Mn"
        )
    if by_characters:
        return [character for character in text if character.isalnum()]
    return re.findall(r"\w+", text)


def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, word in enumerate(a, start=1):
        current = [i]
        for j, other in enumerate(b, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (word != other),
                )
            )
        previous = current
    return previous[-1]


by_characters = "--chars" in sys.argv
arguments = [argument for argument in sys.argv[1:] if argument != "--chars"]
reference = json.load(open(arguments[0], encoding="utf-8"))
# The crops the reference couldn't judge fairly (Japanese sound effects, two columns): its "skip" list, or the Vietnamese ones.
skipped = set(reference.get("skip", ["09-09", "20-10", "12-02", "18-05", "20-05"]))
for path in arguments[1:]:
    readings = json.load(open(path, encoding="utf-8"))
    counts = {True: [0, 0], False: [0, 0]}
    for page, texts in reference.items():
        if page in ("unsure", "skip"):
            continue
        for number, text in enumerate(texts):
            if f"{page}-{number:02}" in skipped:
                continue
            for keep_accents in (True, False):
                expected = words(text, keep_accents)
                counts[keep_accents][0] += edit_distance(
                    expected, words(readings[int(page)][number], keep_accents)
                )
                counts[keep_accents][1] += len(expected)
    (wrong, total), (wrong_letters, _) = counts[True], counts[False]
    unit = "characters" if by_characters else "words"
    print(
        f"{path}: {wrong}/{total} {unit} wrong ({wrong / total:.0%}); without accents {wrong_letters} ({wrong_letters / total:.0%})"
    )
