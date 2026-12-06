# Spec 08: Smaller files by default

Roadmap item [#8](../ROADMAP.md#8-smaller-files-by-default). Related: [03 – Whole-series runs](03-whole-series-runs.md) (needs this to fit on the disk) and [16 – More MangaDex options](16-mangadex-options.md).

## 1. Summary
- **WebP by default:** make Upscale's output a real, small **WebP** (lossy, quality 90) by default, instead of PNG.
- **Comic files only:** add an option to keep **only the comic files** (.cbz) after a Pipeline run.

Why: upscaled PNGs are about 200 MB per chapter, which is too much for whole-series runs on a Mac with 26 GB free.

## Decision (2026-12-02): "Keep only the comic files", built with specs 03 and 41
Built in the `41-durability-test` worktree. Different from section 4's option A, as decided with the user:
- **A Settings checkbox, "Keep only the .cbz files"**, under the comic file dropdown (shown only when Small or Full is picked), setting `keep_only_comic_files`. It works **in every tab that makes comic files** (Download, Translate, Pages to Panels, Upscale), not only the Pipeline: someone who upscales 1,000 images to read them only needs the comic file.
- **In a tab**, a chapter's images are deleted right after its comic file is made: only what the tab made itself, never the input (`delete_images_kept_in_comic_file` in `utils.py`). A chapter whose comic file is newer than its images counts as done, since its images are gone; the "... again" checkboxes redo it.
- **In the Pipeline**, only its last image step makes comic files (the ones to read; before, Pages to Panels and Upscale both made them, twice the time and space), and every step's images, **downloads included**, are deleted only once the whole Pipeline has finished: the next step needs them, and a stopped run must be able to carry on. A chapter that failed keeps its images, so a re-run does only that one.
- **Known limit:** the downloader can't see comic files, so downloading the same chapters again downloads them again.
- **Its "?" help (2026-12-05):** the label is "Keep only the .cbz files (delete the images once they're in a .cbz)"; the "?" explains Off and On, what's never deleted, the Pipeline's timing and how to redo a finished chapter. Its picture (`assets/help/keep-only-comic-files.webp`) shows one Eyeshield 21 chapter in a single tab (304 MB off, 155 MB on) and through the Pipeline (358 MB off, 155 MB on). Approved by the user, 2026-12-05.

## Decision (2026-12-01): WebP quality 85 only, built with spec 13
After the test below, the user decided:
- **Every upscaled image is saved as lossy WebP, quality 85**, with Fast, Better and Best alike (one helper does all the saving, also for spec 13's final resize).
- **The "Image Format" dropdown is removed.** WebP only; PNG only automatically when an image is too big for WebP (16,383 px on a side, as today).
- **The small comic file's `method=6` → `method=4`** (the optional quick win in section 4).
- **Built in the same worktree as [spec 13](13-fit-small-panels-to-screen.md)** (`13-06-upscale-to-a-size`).
- **Not in this build:** "Keep only the comic files" (it deletes files and has nothing to do with upscaling); it stays here for later.
- Out of date below: the default `image_format` is already `"webp"` (section 3 says `"png"`), and quality 85 replaces the 90 recommended in section 4.

### Measured on the Windows PC (2026-12-01)
10 pages of each chapter (`benchmarks/test-chapters.md`), upscaled 2× with each model, then saved each way with Pillow (WebP `method=4`). Sizes are for a **whole chapter of about 20 pages** (the 10-page numbers doubled, rounded). "Looks" is PSNR against the exact PNG: about 40 dB or more can't be told apart by eye.

**Black and white (Shachou ch. 3, pages become 2,254 × 3,200 px):**

| Saved as | Fast | Better | Best | Looks |
|---|---|---|---|---|
| **Today** (Fast/Better: waifu2x's lossless WebP; Best: WebP 95) | 104 MB | 92 MB | 37 MB | exact / 49 dB |
| PNG | 165 MB | 154 MB | 53 MB | exact |
| WebP 90 | 26 MB | 25 MB | 31 MB | 43–45 dB |
| **WebP 85 (picked)** | **22 MB** | **~21 MB** | **27 MB** | 41–42 dB |
| WebP 80 | 19 MB | 18 MB | 24 MB | 39–40 dB |
| WebP 70 | 16 MB | – | 21 MB | 37 dB |
| WebP 50 | 13 MB | – | 18 MB | 35 dB |
| JPEG 90 | 34 MB | 33 MB | 40 MB | 41 dB |

**Color (Dragon Ball ch. 93, Official Colored, pages become 3,120 × 4,800 px; Best = IllustrationJaNai):**

| Saved as | Fast | Better | Best | Looks |
|---|---|---|---|---|
| **Today** | 161 MB | 128 MB | 31 MB | exact / 44 dB |
| PNG | 222 MB | 188 MB | 182 MB | exact |
| WebP 90 | 25 MB | 24 MB | 23 MB | 42–43 dB |
| **WebP 85 (picked)** | **20 MB** | **~19 MB** | **19 MB** | 41 dB |
| WebP 80 | 17 MB | 16 MB | 16 MB | 40 dB |
| WebP 70 | 14 MB | – | 13 MB | 38–39 dB |
| WebP 50 | 11 MB | – | 11 MB | 37 dB |
| JPEG 90 | 42 MB | 41 MB | 41 MB | 41 dB |

| Finding | |
|---|---|
| Fast and Better | **5–8× smaller** at WebP 85: waifu2x's own "webp" is lossless, almost PNG-sized, and slow to save |
| Best | Already lossy (95), so only ~25–40% smaller |
| By eye (side-by-side crops, below) | PNG, 90, 85 and 80 look the same, also on faces and screentone. At 70 and below, screentone dots and light gray shading start to soften and fade. Lettering looks the same even at 50 |
| Below 80 | Only ~20% smaller again, for visible softening: not worth it |
| JPEG | Bigger than WebP at every quality, and halos around lines |
| Save time | Pillow WebP 85 takes ~0.8 s per page this size (`method=4`), ~0.25 s with `method=0` (~7% bigger) |
| Upscale time (10 pages, 2×) | Fast 81 s, Better 145 s, Best 41 s (B&W); Fast 167 s, Better 298 s, Best 65 s (color). Best faster than Fast on this PC is odd: check later, outside this spec |
| The biggest visual difference | Is the **model**, not the format: Best keeps clean screentone dots; Fast and Better turn them into a gray mesh, even in PNG |

### Comparison images
In [`benchmarks/images/file-formats/`](../benchmarks/images/file-formats/), saved as lossless WebP (every pixel exact, half the size of PNG), so they show only the differences being compared.

**Characters (Shachou ch. 3), real pixels.** Rows Fast / Better / Best, columns PNG, WebP 90, 85, 80, 70. The model makes a much bigger difference than the format:

![Top woman: Fast, Better, Best, as PNG and WebP 90 to 70](../benchmarks/images/file-formats/1-characters-top-woman-fast-better-best.webp)
![Bottom woman: Fast, Better, Best, as PNG and WebP 90 to 70](../benchmarks/images/file-formats/2-characters-bottom-woman-fast-better-best.webp)

**PNG and WebP 90, 80, 70, 60, 50, zoomed 2× (Best).** Up to 80 they look the same; from 70, screentone and light gray shading soften:

![Black and white face, PNG and WebP 90 to 50](../benchmarks/images/file-formats/3-bw-face-webp-90-to-50.webp)
![Black and white text, PNG and WebP 90 to 50](../benchmarks/images/file-formats/4-bw-text-webp-90-to-50.webp)
![Color face, PNG and WebP 90 to 50](../benchmarks/images/file-formats/5-color-face-webp-90-to-50.webp)
![Color text, PNG and WebP 90 to 50](../benchmarks/images/file-formats/6-color-text-webp-90-to-50.webp)

**How far it can go: PNG and WebP 90, 85, 50, 25, 10, 0, zoomed 4× (Fast), with the size of 10 pages in each label** (added 2026-12-02, for the user). At normal size even 50 is hard to tell apart; 25 and 10 smear screentone and blotch color edges; 0 is clearly broken. Going from 85 to 50 saves only ~4 MB per 10 pages, against ~70–100 MB from PNG to 85:

![Black and white face, PNG and WebP 90 to 0](../benchmarks/images/file-formats/7-bw-face-webp-90-to-0.webp)
![Black and white text, PNG and WebP 90 to 0](../benchmarks/images/file-formats/8-bw-text-webp-90-to-0.webp)
![Color, PNG and WebP 90 to 0](../benchmarks/images/file-formats/9-color-webp-90-to-0.webp)
![Color hair, PNG and WebP 90 to 0](../benchmarks/images/file-formats/10-color-hair-webp-90-to-0.webp)

**What others say:** a manga downloader recommends WebP 80 for manga and 90 for detailed color ([Atahon](https://diogorainhalopes.github.io/atahon/docs/compression/)). WebP works in Komga, Kavita, OpenComic and Panels, and on every phone, tablet and computer ([Komga](https://komga.org/docs/guides/image-formats), [Kavita](https://newreleases.io/project/github/Kareadita/Kavita/release/v0.7.3)). The exception is **Kobo e-ink readers**, which don't reliably open WebP ([Kobo help](https://help.kobo.com/hc/en-us/articles/360017763713), [MobileRead](https://www.mobileread.com/forums/showthread.php?p=4597504), [reCBZ](https://pypi.org/project/reCBZ/)); Kindles need a converter for comics anyway ([KCC](https://wiki.mobileread.com/wiki/Kindle_Comic_Converter)). AVIF and JPEG XL are smaller still but many readers can't open them, and this Pillow (11.1) can't write AVIF.

## 2. Is it doable?
**Yes**, but with a catch the roadmap missed:
- **waifu2x's own "webp" output is lossless**, so picking "webp" in the app today only saves about 43%, not 90%.
- To get the ~10× saving, the app has to re-save each image as lossy WebP after waifu2x.

## 3. What's already true (roadmap claims checked)
| Claim | Status | What's really true |
|---|---|---|
| Upscaled PNGs are 217 MB per chapter (Shachou) vs 22 MB as WebP | ✅ for **WebP 80% made with Pillow** | That's what benchmarks/file-sizes.md measured, but it isn't what the app makes. |
| "Default Upscale's image format to WebP: same look at a fraction of the size" | ⚠️ **not with the current code** | Measured on 10 upscaled Shachou panels: PNG **21.0 MB**, waifu2x WebP **12.0 MB** (pixel difference 0.0, so lossless), Pillow WebP q80 **2.4 MB**, q90 **3.3 MB**. The waifu2x source uses `WebPEncodeLossless*` (`src/webp_image.h`). |
| The Upscale "Image Format" dropdown already has webp | ✅ | `SettingsUpscaleImages.py`: jpg, png, webp. Default `"image_format": "png"` in `default_settings.py`. |
| Best (janai.py) saves WebP lossy | ✅ | `quality: 95` (about 4.0 MB for the same 10 panels) |
| Resizes after upscaling re-save at Pillow's default | ⚠️ new finding | The 4K cap, custom height and max width call `pil_image.save(output_image)`, so WebP becomes quality 80 there: a different quality than the rest. |
| The rest of the app reads WebP | ✅ | `utils.IMAGE_EXTENSIONS` has `.webp`. Tests already cover WebP from Upscale (`tests/test_upscale.py`) and Best (`tests/test_janai.py`). Images to Video with WebP input isn't tested yet. |
| A new default only reaches new installs | ⚠️ | `set_client_storage_default_values` only fills in **empty** settings, so your stored `"png"` stays until you change the dropdown or use "Reset All Settings". |
| Small comic files take "a few seconds" per chapter | ⚠️ **0.53 s per panel** | About 51 s per 97-panel chapter. `get_small_comic_file_image` uses `method=6`, the slowest WebP setting. |

**WebP speed/size on 10 upscaled panels (1880×1074, gray):**

| Pillow WebP setting | Size (10 panels) | Time per panel | Average pixel change (0–255) |
|---|---|---|---|
| PNG (now) | 21.0 MB | 0.03 s | 0 |
| waifu2x "webp" (now) | 12.0 MB | — | 0 |
| q90, method 0 | **3.47 MB** | **0.11 s** | ~1 |
| q90, method 4 (Pillow's default) | 3.31 MB | 0.24 s | 1.0 |
| q90, method 6 | 3.27 MB | 0.81 s | 1.0 |
| q80, method 4 | 2.48 MB | 0.24 s | 1.8 |

So **q90 with method 0** costs about 11 s per 97-panel chapter and makes the files **~6× smaller** than PNG. Method 6 costs 7× more time for 1% less size.

## 4. Recommended approach
| Option | Verdict |
|---|---|
| **A. Default `image_format` to `"webp"`, and when it's webp, re-save each finished image as WebP quality 90, method 0.** Use one small helper, `save_image(pil_image, path)`, everywhere Upscale saves (the 3 existing resizes + the new re-save + janai's save). | ✅ **Recommended.** About 15 lines. |
| B. Have waifu2x write PNG, then convert it to WebP | ❌ Same result, but more code: the output file names and the "did waifu2x make it?" check would change |
| C. Quality 80 (like the benchmark) | ❌ Smaller (2.5 vs 3.3 MB), but it's the master copy that gets made into comic files and video later; 90 leaves headroom. *Your call, see questions.* |
| D. Lossless WebP (what waifu2x does now) | ❌ Only 43% smaller |
| E. AVIF/JPEG XL | ❌ Pillow 10/11 support is patchy, and comic readers (Panels, Mihon) support WebP best |

**Comic files only:**

| Option | Verdict |
|---|---|
| **A. A Settings checkbox under the comic file dropdown: "Keep only the comic files (delete the image folders once the Pipeline finishes)".** Only enabled when a comic file size is picked. At the end of a successful `run_pipeline`, delete the image folders that have a matching `.cbz` next to them in the step folders. Keep `1-mangadex-download`, so the downloader can still resume (spec 03), unless you say otherwise. | ✅ **Recommended.** About 15 lines in `PipelineView.py`. |
| B. Delete right after each chapter's comic file is made | ❌ The next step needs those images |
| C. Ask the downloader for .cbz (`--save-as cbz`) | ❌ Pages to Panels needs loose images |
| D. Also for the single tabs | ❌ Not now: surprising to delete a tab's output. Pipeline only. |

**Optional quick win:** in `get_small_comic_file_image`, change `method=6` to `method=4`. That makes it **~3× faster** (0.81 → 0.24 s per panel in the test above) for ~1% bigger comic files. One-word change.

## 5. Files to change
| File | Change | Reuse |
|---|---|---|
| `default_settings.py` | `"image_format": "webp"`, and new `"keep_only_comic_files": False` | — |
| `utils.py` | New `save_image(pil_image, path)`: WebP/JPG → `quality=90`, WebP `method=0`; PNG as is. *(Optional: `method=6` → `4` in `get_small_comic_file_image`.)* | — |
| `gui_classes/UpscaleImagesView.py` | In the per-image loop of `process_image_folder`: if the format is webp and the image wasn't already re-saved by a resize, open it and `save_image` it. The 3 `pil_image.save(output_image)` calls → `save_image`. | `replace_extension` |
| `janai.py` | `result.save(output_image, **save_options)` → `save_image(result, output_image)` | — |
| `gui_classes/AppSettingsView.py` | The checkbox below the comic file dropdown | `WrappingCheckbox` |
| `gui_classes/PipelineView.py` | After a successful run, delete the step image folders that have a matching `.cbz` (not step 1). The review line says so. | `get_step_output_directory`, `PIPELINE_STEP_FOLDER_NAMES` |

## 6. Steps
Built with spec 13 (decision at the top):
- [x] Add `save_image` (WebP quality 85): every finished image (waifu2x, the noise -1 copy, "Best") is saved through it once, after all the resizes. `janai.py` still saves its result at 95 first, so an image is never compressed twice at 85.
- [x] Remove the "Image Format" dropdown and the `image_format` setting: always WebP, PNG only when an image is too big for WebP. The Pipeline's review line and the tests follow.
- [x] Tests for WebP size and quality.
- [x] `method=4` for small comic files.
- [x] Add the measurements above to benchmarks/file-sizes.md.

Later (not in this build):
- [x] Add the "keep only comic files" checkbox, and the clean-up (each tab, and the end of the Pipeline). Built with specs 03 and 41 (decision at the top).

## 7. How to test
| Test | How |
|---|---|
| Unit: WebP output is lossy and small | Fake waifu2x writes a lossless WebP → after `process_image_folder`, the file is lossy and smaller (check with Pillow) |
| Unit: resizes keep quality 90 | Existing 4K-cap/height tests with `image_format="webp"` |
| Unit: comic-only clean-up | A fake pipeline run with `save_as_cbz="small"` and the checkbox on → `.cbz` files are kept, the image folders are gone, and `1-mangadex-download` is kept |
| Unit: off = no change | The existing tests pass |
| Real | Upscale Shachou ch. 3 (Fast and Best) with webp → expect about **30 MB** instead of 193–217 MB. Open a few side by side with the PNGs. |
| Real | Images to Video with WebP input (not tested yet) |

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | **Small:** ~30 lines plus tests |
| Value | **Medium–High:** ~6× less space; needed for spec 03 |
| Risks | Lossy: an average pixel change of ~1/255 at q90 (not visible, but it's not exact). Re-encoding for the small comic file loses a little more. The existing "png" setting isn't changed automatically. |

**Open questions for you:**
1. **Quality 90 or 80?** 90 = 3.3 MB, 80 = 2.5 MB per 10 panels.
2. Should Best's WebP drop from quality 95 to 90 to match? (4.0 vs 3.3 MB)
3. Should "keep only comic files" also delete the **downloaded pages** (step 1)? That saves ~3.8 GB for Slam Dunk, but resuming would then re-download.
4. Should your saved "png" setting be switched to webp automatically once, or will you change the dropdown yourself?
5. Do the optional `method=4` speed-up for small comic files? (~3× faster)

## 9. Sources
- waifu2x WebP encoder (lossless): https://github.com/nihui/waifu2x-ncnn-vulkan/blob/master/src/webp_image.h
- Pillow WebP options (`quality`, `method`): https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#webp
- [benchmarks/file-sizes.md](../benchmarks/file-sizes.md)
- Measurements in this spec: 10 upscaled Shachou ch. 3 panels (2×, Fast model), M1 Mac, 2026-11-19
