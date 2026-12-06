# Spec 53: Best keeps panels that are already sharp as they are

Written 2026-12-05. Follows [spec 52](52-720p-sharpness.md) (540p–900p Sharpness) and spec 03's waifu2x retry.

## 1. Why
With "Best", a panel that's already as big as the Sharpness (e.g. a 1,000 px panel at 540p) isn't made bigger, only "cleaned up", by waifu2x (cunet, noise level 0), because Best's own models (MangaJaNai, IllustrationJaNai) can only make images bigger. That clean-up is:
- **Slow:** Shachou ch. 3 at 540p has 13 such panels, and waifu2x takes **~100 s** for them (measured 2026-12-05, each on its own: 1.7–10 s, and 36 s for panel 96, 2886 × 4092). The user's run of ch. 3–4 at 540p took 6 min 18 s, about half of it these clean-ups (29 panels).
- **Fragile:** waifu2x's clean-up model crashes on some exact sizes (1047 × 1201, ch. 3's panel 61), which spec 03 works around by retrying each lost image on its own, 1 to 3 pixels bigger.
- **Barely visible:** zoomed in 2×, the download and waifu2x's clean-up look the same (the screentone, the lines, a color panel's edges). Spec 52 §5d already found Best's 2× pass shrunk back is worse (soft grey screentone).

![Shachou ch. 3's panels 58 and 96, zoomed in 2×: kept as downloaded, and waifu2x's clean-up](../benchmarks/images/cleanup/1-download-vs-waifu2x.webp)
*Zoomed in 2×: kept as downloaded (left) and waifu2x's clean-up (right) look the same. The clean-up took 3.6 s and 36 s for these two panels.*

**Result** (Shachou ch. 3–4 and the cover, 194 images, 29 already 540p-sharp, Best, the same panels one run after the other): **6 min 20 s before, 1 min 51 s after** (3.4× faster). Details in [benchmarks/upscaling.md](../benchmarks/upscaling.md).

## 2. What
With **Best**, a panel that's already as sharp as the Sharpness is **saved as it is** (in the output format, WebP), with no clean-up. Best then doesn't use waifu2x at all (nothing to download for it).
- **Standard** (waifu2x) doesn't change: its "Smoothing" setting is the user's choice, and it applies to these panels too.
- The "Smoothing" setting stays hidden with Best, as today.

## 3. How (code)
- `gui_classes/UpscaleImagesView.py`, `process_image_folder`: with Best, `noise_level` is set to `-1` instead of the default (today: `DEFAULT_SETTINGS["noise_level"]`). `upscale_all_images` already copies a ratio-1 image as it is when the noise level is -1 ("With no clean-up (noise level -1)..."), and `save_upscaled_images` saves it in the output format.
- `upscale_all_images`: Best no longer downloads waifu2x first ("make_sure_waifu2x_is_downloaded" when an image has ratio 1), since it isn't used.
- The log line says "already that sharp (kept as they are)" instead of "(only cleaned up)", and the "Sharpness" help says an image already that big is kept as it is with Best.
- A Best chapter upscaled before has `noise_level` 0 in its `upscale-info.json`, so it's upscaled again once (its few cleaned-up panels change). That's expected.

## 4. Test chapters
**Shachou to Sake to Hoshi ch. 3 to 4** (MangaDex `https://mangadex.org/title/7991e715-40ae-4c3e-b0e0-aa8bee90ece7`, chapters 3, 3.5 and 4, plus the series cover), Best, at 540p: ch. 3 has 13 panels already that sharp (panel 61 is the 1047 × 1201 one), ch. 3.5 has 4, ch. 4 has 11, the cover 1.

## 5. Steps
- [x] 1. Best saves panels already that sharp as they are (`noise_level` -1), and doesn't download waifu2x.
- [x] 2. Comments, the log line, the "Sharpness" help, `benchmarks/upscaling.md` (a new section; the older tables are marked as from before spec 53) and spec 52 §5d. The "Upscale Model" help and the README didn't mention the clean-up, so they're unchanged.
- [x] 3. Tests: with Best, a ratio-1 panel is saved as it is (same pixels, WebP) and waifu2x isn't run or downloaded; Standard still cleans it up.
- [x] 4. Before | after picture (`benchmarks/images/cleanup/1-download-vs-waifu2x.webp`): ch. 3's panels 58 (screentone) and 96 (color), zoomed 2×, as downloaded and after waifu2x's clean-up.
- [x] 5. Real run: Shachou ch. 3–4 at 540p with Best: 6 min 20 s before (6 min 18 s in the user's own run), 1 min 51 s after. Time and look in `benchmarks/upscaling.md`, a row in `benchmarks/test-chapters.md`.
- [x] 6. Review subagent, fix, tests (fast and end-to-end).
