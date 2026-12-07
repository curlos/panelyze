# Specs

One plan per [ROADMAP.md](../ROADMAP.md) item, written in Nov 2026 for future work (see [PROGRESS.md](PROGRESS.md) for which are done). Every spec has the same 9 sections: summary, is it doable, what's already true (roadmap claims checked ✅ / ⚠️), recommended approach, files to change, steps, how to test, size/risks/open questions, sources.

Speed numbers in some specs were measured while other jobs ran on the same Mac, so the specs say which ones to re-measure.

| # | Spec | Doable? | Size | Value | Recommended approach |
|---|---|---|---|---|---|
| 1 | [Translate raw Japanese pages](01-translate-japanese-pages.md) | Yes | Large | High | Magi finds boxes, manga-ocr reads them, a vision LLM (Claude default, Gemini cheap, Ollama free) translates the whole page with the image + a series glossary; color fill or manga-LaMa to erase; Comic Neue lettering |
| 2 | [Check the untested things](02-untested-checks.md) | Yes | Small | High | 3 checklists: rebuild the app (the current `dist/` is out of date), first-time model download into a scratch folder, Core ML turned off |
| 3 | [Whole-series runs](03-whole-series-runs.md) | Yes | Small–Medium | High | "Skip chapters already done" checkbox; batches by volume; needs #8 first (only 26 GB free) |
| 4 | [Magi on the Neural Engine](04-magi-neural-engine.md) | Partly | Small–Medium | Low alone, Medium with #3 | One fixed 1333×800 padded model (not one per page shape: 140 shapes found); try plain padding on the GPU first |
| 5 | [Faster "Best" for color](05-faster-best-color.md) | Yes | Small | Medium–High | Switch to IllustrationJaNai V3 SPAN: runs on the Neural Engine, about 12× faster per tile |
| 6 | [Upscale to video size](06-upscale-to-video-size.md) | Yes | Small | None at 2×, Medium at 4× | Dropped (2026-12-01): the images should match the picked sharpness |
| 7 | [Highlight text boxes on the fast path](07-page-reading-highlight-boxes.md) | Yes | Small–Medium | Medium | Save each text box as fractions of its panel in `panel-text.json` |
| 8 | [Smaller files](08-smaller-files.md) | Yes | Small | Medium–High | Every upscaled image as lossy WebP 85, no Image Format choice (built with 13); "keep only comic files" later |
| 9 | [Blurry scans](09-blurry-scan-upscaling.md) | Partly | Small | Low | No blurry manga found; an optional "shrink if nothing is lost" check, only after a test |
| 10 | [AMD gaming PC](10-amd-gaming-pc.md) | Probably | Small code, 1–2 h setup | Low–Medium | Windows + AMD TheRock nightly (now lists gfx1031 as tested) |
| 11 | [Smaller ideas](11-smaller-ideas.md) | Yes | Small | Low | 2 fps video without highlighting; launcher script; per-chapter timing line; close the GPU outlier |
| 12 | [Project name](12-project-name.md) | — | — | — | Keep "Panelyze", add a tagline; no clashes in manga |
| 13 | ["Sharpness" instead of "Upscale Ratio"](13-fit-small-panels-to-screen.md) | Yes | Small–Medium | Medium | A "Sharpness" dropdown (1080p / 1440p / 4K / 8K) replaces "Upscale Ratio" and the 4K checkbox; each image gets its own ratio |
| 14 | [Folder structure](14-folder-structure.md) | Yes | Medium (mechanical) | Medium | Rewritten 2026-12-07: the 25 root modules into one `panelyze/` folder (`gui_classes/` and `magi_model/` stay); `gui.py` stays in the root. Built with spec 32, before its Mac test, so the packaged apps are tested once |
| 15 | [Format, lint, CI](15-format-lint-ci.md) | Yes | Small | High | Ruff + Pyright + pre-commit + GitHub Actions |
| 16 | [More MangaDex options](16-mangadex-options.md) | Yes | Small | Medium–High | "Chapters" box (`1-5, 7-10`), Volumes box, cover option |
| 17 | [More sources for pages](17-second-downloader.md) | Yes (import, page URL, comix.to, Internet Archive) | Medium | High | Import .cbz/.zip/.epub/.pdf + "Download pages from a URL" (e.g. DC preview pages), then a comix.to downloader (headless browser) and a public-domain Internet Archive downloader; first test of American, Western and French comics |
| 18 | [Type-check fixes](18-type-check-fixes.md) | Yes | Small–Medium | Medium | 88 real-code errors, about 20 real bugs; about 60 one-line edits |
| 19 | [Downloadable app on GitHub](19-github-release-app.md) | Yes | Small | High | Rebuild, test, `gh release create` unsigned; CI builds later |
| 20 | [Optional free NVIDIA GPU](20-optional-nvidia-gpu.md) | Yes | Small | Low–Medium | A Kaggle/Colab notebook that runs Magi on uploaded chapters |
| 21 | [Fresh machine test](21-fresh-machine-test.md) | Yes | Small | High | New macOS user account (packaged app) + GitHub Actions macOS runner (from source) |
| 22 | [Panel reader](22-panel-reader.md) | Yes | Tiny | Medium | Use the Panels app with the .cbz the app already makes; docs only |
| 23 | [Cleanup](23-cleanup.md) | Yes | Tiny | High (disk) | About 2.8 GB safe now; ask about `testing-output` (17 GB) and old git stashes (about 600 MB) |
| 24 | [Non-manga upscale test](24-non-manga-upscale-test.md) | Yes | Small, then Medium | Low, then Medium | Scratch comparison; "Best" drops transparency today. Then "Upscale any image": a photo model and the transparency fix (the size dropdown moved to 13) |
| 25 | [Full code review](25-full-code-review.md) | Yes | Medium | High | 6 Claude subagents by area (+ free CodeRabbit on PRs), after #23 → #15 → #18 → #14 |
| 26 | [Colorize B&W manga (experimental)](26-colorize-manga.md) | Partly | Medium | Low–Medium | Magi v2 names characters from reference pictures (works on the M1); coloring via Gemini image API (~$0.80/chapter), keeping the original lines. Start with a <$2 test, no app code |
| 27 | [Pick the reading direction automatically](27-reading-direction-from-mangadex.md) | Yes | Small–Medium | High | MangaDex has no direction field, so: user pick → "Long Strip" tag (webtoon) → "4-Koma" tag (right strip first if Japanese, else left) → language (ja = right to left, else left to right) → image checks |
| 28 | [Join floating speech bubbles to their speaker's panel](28-floating-bubbles-join-panel.md) | Yes | Medium | Medium–High | Add Magi's tiny speaker/tail/dialogue heads (~2 MB) to the fast model; split bubble-only panels per bubble and attach each to its speaker's panel, within size limits |
| 29 | [Less memory for webtoons](29-webtoon-memory.md) | Yes | Medium | Medium | A "lazy strip" that builds only the part each window or crop needs, instead of one 282,000 px image (3.2 GB peak) |
| 30 | [Skip first/last images (optional)](30-skip-intro-credit-pages.md) | Yes | Small | Low | Two number settings, 0 by default; no automatic credit detection (not reliable) |
| 31 | [Test the untested formats](31-format-testing-followups.md) | Yes | Small | Medium | Spreads, Western comics, more 4-koma, webtoon upscaling and video text: measure only |
| 32 | [Downloadable Windows app](32-windows-app.md) | Yes (A), Probably (B) | Medium (A), Medium–Large (B) | High | (A) one Windows zip with CPU PyTorch (waifu2x still uses the GPU), built by a new `build_windows_app.ps1`; then (B) Magi and "Best" on ONNX Runtime + DirectML, for any GPU from a small download |
| 35 | [Show every speech bubble once, and closer shots](35-panels-without-repeats-and-closer-shots.md) | Probably (A), Yes but experimental (B) | Small–Medium (A), Medium–Large (B) | Medium (A), Low–Medium (B) | Draft, not researched: (A) measure overlapping panels, then give each shared bubble to one panel and trim or merge the other within limits; (B) a camera move to each speaker inside big panels in the video |
| 36 | [Better text reading](36-better-text-reading.md) | Yes | Medium | Medium–High | Draft, not researched: keep Magi for finding text boxes, read them again with a second OCR (Apple Vision, PaddleOCR, a vision LLM...) and check the words against a dictionary and the sentence |
| 37 | [Better voices](37-better-voices.md) | Yes, in steps | Medium–Large | High (videos) | Draft, not researched: a voice per character, a narrator for captions, shouting/whispering, emotion from the text and from the character's face; compare newer engines (OpenAI, ElevenLabs, Kokoro, XTTS...) |
| 38 | [Character sheets (experimental)](38-character-sheets.md) | Probably | Medium–Large | Low–Medium alone, High with 26 and 37 | Draft, not researched: the user's pictures of each character; Magi v2 names them, for coloring (26), voices (37) and name tags |
| 39 | [Highlighter-style highlighting](39-highlighter-text-highlighting.md) | Yes | Small | Medium | Draft, not researched: a Style option (Box / Highlighter / Spotlight) for "Highlight Text Boxes in Images" |
| 40 | [Housekeeping and the first release](40-housekeeping-and-release.md) | Yes | Medium | High | Specs 23, 12, 18, 25, 02, 21 and 19 in one worktree, one plan and one review; 14 and 15 later |
| 41 | [Durability test and whole-series benchmarks](41-durability-test.md) | Yes | Small code, a lot of machine time | High | Dragon Ball (Official Colored, MangaDex) and Slam Dunk (comix.to) through Download → Pages to Panels → Upscale: 10 chapters on the Mac, then 50 and the whole series on the Windows PC; memory, time and disk every minute; keep the computer awake during jobs |
| 42 | [One-program app with `flet build`](42-one-program-app-with-flet-build.md) | Probably | Medium | Medium | Build the Mac app with `flet build macos` (Python inside one real app) instead of `flet pack`, replacing spec 40's one-Dock-icon workaround. Building already works on GitHub (Apple Silicon only); making the self-test run in it comes first |
| 43 | [Rename "Panel-By-Panel" to "Pages to Panels"](43-rename-panel-by-panel.md) | Yes | Small | Low–Medium | Rename what's shown (also "Images to Video", "Text-to-Speech" with a lowercase "to"); map the old saved start tab; output folder `Panels` and Pipeline step folders named after what's in them; setting keys and code names stay |
| 44 | [Animate the panels (very experimental)](44-animate-panels.md) | Partly | Large (A: Small–Medium) | Unknown until tried | Draft, not researched: "make our own anime". First (A) camera moves and depth parallax with no video AI; then compare open image-to-video models on this PC's GPU and maybe a paid service; text erased and maybe colorized first |
| 45 | [Desktop app basics](45-desktop-app-basics.md) | Yes (A), Probably (B) | Small (A), unknown (B) | High (A) | (A) a `LICENSE` file, "a new version is available", ask before closing during a job, remember the window; (B, research first) a notification when a long job ends, drag and drop |
| 46 | [Better translators](46-better-translators.md) | Yes | Small code, Medium runs | Medium–High | Whole-chapter tests of Index-Translate 9B (fewest Japanese → English mistakes, 5–10× slower than PLaMo 8B) and the manga 2B (as good as PLaMo 2B, faster); then "Automatic (best quality)" and the 8 GB pick |
| 47 | [Koharu's text detector](47-koharu-text-detector.md) | Probably | Medium–Large | Medium–High | Koharu's RF-DETR detector for Translate's text boxes and sound effects (Magi keeps panels), run without `rfdetr` (it needs transformers 5); erase only the letters, LaMa at page size |
| 48 | [Show the picked images, and only what was just downloaded](48-input-previews-and-just-downloaded.md) | Yes | Medium | Medium–High | (A) a row of small thumbnails in every tab's input box; (B) after a download, Pages to Panels, Upscale, Translate and Images to Video get only the chapters just downloaded, not the whole series; (C) pick several folders at once |
| 49 | [Every panel and every line shown exactly once](49-every-panel-and-line-once.md) | Yes | Medium | High | Magi finds a panel drawn across another (Shachou ch. 1 p. 4: the boss) but its own 50%-overlap filter drops it, losing 2 lines; "Show full characters" then cuts and repeats text. Bring back dropped panels that hold lost text or art (not duplicates), trimmed; growing never cuts text; a lost/twice count in the Log. Takes over 35 part A |
| 50 | [Split upscaled webtoon strips into pieces](50-split-webtoon-strips.md) | Yes | Small–Medium | Low–Medium | After upscaling, cut a long strip into pieces of at most 16,000 px and save them as WebP 85, instead of one huge PNG (about 100 MB a strip); simple cuts, as webtoon readers show the pieces as one scroll |
| 51 | [A "?" with a picture for every hard setting](51-setting-help-dialogs.md) | Yes (built) | Medium | High | Written after the work: a "?" after 16 hard settings opens a dialog with a real page off and on (or each choice), where it's from, and plain lines with each choice as a pill; .cbz Small never bigger |
| 54 | [A simpler README, new pictures and a demo video](54-simpler-readme-and-demo-video.md) | Yes | Medium | High | In progress (planned for 2026-12-07): the README cut from 2,724 to about 700 words, with one hero picture and a before / after picture per feature, all from Slam Dunk (safe, and on MangaDex in English; Japanese pages imported for Translate). The rest moves to `docs/GUIDE.md`. Then a demo video with the same shots |

## Suggested order
Top to bottom. The spec numbers are IDs, not the order, so they never change.

1. **New sources and comic types:** 17 (American, Western and French comics, like Webtoon mode was for webtoons)
2. **Pages to Panels polish:** 49 (lost dialogue, first) → 27 → 28 → 29 → 31 → 30
3. **Quick wins:** 12 → 22 → 23 → 05 → 08 → 16 (any order); 43 after 10 and 40 are merged, before the first release; 48 (A first, then B and C)
4. **Code health:** 15 → 18 → 14 → 25 (in this order)
5. **Ship the app:** 02 → 21 → 19 (in this order); 45 (A) with or right after the first release
6. **Bigger features:** 13 + 06 (one worktree) → 07 → 03 → 01 (03 needs 08 and 16 first). 41 (durability test) alongside 03: its 10-chapter runs can come first, its whole-series runs after 03. After 01: 36 (Translate's reader first) → 46 → 47
7. **Later / experimental:** 11, 24, 09, 04, 10, 20, 26 (any order). 42 (`flet build`) when the packaging is reworked anyway (with 32, or signing)
8. **Videos people would watch (drafts, research first):** 35 → 39 → 36 → 37 → 38 (38 goes well with 26 and 37) → 44 (last: the most experimental)

Which specs are done: [PROGRESS.md](PROGRESS.md).
