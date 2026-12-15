# Upscaling benchmarks

waifu2x, Real-CUGAN, MangaJaNai and IllustrationJaNai. Every upscale here is 2×.

See [the overview](README.md) for the machine, the test chapters, and what "panels" and "pages" mean.

## waifu2x settings

| How | 48 Shachou panels | Same image as before? |
|---|---|---|
| One waifu2x run for each panel (before) | 43.6 s | — |
| **One run for the whole folder** | **23.5 s** | ✅ identical |
| More threads (2:2:2 or 2:4:4) | 25.2 s | ✅ identical, no faster |
| Tile size 128 / 256 / 400 | 29.0 / 26.0 / 25.4 s | no faster (128 and 256 change pixels slightly) |
| **Faster model** (`upconv_7` instead of `cunet`) | **10.4 s** | very slightly different (4 of 255 on average) |

The whole folder is faster because waifu2x loads its model and starts the GPU once, not 48 times.

## Every upscaler, black and white (Shachou ch. 3, 97 panels)

| Upscaler | Time | How it looks |
|---|---|---|
| Plain resize (no AI) | instant | soft and blurry |
| **waifu2x fast** (default) | **30 s** | sharp; gray shading a little busy |
| waifu2x cunet | 70 s | sharp; gray shading a little cleaner |
| Real-CUGAN se / pro | 78 s / 75 s | ❌ smears gray shading into a waxy texture (pro also tints it purple) |
| MangaJaNai with PyTorch on the GPU | 466 s | ✅ **by far the best**: crisp, even halftone dots, like a printed book |

## Every upscaler, color (One Piece ch. 567, 97 panels)

| Upscaler | Time | How it looks |
|---|---|---|
| Plain resize (no AI) | 5.0 s | soft |
| waifu2x fast | 8.7 s | sharp, with purple/blue fringes along some lines |
| waifu2x cunet | 26.0 s | cleaner, a few smudges |
| Real-CUGAN se / pro | 25.6 s / 25.3 s | good on color: clean flat colors |
| MangaJaNai | 109 s | ❌ turns color into black and white dots (it's a black-and-white model) |
| IllustrationJaNai with PyTorch on the GPU | 185 s | ✅ cleanest: smooth colors, crisp lines |

## Making MangaJaNai faster

| How | 20 Shachou panels, per panel | Looks the same? |
|---|---|---|
| PyTorch on the GPU (tiles fit each panel) | 1.60 s | — |
| Fixed-size tiles (384 / 512) | 3.08 s / 2.86 s | ✅ (slower: small panels get padded) |
| Half precision + fixed tiles (384 / 512 / 768) | 2.44 s / 2.21 s / 2.88 s | ✅ |
| Core ML on the GPU | 1.72 s | ✅ |
| **Core ML on the Neural Engine** | **0.44 s** (3.6× faster) | ✅ |
| *(waifu2x fast, for comparison)* | *about 0.31 s* | |
| **Core ML on the Neural Engine, all 92 B&W panels of the chapter** (re-measured, includes opening and saving each PNG) | **0.66 s** on average (66.8 s in total, of which the first panel took 7.1 s to load the model) | ✅ the 0.44 s above was only the 20-panel sample, so the whole chapter is about 2× slower than waifu2x fast (30 s) |

## Making MangaJaNai on the Neural Engine even faster

All 92 B&W Shachou panels, one fresh process per test. Model loading (about 6 s) isn't included.

| How | 92 panels | Looks the same? |
|---|---|---|
| Before (tiles overlap by 16 px) | 61.3 s: upscaling 56.2 s, saving 4.4 s, opening 0.7 s | — |
| Faster PNG saving | 62.0 s | ✅ identical, no faster |
| **Tiles overlap by 8 px (used)** | **50.9 s** (17% faster) | ✅ no seams; a few halftone dots shift (5.6% of pixels on the worst panel) |
| Tiles overlap by 4 px | 49.4 s | ✅ but changes a bit more than 8 px, for 1.5 s |
| Skip blank tiles | 66.9 s | ✅ identical, no faster (no tile was blank enough) |
| Batching tiles into one Core ML call | 62.0 s | ✅ identical, no faster |
| Neural Engine and GPU at the same time | 145.1 s | ❌ 2.4× slower |
| Shrinking panels to 75% first | 39.2 s | ❌ visibly softer and smaller |

The 8 px overlap also applies to IllustrationJaNai: the 5 color Shachou panels took 111 s instead of 125 s, and the output was nearly identical (0.06% of pixels visibly changed).

## Making IllustrationJaNai (color) faster

| How | Speed | Result |
|---|---|---|
| PyTorch on the GPU, half precision | 0.35 s per 256 px tile | ❌ broke some panels (numbers overflowed into blank pixels) |
| **Core ML on the GPU** | **0.23 s per 256 px tile** (1.5× faster) | ✅ same output as PyTorch |
| Core ML on the Neural Engine | — | ❌ Apple's compiler got stuck |
| Tiles fitted to each panel (PyTorch) vs fixed (Core ML) | 39.4 s vs 39.4 s for 20 panels | no faster |

| Why MangaJaNai runs on the Neural Engine and IllustrationJaNai doesn't | |
|---|---|
| MangaJaNai (ESRGAN design) | Almost all convolutions (small filters slid over the image), exactly what the Neural Engine is built for |
| IllustrationJaNai (FDAT design) | Transformer-style, with attention and lots of reshaping. Apple's Neural Engine compiler couldn't handle it. |

## "Best" upscale in the app (MangaJaNai for B&W + IllustrationJaNai for color)

| Ran on | First time ever (one-time model setup) | After that | waifu2x fast |
|---|---|---|---|
| Shachou ch. 3, 97 panels (92 B&W + 5 color cover panels) | 523 s | **138 s** | 31 s |
| One Piece ch. 567, 97 panels (96 color + 1 B&W) | 188 s | **142 s** | 10 s |

Color is the slow part, because IllustrationJaNai can't use the Neural Engine.

### Soft pastel color pages kept in color (spec 54 §9, Windows PC, 2026-12-13)

"Best" picks the model with `is_color_image`. It used to need strong color, so soft pastel pages went to MangaJaNai and came out gray. Now an image with several clearly different hues also counts as color, while a black-and-white scan with one tint everywhere stays gray. Checking all 325 panels of Spy x Family ch. 1 takes 0.43 s (1.3 ms each).

![Spy x Family ch. 1 panel 1 upscaled: gray before, color kept now](images/color-detection/1-pastel-panel-stays-color.webp)
*Spy x Family ch. 1 panel 1 after Upscale: turned gray before (MangaJaNai even added screentone), color kept now (IllustrationJaNai).*

## Other upscaling findings

| Finding | Details |
|---|---|
| The right MangaJaNai model matters | There's one model per page height (1200p–2048p). On Shachou (1600 px pages), the 1600p model made clean, even dots. The 1200p model made finer dots with streaky lines. So Panel-By-Panel now saves each panel's page height inside the panel file. |
| Upscaling pages instead of panels is slower | Unlike Magi, upscalers work on every pixel, and pages also have the gutters and margins. Shachou: 27 pages = 63.6 million pixels vs 97 panels = 52.9 million (1.2×). One Piece: 18.7 vs 17.6 million (1.06×). |
| waifu2x can't fix blur | It sharpens enlarged pixels and removes noise, but a big, blurry image stays blurry. |

## Upscale time per model on the Windows PC (specs 08 and 13, 2026-12-01)

The same 10 pages as the format test in [file-sizes.md](file-sizes.md), upscaled 2× (RX 6700 XT), PNG output:

| Chapter | Fast | Better | Best |
|---|---|---|---|
| Shachou ch. 3, B&W (1,127 × 1,600 px pages) | 81 s | 145 s | 41 s |
| Dragon Ball ch. 93, color (1,560 × 2,400 px pages) | 167 s | 298 s | 65 s |

"Best" was faster than "Fast" here, unlike on the M1 (waifu2x's Vulkan path seems slow on this card): worth a look later, outside these specs.

## Every model at 1080p (spec 13, Windows PC, 2026-12-02)

Panels made by Pages to Panels from the same 10 pages of each chapter, upscaled by the app at 1080p, smoothing Light (0). The full grid (1440p, 4K and 8K too) was stopped after 1080p: it would have taken several hours (1080p alone took 19 minutes, and each level up is about 2–4x slower).

| Chapter | Fast | Better | Best |
|---|---|---|---|
| Shachou ch. 3, B&W, 46 panels (24 at 4x, 22 at 2x) | 2m18s, 15.2 MB | 3m57s, 14.3 MB | **1m22s**, 21.0 MB |
| Dragon Ball ch. 93, color, 54 panels (12 at 4x, 42 at 2x) | 3m27s, 9.8 MB | 5m59s, 9.4 MB | **1m55s**, 9.3 MB |

Best is the fastest on this PC at every level measured (here, and at 1440p and 4K above), about 1.7x faster than Fast and 3x faster than Better. On the M1 Mac it's the other way around (Fast about 4x faster than Best). waifu2x seems slow on the RX 6700 XT (46 panels at 2x: 60 s, about the M1's time for a whole chapter); to look into later.

## Smoothing (waifu2x's noise level) compared (spec 13, Windows PC, 2026-12-02)

Each image is one panel upscaled to 1440p: the original only stretched, then Standard (waifu2x Fast) and the old Better (cunet) at every noise level (-1 to 3, now Off / Light / Medium / Strong / Strongest), and Best, as crops at 100%. One Piece ch. 784 is small color JPEGs (780 × 1,200 pages), Shachou ch. 3 black and white with screentone.

- On the small color JPEGs, Off and Light enlarge the download's blockiness (crinkly skin, jagged edges); Medium and Strong clean it up; Strongest starts losing thin lines.
- On black and white, Fast at Strong and Strongest wipes out the dot shading; Better kept it at every level.
- Text barely changes. Best is the cleanest on color and turns gray shading into crisp black dots on black and white.
- So Light (0) stays the default, and Smoothing is hidden for Best (its models have no such setting).

![One Piece, Doflamingo](images/smoothing/1-color-one-piece-doflamingo.webp)
![One Piece, Luffy](images/smoothing/2-color-one-piece-luffy.webp)
![One Piece, text](images/smoothing/3-color-one-piece-text.webp)
![Shachou, a face and a bubble](images/smoothing/4-bw-shachou-face.webp)
![Shachou, text](images/smoothing/5-bw-shachou-text.webp)

## Sharpness on real panels (spec 13, Windows PC, 2026-12-01)

The 10 Shachou ch. 3 pages above, cut by Pages to Panels into 46 panels (longest side 336–1,410 px, middle 634 px), upscaled by the app. "Before" is the old default (2× for every panel; Fast saved waifu2x's lossless WebP, Best WebP 95); "now" is the Sharpness setting with WebP 85.

| | AI ratios (panels) | Fast | Best |
|---|---|---|---|
| Before: 2× | all 2× | 63 s, 51.0 MB | 44 s, 18.8 MB |
| Now: 1440p | 14 at 2×, 21 at 4×, 11 at 8× | 298 s, 21.9 MB | 165 s, 32.8 MB |
| Now: 4K | 1 at 2×, 21 at 4×, 24 at 8× | 677 s, 35.6 MB | 352 s, 57.5 MB |

A whole chapter (about 20 pages, about 100 panels) is roughly double. Small panels now get 4× and 8×, so upscaling takes about 5–10× longer than the old 2×, and the panels come out 2–6× bigger in pixels (all 46 have a longest side of exactly 3,840 px at 4K, 2,560 at 1440p). Best's files are bigger than Fast's at the same sharpness: it keeps the fine screentone dots, which compress less. (The Fast 4K run was made before the strip fix, when two of the panels were still treated as strips.)

## 720p and the other sharpness levels (spec 52, Windows PC, 2026-12-05)

![The same eye at each sharpness, 540p to 8K](../assets/help/sharpness.webp)
*Shachou ch. 3, page 13, upscaled with Best at each sharpness, the same eye zoomed to the same size, first as downloaded: 540p is the softest, 8K the sharpest.*

Worked out for all 31,401 Eyeshield 21 panels (the whole series, middle panel 458 px on its longest side), each with the app's own ratio logic (`get_upscale_ratio`), with Best. On this PC the AI works in 512 px tiles, so a pass costs about its tiles. The time per tile (0.30 s, plus 0.15 s a panel) is fitted on the real 1440p night (ch. 1–111: 11,098 panels in 8 h 50 min, [benchmarks/long-runs.md](long-runs.md)); a panel already that sharp is only cleaned up, by waifu2x (~2.1 s, plus 0.8 s a chapter). It matches the single-panel timings (below). Only 1440p was run for real.

| Sharpness | Longest side | Panels per AI pass (already that sharp: only cleaned up by waifu2x / 2× / 4× / 8× / 16×+) | 512 px tiles | Eyeshield 21's whole upscale (334 ch.) |
|---|---|---|---|---|
| 360p (not added) | 640 px | 9,738 / 21,022 / 636 / 5 / 0 | 26,000 | ~9 h (slower: 9,738 clean-ups) |
| 480p (not added) | 854 px | 2,274 / 24,625 / 4,464 / 38 / 0 | 51,000 | ~7 h |
| **540p** | **960 px** | **1,762 / 22,567 / 7,021 / 50 / 1** | **59,000** | **~7 h** |
| **720p** | **1,280 px** | **426 / 15,935 / 14,418 / 619 / 3** | **91,000** | **~9 h** |
| **900p** | **1,600 px** | **89 / 12,342 / 15,694 / 3,258 / 18** | **121,000** | **~11.5 h** |
| 1080p | 1,920 px | 10 / 10,387 / 13,955 / 7,007 / 42 | 158,000 | ~14.5 h |
| 1440p (default) | 2,560 px | 5 / 2,802 / 13,557 / 14,416 / 621 | 283,000 | ~25 h (~1 day), measured |
| 4K | 3,840 px | 1 / 460 / 9,936 / 13,955 / 7,049 | 519,000 | ~44 h (~2 days) |
| 8K | 7,680 px | 0 / 5 / 456 / 9,936 / 21,004 | 1,789,000 | ~150 h (~6 days) |

### On a phone: small panels at 540p to 1440p (spec 52, 2026-12-05)

Two small Shachou ch. 3 panels upscaled with Best, each shown as a phone shows it (the panel fit to a 1,080 px-wide screen), part of it at the screen's real pixels.

![The boss's eyes from a 300 × 407 px panel, not upscaled and at 540p to 1440p](images/sharpness/1-phone-small-face.webp)
*A 300 × 407 px panel: not upscaled it's stretched 3.6× and blurry; 540p is clean but a little soft (stretched 1.5×); from 720p on it looks the same on a phone.*

![Small lettering from a 347 × 457 px panel, not upscaled and at 540p to 1440p](images/sharpness/2-phone-small-lettering.webp)
*Lettering: blurry edges not upscaled, clean from 540p on; 720p and up can't be told apart on a phone.*

The time goes into the AI passes, and each pass works on the panel's own size: every level gives a panel at least one 2× pass, and a lower level only saves time when it skips an extra pass. On Shachou ch. 3's panels 1–10 (Best, 10 panels, run twice each): 540p 23.5 s and 23.2 s, 720p 21.9 s and 22.2 s (about 9 s of each is loading the models). At 540p, one 988 px panel was already big enough and was only cleaned up by waifu2x's cunet: 0.8 s to start waifu2x and 2.1 s to clean it, against 2.3 s for a MangaJaNai 2× pass. Giving such a panel one Best 2× pass instead was tried and undone (below).

### Zoomed in: small panels at 540p to 8K (spec 52, 2026-12-05)

The same part of a small panel at each level, zoomed in to the same size (like a tablet, or pinching on a phone). Times are a panel's own with Best, the model loaded.

![Sena's face from a 415 × 371 px Eyeshield 21 panel, 540p to 4K](images/sharpness/3-zoom-eyeshield-face.webp)
*Eyeshield 21 ch. 1: the download (first) blurry and grainy; 540p (2×, 0.7 s) soft; 720p, 900p and 1080p (4×, ~3 s) clean and alike; 1440p and 4K (8×, ~10 s) a touch crisper; 8K (16×, 20–45 s) looks like 4K at this zoom.*

![The boss's eye from a 300 × 407 px Shachou panel, 540p to 4K](images/sharpness/4-zoom-shachou-eye.webp)
*Shachou ch. 3: the same steps.*

| Level | Eyeshield 21 panel (415 × 371) | Shachou panel (300 × 407) |
|---|---|---|
| 540p | 2×, 0.7 s | 2×, 0.7 s |
| 720p | 4×, 2.8–2.9 s | 4×, 1.6–2.9 s |
| 900p | 4×, 2.9–3.0 s | 4×, 2.7 s |
| 1080p | 4×, 3.1 s | 4×, 2.8–3.3 s |
| 1440p | 8×, 10.0–10.2 s | 8×, 9.8–10.3 s |
| 4K | 8×, 10.9 s | 8×, 10.7–10.8 s |
| 8K | 16×, 43.5–48.6 s | 16×, 19.3–19.8 s |

### Panels already that sharp: Best tried instead of waifu2x, undone (spec 52, 2026-12-05)

![Two Eyeshield 21 ch. 82 panels already 540p-sharp, zoomed in 4×: downloaded, waifu2x's clean-up, Best's 2× pass shrunk back](images/sharpness/5-cleanup-waifu2x-vs-best.webp)
*Zoomed in 4×: waifu2x's clean-up keeps the download's crisp screentone dots; Best's 2× pass, shrunk back, smooths the lines but turns the dots into a soft grey. Kept waifu2x: it looks more like the print. 3 such panels: 4.8 s with Best, 6.8 s with waifu2x (one run, as the app does it).*

### Panels already that sharp: kept as they are with Best (spec 53, 2026-12-05)

Since spec 53, Best keeps a panel that's already as sharp as the Sharpness as it is, with no clean-up (waifu2x isn't used with Best any more). The clean-up looked the same zoomed in, and was most of the time at the low levels.

![Shachou ch. 3's panels 58 and 96, zoomed in 2×: kept as downloaded, and waifu2x's clean-up](images/cleanup/1-download-vs-waifu2x.webp)
*Zoomed in 2×: kept as downloaded (left) and waifu2x's clean-up (right) look the same, on screentone and on color. The clean-up took 3.6 s and 36 s for these two panels.*

| Shachou ch. 3, 3.5, 4 and the cover (194 images, 29 already 540p-sharp), Best, 540p | Time |
|---|---|
| Before: the 29 cleaned up by waifu2x (with its crash on panel 61 and the retries) | 6 min 20 s |
| After: the 29 kept as they are | **1 min 51 s** (3.4× faster) |

Measured with `benchmarks/scripts/long_run.py upscale` on the same panels, one after the other. The tables above that count panels "only cleaned up by waifu2x" are from before spec 53: with Best, those panels now take no time.

### A whole chapter at every level: Shachou ch. 3 (spec 52, 2026-12-05)

Shachou ch. 3's 97 panels (longest side 336–4,092 px, middle 695 px), upscaled with Best by the app's own code (`benchmarks/scripts/long_run.py upscale`), one level after another on a quiet PC, while the change in "Panels already that sharp" just above was in (since undone): the panels already that sharp got one Best 2× pass, shrunk back, instead of waifu2x's clean-up (13 at 540p, 8 at 720p, 5 at 900p and 1080p). The one 4,092 px panel was too big for that and was cleaned up by waifu2x (except at 8K, where it's made 2×). With waifu2x for all of them, 540p and 720p would take a few seconds more; the other levels are the same. "Time (predicted from 512 px tiles)" is worked out from how many 512 px tiles the AI processes, as in [the whole-series math](#720p-and-the-other-sharpness-levels-spec-52-windows-pc-2026-12-05) before the run.

| Sharpness | Panels made 2× bigger | 4× | 8× | 16× | Time (real) | Time (predicted from 512 px tiles) | Output |
|---|---|---|---|---|---|---|---|
| 540p | 96 | – | – | – | 2 min 8 s | 1 min 37 s | 15 MB |
| 720p | 80 | 16 | – | – | 2 min 22 s | 1 min 50 s | 23 MB |
| 900p | 67 | 29 | – | – | 2 min 39 s | 2 min 6 s | 32 MB |
| 1080p | 55 | 41 | – | – | 3 min 4 s | 2 min 29 s | 43 MB |
| 1440p | 35 | 45 | 16 | – | 4 min 28 s | 3 min 49 s | 66 MB |
| 4K | 7 | 48 | 41 | – | 8 min 2 s | 7 min 13 s | 118 MB |
| 8K | 1 | 7 | 48 | 41 | 32 min | 25 min 35 s | 284 MB |

Each row's panel counts add up to 96: the 97th panel (4,092 px) was left to waifu2x (at 8K it's the one made 2×, so all 97 are counted). The 2× column includes the panels already that sharp (in this run, one 2× pass, shrunk back).

- Every run finished with no failed panel.
- The prediction is about 30 s short at every level up to 4K: loading the model (about 10 s), waifu2x's start-up and clean-up of the big panel, and saving. It's right about the steps between the levels. At 8K it's 25% short: 16× images are huge to resize and save.
- 720p is only 11% slower than 540p, and 1080p 1.5× faster than 1440p: Shachou's panels are bigger than Eyeshield 21's (middle 695 px against 458 px), so the low levels already need only one pass. On Eyeshield 21 the gaps are bigger (the whole-series table above: 720p ~9 h, 1080p ~14.5 h, 1440p ~25 h).
- 4K is 1.8× 1440p's time and 8K 7×.

## "Best" on the GPU vs the CPU in the Windows app (spec 32, Windows PC, 2026-12-06)

Shachou ch. 1–3 (73 pages → 241 panels, 240 upscaled), Pages to Panels then "Best" at 1440p, in the built Windows app with the same input: on the GPU (RX 6700 XT, AMD's PyTorch that the app downloads) and on the CPU (Ryzen 5 7600, the PyTorch it comes with).

| | Pages to Panels | "Best" | In all |
|---|---|---|---|
| GPU | 37 s | 9.2 min | **9.8 min** |
| CPU | 74 s | 89.4 min | **90.6 min** |
| GPU is | 2× faster | 10× faster | 9× faster |

**The results are the same: on the CPU you get the same panels and the same upscaled images, at the same quality, only about 10× slower.** Using the CPU instead of a GPU doesn't lower the quality.

- The panels are the same, byte for byte (all 241).
- "Best" isn't byte for byte the same (the GPU rounds its numbers a little differently), but for practical purposes it's the same: nobody could tell which is which. Half the panels differ by under 1 out of 255 on average, which can't be seen. The 15 that differ more (up to 12) have a grainy screentone, whose dots land in other places: as sharp and clean either way.

![Two typical panels at full size: GPU, CPU and the difference, almost white](images/gpu-vs-cpu/1-gpu-vs-cpu-typical.webp)
Two typical panels at full size: the difference column is almost white, so the CPU gives the same result as the GPU.

![The most different panel, zoomed 2× and at reading size: only the grainy screentone's dots moved](images/gpu-vs-cpu/2-gpu-vs-cpu-most-different.webp)
The most different panel: only the grainy screentone's dots moved, the left jacket and every line are the same. Still the same quality, and the same at reading size.

The app's question before the first job that uses PyTorch ("Use your GPU?") shows these numbers for ch. 3 alone (Pages to Panels 9.3 s vs 26.0 s, "Best" 4.1 vs 40.3 min), with Translate's ([translate.md](translate.md)) and a video's ([video.md](video.md)).

## 1080p, the new default Sharpness (spec 60, Windows PC, 2026-12-10)

Shachou ch. 3, 3.5 and 4 (193 panels from Pages to Panels), upscaled with Best by the app (`benchmarks/scripts/long_run.py upscale`), the same panels at each level. The 1080p run started while the fast tests ran for about a minute, so its time is if anything a little long.

| Sharpness | Ch. 3 (97 panels) | Ch. 3.5 (6) | Ch. 4 (90) | All 193 | Saved |
|---|---|---|---|---|---|
| **1080p (new default)** | 131 s | 8 s | 127 s | **267 s** | **84.7 MB** |
| 1440p (old default) | 240 s | 30 s | 216 s | 486 s | 130.4 MB |

1080p takes **about 55% of the time** (1.8× faster) and **35% less space**, in line with the estimate above (~14.5 h vs ~25 h for Eyeshield 21). On a phone the two look the same (spec 52, above). Shown as an iPad Pro shows a panel full screen, 1440p is a little crisper:

![The president's eye from a 667 × 437 px Shachou panel, as downloaded, at 1080p and at 1440p, each stretched to an iPad Pro's full-screen width](images/default-sharpness/1-ipad-eye-1080p-vs-1440p.webp)
*Shachou ch. 3, panel 71, at an iPad Pro's full-screen size: the download is blurry; 1080p is clean, a touch softer; 1440p is a little crisper in the hatching and screentone.*

![The whole Shachou panel at 1080p and at 1440p, at the size you read it](images/default-sharpness/2-whole-panel-1080p-vs-1440p.webp)
*The same panel, whole, at reading size: 1080p and 1440p look the same. A phone screen is about 1080–1290 px wide, so it can't show 1440p's extra pixels; an iPad shows a whole panel at about 1640–2048 px, where the two differ by about 3% of a pixel's brightness on average (8 of 255). The difference above only shows when you zoom in.*

So 1080p is the default (the best for speed, sharp on phones, tablets and 1080p screens, and the same as the 1080p video), and 1440p or 4K stays a click away for reading full screen on a Mac's Retina screen (a MacBook Air is 2560 px wide, about the size of the zoomed-in picture above) or a 1440p/4K monitor. The GPU question's numbers (`JOB_BENCHMARKS` in `gpu_detection.py`) are still the 1440p ones: they say so, and what they compare is the GPU against the CPU, which 1080p doesn't change.
