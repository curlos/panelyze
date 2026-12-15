# Long runs: each tab and the Pipeline on many chapters (spec 41)

How long each tab takes on 1 to 50 chapters, on its own and in the Pipeline, and whether it stays steady: memory, speed per chapter, the computer awake. Every run used the real models, through the app's own code (`benchmarks/scripts/long_run.py`, the app's GUI on a fake page), with `benchmarks/scripts/durability_monitor.py` recording memory, GPU, CPU and disk every 30 s.

| Setup | Details |
|---|---|
| Machine | Windows 11 PC: AMD Radeon RX 6700 XT (12 GB), Ryzen 5 7600, 32 GB, run from source (AMD's TheRock PyTorch, see `DEVELOPING.md`) |
| Settings | The app's defaults (Best upscale at 1440p sharpness, reading direction Automatic), plus **comic files: Small** on every run |
| Series | **Dragon Ball (Official Colored)**, MangaDex, color (Best = IllustrationJaNai). **Eyeshield 21**, MangaDex, black and white (Best = MangaJaNai). **Dragon Tofu** in Japanese, MangaDex (Translate). **Slam Dunk**, comix.to (download only). |
| Output | `~/Documents/Panelyze/41-durability-test/long-runs/<run>/` (`results.json`, `chapters.csv` with each chapter's time, `monitor.csv`) |

"Memory" is the app's private memory with every process it started (the MangaDex downloader, Chrome for comix.to), not counting Ollama.

## Each tab on its own

| Tab | Series | Chapters | Pages / images | Time | Per chapter | Memory | Notes |
|---|---|---|---|---|---|---|---|
| Download | Dragon Ball (Official Colored) | Ch. 1 | 34 pages | 13 s | | | with its comic file |
| Download | Dragon Ball (Official Colored) | Ch. 1–10 | 178 pages | 55 s | 5.5 s | | |
| Download | Dragon Ball (Official Colored) | Ch. 1–50 (49: MangaDex has no English ch. 30) | 803 pages | 3 min 45 s | 4.6 s (0.28 s a page) | flat, 470 MB | |
| Download | Eyeshield 21 | Oneshot + ch. 1–50 (51) | 1,093 pages | 4 min 52 s | 5.7 s | | |
| Download | Slam Dunk, **comix.to** | Ch. 1–10 | 183 pages (9 chapters) | 7 min 22 s | 49 s (2.4 s a page) | up to 3.3 GB while the hidden Chrome is open (the app plus Chrome's own processes), 0.5 GB once the download closes it | ch. 1 failed twice ("page did not become ready within 90 seconds"): skipped, named at the end. Ran at the same time as Translate |
| Download (again) | Slam Dunk, comix.to | Ch. 1–10 | +35 pages | 1 min 31 s | | | only ch. 1 was downloaded: "9 more chapters already downloaded" |
| Pages to Panels | Dragon Ball (Official Colored) | Ch. 1 | 34 → 170 panels | 23 s | | | includes loading Magi (~16 s) |
| Pages to Panels | Dragon Ball (Official Colored) | Ch. 1–10 | 178 → 934 panels | 76 s | 5.9 s (0.37 s a page) | flat, 2.5 GB + 4 GB GPU | |
| Pages to Panels | Dragon Ball (Official Colored) | Ch. 1–50 | 804 → 3,502 panels | 7 min 17 s | 5.9 s, the same at the end as at the start | flat, 2.5–2.6 GB + 4–6 GB GPU | 113 s of it was the series' cover made into a comic file of every chapter: fixed (see below) |
| Pages to Panels | Eyeshield 21 (black and white) | Oneshot + ch. 1–9 | 274 → 1,352 panels | 4 min 54 s | 11–75 s (1.1 s a page early, 0.6 s late) | flat, 2.5–2.7 GB + 6 GB GPU | slower than Dragon Ball: its pages come in many sizes, and AMD's GPU software works out each new size the first time (spec 10) |
| Translate (Ollama, TranslateGemma 12B) | Dragon Tofu, Japanese → English | Ch. 1 | 58 pages | 11 min | 11.2 s a page | 10–13 GB, + Ollama's 8 GB | includes loading Hayai OCR, LaMa and the model |
| Translate | Dragon Tofu | Ch. 1–5 | 127 pages | 17 min 45 s | ch. 2–5: 50–140 s | about 12 GB | |
| Translate | Dragon Tofu | Ch. 1–10 | 218 pages | 23 min 15 s | ch. 2–10: 50–140 s (6.9 s a page early, 4.9 s late) | about 12–14 GB | Windows grew its page file by ~9 GB at the start: Translate plus Ollama is tight on a 16 GB computer |
| Upscale (Best, color) | Dragon Ball panels | Ch. 1 | 170 panels | 10 min 41 s | 3.8 s a panel | flat, 1.8 GB + 1.4 GB GPU | GPU busy 61% of the time |
| Upscale (Best, color) | Dragon Ball panels | Ch. 1–10 | 934 panels | 59 min 6 s | 5 min 16 s (3.7 s a panel early, 3.8 s late) | flat, 1.7–2.0 GB + 1.4 GB GPU | GPU busy 64%; saved one image at a time (before the threads) |
| Upscale (Best, color), saved on 4 threads | Dragon Ball panels | Ch. 1 | 170 panels | 9 min 38 s | 3.4 s a panel | flat, 1.7–1.9 GB | **10% faster** than the same chapter before (10 min 41 s); GPU busy 78% (was 61%) |
| Upscale (Best, black and white), saved on 4 threads | Eyeshield 21 panels | Oneshot + ch. 1–9 | 1,352 panels | 1 h 16 min | 6 min (3.4 s a panel early and late) | flat, 1.4–2.1 GB + 1.8 GB GPU | MangaJaNai; GPU busy 77%; 1.2 GB of images and comic files (about twice Dragon Ball's per panel: bigger panels) |
| Images to Video (Edge voice, 1080p) | Dragon Ball panels | Ch. 1 | 170 panels → 51 MB video | 4 min 48 s | | **up to 12.8 GB** | Magi loaded to read the text (~1 min; panels from the tab have no saved text), then each panel kept ~50 MB in memory until the video was written: fixed (see below) |
| Images to Video, frames made once | Dragon Ball panels | Ch. 1 | 170 panels → 51 MB video | 3 min 20 s | | up to 4.9 GB (2.5 GB of it Magi) | the same video, 30% faster |
| Images to Video, frames made once | Dragon Ball panels | Ch. 1–10 | 934 panels → 10 videos, 299 MB | 22 min | 3 min 41 s for ch. 1 (with loading Magi), then about 2 min (1.4 s a panel early and late) | about 4 GB between chapters, 5–8 GB while a video is written: back to 4 GB after each | GPU only for Magi reading the text |

## The Pipeline

Download → Pages to Panels → Upscale Images (Best), comic files Small, from the series' MangaDex link with a chapter range. Each size ran in the **same output folder** as the one before, so each run also checked resume: the chapters done by the run before were kept, and only the new ones were done.

| Series | Chapters | New chapters | Panels upscaled | Download | Pages to Panels | Upscale | Total | Kept from the run before | Memory | Output |
|---|---|---|---|---|---|---|---|---|---|---|
| Dragon Ball (Official Colored) | 1 | 1 | 170 | 6 s | 15 s | 9 min 45 s (3.4 s a panel) | 10 min 8 s | | max 2.9 GB | 155 MB |
| Dragon Ball | 1–5 | 4 | 331 | 8 s | 22 s | 18 min 42 s (3.4 s) | 19 min 13 s | 1 chapter | max 2.8 GB | 429 MB |
| Dragon Ball | 1–10 | 5 | 433 | 9 s | 25 s | 25 min 50 s (3.6 s) | 26 min 25 s | 5 chapters | max 2.8 GB | 782 MB |
| Dragon Ball | 1–20 | 10 | 701 | 16 s | 41 s | 40 min 9 s (3.4 s) | 41 min 7 s | 10 chapters | max 2.8 GB | 1.4 GB |
| Dragon Ball | 1–50 (49) | 29 | 1,866 | 40 s | 1 min 44 s | 1 h 49 min (3.5 s) | **1 h 52 min** | 20 chapters | max 2.8 GB | 3.1 GB |

| Eyeshield 21 (black and white) | Oneshot + 1 | 2 | 588 | 10 s | 35 s | 31 min 52 s (3.3 s a panel) | 32 min 38 s | | max 2.9 GB | 692 MB |
| Eyeshield 21 | Oneshot + 1–5 | 4 | 418 | 15 s | 26 s | 23 min 20 s (3.3 s) | 24 min 1 s | 2 chapters | max 2.8 GB | 1.1 GB |
| Eyeshield 21 | Oneshot + 1–10 | 5 | 459 | 22 s | 42 s | 25 min 56 s (3.4 s) | 27 min 1 s | 6 chapters | max 2.6 GB | 1.6 GB |
| Eyeshield 21 | Oneshot + 1–20 | 10 | 956 | 30 s | 2 min 10 s | 51 min 43 s (3.2 s) | 54 min 24 s | 11 chapters | max 2.8 GB | 2.7 GB |
| Eyeshield 21 | Oneshot + 1–50 | 30 | 2,847 | 1 min 21 s | 4 min 14 s | 2 h 34 min (3.3 s) | **2 h 40 min** | 21 chapters | max 2.8 GB | 5.7 GB |

All 49 Dragon Ball chapters (3,502 panels) took 3 h 11 min over the five runs, and all 51 Eyeshield 21 chapters (5,268 panels) took 4 h 58 min. Memory stayed at 2.6–2.9 GB from the first chapter to the last in both, and the time per panel didn't change (3.2–3.6 s). Each run's "Download" and "Pages to Panels" times include checking the chapters already done, which takes a few seconds. The Eyeshield 21 runs downloaded every chapter again each time (the Pipeline now clears its downloads at each run), and the chapters split and upscaled before were still kept, because their pages had the same names and sizes. The series' cover (`cover.jpg`, saved by the downloader) is split and upscaled like a one-page chapter, and gets a comic file of its own.

### Stopped half-way, then run again (like the PC turned off), with "Keep only the .cbz files"

Eyeshield 21, oneshot + ch. 1–3 (4 chapters, 164 pages, 817 panels), same Pipeline. The run's Python process was killed (no clean-up at all, like a power cut) one minute after the oneshot's comic file was made, half-way through upscaling ch. 1.

| | What was there |
|---|---|
| After the kill | Every chapter downloaded and split; the oneshot upscaled, with its `.cbz` (its images still there: the Pipeline deletes images only once it finished); ch. 1 half upscaled |
| The same run again | Download 2 s and Pages to Panels 1 s (all kept), the oneshot's upscale kept, ch. 1–3 upscaled (27 min 38 s). "Kept only the comic files: deleted the images of 4 chapters." |
| Left at the end | One `.cbz` per chapter, and the downloader's `download.db`. Also the series' cover in each step: its comic file is next to the series folder, which the clean-up didn't look at (fixed, with a test) |

### Translate and Images to Video, stopped half-way and run again

The same check for the two tabs that got their own "already done" check last (`translate-info.json`, `video-info.json`): the run's process killed during the 2nd chapter, then run again twice.

| Tab | Input | 1st run (killed) | Run again | 3rd run |
|---|---|---|---|---|
| Translate (TranslateGemma 12B) | Dragon Tofu ch. 4–6 (Japanese, 54 pages) | Ch. 4 done, killed 3 pages into ch. 5 | Ch. 4 kept (0 s), ch. 5 and 6 translated: 3 min 7 s, "1 of 3 chapters was already translated (kept)" | 0.8 s, "Already translated (kept): 3 chapters" |
| Images to Video | Dragon Ball panels ch. 2–3 (160 panels) | Ch. 2's video made, killed while making ch. 3's | Ch. 2 kept (0 s), ch. 3 made: 57 s | 0.1 s, "Already made (kept): 2 chapters" |

## What the runs found

| Found | What was done |
|---|---|
| A whole-series MangaDex download also saves the series' cover (`cover.jpg`), so the series folder counted as a "chapter" of its own, and its comic file was made from **every** image under it: all 50 chapters' panels again (113 s, and a duplicate of the whole series on disk) | A chapter's comic file now holds only its own images and its pages' folders (`get_chapter_image_paths` in `panelyze/utils.py`) |
| Images to Video kept every panel of a chapter in memory as moviepy clips, each with the full panel, its scaled copy, a 1080p background and a mask: about 50 MB a panel, 9–13 GB for a 170-panel chapter (more for upscaled panels or a long webtoon chapter: out of memory on a 16 GB computer) | Each frame is made once with Pillow (the panel scaled and centered on black), so a clip holds one 6 MB image (`get_image_clip_fit_to_video_frame`) |
| Upscale (Best) left the GPU idle while each image was resized and saved as WebP (~0.5 s a panel, one at a time, after the whole chapter was upscaled) | Saved on 4 threads at once (one at a time for images over 40 megapixels) |

## Whole-series runs (in the app, overnight)

The runs above stop at 50 chapters. A whole series is run in the app itself, by hand, with the monitor recording alongside.

| Series | Chapters | Pages | Estimate on this PC (Best) | Disk at the end |
|---|---|---|---|---|
| Dragon Ball (Official Colored) | 499 | about 8,000 | Download ~40 min, Pages to Panels ~50 min, Upscale **~33 h** (about 35,000 panels at 3.4 s) | ~45 GB, or ~10 GB with "Keep only the .cbz files" |
| Eyeshield 21 | 334 | 6,704 | Download ~35 min, Pages to Panels ~1.5 h, Upscale **~32 h** (about 34,500 panels at 3.3 s) | ~37 GB, or ~8 GB with "Keep only the .cbz files" |

Upscaling takes most of the time, so a whole series runs over two nights or more. That's what resume is for: stop it (or turn the PC off) in the morning, press Run again in the evening, and it carries on from the first chapter that isn't finished. At the time it downloaded the pages again first (~40 min for a whole series; since 2026-12-05 `1-downloads` is kept, so they're only checked); the chapters already split and upscaled are made from the same pages (by name and size), so they are kept. With "Keep only the .cbz files" on, the images are deleted only once the whole run finished, so a stopped run carries on the same way.

1. Start the app from the worktree: `.\venv\Scripts\python.exe gui.py` (not `flet run -r`, which restarts on every saved file).
2. **Settings:** "Also save each chapter as a .cbz file": **Small**. Optionally tick "Keep only the .cbz files", to keep the disk use low.
3. **Pipeline:** paste the series' MangaDex link (Dragon Ball `https://mangadex.org/title/af0527c1-8734-4498-b128-7090340bc10d`, Eyeshield 21 `https://mangadex.org/title/30460ee1-e7c1-4b1a-90a0-6861f9992c17`), with no chapter range, and tick Download, Pages to Panels and Upscale Images.
4. In a second terminal, from the worktree, start the monitor (it writes a row every minute until Ctrl+C):
   `.\venv\Scripts\python.exe benchmarks\scripts\durability_monitor.py --csv "$HOME\Documents\Panelyze\41-durability-test\dragon-ball-monitor.csv"`
5. Press **Run**. Optionally, in an *administrator* terminal, `powercfg /requests` should list Python under SYSTEM during the job, and nothing after it.
6. In the morning:
   - **If it finished:** check the last lines in Raw Output (any chapters that couldn't be done are named there) and open a few `.cbz` files.
   - **If it's still running and you need the PC:** Stop, or just turn the PC off. Next time, start the app again and press **Run** with the same link: it should skip every finished chapter ("already split", "already upscaled").
7. Send me, for each run: the monitor's CSV and the app's logs (`%LOCALAPPDATA%\Panelyze\Logs\panelyze.log`, plus `panelyze.1.log` and so on from earlier starts of the app, since each start begins a new log).

### Eyeshield 21, the whole series (stopped at ch. 111, enough for spec 41)

Run in the app by the user, from the series' MangaDex link with no chapter range: Download → Pages to Panels → Upscale Images (Best, Sharpness **1440p**), comic files Small, "Keep only the .cbz files" off. Into `~/Documents/Panelyze/41-durability-test/Pipeline`. Times are from the app's log (`%LOCALAPPDATA%\Panelyze\Logs\panelyze.log`, its "Took …" lines) and the comic files' save times. The monitor wasn't running; memory was checked by hand.

**Run 1: Fri 2026-12-04 21:10 → Sat 2026-12-05 08:10 (11 h), stopped by the user during ch. 112.**

| Step | From → to | Took | What it did | Output |
|---|---|---|---|---|
| Download | 21:10 → 22:17 | 1 h 6 min | All 334 chapters (oneshot + ch. 1–333), 6,712 pages | 1.46 GB |
| Pages to Panels | 22:17 → 23:19 | 1 h 2 min | All 334 chapters → 31,402 panels (about 94 a chapter, 4.7 a page) | 3.61 GB |
| Upscale | 23:19 → 08:10 | 8 h 50 min (stopped) | **Oneshot + ch. 1–111 (112 chapters), 11,098 panels**, about 2.9 s a panel, 4.7 min a chapter | 10.6 GB (5.31 GB images + 5.30 GB `.cbz`) |

- **Steady all night:** every 20 chapters took 1 h 27–34 min, from the first 20 to the last. Memory was 3.0 GB at 06:50 (2.6–2.9 GB in the 50-chapter runs); no chapter failed.
- **The upscale ratios at 1440p** (the panels it started, ch. 112 included): 5,582 at 4×, 4,610 at 8×, 923 at 2×, 98 at 16×, 1 at 32×. Most panels need two or three AI passes.
- **The download was twice the estimate** (1 h 6 min, not ~35 min). The first ~1,700 pages came at about 32 MB/s, then most pages at under 1 MB/s: MangaDex's image servers, not the app. Its tracking server (`api.mangadex.network/report`) also returned error 522 more than 200 times; the downloader retried it on the side, and no page was lost. The 37 tracebacks this leaves in the log ("We have problem in queue worker") are that, and harmless.
- **Pages to Panels** took 1 h 2 min (estimate ~1.5 h): about 0.55 s a page.
- **Stop** worked as it should: "Stopping after the image being upscaled…", then "Pipeline stopped at "Upscale Images". The steps that finished are kept…". Ch. 112 has no `upscale-info.json`, so the next run does it again.
- The log ended each chapter with "Waifu2X: Finished upscaling…" although Best is MangaJaNai: now "Upscale Images: Finished <chapter>".

**Stopped here by choice (decided with the user, 2026-12-05):** 111 chapters were enough for spec 41. Memory stayed flat (about 3 GB) for almost 9 hours of upscaling, the time per chapter was steady (about 1.5 h per 20 chapters), no chapter failed, and Stop worked; Download and Pages to Panels already did the whole series, and resuming was checked on the smaller runs above. Ch. 112–333 would run the same code on the same kind of panels. A run over several nights (the PC asleep or restarted between them) is left for the user's own testing of the packaged app, later.

**The rest, if run later:** ch. 112–333 (222 chapters, about 20,300 panels): **about 16 h** of upscaling at 2.9 s a panel, plus about 1 h at the start of each run, which downloaded the whole series again at the time (`1-downloads` was cleared at each run; since 2026-12-05 it's kept, so the pages are only checked; the chapters already split and upscaled are kept either way). Disk at the end: about 31 GB for the upscaled images and `.cbz` files, plus 5 GB of downloads and panels.

| Run | When | Chapters upscaled | Took | Notes |
|---|---|---|---|---|
| 1 | 2026-12-04 21:10 → 12-05 08:10 | Oneshot + 1–111 | 11 h (Upscale 8 h 50 min) | above |

## More Pipeline runs in the app (2026-12-08 → 13)

Run in the app by the user: Download → Pages to Panels → Upscale Images (Best, Sharpness **1440p**), the other settings left as they were (reading direction Automatic, panels saved together, very tall panels split), comic files on. Times are from the app's log (its "Took …" and "Pipeline finished in …" lines); page and panel counts from the output folders. Shachou and both JoJo parts were run in the built Windows app, into the default `~/Documents/Panelyze/Pipeline`; Spy x Family from source, into spec 54's folder. All on the AMD Radeon RX 6700 XT.

| Series | Source | Chapters | Pages → panels | Download | Pages to Panels | Upscale: Best, Sharpness 1440p | Model (Best picks it per panel) | Total | Per panel (Upscale) | Output |
|---|---|---|---|---|---|---|---|---|---|---|
| Spy x Family (black and white, a few color pages) | comix.to | Ch. 1–10 + 2 extras (8.1, 8.5) = 12 | 404 → 1,875 | 1 min 40 s | 2 min 30 s | 1 h 20 min | MangaJaNai (about 99% of panels), IllustrationJaNai for the color pages | **1 h 24 min** | 2.6 s | 1.54 GB (792 MB images + 792 MB `.cbz`) |
| Shachou to Sake to Hoshi (black and white) | MangaDex | Ch. 1–61 + 8 extras (1.5–7.5, 50.5) = 69 | 1,408 → 4,654 | 6 min 18 s | 6 min 4 s | 2 h 31 min 39 s | MangaJaNai (about 97%), IllustrationJaNai for its few color panels | **2 h 44 min** | 2.0 s | 2.76 GB |
| JoJo's Bizarre Adventure Part 3: Stardust Crusaders (official color) | MangaDex | Ch. 1–45 (45, no extras) | 825 → 3,851 | 6 min 35 s | 4 min 32 s | 3 h 5 min | IllustrationJaNai (about 99%) | **3 h 16 min** | 2.9 s | 2.79 GB (1.39 GB images + 1.39 GB `.cbz`) |
| JoJo's Bizarre Adventure Part 7: Steel Ball Run (official color) | MangaDex | The whole series: ch. 1–95 + 3 extras (98) | 3,808 → 15,489 | 7 min 28 s | 17 min 21 s | 12 h 2 min, in two runs (5 h 24 min, stopped, then 6 h 39 min) | IllustrationJaNai (about 99%) | **12 h 27 min** | 2.8 s | 7.01 GB (3.47 GB images + 3.54 GB `.cbz`) |

- **Every run used the same upscale settings:** Best at Sharpness 1440p. Sharpness changes the time the most: a lower one needs fewer AI passes per panel: on Eyeshield 21, 1080p was worked out at about 58% of 1440p's time and 540p at about 28% (`benchmarks/upscaling.md`, "Sharpness"), so compare these times only with other 1440p runs.
- **The model:** Best picks MangaJaNai for black-and-white panels and IllustrationJaNai for color ones, panel by panel. The log doesn't say which, so the shares above come from the app's own color check (`is_color_image`) run afterwards on 300 panels of each series. Spy x Family used both in one run (the Activity panel: IllustrationJaNai, then MangaJaNai 1200p, 1920p and 2048p).
- **Steel Ball Run** (Part 7) was stopped once by the user, during ch. 41 (43 of 98 chapters): "Stopping after the image being upscaled…", then "Pipeline stopped at "Upscale Images"". Run again with only Upscale ticked, it kept the 42 finished chapters ("Already upscaled (kept)") and did the other 56 in 6 h 38 min 32 s. Before it, the same folder's Shachou run was run again with Pages to Panels and Upscale: everything kept, 1 min 2 s.
- **Per panel:** 2.0–2.9 s, about the same as the runs above (2.9–3.6 s) or a little faster.
- **MangaDex's servers** were slow at times in all three MangaDex runs (Shachou, Stardust Crusaders, Steel Ball Run): error 522 from its tracking server and "Unhandled HTTP error" tracebacks, which the downloader retries on the side (see Eyeshield 21 above).
- **Found: a download that failed half-way still counts as done.** In Stardust Crusaders (Part 3), the connection broke on ch. 45's page 10 ("Connection broken: IncompleteRead", then "Command failed with return code 2"). The Pipeline carried on with no warning: ch. 45 was split and upscaled with only its first 9 pages (and a leftover `09.jpg.temp`), got its comic file, and the run ended with "Pipeline finished". Left for its own spec.
