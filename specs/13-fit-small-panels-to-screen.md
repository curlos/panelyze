# Spec 13: A "Sharpness" setting instead of "Upscale Ratio"

Roadmap #13. Rewritten on 2026-12-01 after talking it through with the user. Replaces the older plans (an iPad-sized box, a renamed "Custom Image Height" checkbox, the video frame as a target). [Spec 06](06-upscale-to-video-size.md) is dropped (see there). Related: [05 – Faster Best](05-faster-best-color.md), [08 – Smaller files](08-smaller-files.md), [24 – Non-manga upscale test](24-non-manga-upscale-test.md) (its "4K / 8K" dropdown idea is this one).

## 1. What changes
The Upscale tab asks today "how many times bigger?" (**Upscale Ratio**, 1×–32×, default 2×), plus a **"Don't upscale past 4K"** checkbox. Every image gets the same ratio, so a small panel ends up much less sharp than a big page.

Instead, one dropdown: **Sharpness: 1080p / 1440p (default) / 4K / 8K**, like the quality menu of a YouTube video. Panelyze picks each image's upscale ratio itself, so every image comes out about equally sharp. That's the whole change: the ratio is decided behind the scenes, and the images never go past the picked level.

- **Upscale Model** stays as its own setting: it's which AI does the work, not how far. Changed 2026-12-02: two choices, **Best** (MangaJaNai / IllustrationJaNai, now the default) and **Standard** (waifu2x, the old "Fast"; saved as "fast"). "Better" (waifu2x cunet) was removed: barely cleaner than Fast, and the slowest on both computers. The descriptions say the quality and the AI used, not the speed, which depends on the computer (Best was 1.7x faster than Fast on the Windows PC, about 4x slower on the M1 Mac; see `benchmarks/upscaling.md` and [spec 11 E](11-smaller-ideas.md#e-waifu2x-is-slow-on-the-windows-pc)). A saved "better" runs as Standard.
- In a reader app or a video the images look the same size (they're fitted to the screen), only sharper. The extra pixels only show in the file size.
- No 720p or 360p: most downloaded pages are already 1080p-sharp (about 1,800–2,400 px), so those levels would do nothing.

Each choice has a short line under the dropdown (`SHARPNESS_DESCRIPTIONS` in `SettingsUpscaleImages.py`): 1080p "Sharp on phones and laptops. The fastest.", 1440p "Sharp on tablets like an iPad, and on most monitors", 4K "Sharp on any screen, even a 4K monitor", 8K "For zooming in a lot or printing. Much slower, with bigger files.".

The old 1× choice ("only clean up, don't enlarge") is gone: images already as sharp as the picked level are still only cleaned up.

## 2. How it works behind the scenes
| | |
|---|---|
| Target | Each level is a length for the image's **longest side**: 1080p = 1,920 px, 1440p = 2,560, 4K = 3,840, 8K = 7,680. |
| AI ratio | The smallest of 2×, 4×, 8×, 16×… that reaches the target, or one step less when that already lands within 1.5× of it (today's rule for "Best", `get_best_upscale_ratio`, now for every model). **No cap of our own:** the user picked 8K, so they get 8K, even if it's slow on small panels. Only two limits: at most **32×** (waifu2x can't do more; a tiny image gets the rest from the resize), and never past the 16,384 × 16,384 px memory limit (so one odd image can't stop the whole folder). |
| Last bit | A plain resize (Lanczos) lands the image exactly on the target (a small stretch or shrink). |
| Already sharper than the target | Ratio 1: only cleaned up by waifu2x (as today), never shrunk. |
| Long strips (more than 3× taller than wide **and** already taller than the picked level, webtoons) | Judged by their **width** against the level's short side (4K → 2,160 px, 1080p → 1,080). Then resized to exactly that width like any other image (changed 2026-12-02: before, they kept whatever the AI made, e.g. 2,760 px for 4K, so strips of different lengths came out at different widths). The final size never goes past the 16,384 × 16,384 px pixel limit: at 8K a very long strip stays narrower (Eleceed ch. 2's 690 × 22,400 strip: about 2,880 px wide, not 4,320). Splitting strips into pieces is [spec 50](50-split-webtoon-strips.md). Fixes today's bug: an 800 × 17,600 px strip is "already past 4K" and never upscaled. A strip often ends up taller than WebP allows (16,383 px), so its folder is saved as PNG, as before. Wide images (spreads, thin spacers) and small tall panels (e.g. a 126 × 400 cut-out) aren't strips: they're measured by their longest side like any other image. |
| Safety | The disk space check stays. Only an image that's already more than 16,384 × 16,384 px is refused. Pillow's own "decompression bomb" limit (about 179 million pixels by default) is raised to that same limit, as a 4× webtoon strip (e.g. 2,760 × 89,600 px) is bigger and crashed when it was opened to be saved (found 2026-12-02 on Eleceed ch. 2). |
| Working folder (added 2026-12-02) | The AI writes into a `panelyze-upscale-…` folder inside the output folder, and each image lands in the output folder only once it's resized and saved small; the working folder is deleted at the end (also after a cancel or an error). Before, the AI's images (e.g. 4,712 px for "4K") showed up in the output folder during the run, and one opened in Windows Photos (which locks it, and the images next to it) crashed the whole folder at the last step ("Invalid argument", One Piece vol. 78 and 87). An image that still can't be saved (e.g. an old one from an earlier run open in a viewer) is reported and skipped; the others are saved. |
| Saved settings | Everyone starts on 1440p (the default, changed from 4K on 2026-12-02: it's as sharp as phones, tablets and most monitors show, in about half the time; 4K and 8K are there for 4K monitors and zooming in); the old "Upscale Ratio" and "Don't upscale past 4K" settings are dropped, not moved over (Panelyze isn't released yet, so nobody else has them). |
| Removed (2026-12-02) | The "Use Custom Image Height" and "Use Max Image Width" checkboxes. Sharpness already gives every image the same size (what the custom height was for, from the panel-by-panel tab in January 2025), and images no longer get past it, saved as WebP 85 (the max width was for colorspreads that came out at 100+ MB after a 4x upscale). The custom height even worked against Sharpness: it made a wide spread 3x wider than the picked level. |
| Smoothing (added 2026-12-02) | "Noise Level" (-1 to 3) is renamed **Smoothing** (picked over "Clean Up", which hides that too much of it smooths away real detail): Off / Light (default, still 0) / Medium / Strong / Strongest, each with a plain-words line (`SMOOTHING_LEVELS` in `utils.py`, `SMOOTHING_DESCRIPTIONS` in `SettingsUpscaleImages.py`). Saved values are unchanged. Compared on One Piece ch. 784 (small color JPEGs: 1–2 remove the blocky, crinkly look) and Shachou ch. 3 (black and white: on Fast, 2–3 wipe out the dot shading), so Light stays the default (images: `benchmarks/upscaling.md`, "Smoothing compared"). It's only shown for Standard (hidden when "Best" is picked): MangaJaNai and IllustrationJaNai have no settings (each model is a fixed network; the only choice is which model, which Panelyze already makes by page height). A Best run cleans the few images waifu2x only cleans up at the default, and the Pipeline review line leaves the smoothing out. |
| Not changed | The Pipeline uses the same Sharpness as the Upscale tab. |

Examples at 4K:

| Image | What happens |
|---|---|
| Small panel, 458 px | AI 8× → 3,664 px, then a small stretch to 3,840 |
| Normal page, 2,000 px | AI 2× → 4,000 px, then a small shrink to 3,840 |
| Big page, 5,000 px | Already sharper than 4K: only cleaned up, same size |
| Webtoon strip, 800 px wide | AI 2× → 1,600 px wide (within 1.5× of 2,160), then stretched to 2,160 px wide |

Cost: small panels get more AI work than today's 2×, so a 4K chapter of cut-out panels takes longer (each extra 2× step is about 4× the work). That's the trade-off the user accepted.

## 3. Files to change
| File | Change |
|---|---|
| `utils.py` | `SHARPNESS_LEVELS` (1920/2560/3840/7680 and their names); two helpers, `get_upscale_ratio` (an image's AI ratio for a level; merges `get_capped_upscale_ratio` and `get_best_upscale_ratio`) and `get_sharpness_size` (its size after the resize); `MAX_UPSCALED_PIXELS` replaces `MAX_UPSCALED_IMAGE_SIDE`. |
| `gui_classes/UpscaleImagesView.py` | `process_image_folder`: read `sharpness` instead of `upscale_ratio` + `limit_upscale_to_4k`; the ratio loop uses the helper; the "shrink to 4K" step becomes "resize to the target" for upscaled images (strips by their width); update the messages and the error tip (line ~176). |
| `gui_classes/SettingsUpscaleImages.py` | The Sharpness dropdown (with the description) replaces the Upscale Ratio dropdown and the 4K checkbox. |
| `default_settings.py`, `gui.py` | `"sharpness": 2560` (1440p, changed from 4K on 2026-12-02) instead of `upscale_ratio` and `limit_upscale_to_4k`. The old settings aren't moved over. |
| `gui_classes/PipelineView.py` | The review line (`get_settings_review`, lines ~237–245) shows the sharpness instead of "2x … at most 4K". |
| Tests | `tests/test_utils.py`, `tests/test_upscale.py`, `tests/test_pipeline.py`, `tests/test_gui.py`, `tests/test_e2e.py`: new cases, and the old ones that set `upscale_ratio` / `limit_upscale_to_4k` updated. |

## 4. Steps
- [x] 1. Helper in `utils.py`, with tests.
- [x] 2. `UpscaleImagesView`: ratios and the final resize.
- [x] 3. Settings dropdown, defaults, Pipeline review line.
- [x] 4. Update the old tests; fast tests, then e2e.
- [x] 5. Quick timing on this PC: one chapter (downloaded into the spec's folder, logged in `benchmarks/test-chapters.md`), Fast and Best, today vs 4K. Add it to `benchmarks/upscaling.md`.
- [ ] 6. Look at the results: a small panel and a big page at 4K, by eye.

## 5. How to test it
- Helper (4K): 458 px panel → 8×; 2,000 px page → 2×; 5,000 px page → 1×; 1,500 × 300 wide panel → 2× (3,000 px is within 1.5× of 3,840); 800 × 17,600 strip → 2×; 8K on a 360 px panel → 16×.
- Upscale runs with the fake waifu2x / JaNai (as the existing tests do): every upscaled image's longest side equals the target; a big image keeps its size; a strip is resized to the width for its level (capped by `MAX_UPSCALED_PIXELS`); a strip whose AI image is too tall for WebP but whose final image fits is still saved as WebP.

## 6. Later (not in this spec)
- **JaNai's 4× models** (added 2026-11-27, from spec 33): both JaNai zips also have 4× models (MangaJaNai: 7, one per page height; IllustrationJaNai: FDAT M, FDAT XL, DAT2). One 4× pass could be faster and cleaner than two 2× passes, which matters more now that small panels get 4× and 8×. Needs a benchmark (time, Core ML on the Mac, quality side by side) before switching. Its own spec.
- **Copy instead of clean up** (from spec 06): images that get ratio 1 are cleaned up by waifu2x cunet, which is slow on big images. Just copying them would save time, but changes today's behavior for big pages.
