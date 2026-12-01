# 36. Better text reading: a second OCR and a word check

Related: [#35 bubbles shown once](35-panels-without-repeats-and-closer-shots.md), [#37 better voices](37-better-voices.md), [#1 translate Japanese pages](01-translate-japanese-pages.md)

New item, not on the roadmap yet. **Draft from the user's ideas (2026-11-22), not researched yet**: written from what's already known, to be checked and researched before building.

## 1. Summary

Magi finds the text boxes very well, but its reading of the words (OCR) makes mistakes, especially with unusual comic fonts. The text it reads goes into the transcript, the voice, and (with spec 1) translation, so mistakes are heard and seen.

Two ideas, which can be combined:
1. **A second OCR:** keep Magi for **finding** the text boxes, but read each box's picture with a stronger OCR made for reading text.
2. **A word check:** run Magi's text through a dictionary and context check. A word that isn't a real word (e.g. "yedj" for "yes") is probably a misreading, and the words around it suggest the right one.

### Reading other languages for Translate (added 2026-11-23)

Spec 1's Translate reads Japanese with Hayai OCR, and that works well. Every other source language (Spanish, French, Indonesian and the rest of the 30 Latin-script languages) is read by Magi's reader, which was trained on printed English. It garbles them: "¿Puedes por favor despertar a Yuichi?" came out as "Yuna, episodes for favor desperate a yuichi". English pages read fine.

So for those languages the reader is what holds translation back, not the translator:
- **PLaMo 3 Translate** made the fewest mistakes for Japanese → English. It also knows 21 of our languages, but it only gets the text, never the page, so it passes the reader's mistakes straight through ("Are you Miranda?").
- **TranslateGemma 12B and Qwen3-VL**, which see the page, fix most of them. That's the only reason they're the default for other pairs (`benchmarks/translate.md`, "Other language pairs" and "New languages").
- With a good reader, PLaMo could be the default for other pairs too, and it's 3–10× faster than TranslateGemma 12B.

What this adds to the spec:
- The second OCR must read the Latin-script source languages in `translate.LANGUAGES`, not only English.
- It must run on Windows as well as the Mac (specs 10 and 32). That makes PaddleOCR and EasyOCR the first local candidates (multilingual, both systems). Apple Vision can only be a Mac-only extra.
- Test set: add Spanish bubbles (Soul Anomaly ch. 1, which also has the official English) and at least one other language, such as the Indonesian Soul Anomaly chapter in `benchmarks/test-chapters.md`.
- Translation check: rerun the Soul Anomaly Spanish → English comparison with the new reader, for PLaMo 8B, TranslateGemma 12B and Qwen3-VL 4B. If PLaMo comes out best, make it the default for the pairs it knows (`default_for` in `translate.OLLAMA_MODELS`).
- When it's done, remove the "reading is unreliable" note that Translate shows for these languages (spec 1).

**Later, maybe: Korean and Chinese as source languages** (noted 2026-11-25). Translate only offers Japanese and Latin-script languages; the README says Korean, Chinese, Cyrillic and right-to-left languages aren't supported yet. Of those, Korean and Chinese *sources* would matter most to the user: untranslated manhwa and manhua are a big share of raws, read in English. The translators already know them (TranslateGemma, Qwen3-VL), and the target stays English, so the lettering doesn't change. It needs:
- A reader for Korean and Chinese: the same multilingual OCR picked above if it reads them well (PaddleOCR reads both), or Baberu OCR for Chinese (spec 1, §3).
- Checking that Magi finds the text boxes on full-color webtoon strips (Pages to Panels already joins them into one long strip, see `join_webtoon_strip`).
- `LANGUAGES` in `translate.py`: Korean and Chinese as source only (like Japanese), and the "spaces between characters" clean-up that Japanese gets.
- A test chapter in each with an official English version, added to `benchmarks/test-chapters.md`.

Other targets (Russian, Korean, Arabic …) need fonts and lettering changes (Cyrillic: a font; Chinese/Korean: a CJK font and line breaks by character; right to left: shaping support), and aren't planned.

### Measured in spec 1: which reader for Translate (2026-11-25, moved here 2026-11-30)

Spec 1 benchmarked the readers for Translate's pages that aren't Japanese, then left building one for this spec. Full tables, pages and scripts: `benchmarks/translate.md`, "Which reader for pages that aren't Japanese" (on main after spec 1 is merged).

- **Ten languages, the same text boxes** (Shachou ch. 3 in Vietnamese, English, Spanish, French, Portuguese, Chinese, Ukrainian and Japanese; Polish and Korean from other series; Arabic and Thai by eye). Share of words wrong, characters for Chinese, Korean and Japanese:
  - **Magi** today: 94% Vietnamese, 5% English, 29–50% Spanish/French/Portuguese/Polish, 108% Ukrainian, 149% Chinese, 68% Korean. It makes up English for scripts it can't read.
  - **Qwen3.5 4B** through Ollama (3.3 GB): 1–18% on every language (Vietnamese is the hardest), **0.6 s a box** with 4 boxes sent at once. **The recommended reader.**
  - Qwen3-VL 4B: about the same reading, but Ollama can't run it 4 at once, so it's slower.
  - PaddleOCR PP-OCRv6 (CPU, 0.2 s a box): 12–15% on Spanish, French, Portuguese and Chinese, weak on Vietnamese and Ukrainian, and a new package. EasyOCR, GLM-OCR, MiniCPM-V, Granite Vision, DeepSeek-OCR and Windows OCR were all worse.
  - **Hayai stays for Japanese** (0%).
- **Mixed pages:** some teams leave the Japanese title and sound effects on their pages, which then count as Japanese and Hayai reads their Vietnamese lines too. The reader has to be picked **per box**, not per page.
- **Better reading gives better translations:** TranslateGemma 12B into English, the same pages, from Magi's reading and from Qwen's (Vietnamese, Chinese, Spanish examples in the benchmarks).

So this spec's "second OCR" for Translate is settled: Qwen3.5 4B, Hayai for Japanese, Magi as the fallback when Qwen isn't installed. The Mac (M1) speed is still to be measured. The plan written in spec 1 for building it:
- In `translate.py`: a `READERS` table like `OLLAMA_MODELS`; `get_reader(settings)` (Automatic: the best one installed, otherwise Magi); `read_boxes` instead of `read_latin` for boxes that aren't Japanese.
- Per box: kana means Japanese, hanzi without kana means Chinese; on a Japanese page, a box Hayai reads as Latin, Hangul or Cyrillic is read again with the chosen reader.
- Ollama reader downloaded like the translators; it reads every page first and is unloaded before translating, so two models never share the graphics card.
- A "Text reader" setting under Model (`translate_reader`), named in the Pipeline review row, and each page's reader saved in `translation.json`.
- Chinese, Korean and Russian accepted as page languages (TranslateGemma and Qwen; PLaMo stays Japanese only), and the README's "not supported yet" line updated: they can be translated from, not into.
- The Magi-based video and Pages to Panels text (the rest of this spec) can use the same reader later.

## 2. Is it doable?

Yes. The text boxes are already found, so each one can be cropped and read again. The word check can start small: `pyspellchecker` is already installed (spec 17).

## 3. What's already true

| Claim | Status |
|---|---|
| Magi misreads some words | ✅ Shachou ch. 3 and ch. 8 (spec 17): "Presi- dental" (presidential), "JOMEONE" (someone), "work- Ries" (wor- ries), "Proba- sly", "conversa- lion", "emban- rassing", "hallucti- nation", "IsHizumi"; Shachou ch. 3 on the Windows PC (2026-11-24): "walking on eggghells" (eggshells), which the voice then reads as written |
| Words split over two lines are joined for the voice when that makes a real word | ✅ Spec 17 (`join_words_split_across_lines`, using pyspellchecker). Checked 2026-11-24: "Presi- dential" → "Presidential" and "egg- shells" → "eggshells", but when Magi misreads one half, the joined word isn't real and nothing is joined: "Presi- dental", "conversa- lion", "emban- rassing", "hallucti- nation" stay split. **Idea (the user, 2026-11-24): then try the closest real word** (pyspellchecker's `correction`, at most 1–2 letters off: "presidental" → "presidential", "conversalion" → "conversation"), and measure it on the test set so it doesn't turn names or slang into other words |
| The text boxes' positions are saved | ✅ `magi-data.json` (video) and `panel-text.json` (Pipeline) |
| The transcript can be edited by hand and is then reused | ✅ `transcript.txt` next to the video |

## 4. Recommended approach + alternatives

1. **Build a small test set first:** about 100 bubbles from the test chapters, with the right text typed by hand. Count how many words each option gets wrong.
2. **Compare second OCRs** on each text box's crop (candidates from what's known; to be checked):

   | Option | Notes |
   |---|---|
   | Apple Vision (macOS text recognition, through pyobjc) | Free, on the Mac, fast, good with English. Mac only (the app is Mac only anyway). |
   | PaddleOCR / EasyOCR | Free and local; quality on hand-lettered comic fonts to be tested |
   | Tesseract | Free, but usually weak on comic fonts |
   | A vision LLM (Claude, Gemini) reading the bubble crops | Probably the best, but costs money per chapter and needs a key and internet |
   | manga-ocr | Japanese only: for spec 1, not English |

3. **Word check:** for each word that isn't in the dictionary:
   - when the two OCRs disagree, prefer the reading that's real words;
   - otherwise, suggest the closest real word that fits the sentence (a small local language model, or an LLM), and only change it when it's clearly better;
   - never change names, made-up words or sound effects ("IsHizumi", "Skedaddle"): only fix a word when the fix is clearly more likely, and keep a list of names per series.
4. Keep Magi's original text in `magi-data.json`, so a bad fix can be undone.

| Alternative | Why not (alone) |
|---|---|
| Only a dictionary check | Can't tell "IsHizumi" (a name) from a misreading, and can't pick between several close words without context |
| Replace Magi completely | Magi's text box finding and speaker links are still the best part |

## 5. Files to change

| File | Change |
|---|---|
| `magi.py` | After Magi reads the text: optionally read each text box again with the second OCR |
| New `text_check.py` | The word check (dictionary, context, names list) |
| `gui_classes/AppSettingsView.py` or the Pages to Panels / Images to Video settings | "Check the text" option, and the second OCR if more than one |
| `requirements.txt` + lock | The chosen OCR package (shared venv: install on purpose) |
| Tests | The test set as a fixed comparison |

## 6. Steps

- [ ] Make the test set (bubbles + correct text) from 2–3 test chapters.
- [ ] Measure Magi alone, each second OCR, and the word check on it.
- [ ] Split words with a misread half ("Presi- dental"): join to the closest real word when the joined word isn't one; measure on the test set (names and slang must stay).
- [ ] Build the best combination as an option; check it on a whole chapter.
- [ ] Use it for Translate's non-Japanese source languages; rerun the Soul Anomaly comparison and pick the default per pair (see "Reading other languages for Translate").
- [ ] Translate's reader: build Qwen3.5 4B per box, with Hayai for Japanese and Magi as the fallback, and Chinese, Korean and Russian as source languages (see "Measured in spec 1"). This can be done first, on its own.

## 7. How to test

| Check | Pass |
|---|---|
| Test set | Clearly fewer wrong words than Magi alone (target to be set after measuring) |
| Names and sound effects | Not changed |
| Speed | Not much slower per chapter (to be measured) |

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Medium |
| Value | Medium–High: better voice, transcripts, and translation (spec 1) |
| Risk | "Fixing" correct words (names); slower runs; a paid OCR costs money |
| Open questions | Which OCR wins on comic fonts? Local only, or allow a paid LLM option? |

## 9. Sources

- Misread words seen in Shachou to Sake to Hoshi ch. 3 and ch. 8 (spec 17 session, 2026-11-21)
