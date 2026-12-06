# Spec 41: Durability test and whole-series benchmarks

Related: [03 – Whole-series runs](03-whole-series-runs.md) (resuming, batches), [08 – Smaller files](08-smaller-files.md) (disk space), [16 – More MangaDex options](16-mangadex-options.md) (chapter and volume ranges), [17 – More sources](17-second-downloader.md) (comix.to), [33 – Manage app folders](33-manage-app-folders.md) (the lock-up fix that started this).

## 1. Summary
Prove that Panelyze stays up for jobs that run for hours, and measure how long a whole series takes. The test case is the most common big job: someone running a **whole series** through **Download → Pages to Panels → Upscale**. The app must not crash, lock up, slow down, or run out of memory, even when the window is resized, the internet drops, or the job is cancelled and started again. Anything that breaks gets fixed in this spec, or written into spec 03 if it's a missing feature.

Two series, one per downloader, one color and one black and white:
- **Dragon Ball (Official Colored)** from **MangaDex**, upscaled with IllustrationJaNai.
- **Slam Dunk** from **comix.to**, upscaled with MangaJaNai.

Each runs in three sizes: **10 chapters → 50 chapters → the whole series**, so problems show up early. Every run is timed step by step, for a new `benchmarks/whole-series.md` ("the whole of Dragon Ball took X to download, Y to split into panels, Z to upscale").

**Where:** the 10-chapter runs on the Mac, by Claude. The 50-chapter and whole-series runs on the **Windows PC** (32 GB, stronger GPU), by the user, with steps written out for them. A long run doesn't damage a GPU (it slows itself down when hot), but the PC has the memory and speed for it, and the user prefers not to tie up the Mac for a night.

## Decision (2026-12-02): Windows only, each tab and the Pipeline, up to 50 chapters
Built together with [03](03-whole-series-runs.md) (resume) and the rest of [08](08-smaller-files.md) (keep only the comic files), in this worktree. The user decided:
- **Windows only.** The Mac isn't tied up; a 10–50 chapter Mac check can be a spec of its own later. Claude runs on the Windows PC now, so Claude does the runs up to 50 chapters; the user does the whole-series runs in the app, overnight, and sends the log and the monitor's CSV.
- **Series:** Dragon Ball (Official Colored) for color (IllustrationJaNai) and **Eyeshield 21** for black and white (MangaJaNai; 334 chapters, 6,704 pages, all hosted on MangaDex, `30460ee1-e7c1-4b1a-90a0-6861f9992c17`), both from MangaDex. Slam Dunk on comix.to only for a download check. No 1,000-chapter run (One Piece has 1 English chapter hosted on MangaDex; One Piece (Official Colored) has 763).
- **Sizes:** 1 → 10 → 50 chapters (more steps for the Pipeline), each passing before the next.
- **Each tab is benchmarked on its own first**, then the Pipeline: many people use one tab (e.g. Upscale on 1,000 images), not the Pipeline. Translate on 1–20 chapters (local Ollama). Every run goes in a table in [benchmarks/long-runs.md](../benchmarks/long-runs.md), with the chapters, pages and steps.
- **Comic files on** for the runs: a whole series is for reading.
- **One bad chapter doesn't stop a job:** it's skipped, said at the end, and done again on the next run. A full disk or no memory still stops it.
- **Parallel work** only where it's measured to help, and stays small: the GPU is one, so two AI steps at once don't get faster.

Corrections to section 3 (checked 2026-12-02): the "already done" files are `panels-info.json` and `download-info.json` (no `.panelyze` files); the log is one file for each time Panelyze is opened (the last 9 are kept), not one per run; upscaled images are WebP since spec 08; on the PC "Best" is faster than Standard; a chapter's error stopped the whole job (`JobView.start_job`), now fixed; `scripts/` doesn't exist, so the scripts are in `benchmarks/scripts/`.

## 2. Is it doable?
**Yes.** Nothing new is built for the test itself: it's the normal app plus a small script that records memory, time and disk space every minute. Fixes depend on what it finds.

## 3. What's already true (checked 2026-11-26)

**Test series:**

| Series | Source | Chapters | Pages | Color | "Best" upscale model |
|---|---|---|---|---|---|
| **Dragon Ball (Official Colored)** | MangaDex [`af0527c1-8734-4498-b128-7090340bc10d`](https://mangadex.org/title/af0527c1-8734-4498-b128-7090340bc10d/dragon-ball) | **499** of 519 in English, hosted on MangaDex (API) | **7,935** (13–34 a chapter) | Color | IllustrationJaNai |
| **Slam Dunk** | comix.to [`w25zn-slam-dunk`](https://comix.to/title/w25zn-slam-dunk) | 276 (+ extras); not counted on comix.to yet | ~5,500 (MangaDex's count, spec 03) | Black and white | MangaJaNai |

Slam Dunk is also complete on MangaDex (`319df2e2-…`, 278 chapters), so if comix.to can't do the whole series, MangaDex is the fallback. Not usable on MangaDex: the black-and-white "Dragon Ball" (0 English chapters hosted there, only links), Rurouni Kenshin and Akira (0).

**What already protects long jobs** (checked in the code):

| Guardrail | Where |
|---|---|
| A job that fails as it starts, or in the middle, always ends and unlocks the app | Every job's `finally` calls `set_job_running(False)` (spec 33 fix; tested in `test_gui.py`) |
| Resizing the window (also during a job) doesn't break the tab's buttons | `handle_resized` in `gui.py` (spec 33 fix) |
| The app keeps only the last 2,000 output lines on screen | `MAX_LINES_IN_APP` in `AppOutput.py` |
| The MangaDex download runs in its own process, retries failed requests 5 times, checks every page's hash, and waits on MangaDex's rate limit | `mangadex_downloader` (see spec 03) |
| Downloading again skips chapters already downloaded; Pages to Panels skips chapters already split | `.panelyze` info files (`utils.py`), `get_panels_info` |
| A full disk gives one clear message instead of a crash | `check_free_space`, `get_error_text` (spec 33) |
| Cancel on every job | — |

**Not covered yet:**

| Gap | Details |
|---|---|
| ⚠️ **The computer can go to sleep during a job** | Nothing in the code keeps it awake (no `caffeinate` or `IOPMAssertion` on the Mac, no `SetThreadExecutionState` on Windows). An overnight job pauses when the computer sleeps. |
| ⚠️ **Memory over hours: never measured** | Magi and the upscalers stay loaded for the whole job. A slow leak (Python, PyTorch, Core ML) would show only after hours. |
| ⚠️ **The Pipeline starts over on a re-run** | It deletes every step's folder at the start (spec 03), so a run that stops at hour 9 loses its Pages to Panels and Upscale work. Downloads are kept. |
| ❓ comix.to over hundreds of chapters | It's slower, and it uses a browser (spec 17). Its limits over a long download are unknown. |
| ⚠️ **Upscale doesn't skip what's already upscaled** | Checked 2026-11-26: it redoes every image each time. The fix is planned in [spec 03](03-whole-series-runs.md) ("Upscale: skip chapters already upscaled"), so do 03 before the whole-series runs. |
| ❓ Does one bad chapter stop the whole job, or is it skipped? | Not checked for each tab. |
| ❓ How big does one run's log get? | Each run is one file (the last 10 runs are kept), with no size limit inside a run. |
| The monitor script | `psutil` isn't installed, so it reads memory with `ps` on the Mac and PowerShell's `Get-Process` on Windows (no new package). |
| Disk | **46 GB free** on the Mac (`df`, 2026-11-26). The PC's free space: to check. |

**Estimates for the Mac** (from spec 03's speeds and [benchmarks/upscaling.md](../benchmarks/upscaling.md); the test measures the real ones, and the PC's are unknown). Panels per page estimated at ~3.6.

| Step | Dragon Ball (7,935 pages, ~28,600 panels) | Slam Dunk (~5,500 pages, ~19,800 panels) |
|---|---|---|
| Download | ~48 min (MangaDex, 0.36 s a page) | slower on comix.to: to measure |
| Pages to Panels (0.34 s a page, plus saving) | ~45 min + | ~31 min + |
| Upscale, Fast (waifu2x, 0.32 s a panel) | ~2.5 h | ~1.8 h |
| Upscale, Best (IllustrationJaNai ~2 s a panel; MangaJaNai ~0.7 s) | **~16 h** | ~4 h |
| Comic file, per set (0.53 s a panel) | ~4.2 h | ~2.9 h |
| Disk, upscaled as PNG | ~58–69 GB | 40–48 GB |
| Disk, upscaled as WebP | ~9 GB | ~6.5 GB |

So the whole-series runs need WebP output (spec 08, or picked in the tabs) and probably no comic files, or they run in batches.

## 4. Recommended approach

| Option | Verdict |
|---|---|
| **A. 10 → 50 → all chapters, for each series. 10 on the Mac (Claude), 50 and all on the Windows PC (the user). Memory, time and disk recorded every minute, and each step timed for the benchmark.** Fix what breaks between sizes. | ✅ **Recommended.** Problems show up in the first hour instead of at hour 12, and the long runs use the stronger machine. |
| B. Go straight to the whole series | ❌ A problem at hour 9 costs a night, and the run can't resume (spec 03) |
| C. Everything on the Mac | ❌ The user prefers not to tie up the Mac overnight, and the whole of Dragon Ball on Best is ~16 h of upscaling there |
| D. A fake long job in the tests (thousands of tiny images) | ⚠️ Useful extra for the app's own memory, but it doesn't run the real models, which are the likeliest leaks |
| E. Internet Archive as a third source | ⚠️ Optional. It's for public-domain comics, one item (a book or an issue) per link, so a "whole series" there is many links. A single long item would test it; the user would pick it. |

## 5. Files to change
| File | Change |
|---|---|
| `scripts/durability_monitor.py` (new) | Every 60 s, append to a CSV: time, the app's memory (its process and child processes), free memory, free disk, and the newest line of the log. `ps` on the Mac, `Get-Process` on Windows. |
| `gui.py` or `utils.py` | **Keep the computer awake while a job runs** (Mac: `caffeinate -i -w <the app's pid>` while a job runs, or an IOKit assertion; Windows: `SetThreadExecutionState`). Small. |
| Wherever the test finds a problem | Fixes, each with a test |
| `benchmarks/test-chapters.md` | A row for each test series and size |
| `benchmarks/whole-series.md` (new) | For each series, size and machine: time for each step (download, panels, upscale), time per chapter over the run, memory over the run, disk used |

## 6. Steps
- [x] Check in the code: one bad chapter stopped each tab's job (now skipped); what each tab saves (WebP since spec 08).
- [x] Keep the computer awake while a job runs (`keep_awake.py`, from `gui.set_job_running`: Windows `SetThreadExecutionState` on a thread of its own, Mac `caffeinate -i -w`), with a test.
- [x] Skip a chapter that fails (`JobView.start_job`), with tests.
- [x] Write the monitor script (`benchmarks/scripts/durability_monitor.py`, Windows) and the runner (`benchmarks/scripts/long_run.py`: any tab or the Pipeline, no window, each chapter timed).
- [x] A simulated long job in the fast tests (200 chapters, fake models: memory stays flat).
- [x] Each tab on its own, 1 → 10 → 50 chapters (Translate 1 → 5 → 10, Images to Video 1 → 10), color and black and white.
- [x] The Pipeline, 1 → 5 → 10 → 20 → 50 chapters (Dragon Ball 3 h 11 min, Eyeshield 21 4 h 58 min in all; memory flat at 2.6–2.9 GB).
- [x] comix.to: 10 chapters of Slam Dunk (9 at first, ch. 1 skipped after timing out; the re-run got it).
- [x] Fix what the runs found: a series' cover made a comic file of the whole series; Upscale left the GPU idle while saving (now 4 threads, 10% faster); Images to Video kept ~50 MB a panel in memory (13 GB for a chapter, now ~6 MB); the Pipeline's clean-up missed the series' cover.
- [x] Write the user's steps for the whole-series runs (`benchmarks/long-runs.md`).
- [x] Write `benchmarks/long-runs.md`, update the README.
- [x] The whole series, in the app (the user): Eyeshield 21, Download and Pages to Panels for all 334 chapters, Upscale for the oneshot + ch. 1–111 overnight (8 h 50 min, memory flat at ~3 GB, no failures, Stop worked). Stopped there by choice (decided with the user, 2026-12-05): enough for this spec (`benchmarks/long-runs.md`).
- *(Optional, later, the user)* The rest of Eyeshield 21 (ch. 112–333, ~16 h of upscaling), and a run over several nights with the packaged app.

## 7. How to test
| What | Passes when |
|---|---|
| The job finishes | Every chapter is done, or skipped with a clear reason in Raw Output |
| No crash, no lock-up | The app answers clicks the whole time (switching tabs, scrolling Raw Output) and can start another job afterwards |
| Memory | Flat after the first few chapters: no steady climb over hours (compare hour 1 to the last hour) |
| Speed | Time per chapter about the same at the end as at the start (no slowdown from heat or a growing list) |
| Resize, tab switches, Wi-Fi off, cancel and re-run | No errors except the expected one for the Wi-Fi; the re-run skips what's done |
| Sleep | The computer doesn't sleep during the job (and does again afterwards) |
| Disk | The run fits, or stops with the clear "disk is full" message |

Test chapters go in the spec's own output folder (`~/Documents/Panelyze/41-durability-test/` on the Mac), each one listed in `benchmarks/test-chapters.md`. **Don't open Finder.**

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | **Small** code (the monitor, keep-awake), plus **a lot of machine time** (two 1-hour Mac runs, then several long PC runs) |
| Value | **High:** a whole series is the most common big job, and a crash at hour 9 loses the night. The benchmark also tells users what to expect. |
| Risks | Disk space. comix.to or MangaDex removing a series mid-run. comix.to limits. Heat slowdowns. Fixes found here may be big (e.g. a memory leak in a model). Claude can't watch the PC runs, so they depend on the monitor's CSV and the log. |

**Open questions for you:**
1. Upscale on **Best** or **Fast** for the whole-series runs? Best stresses the models (and memory) the most, but it's the slowest.
2. Comic files on or off for the long runs? On roughly doubles the time and space.
3. Do spec 03 (resume) **before** the whole-series runs, so a stopped run can continue? Recommended, otherwise a stop at hour 12 starts over.
4. Internet Archive: worth one long item, or skip it?

## 9. Sources
- MangaDex API, checked live 2026-11-26: `https://api.mangadex.org/manga/af0527c1-8734-4498-b128-7090340bc10d/feed?translatedLanguage[]=en&includeExternalUrl=0` (and the same for Slam Dunk, `319df2e2-e6a6-4e3a-a31c-68539c140a84`, and the black-and-white Dragon Ball, `40bc649f-7b49-4645-859e-6cd94136e722`)
- Dragon Ball (Official Colored): https://mangadex.org/title/af0527c1-8734-4498-b128-7090340bc10d/dragon-ball
- Slam Dunk on comix.to: https://comix.to/title/w25zn-slam-dunk
- [Spec 03](03-whole-series-runs.md) (speeds, disk, the downloader's retries and resume), [benchmarks/upscaling.md](../benchmarks/upscaling.md) (IllustrationJaNai: 39.4 s for 20 panels with Core ML)
