# Translate: which local model, and what the lettering gets wrong

How the **Translate** tab ([spec 01](../specs/01-translate-japanese-pages.md)) was tested, November 22–23, 2026: every local (Ollama) model that fits a 16 GB Mac, against the official English (or Spanish), on three chapters and four language pairs. Every number in the sections before "Windows PC (RX 6700 XT) vs. the M1" comes from a real run on the 16 GB M1, one run each, so a difference of one or two mistakes is noise. Times are the translator only; the Shachou runs were the slowest (the Mac was under memory pressure), so each time is a range.

A **mistake** is a wrong meaning, wrong person or broken name, counted by Claude against the official version. **Junk** is lettering put on something that isn't dialogue (a stray mark, a sound effect).

![Shachou ch. 3 page 2: the official English, Claude, Gemini and three local models](images/translate/4-shachou-page-2.jpg)

## The result

| | Pick | Why |
|---|---|---|
| Japanese to English, 16 GB+ RAM | **PLaMo 3 Translate 8B** (5.3 GB on disk) | Fewest mistakes of the local models on 2 of 3 chapters (tied on the third), and 3–4 times faster than TranslateGemma 12B on the M1 (3–10 times on the Windows PC). Only knows Japanese and English, and can't see the page |
| Any other pair, 16 GB+ RAM | **TranslateGemma 12B** (8.1 GB) | Best local model for Spanish to English, English to Spanish and Japanese to Spanish. Sees the page, so it fixes most of what the reader got wrong |
| 8 GB RAM | **PLaMo 3 Translate 2B** (Japanese to English), **Qwen3-VL 4B** (anything else) | Qwen3-VL sees the page; TranslateGemma 4B doesn't, and scored ~11 mistakes on Spanish to English |
| 32 GB+ RAM | The 16 GB picks | PLaMo 31B, TranslateGemma 27B and Ministral 3 14B were tested on the Windows PC: none beat PLaMo 8B for Japanese to English, and they were 3–25 times slower (other pairs not tested with them) |
| Best quality overall | **Gemini, ChatGPT or Claude** with an API key | 0–1 mistakes. Gemini's free tier allows about 20 requests a day (about one chapter) |

The app picks the default this way (`get_default_model` in [panelyze/translate.py](../panelyze/translate.py)): the best model for the picked languages that fits the computer's RAM and is downloaded already or has room to be.

## Japanese to English (three chapters)

| Model | On disk | Sees the page | Shachou ch. 3 p. 1–3 (~34 lines) | Dragon Tofu ch. 24 p. 1–5 (21 lines) | Soul Anomaly ch. 1 p. 2–5 (~31 lines) | Seconds a page |
|---|---|---|---|---|---|---|
| Claude (blind subagent, reference) | cloud | yes | 0 | 1 | – | – |
| Gemini 3.6 Flash (free tier) | cloud | yes | 0 | 0 | – | 10–20 |
| **PLaMo 3 Translate 8B** (line by line) | 5.3 GB | no | 4 | **2** | **2** | **9–29** |
| **TranslateGemma 12B** | 8.1 GB | yes | 4 | 3 | 3 | 38–62 |
| Ministral 3 8B (the first default) | 6.0 GB | yes | 8 | 3 | – | 36–51 |
| Qwen3.5 9B | 7.6 GB | yes | 4 (the only local model with the boss as "she") | – | – | 67 |
| Gemma 4 12B | 7.7 GB | yes | 5 | – | – | 63 |
| PLaMo 3 Translate 2B (line by line) | 1.8 GB | no | 5 | – | – | 10 |
| TranslateGemma 4B (line by line) | 3.3 GB | no | – | 5 | 6 | 6 |
| Qwen3-VL 4B | 3.3 GB | yes | 7 | – | 6 | 26–36 |
| Hy-MT2 7B (line by line) | 4.6 GB | no | 6 | – | – | 22 |
| Ministral 3 3B | 3.0 GB | yes | 11 | – | – | 23 |
| TranslateGemma 4B in the page request | 3.3 GB | – | broken (copies the Japanese back) | – | – | – |
| Hy-MT2 1.8B | 1.1 GB | – | broken (repeats until Ollama stops it) | – | – | – |

- Gemma 4 and Qwen3.5 aren't offered: Ollama can't force their answer into the JSON the page request needs ("structured output is unavailable").
- Every local model breaks some names (石墨 = Ishizumi became "Ishiboku", "Stone", "graphite") and most call Shachou's female boss "he". A per-series name sheet belongs in spec 38.
- Typical mistakes: "Wow, what amazing people!" for わーすごい人だね ("look at all these people"), "Sit cross-legged!" (PLaMo) and "Sit down, loser!" (Ministral) for "Chanbo, sit down!", "can you come with me?" (TranslateGemma) for "go wake Yuichi up".

![Dragon Tofu ch. 24 page 04](images/translate/8-dragon-tofu-page-04.jpg)
![Dragon Tofu ch. 24 page 02](images/translate/7-dragon-tofu-page-02.jpg)
![Dragon Tofu ch. 24 page 00](images/translate/6-dragon-tofu-page-00.jpg)
![Shachou ch. 3 page 1](images/translate/3-shachou-page-1.jpg)
![Shachou ch. 3 page 3](images/translate/5-shachou-page-3.jpg)
![Soul Anomaly ch. 1 page 03, Japanese to English](images/translate/9-soul-anomaly-japanese-english.jpg)

## Other language pairs (Soul Anomaly ch. 1, pages 2–5)

Soul Anomaly was written in English; the publisher's own group also posted it in Spanish and Japanese (the Japanese is a free localization). Full color. The Spanish counts are rough and are for a Spanish reader to check.

| Pair | TranslateGemma 4B (8 GB) | Qwen3-VL 4B (8 GB) | TranslateGemma 12B (16 GB) | PLaMo 8B (16 GB) |
|---|---|---|---|---|
| Spanish → English | ~11, 6 s | ~3, 26 s | **~1**, 35 s | – (Japanese only) |
| English → Spanish | ~3, 5 s | ~3, 27 s | **~1**, 34 s | – |
| Japanese → Spanish | ~6, 6 s | ~5, 28 s | **~4**, 41 s | – |
| Japanese → English | ~6, 6 s | ~6, 26 s | ~3, 40 s | **~2**, 16 s |

**The weak step for English and Spanish pages is reading, not translating.** Magi's reader was trained on printed English: it reads "¿Me estás mirando?" as "jme estas Mirando", "¿Puedes por favor despertar a Yuichi?" as "Yuna, episodes for favor desperate a yuichi", and made up whole sentences for boxes with no text at all (fixed, see below). Models that see the page fix most of it ("What are you looking at?"); line-by-line models can't ("Are you Miranda?"). A better reader for these languages is spec 36.

![Spanish to English](images/translate/10-soul-anomaly-spanish-english.jpg)
![English to Spanish](images/translate/11-soul-anomaly-english-spanish.jpg)
![Japanese to Spanish](images/translate/12-soul-anomaly-japanese-spanish.jpg)

## Windows PC (RX 6700 XT) vs. the M1

Every suggested model (the 9 the app offers), on 2026-11-23, on the Windows PC, on both **whole** chapters (Shachou ch. 3, 22 pages; Dragon Tofu ch. 24, 21 pages), Japanese to English. One run each. All the raw results (every mistake, every line of every model, logs, comparison images for each tier, every lettered page) are on the PC, outside the repo, in `~/Documents/Panelyze-archive/01-translate-japanese-pages-pc-2026-11-23/` (start with its `README.md`).

| | M1 Mac | Windows PC |
|---|---|---|
| Chip | Apple M1, 16 GB shared memory | Ryzen 5 7600, 32 GB RAM, **Radeon RX 6700 XT with 12 GB of its own** |
| Ollama | 0.40.16 | 0.40.16, then 0.40.17 (it updated itself on a restart); the card through Vulkan (AMD's ROCm skips the 6700 XT on Windows) |
| Magi and Hayai | PyTorch on the M1's GPU | PyTorch 2.15 for AMD (TheRock), on the 6700 XT |

### Speed and mistakes, every model

Translator seconds a page (the whole job adds about 40 s to 1.5 minutes a chapter for finding and reading the text and lettering). Mistakes are counted the same way as above, against the official English, by two scoring subagents that kept one written decision per line for every model. "Pages 1–3" and "pages 1–5" are the same pages the M1 was scored on.

| Tier | Model | PC: s/page Shachou / Dragon Tofu | M1: s/page | Shachou mistakes, 22 p. (pages 1–3; M1) | Dragon Tofu mistakes, 21 p. (pages 1–5; M1) |
|---|---|---|---|---|---|
| 8 GB | **PLaMo 3 Translate 2B** | 2.3 / **0.8** | 10 | 25 (6; M1 5) | **8** (2) |
| 8 GB | TranslateGemma 4B | 2.1 / 1.2 | 6 | 62 (11) | 21 (4; M1 5) |
| 8 GB | Qwen3-VL 4B | 15.8 / 6.7 | 26–36 | 38 (7; M1 7) | 21 (4) |
| 16 GB | **PLaMo 3 Translate 8B** | 5.9 / 1.9 | 9–29 | **21** (**4**; M1 4) | **8** (3; M1 2) |
| 16 GB | TranslateGemma 12B | 19.2 / 18.8 | 38–62 | 43 (7; M1 4) | 16 (4; M1 3) |
| 16 GB | Ministral 3 8B | 12.6 / 10.1 | 36–51 | 45 (8; M1 8) | 15 (3; M1 3) |
| 32 GB | PLaMo 3 Translate 31B | 49.7 / 23.1 | – | 24 (6) | **8** (2) |
| 32 GB | Ministral 3 14B | 22.4 / 19.9 | – | 35 (7) | 15 (3) |
| 32 GB | TranslateGemma 27B | 62.7 / 46.7 | – | 35 (8) | 9 (1) |

- **PLaMo wins at every size, on both chapters.** The three PLaMo sizes are within noise of each other (8 / 8 / 8 on Dragon Tofu, 21–25 on Shachou), so the 31B isn't worth being 8–12 times slower than the 8B. On pages 1–3 and 1–5 the PC's counts match the M1's within one or two (except TranslateGemma 12B on Shachou, 7 against 4), as they should: the same model gives about the same translation on either computer.
- **Bigger helps within a family, but not past PLaMo:** TranslateGemma 27B beat its 12B (Dragon Tofu 9 against 16, Shachou 35 against 43) and nearly matched PLaMo on Dragon Tofu, at 11–25 times PLaMo 8B's time a page; Ministral 3 14B tied its 8B on Dragon Tofu (15 and 15) and made 10 fewer on Shachou (35 and 45). TranslateGemma 27B also called Shachou's boss "he" the most of any model (14 lines).
- **Seeing the page didn't fix the female boss:** the page-reading models still called Shachou's boss "he", "sir" or "Mr. President" 3–14 times (Qwen3-VL only 3, mostly because it gets the person wrong in other ways; TranslateGemma 27B 14), about as often as PLaMo (7–11), which can't see her. Where the image helped was names: Ministral 3 8B wrote "Ishizumi" right twice, which no PLaMo did.
- **Almost every model letters the same junk** (Shachou 14–18 lines, Dragon Tofu 10–12): the author's credit, sound effects the official English keeps as art (ピクッ, バタン), the labels on beer cans, and misread marks. It comes from the reading step, not the translator.
- Ministral 3 8B got stuck on Shachou page 17 every time (Ollama's "token repeat limit reached") until the app asked again with a penalty on repeats (see the bugs table below); its scores are from that finished run. Every page-reading model, PLaMo 31B and the Ministral 8B re-run ran with the Windows desktop moved off the graphics card; PLaMo 2B and 8B and TranslateGemma 4B ran before that, but they fit in the card's memory either way, and PLaMo 31B (52% on the card) and TranslateGemma 27B (87%) don't fit in any case.

**The glossary and local models.** The page-reading models are sent a series glossary (names and voice notes they add themselves). TranslateGemma 12B on Dragon Tofu made 16 mistakes with its own glossary and 18 with none: only 4 lines differed (with it, two "Chanbo"s were right, page 8's thought bubble was translated, and a wrong team name replaced "Jundonia" on page 14; the name was still "Chambo" on page 5), a difference within the noise of one run, while each page took 18.8 s with it and 14.5 s without. So Ollama models no longer get or fill the glossary; Gemini, ChatGPT and Claude still do.

![Shachou ch. 3 page 2 on the PC: the 16 GB models](images/translate/13-pc-shachou-page-2-16gb.jpg)
![Shachou ch. 3 page 2 on the PC: the 32 GB models](images/translate/14-pc-shachou-page-2-32gb.jpg)

How it was run: [run_translate.py](scripts/translate/run_translate.py) once per model and chapter, one model at a time, each model's pages in their own folder so each kept its own glossary. (A first round put every model's pages side by side, so the page-reading models shared one glossary file and fed each other's name guesses; re-run separately, their scores moved by 1–4 mistakes either way, about the noise of one run, except TranslateGemma 27B, which went from 18 to 9 on Dragon Tofu: the shared names had hurt it. Even so, none of them passed PLaMo.)

### New languages (Soul Anomaly ch. 1, 4 pages each)

Translate now offers 30 Latin-script languages besides Japanese (spec 01, step 27). Checked on the PC, by eye (no official French or German version to count against):

| Pair | Model | s/page | What came out |
|---|---|---|---|
| Japanese → French | TranslateGemma 12B | 15–27 | Fluent, accents lettered fine (ESPÈCE, ÇA). Two meaning errors: "go wake Yuichi" became "tu peux venir avec nous ?" (the same slip as into Spanish on the M1), and the slang ガンつけてんじゃねー ("don't glare at me") became "Tu as un flingue" ("you've got a gun") |
| English → German | TranslateGemma 12B | 14–28 | Fluent ("Ich bin doch der Einzige hier."); "You lookin' at me?" became plural ("Schaut ihr mich an?") |
| Indonesian → English (a new source language) | TranslateGemma 12B | 14–25 | The real lines came out right ("Do you see me?", "Oh, it's just me here."), but Magi's reader made up a chat-log line for the scanlator's sideways note, which became an invented sentence lettered in the margin |
| Indonesian → English | PLaMo 3 Translate 8B | 2–8 | Fast, but it can't see the page: it passed the reader's mistakes through ("Who Else Do You Call Carl?") and copied the made-up URL |
| Spanish → English | PLaMo 3 Translate 8B | 2–8 | Same: the reader's garble came through ("Yuna, episodes for favor desperate a yuichi?"); TranslateGemma 12B, which sees the page, scored ~1 mistake here on the M1 |

So the new languages work end to end; as with Spanish, **reading** is the weak step for anything but Japanese (spec 36), and for those pairs the page-reading TranslateGemma 12B stays the better default. Signs and sound effects already in English get erased and lettered again (the French "YUICHI'S ROOM." sign, the German "BAM!").

![Soul Anomaly ch. 1: Japanese to French, English to German, Indonesian to English](images/translate/15-pc-soul-anomaly-languages.jpg)

### Does the translator need the From language? (2026-11-25)

Soul Anomaly ch. 1 pages 2–5 into English, one run each. The page was always read the right way (Hayai for Japanese, Magi's reader for Spanish); only the language named in the prompt changed: the right one, a wrong one (Estonian), or none at all (no source language anywhere in the prompt). Mistakes counted blind against the official English by a subagent.

| Pages, model | Right From | Wrong From (Estonian) | No From |
|---|---|---|---|
| Spanish, TranslateGemma 12B (sees the page; 31 lines) | 1 | 2 | 1 |
| Japanese, TranslateGemma 12B (sees the page; 37 lines) | 5 | 5 | 4 |
| Spanish, TranslateGemma 4B (line by line, text only; 31 lines) | 17 | 20 | 17 |

- **No From was as good as the right one** in all three; the differences are single lines, within one run's noise. The 12B model's versions were nearly identical (4–10 of 31–37 lines worded differently at all).
- **A wrong From was slightly worse** in all three, most clearly for the text-only 4B model: told the text was Estonian, it left Spanish untranslated ("Hermana Pequena", "Luces Linda", "Las Escaleras") and broke more names.
- The mistakes all versions share come from reading, not from the From language (garbled Spanish read as "Miranda", ガン read as a gun, "Shira" for Shiro). The From language still decides **how the page is read** (Japanese with Hayai, everything else with Magi's reader), which wasn't part of this test.

### The graphics card's own memory decides the speed

On a PC with a graphics card, a model is only fast if it fits in the **card's** memory (12 GB here), not the computer's RAM (32 GB). What doesn't fit, Windows quietly moves into the RAM, and Ollama still reports "100% on the GPU". TranslateGemma 12B (about 8.8 GB with its image reader) shows it:

| TranslateGemma 12B on the 6700 XT | On the card | Spilled to RAM | Writes |
|---|---|---|---|
| Windows desktop on the card, reading models kept (the first runs) | 4.8 GB | 4.0 GB | 4.9 tokens/s |
| After the memory fixes below | 6.1 GB | 2.7 GB | 10.9 tokens/s |
| **Also the monitor on the motherboard** (the desktop moves to the Ryzen's built-in graphics) | 8.0 GB | 0.8 GB | **37.8 tokens/s** |

What used the card's memory besides the model: the Windows desktop (`dwm`, **3.5 GB** at 2560×1440, 120 Hz; it only let go after a restart with the monitor on the motherboard), AMD's runtime in Panelyze's own process (2.1 GB, even with no model loaded), browsers and VS Code (~0.8 GB). For comparison, TranslateGemma 4B (2.9 GB) wrote at about **108 tokens/s** on the card, against **21.5** on the M1.

### Bugs found on Windows (fixed)

| Problem | Effect | Fix |
|---|---|---|
| A model stuck repeating itself stopped the whole chapter | Ministral 3 8B wrote "Piiii…" for ピロン♪ on Shachou p. 17 every time, and Ollama ended with "500 Server Error" (a 500 "token repeat limit reached"); the job stopped there | Asked once more with `repeat_penalty: 1.1` (it then finished every time; temperature 0.3 only half the time), else a plain message. Not Windows-only |
| Ollama called at `localhost` | Windows tries IPv6 first, which Ollama doesn't listen on: **every request waited 2 s** (TranslateGemma 4B: 23 s a page instead of 2) | `OLLAMA_URL` is `http://127.0.0.1:11434` |
| PyTorch's memory not handed back after reading the text | `free_reading_models` only emptied the Mac's cache; on AMD/NVIDIA cards PyTorch kept it | `torch.cuda.empty_cache()` too |
| Magi's model never freed | After a page is run, something inside PyTorch keeps the model alive, so its 1.9 GB stayed on the card (likely on the Mac too) | The model is moved to the processor before it's dropped |
| `test_a_model_too_big...` failed on Windows | The test only blocked the Mac's way of reading the memory | The test pretends to be a Mac |

Not a Panelyze bug, but worth knowing: on this PC PyTorch lists the Ryzen's built-in graphics as GPU 0, and runs fail on it ("TensileLibrary.dat ... gfx1036"). Spec 10 fixes the GPU choice; these runs used `HIP_VISIBLE_DEVICES=1`.

## GPU vs CPU in the Windows app (spec 32, Windows PC, 2026-12-06)

Shachou ch. 3, the Japanese raw (22 pages), the whole of Translate except the translator itself (a stand-in answered every line, since Ollama runs on its own and isn't part of PyTorch): Magi and Hayai find and read the text, LaMa erases it, then the lettering. Each run after a warm-up, the same code on the GPU (RX 6700 XT, the GPU PyTorch) and the CPU (Ryzen 5 7600): **64.1 s on the GPU, 136.7 s on the CPU, about 2× faster.** The GPU helps Translate least of the AI jobs: erasing and lettering are a big part of it. With Ollama, the translator's own time comes on top, the same either way (Ollama picks the GPU by itself).

## Lettering problems found and fixed

Found on Dragon Tofu ch. 24 and Soul Anomaly ch. 1 after Shachou ch. 3 looked clean (no letters past a bubble, caption box or panel border on pages 1–3 for all 11 models, 33 lettered pages, checked zoomed in).

![Before](images/translate/1-dragon-tofu-issues-before.jpg)
![After](images/translate/2-dragon-tofu-issues-after.jpg)

| Problem | Cause | Fix (in [panelyze/translate.py](../panelyze/translate.py)) |
|---|---|---|
| Text lettered on top of other text (a chapter title, "…GUILD WON") | Magi found one bubble twice, once "in the bubble" and once "on the art" | Two lines whose boxes overlap by half and whose text is almost the same become one (`remove_repeated_lines`) |
| "▯." lettered | The translator sent back Japanese (ド), which the fonts can't draw | Japanese in a translation is dropped; the line is empty if no letters are left (`remove_japanese`) |
| "Doh…", "Tsu", "A", "Okay." lettered over the art; a TV screen's picture erased and replaced by "…" | Lone marks on the art (ド, ッ, 死, あ, a "…" read off a drawn face) | Text on the art with fewer than 2 letters is left alone (`is_left_alone`) |
| The crowd's stands and the wall art wiped white; "WOO-HOO!" lettered over the art | Big sound effects (ウオオオオオ, ド) sit on a white wall or sky, which counted as a speech bubble, and erasing a bubble fills every drawing in it | A "bubble" line with letters over 8% of the page's height is left alone. The biggest real dialogue in the tests was 6%; the sound effects were 12–31% |
| "I have a few more of the" lettered on a roof (English and Spanish pages) | At Magi's low 0.1 threshold, its English reader makes up a sentence for a box with no text | English and Spanish pages use Magi's own 0.3 (Japanese keeps 0.1, which it needs for captions): every made-up line went, every real line stayed |
| "Yuichi'sroom" | Spaces were removed from everything Hayai read | Only spaces next to Japanese characters are removed |

**Still open:**
- **Big shouts:** a real shout in a big bubble (like One Piece's "PEOPLE'S DREAMS… DON'T EVER END!!", or a short big え!?) could pass the 8% rule and be left in Japanese. Checked on both whole chapters on the Windows PC: the sound effects on white were 11–31% and the biggest real lines 7.5–7.8%, so the rule held, but with little room. The one real line it skipped (9.6%) only measured that big because its text area leaked out of a spiky bubble into a face (spec 01, step 21).
- **Screentone:** text erased from grey screentone leaves a flat white rectangle (every model, Claude too). LaMa would match the tone, but slower.
- **Names and genders** with local models (spec 38).

## Which reader for pages that aren't Japanese (2026-11-25)

Magi finds the text boxes well, but its reader was trained on English: it drops accents and special letters, and it can't read other scripts at all, so the translator gets garbled text and makes up English that sounds right ("Lawyer - Van-Adoi" for "Là Nguyễn Văn Mười", "The big boss is worried about something" for a Chinese line Magi read as "EMAXIXIXIXIX BOSE YOU'T"). Each reader below read the same text boxes (Magi's boxes, saved as crops) on 10 languages, and was scored against a reference written by a blind subagent from the crops alone.

**Pages:**
- 5 bubble-heavy pages per language (Vietnamese: 6 pages, Arabic and Thai: 3, checked by eye only). Rows in [test-chapters.md](test-chapters.md).
- Shachou to Sake to Hoshi ch. 3 on MangaDex in [Vietnamese](https://mangadex.org/chapter/9d33cd9a-baae-4f96-bf35-5017ba3d3285), [English](https://mangadex.org/chapter/f54fb875-d732-42d2-9926-b25767ee4cda), [Spanish](https://mangadex.org/chapter/2ef9aa76-7cd4-4e03-9893-527e592b7ff3), [French](https://mangadex.org/chapter/dadc97f1-7af3-4621-8513-c493322faae3), [Portuguese](https://mangadex.org/chapter/76b7e527-6a68-46a0-9b6e-52f780a7b7c0), [Chinese](https://mangadex.org/chapter/731bbe1d-aa09-47a1-b085-f649778b6c33) and [Ukrainian](https://mangadex.org/chapter/561627bc-c55e-429f-b2f1-ec620f0441d1) (Russian has no ch. 3), and the Japanese raw from [Niconico](https://sp.manga.nicovideo.jp/watch/mg939870), so the art and the bubbles are the same and only the language changes.
- Ki ni Natteru Hito ga Otoko ja Nakatta in Polish ([ch. 1](https://mangadex.org/chapter/52d74c24-c188-47da-8e3d-73d93db3c1d3), [ch. 2](https://mangadex.org/chapter/85feaf1a-8203-4853-90ed-e24ca9875e23)) and Arabic ([ch. 0](https://mangadex.org/chapter/1ff4493d-4637-4915-87a2-a20ee1fb10d3), [ch. 1](https://mangadex.org/chapter/12c95ea0-7c4f-4537-80bc-b93cf7853fc7)); Kaguya-sama wa Kokurasetai [ch. 200](https://mangadex.org/chapter/e109815d-7ce0-4ee2-a5b3-53c7acf7ec92) in Korean; Mairimashita! Iruma-kun [ch. 453](https://mangadex.org/chapter/36031185-be91-49b6-8954-3edf24493f3e) in Thai.
- The 5 pages were the ones with the most boxes, which for Spanish took in a credits page and an ad page (many small boxes; most skipped in the reference).

**Scoring:** the share of words wrong (characters for Chinese, Korean and Japanese), from the edit distance, without capitals and punctuation, with a word split over two lines counted whole ("ASOM- BRADOS", "real-mente"). Above 100% means the reader added text that isn't there. Boxes the reference couldn't judge (Japanese sound effects, two bubbles in one box) are left out.

**Speed:** seconds per box on the Windows PC (RX 6700 XT 12 GB, Ollama 0.40.18), the Ollama readers one box at a time unless said. Magi reads about 0.3 s a box on the graphics card.

| Reader | Size | vi | en | es | fr | pt | pl | uk | zh | ko | ja | s per box |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Magi (Hayai for Japanese), today | in the app | 94% | 5% | 32% | 29% | 42% | 50% | 108% | 149% | 68% | **0%** | ~0.3 |
| PaddleOCR PP-OCRv6 (RapidOCR, ONNX, CPU) | ~20 MB a script | 63% | 13% | 15% | 13% | 12% | 40% | 45% | 14% | 27% | 11% | 0.2 |
| EasyOCR (CPU) | ~15–20 MB a script | 35% | 22% | 29% | 16% | 25% | 52% | 51% | 87% | 26% | 95% | 0.1 |
| **Qwen3-VL 4B** (Ollama) | 3.3 GB | 15% | 1% | 3% | 4% | 3% | 12% | 7% | **4%** | **2%** | 17% | 5.9 |
| Qwen3-VL 2B | 1.9 GB | 13% | 1% | 5% | 3% | 4% | 19% | 7% | 22% | 2% | 37% | 4.3 |
| Qwen3-VL 4B, one call per page | 3.3 GB | 22% | 2% | 42% | 22% | 11% | 19% | 11% | 6% | 17% | 36% | 2.2 |
| Qwen3-VL 4B, grid of 9 boxes | 3.3 GB | 33% | 2% | 9% | 4% | 4% | 15% | 5% | 7% | 3% | 4% | 1.4 |
| Qwen3-VL 2B, grid of 9 boxes | 1.9 GB | 23% | 1% | 4% | 6% | 4% | 16% | **3%** | 23% | 3% | 14% | 0.6 |
| **Qwen3.5 4B** | 3.3 GB | 18% | 1% | 4% | 9% | 4% | **11%** | 8% | 8% | 3% | 7% | **0.6** with 4 at once (2.4 one at a time) |
| Qwen3.5 2B | 2.7 GB | 26% | 4% | 3% | 8% | 5% | 13% | 10% | 12% | 3% | 17% | 0.6 with 4 at once |
| Gemma 4 E4B (thinking off) | 6.6 GB | **9%** | – | **3%** | – | – | – | 6% | 45% | – | 42% | 2.4 |
| GLM-OCR | 2.7 GB | 74% | – | 7% | – | – | – | 40% | 9% | – | 20% | 0.6 with 4 at once |
| MiniCPM-V 8B | 5.5 GB | 68% | – | 13% | – | – | – | 73% | 60% | – | 103% | 1.3 |
| Granite 3.2 Vision 2B | 2.4 GB | 81% | – | 29% | – | – | – | 50% | 156% | – | 228% | 1.4 |
| DeepSeek-OCR 3B (template markers stripped) | 6.7 GB | 82% | – | 75% | – | – | – | 79% | 198% | 346% | 217% | 3.7 |
| Windows OCR (only English installed) | built in | – | 59% | – | – | – | – | – | – | – | – | <0.1 |

"–": not run on that language (the later candidates ran on 5 languages that cover the hard cases first).

**What came out:**
- **Vision models read every script; Magi reads only English.** Qwen3-VL 4B and Qwen3.5 4B are within a few points of each other on every language, at 1–18% wrong where Magi is at 29–149%. Vietnamese is the hardest for all (tone marks stacked on vowels), then Polish (small, cramped 4-koma lettering).
- **Qwen3.5 4B is the best trade:** about the same reading as Qwen3-VL 4B (better on Polish and Japanese), at 0.6 s a box when 4 boxes are sent at once. Ollama answers several requests at a time for Qwen3.5 but not for Qwen3-VL (it runs Qwen3-VL on its older engine): 4 at once made Qwen3-VL 4B *slower* (488 s for the Vietnamese boxes against ~340 s).
- **Hayai stays for Japanese**: 2 characters wrong out of 570; the best vision model, Qwen3-VL 4B in a grid, made 4%.
- **One call per page** (the numbered page image) is 3× faster than per box but loses small boxes (Spanish 42%). **The grid** (9 crops in one image, numbered) keeps most of the per-box quality at 4× the speed, but loses accents on Vietnamese (33%), where the crops are shrunk to fit.
- **Gemma 4 E4B** reads Vietnamese best of all (9%) and Spanish and Ukrainian as well as Qwen, but it's weak on Chinese and Japanese and twice the download. It needs its thinking turned off: with it on, its thinking used up the answer's length and it answered nothing for most boxes.
- **Didn't work here:** PaddleOCR-VL (the only Ollama build is a community one that can't take images in this Ollama), DeepSeek-OCR (chat-template markers in every answer and many misreads, so likely an Ollama template problem), Granite Vision and MiniCPM-V (far behind), Windows OCR (only the languages whose Windows language pack is installed, and 59% wrong on English lettering).
- **PaddleOCR on the CPU** is the only fast non-vision reader worth anything (12–15% on Spanish, French, Portuguese and Chinese, 0.2 s a box), but it needs a reading-order fix for vertical text (fixed in the script: right column first) and a new package.
- **Mixed pages:** the Vietnamese team left the Japanese title, summary and sound effects on 5 of the 28 pages, so they counted as Japanese and Hayai read their Vietnamese lines too ("Budi Sang Tøt Lanh!" for "Buổi sáng tốt lành"). The reader has to be picked per box, not per page.
- **Arabic and Thai** (by eye): Magi makes up English ("[09:03] <gordonDrogon> Jila"); PaddleOCR, EasyOCR and the Qwen models read the script. Qwen3-VL adds Arabic vowel marks that aren't on the page and Qwen3.5 once put an Arabic line's words in the wrong order. Reading them is possible; lettering into them is the hard part.

**Better reading gives better translations** (TranslateGemma 12B into English, the same pages):

| Language | From Magi's reading | From Qwen3-VL 4B's or Qwen3.5 4B's |
|---|---|---|
| Vietnamese | "I hope I can slip past her…" · "...because the chairman is so strict..." · "Lawyer - Van-Adoi: 'Izumi...'" | "I hope I can help you..." · "...because the chairman is drunk..." · "I'm Nguyen Van Muoi, also known as 'Izumi'..." |
| Chinese | "The big boss is worried about something." · "Haha! I'm so glad I've been..." | "Even though the President doesn't remember..." · "That cute, clingy look... I bet no one could imagine it..." |
| Spanish | "Great, this means a lot to me." (from "Gra- class") | "Thank you, this means a lot to me." |

![Vietnamese page 15: the original, the English from Magi's reading, and from Qwen3-VL 4B's](images/translate/16-reader-vietnamese-page-15.jpg)
![Chinese page 3: the original, the English from Magi's reading (made up), and from Qwen3.5 4B's](images/translate/17-reader-chinese-page-03.jpg)
![Spanish page 18: the original, the English from Magi's reading, and from Qwen3.5 4B's](images/translate/18-reader-spanish-page-18.jpg)

**Recommendation:** Japanese pages keep Hayai; every other page (and every box on a mixed page that isn't Japanese) is read by Qwen3.5 4B through Ollama, 4 boxes at a time, with Magi as the fallback when it isn't there. One reader rather than a fast and a best pair: Qwen3.5 2B is no faster and only 0.6 GB smaller. The speeds were measured on the Windows PC only; the Mac (M1) is still to be checked.

Scripts: [run_reader.py](scripts/translate/run_reader.py) (finds and crops the boxes, or translates with a saved reading), [read_crops.py](scripts/translate/read_crops.py) (every reader), [score_readers.py](scripts/translate/score_readers.py), [summary.py](scripts/translate/summary.py) (this table).

## Koharu, and new models (2026-11-27)

[Koharu](https://github.com/koharu-rs/koharu) (MIT/Apache-2.0, Rust) is another app that translates manga on the computer. Its code was read for ideas, then the models it uses, and others found online, were tried on the same pages as above. All on the Windows PC (RX 6700 XT 12 GB).

**What Koharu does differently** (its editor, canvas, proofreading and PSD export are left out: Panelyze translates automatically):

| Step | Koharu | Panelyze | Taken? |
|---|---|---|---|
| Finding the text | Its own detector (below): text, sound effects, bubbles and panels, with a mask over each word's letters | Magi's boxes; sound effects guessed by size (`is_left_alone`) | Measured below |
| Reading | Hayai (the same), Baberu OCR, manga-ocr-ar, all for Japanese. The other boxes' letters reaching into a crop are painted over first | Hayai for Japanese, Magi for the rest (Qwen3.5 4B measured above) | Painting over neighbours: an idea for later |
| Translating | One conversation per chapter (earlier pages and their translations), summarized into Characters / Terms / Story when it gets long; Index-Translate 9B by default | One page at a time, the page before, a glossary for cloud translators | Index-Translate measured below |
| Erasing | Only the letters (its masks); plain paper filled with one color, gradients with OpenCV's Telea, LaMa (the same weights as ours) for the rest, at the page's own size up to about a megapixel | The whole box; flat bubbles filled, LaMa on art at 512 px | An idea for later |
| Lettering | A translation that equals the original keeps its own lettering | Erased and lettered again | **Yes** (`is_unchanged`): an English sign on a Japanese page, a name, "!?", full-width letters too |

### Translators

Mistakes counted the same way as above, on the same pages; the PLaMo 8B and TranslateGemma 12B rows are the earlier runs.

| Model | On disk | Licence | Shachou p. 1–3 | Dragon Tofu p. 1–5 | Soul Anomaly p. 2–5 (Japanese) | Soul Anomaly p. 2–5 (Spanish) | Seconds a page |
|---|---|---|---|---|---|---|---|
| PLaMo 3 Translate 8B (16 GB pick) | 5.3 GB | PLaMo Community License | 4 | 2 | 2 | – (Japanese only) | 3–8 |
| TranslateGemma 12B (16 GB pick for other pairs) | 8.1 GB | Google's (see its card) | 4 | 3 | 3 | ~1 | 15–32 |
| **Index-Translate 9B** (Koharu's default) | 6.4 GB | Apache-2.0 | **~2–3** | **~0–1** | ~2–3 | ~1–2 | 10–44 |
| Index-Translate 2B, manga fine-tune ([fumetodev](https://huggingface.co/fumetodev/Index-Translate-2B-JP-Manga-Finetune-v1-GGUF)) | 1.3 GB | Apache-2.0 | ~5–6 | ~2–3 | ~5 | – (Japanese only) | **0.4–4** |
| PLaMo 3 Translate 2B (8 GB pick) | 1.8 GB | PLaMo Community License | 5 | – | – | – | 10 |
| Gemma 4 E2B | 4.6 GB | Google's (see its card) | ~6–7 | ~5 | ~6 | ~4 | 2–17 |

- **Index-Translate 9B made the fewest mistakes of any local model on Japanese to English**: "Wow, there are so many people here!" (わーすごい人だね, which every other model got wrong but PLaMo 8B), "Chanbo, sit down!", the female boss as "she" (only Qwen3.5 9B did that before). Its misses: names ("Sekiki" for 石墨, "Shirakura"), and ガンつけてんじゃねー became "Don't just slam the door like that!?". It answers in the app's page request (JSON) through Ollama, so it needs no change but a place in the model list. It's slower than PLaMo 8B: 33–44 s on a busy page.
- **The manga 2B** is very fast (under a second on most pages) and about as good as PLaMo 2B: "Chanbo, sit down!" right, but "It's been a huge secret" for めちゃくちゃ裏目に出てる ("it's totally backfiring"). Japanese to English only, line by line in its own prompt.
- **Gemma 4 E2B** is fast but made the most mistakes ("Get into the chumbo position!", "Pretty lights with your new uniform"). One small online test had it ahead of TranslateGemma 4B; on manga it isn't. Hy-MT2 1.8B, ranked well in that same test, broke here earlier (it repeats itself).

### Koharu's detector against Magi

Koharu's detector is [RF-DETR Seg](https://github.com/roboflow/rf-detr) (Roboflow, Apache-2.0) trained by Koharu's author on Manga109: [mayocream/koharu-layout-highres](https://huggingface.co/mayocream/koharu-layout-highres) (Apache-2.0, 47M parameters, 186 MB). It finds text, sound effects, bubbles and panels, with a mask over each one's letters; no characters, no who-says-what. Run here with the `rfdetr` package, on 33 pages from 6 sets (Japanese black and white, English color, Korean, a Polish 4-koma, One Piece, Shachou in English). A box counts as found by both when half of the smaller one is inside the other.

| | Magi v2 | Koharu's detector |
|---|---|---|
| Panels | 131 | 136; 130 the same, so no reason to switch for panels |
| Text boxes | 413 (Japanese pages at 0.1, as Translate runs it): junk boxes on the art (emblems, logos, birds) and vertical columns cut into pieces | 322, one box per block; 61 of them sound effects, as their own class (ウオオオオ, ドキーン, English "rustle") |
| Bubbles | – | 197, with their outline |
| Mistakes seen | The junk boxes | Two neighbouring Polish bubbles' text merged into one box; a background "THERE…" called a sound effect |
| Speed, RX 6700 XT | 0.2 s a page | 1.4 s a page at 1440 px (0.5 s at 1200 px) |

- **1920 px, the size it was trained at, doesn't fit on the 12 GB card**: PyTorch on this card has no memory-saving attention, and the model's attention alone wants 14.65 GB. At 1440 px it keeps 96% of the 1920 px text boxes (10 of 261 missed, 12 added), and the same bubbles and panels. At 1920 px on the processor it takes 15–22 s a page.
- `rfdetr` needs transformers 5 and a newer huggingface-hub, which would break Magi and Hayai in the app's venv: it was run in a separate venv on top of the app's PyTorch.

### Magiv3

[Magiv3](https://huggingface.co/ragavsachdeva/magiv3) (2025, Magi's authors, 0.8B, 1.67 GB, Florence-2 based; the same non-commercial terms as Magi v2) finds panels, text, characters and speech-bubble tails, groups characters and links text to speakers, and reads Japanese. Its paper has it best at grouping characters and linking tails, with Magi v2 slightly better at who says what. On the 33 pages: **2.05 s a page** on the RX 6700 XT, plus 7.6 s to load, about 10 times Magi v2's 0.2 s. Its model code needs transformers 4.49 and `pytorch-metric-learning` (run in a separate venv). Not worth the slowdown for panels or text; maybe for the character voices in Images To Video, after a quality test.

### Other models looked at (not run)

| For | Model | Why not (yet) |
|---|---|---|
| Reading Japanese | [Baberu OCR](https://huggingface.co/genshiai-daichi/baberu-ocr) (Apache-2.0, Japanese, Chinese, English) | Reported below Hayai on JMangaBench (94.9 vs 98.7) |
| Reading Japanese | manga-ocr-ar-experimental | CC BY-NC-SA, and Japanese only |
| Finding text | [comic-text-and-bubble-detector](https://huggingface.co/ogkalu/comic-text-and-bubble-detector) (RT-DETR-v2, used by Comic Translate), [yolo11-manga-seg](https://huggingface.co/chiqui7/yolo11-manga-seg) (MIT) | Worth a run next to Koharu's; no published scores |
| Finding panels | [manga-panel-detector-yolo26n](https://huggingface.co/leoxs22/manga-panel-detector-yolo26n) | AGPL-3.0; Magi's panels are already good |
| Erasing | AOT (23 MB, MIT), MI-GAN | Faster than LaMa, not better; Qwen-Image is research-only |
| Emotion of a line (voices) | [multilingual-emotions-small](https://huggingface.co/Horizon-Labs/multilingual-emotions-small) (Apache-2.0, 141M, 36 languages incl. Japanese and Spanish, 28 emotions) | The current English-only model has no stated licence; this one is the candidate if the voices read translations |
| Voices | Chatterbox (MIT, 23 languages, emotion control), IndexTTS-2.5 (Japanese, Spanish, emotion; licence limits commercial use), Kokoro (small, no emotion) | Free and on the computer, unlike Edge and Azure; for a later spec |

Scripts and data: the runs are in `~/Documents/Panelyze/01-translate-japanese-pages/benchmarks/new-translators/`; the detector comparison pictures were made with a throwaway script (Magi left, Koharu's detector right).

## Gemini, ChatGPT and Claude with real API keys (2026-11-30)

The first real runs of ChatGPT and Claude through the app's code (`translate_chapter`, the page image on, the glossary on), and Gemini again on a paid key. On the Windows PC (the reading and lettering on the RX 6700 XT; the translators in the cloud). Same pages and the same mistake counting as above.

| Model | Shachou p. 1–3 | Dragon Tofu p. 1–5 | Soul Anomaly p. 2–5 (Japanese) | Soul Anomaly p. 2–5 (Spanish) | Seconds a page | Per 20 pages (test pages) | Whole Shachou ch. 3 (22 pages) |
|---|---|---|---|---|---|---|---|
| **Claude Sonnet 5.5** | 1 | 0 | 0 | 0–1 | **2–8** | **$0.20** | 3.1 min, $0.30 |
| **GPT-6 Sol** | 0 | 0 | 0 | 0–1 | 3–12 | $0.22 | 4.5 min, $0.37 |
| Claude Opus 5.5 | 0 | 0 | 0 | 0–1 | 2–7 | $0.47 | – |
| Gemini 3.8 Flash | 0 | 1 | 0 | 0–1 | 6–74 | $0.23 | 13.8 min, $0.22 |
| **Gemini 3.8 Flash, thinking "low"** (now the app's) | 0 | 0 | 0 | – | 4–27 | ~$0.04 | – |
| *Index-Translate 9B (best local)* | *~2–3* | *~0–1* | *~2–3* | *~1–2* | *10–44* | *free* | |
| *PLaMo 3 Translate 8B (local default)* | *4* | *2* | *2* | *–* | *3–8* | *free* | |

- **All four are about equally good**, and better than every local model: "Ishizumi", the boss as "she", "Chanbo, sit down!", ガンつけてんじゃねー as "Quit glaring at me" / "Don't eyeball me". About 100 lines, one run each: one mistake apart is noise. Their misses: Sonnet had the boss's employee "mention" what she said ("what I mentioned the other day"); Gemini had "I just wish they'd quiet down" for "I hope it starts soon"; three of four gave "their story" for the Spanish "su historia" (official: "his").
- **Speed:** Sonnet and GPT-6 Sol are as fast as PLaMo 8B on the RX 6700 XT, and far faster than the local models that see the page. Gemini 3.8 Flash thinks at length on some pages (up to ~7,000 output tokens, 60–74 s). With `reasoning_effort: "low"` it used about a seventh of the output tokens, was about twice as fast and made no more mistakes (it fixed its "quiet down" line), so the app now asks Gemini for low thinking. It's still slower than Sonnet and GPT-6 Sol.
- **The app's defaults now:** Claude Sonnet 5.5 (not Opus: as good and as fast here, under half the price), GPT-6 Sol, Gemini 3.8 Flash with low thinking (the cheapest, with a free tier).
- **Cost:** Opus came in below the earlier estimate ($0.47, not $1.10 a chapter) because it barely thinks at the default effort; the others are $0.20–0.37 a chapter. A page's request came to about 4,400 input tokens on Claude, 3,200 on GPT and 1,900 on Gemini (the same text, so the difference is how each counts the image), so on a whole chapter (and a growing glossary) GPT and Sonnet cost more than on the short test.
- **English into Spanish** (Soul Anomaly p. 2–5, for a Spanish reader to check): all four read naturally, in Spain's Spanish ("mona", "guapa", "coño"); the app has one "Spanish".
- **The glossary was shared between these runs**, since every run's output folder was in the same folder (the glossary is kept next to the chapter's folder): the GPT and Claude runs started with names Gemini's runs had added (e.g. Kenichi Ishizumi). In the app each series has its own folder, so this only affects these test runs.
- **Total spent:** about $2.00 (Anthropic $0.97, OpenAI $0.58, Google $0.45).

![Shachou ch. 3 page 2: the official English, the four cloud models and PLaMo 8B](images/translate/19-cloud-shachou-page-2.jpg)
![Shachou ch. 3 page 3: PLaMo 8B has the boss as "they" and "he", the name as "Ishigumi", and turns the narration into "you"](images/translate/22-cloud-shachou-page-3.jpg)
![Dragon Tofu ch. 24 page 02: the official English, the four cloud models and PLaMo 8B](images/translate/20-cloud-dragon-tofu-page-02.jpg)
![Soul Anomaly ch. 1 page 03 from Japanese: the official English, the four cloud models and Index-Translate 9B](images/translate/21-cloud-soul-anomaly-page-03.jpg)

Script: [run_cloud.py](scripts/translate/run_cloud.py) (like run_pair.py, adding up each answer's tokens and the cost; `REASONING_EFFORT=low` tries a lower thinking effort). Runs in `~/Documents/Panelyze/01-translate-japanese-pages/benchmarks/cloud/` and `cloud-gemini-low/`.

## How it was tested

| Step | How |
|---|---|
| Chapters | Listed in [test-chapters.md](test-chapters.md). Shachou ch. 3's Japanese pages come from Niconico's reader, saved with [save-canvas-pages.js](scripts/translate/save-canvas-pages.js) in the browser's console; the others come from MangaDex |
| Running a model | [scripts/translate/run_translate.py](scripts/translate/run_translate.py) (Japanese to English, first N pages) and [run_pair.py](scripts/translate/run_pair.py) (any pair, any pages), both timing the translator. Run one model at a time, `ollama stop <model>` after each, and check `memory_pressure` first: old processes once pushed the Mac 7 GB into swap and made a model 6 times slower |
| The Claude reference | Always from a **blind subagent** that only gets the numbered pages ([make_blind.py](scripts/translate/make_blind.py)) and the line list, never the official English. Its answer is lettered with [run_by_hand.py](scripts/translate/run_by_hand.py) |
| Re-lettering after a code change | [reletter.py](scripts/translate/reletter.py) letters a chapter again from a saved `translation.json`, without asking any model |
| Side-by-side images | [compare.py](scripts/translate/compare.py) |
| Downloads | [md_download.py](scripts/translate/md_download.py) `<chapter id> <folder>` |
