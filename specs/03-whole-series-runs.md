# Spec 03: Whole-series runs (e.g. all of Slam Dunk)

Roadmap item [#3](../ROADMAP.md#3-whole-series-runs). Related: [08 – Smaller files](08-smaller-files.md) (disk space) and [16 – More MangaDex options](16-mangadex-options.md) (volume ranges, no cover).

## 1. Summary
Download and convert a whole series in one go: e.g. Slam Dunk, 278 chapters. The download part already works if you paste the manga's URL. Three things are missing:
- **Resuming:** a long run that stops halfway has to start over.
- **Disk space:** the series doesn't fit on this Mac's free space with the current PNG output.
- **Batches:** an easy way to run the series in parts.

## Decision (2026-12-02): built together with the rest of spec 08 and spec 41, on Windows
Built in the `41-durability-test` worktree, with [08](08-smaller-files.md)'s "keep only the comic files" and [41](41-durability-test.md). The user decided:
- **Resume is always on, with no checkbox:** running the same job again skips every chapter that's already done with the same settings, also after the computer was turned off. Every tab that makes something can tell (Translate, Pages to Panels, Upscale, Images to Video: each saves an info file in a chapter's folder once it's finished, e.g. `translate-info.json`, with its pages' names and sizes and the settings), and each has an "... again even if already ..." checkbox to redo them. The Pipeline keeps every step's folder, `1-downloads` too (since 2026-12-05; before, the downloads were cleared and downloaded again, because a kept `1-downloads` holding another link's series would have had the next steps work on both). The downloaders skip what's already there (MangaDex's own `download.db`, which checks every page's file against its SHA-256; the app's `download-info.json` for comix.to, the Internet Archive and web pages), and the next steps only do the chapters the link asked for.
- **"Cancel" is now "Stop"** (the job's button and its messages): what finished is kept and running it again carries on, so it works as a pause that also survives closing Panelyze. No separate Pause button: a paused job would keep the other tabs locked, and be lost when the app closes.
- **Upscale skips chapters already upscaled** (`upscale-info.json`, like Pages to Panels' `panels-info.json`), with an "Upscale again even if already upscaled" checkbox. The file is written only once every image of the chapter is saved.
- **Not needed any more:** the done-list in `JobView` (each step has its own check), and batches by volume (spec 16): this was for the Mac's 26 GB free; the Windows PC has 280 GB, and WebP (spec 08) is done.
- Out of date below: `tidy_chapter_folder_names` is gone (folders are named right when downloaded, `run_mangadex.py`), and the disk numbers are the Mac's.

## 2. Is it doable?
**Yes.** MangaDex's limits don't get in the way (see below). The downloader already skips chapters it has finished. The main work is in Panelyze:
- don't wipe the Pipeline's folders on a re-run;
- skip chapters that are already done;
- keep the files small (spec 08).

## 3. What's already true (roadmap claims checked)

**Slam Dunk on MangaDex** (checked live via the API on 2026-11-19):

| Fact | Value |
|---|---|
| Manga | "Slam Dunk!", `319df2e2-e6a6-4e3a-a31c-68539c140a84` |
| English chapters | **278**: 1–276, plus 10.5 and 276.5. 31 volumes. |
| Uploads | 291. Chapters 1–12 have 2 groups, and the downloader keeps only one per chapter by default. |
| Pages | **5,497**, about 19.8 per chapter (3 to 37) |
| Problem chapters | 0 with no pages, 0 external links, 0 unavailable, 0 without a title |

**Roadmap claims:**

| Claim | Status | What's really true |
|---|---|---|
| "About 278 chapters" | ✅ | 278 |
| "About 20 pages per chapter, about 5,600 pages" | ✅ | 19.8 per chapter, 5,497 pages |
| Download: about 5 s per chapter, about 25 min | ✅ roughly | Measured on Dragon Ball ch. 93: **5.7 s for 16 pages** (0.36 s a page). That's about **33 min** for the series. |
| Pages to Panels: 15–20 s per chapter, 1–1.5 h | ⚠️ too high | benchmarks/magi.md: 9.2 s for 27 pages (0.34 s a page). That's about **7 s per chapter, ~31 min** in total, plus saving the files. |
| Upscale Fast: about 25 s per chapter, about 2 h | ✅ | 31 s for 97 panels (0.32 s a panel). At ~3.6 panels a page (Shachou's ratio, an estimate for Slam Dunk), that's about **1.8 h**. |
| Upscale Best: 45–60 s per chapter, about 4 h | ✅ | About 0.7 s per B&W panel on the Neural Engine, so about **~4 h** |
| Small comic files: "a few seconds" per chapter, about 15 min | ⚠️ **far too low** | Measured now: **0.53 s per panel** (10 upscaled panels). That's about 51 s per 97-panel chapter, **~2.9 h for the series**, and twice that, because a comic file is made after Pages to Panels *and* after Upscale. |
| Disk: upscaled PNGs about 2.4 MB a panel, "200+ GB" for the series | ⚠️ too high | About 2.0–2.4 MB a panel × ~19,800 panels = **40–48 GB** |
| Small comic files about 6 GB | ✅ | 0.25 MB a panel, so about **5 GB** |
| Check rate limits | ✅ not a problem | API: about **5 requests/s per IP**; `/at-home/server`: **40 a minute**. A run needs 1 feed call plus 1 at-home call per chapter (278), spread over ~33 min, so roughly 8 a minute. The downloader also waits and retries by itself on a 429 (`network.py`: waits `x-ratelimit-retry-after`, or 120 s). |
| Check missing pages | ✅ handled by the downloader | It skips chapters with 0 pages, retries failed requests 5 times, and checks every page's hash (SHA-256). Running it again re-downloads only missing or broken pages. |
| Upscale skips images it already upscaled | ❌ **No** (checked 2026-11-26) | The Upscale tab deletes the chapter's upscaled images from the last run and does them all again (`process_image_folder` in `UpscaleImagesView.py`; on purpose, so a file left from an old run is never taken for a new one). Clicking Upscale twice on the same image redid it (9 s, "0 B" because the new file replaced the old one). Download and Pages to Panels do skip (see the next row and `panels-info.json`). |
| Resuming: skip chapters already done | ⚠️ only half true | **The downloader** resumes: tested with a 2nd run, which took **1.0 s** ("is verified. no need to re-download"). **The Pipeline** deletes every step's folder at the start of each run (`PipelineView.run_pipeline`, `shutil.rmtree(step_output_directory)`), so nothing can be resumed. |

**New problems found:**

| Problem | Details |
|---|---|
| ⚠️ **Free disk space is only 26 GB** | `df` on this Mac. Peak space for the series with the current settings: downloads 3.8 GB + panels 8.3 GB + upscaled PNG 40–48 GB + 2 sets of comic files 10 GB = **~65 GB**. **It doesn't fit.** With WebP from spec 08 and comic files after Upscale only, it's about 3.8 + 8.3 + 6.5 + 5 = **~24 GB**. That's tight, so run it in batches by volume (spec 16). |
| ⚠️ **Renaming folders breaks the downloader's resume** | `tidy_chapter_folder_names` renames `"Vol. 1 Ch. 3 - "` to `"Vol. 1 Ch. 3"`, but the downloader's `download.db` remembers the old name. I tested this by renaming a folder: the next run re-downloaded all 16 pages into a new folder. It only affects chapters without a title (Slam Dunk has none), so it's a known limit, not a blocker. |
| ⚠️ **The manga cover may become a fake "chapter"** | A manga URL saves `cover.jpg` in the manga folder (`mangadex_downloader/main.py`), and `get_image_folders` treats any folder with images as a chapter. Pages to Panels would then run on a "chapter" that's just the cover. Not tested yet; spec 16 adds `--cover none`. |

## 4. Recommended approach

| Option | Verdict |
|---|---|
| **A. Pipeline checkbox "Skip chapters that are already done (resume)".** When it's on: (1) the step folders aren't wiped; (2) each tab skips chapters listed in a small `.panelyze-done.txt` in that step's output folder, and adds each chapter to the list when it finishes. The download step needs nothing, since the downloader already resumes. | ✅ **Recommended.** About 20 lines, in 2 files. |
| B. Skip a chapter if its output folder already exists | ❌ A half-finished chapter (stopped mid-way) would count as done |
| C. Run the whole pipeline one chapter at a time (download ch. 1 → panels → upscale → delete → ch. 2 …) | ❌ The best for disk space, but it's a rewrite of how the Pipeline works |
| D. One big run with no batches | ❌ Doesn't fit in 26 GB. Use batches by volume (spec 16) plus WebP (spec 08). |
| E. Keep the done-list in app settings instead of a file | ❌ It would go stale if the user deletes folders. A file next to the output stays correct. |

### Upscale: skip chapters already upscaled (added 2026-11-26)
Pages to Panels already does this well, so Upscale copies it:
- After a chapter is upscaled, save an **`upscale-info.json`** in its upscaled folder: the input images (names and sizes) and every setting that changes the result: `upscale_model`, `sharpness` and `noise_level`. It's like `get_panels_info` and `read_panels_info` in `MagiPanelByPanelView.py`.
- Next time, if the file matches (and the upscaled images are still there), the chapter is **kept** instead of done again ("Already upscaled (kept)", and "2 of 5 chapters were already upscaled (kept)" at the end, like Pages to Panels).
- A checkbox **"Upscale again even if already upscaled"** (setting `upscale_again`, off by default), like Pages to Panels' "Split into panels again even if already split".
- The file is only written once the whole chapter is done, so a chapter stopped half-way (cancelled, crashed) is done again.

This works in the Upscale tab on its own, and in the Pipeline once its folders aren't wiped (option A). With it, option A's done-list is only needed for the tabs that don't have their own check yet (Images to Video).

## 5. Files to change
| File | Change | Reuse |
|---|---|---|
| `gui_classes/JobView.py` | In `start_job`'s chapter loop: if `self.skip_finished_chapters` is on and the chapter's path (relative to the input folder) is in the done file, skip it (and report it as skipped). After `process_image_folder`, add it to the file. | `get_image_folders`, `report_progress` |
| `gui_classes/PipelineView.py` | Add the checkbox (setting `pipeline_resume`). When it's on, skip the `rmtree` in `run_pipeline`, and set `step_view.skip_finished_chapters = True` around `start_job`, like `ignore_group_by_page` is set now. Add a line to `get_settings_review`. | the `ignore_group_by_page` pattern in `run_step` |
| `default_settings.py` | `"pipeline_resume": False`, `"upscale_again": False` | — |
| `gui_classes/UpscaleImagesView.py` | `get_upscale_info` / `read_upscale_info`; skip the chapter when they match (before the old images are deleted), save the file after the chapter is done; the "Upscale again even if already upscaled" checkbox; a "kept" summary at the end | `get_panels_info`, `read_panels_info`, `kept_chapters` in `MagiPanelByPanelView.py` |
| *(from spec 16)* | Start/End Volume, and `--cover none` | — |
| *(from spec 08)* | WebP by default, comic files only | — |

## 6. Steps
- [x] Do spec 08 (WebP by default) first, or the series won't fit on the disk. (Done with spec 13.)
- ~~Do spec 16's Start/End Volume and "no manga cover".~~ Not needed (see the decision). The cover became a fake "chapter" as feared, but now harmless: its comic file holds only the cover (`get_chapter_image_paths`).
- [x] Upscale: skip chapters already upscaled with the same settings (`upscale-info.json`), with the "Upscale again even if already upscaled" checkbox.
- ~~Add the done-list to `JobView.start_job`.~~ Not needed: each step has its own check.
- [x] The Pipeline keeps the folders of Pages to Panels and Upscale (always, no checkbox). Download's was cleared at first (see the decision), and is kept too since the step below.
- [x] Translate and Images to Video skip finished chapters too (`translate-info.json`, `video-info.json`, with "Translate again" and "Make the video again" checkboxes), and the Pipeline keeps their folders. A chapter Translate redoes loses its old pages first (not `translation.json`: its lines are reused), so a chapter that fails doesn't leave old pages for the next step. The receipts' helpers are shared (`get_images_info`, `read_info_file`, `write_info_file` in `utils.py`). Each receipt also has a fingerprint of the files the user can fix by hand (`translation.json`, `transcript.txt`) and of the panels' text and reading direction, so an edit there redoes that chapter on its own (found in review); numbers typed again as text ("1080") aren't a change. Known limits: Translate's "Automatic" model isn't in the receipt (the model it picks for a page can change with what's downloaded), and a Pipeline's kept `2-translated` holds every chapter of a series done before, like `3-panels` and `4-upscaled-images`.
- [x] "Cancel" renamed to "Stop" (the job's button and its messages).
- [x] The Pipeline's later steps only do this run's chapters (2026-12-05, asked by the user): the folders at the top of the first step's input, or what Download just downloaded (`get_run_chapter_names` in `PipelineView.py`). Before, a step also took the chapters an earlier run left in its folder, and redid them if a setting had changed (e.g. ch. 1–10 at 1440p yesterday, re-upscaled at 1080p with today's ch. 11–20). In number order, without hidden folders. With several series (a MangaDex list), it's per series. After a download, it's what the downloader says the link asked for (see the `1-downloads` step below). A first input with images right in it (a single chapter, or a series with its cover) still does everything, as before.
- [x] "Translate again" translates from scratch (2026-12-05, asked by the user): it also deletes the chapter's `translation.json`, so the translator reads every page again. Before, it only lettered again with the saved lines, and the help said to delete `translation.json` by hand for a new translation. With it off, the saved lines are still reused (a font change, a line fixed by hand).
- [x] The Pipeline keeps `1-downloads` too (2026-12-05, asked by the user): a re-run doesn't download again what's already there (a MangaDex chapter is checked in seconds instead of downloaded in minutes). The steps after Download only do the chapters the downloader says the link asked for, downloaded now or already there (`DownloadSummary.folders`, `get_downloaded_input` in `PipelineView.py`), not an older chapter (e.g. ch. 48) or another series left in the folder. A web page or Internet Archive item: its own folder. With "Keep only the .cbz files" a chapter's downloaded pages are still deleted at the end, so it's downloaded again next time (the later steps still skip it).
- [x] Upscale redoes only the images that failed (2026-12-05, found by the user: 10 of the 13 panels waifu2x was cleaning up in Shachou ch. 3 at 540p failed, and the next run upscaled all 97 panels again). A chapter that got to the end with failed images now has its `upscale-info.json` too, naming them (`failed_images`): the next run, with the same images and settings, only upscales the images that aren't saved and keeps the others. It's still listed as failed at the end, keeps its images with "Keep only the .cbz files", and is kept once they're all saved. A chapter that was stopped half-way still has no info file, so it's done again whole.
- [x] waifu2x gets a few more tries for the images it didn't make, each on its own and 1 to 3 pixels bigger (2026-12-05, found by the user). The cause of Shachou ch. 3's failures: waifu2x (its clean-up model, the one for panels already that sharp) crashes with Windows' "access violation" (3221225477) on some exact sizes, whatever the image: 1047 × 1201 px (panel 61) crashes every time, even blank, while 1046 or 1048 px wide, or 1200 or 1202 px tall, is fine (it's not about being bigger than the Sharpness: panel 96, 2886 × 4092, works). The crash also loses every image after it in that run (here 9 more). So the retry goes one image at a time, each with an extra column and row (copies of its edge), cut off again afterwards: all 13 made, checked on the real panels. If that size crashes too, it tries 2, then 3 extra pixels, then the image is a failed one (asked by the user; 0 of 120 random sizes crashed, and every size next to 1047 × 1201 worked, so one is almost always enough). When it made none of them (the crash can be on the first one), the first is tried on its own, and the others only if that works (otherwise waifu2x can't work at all, e.g. no graphics card). A broken image in the retry is reported as failed without losing the chapter's other images, and an image that finished before a Stop is still cut back to its size (found in review). Best's own models (MangaJaNai, IllustrationJaNai) aren't waifu2x and aren't affected. A failed image is redone next time even if it has a file (one being saved when the app was killed can be cut off) (found in review).
- [x] "Download again even if already downloaded" has a "?" help (text only, like the other "... again" options): it's for every site, and MangaDex already downloads a missing or changed page again on its own.
- [x] A link to one chapter with a chapter range is refused (2026-12-05, found by the user: "chapters 3 to 4" with a Shachou `mangadex.org/chapter/…` link downloaded ch. 48 instead, as the downloader ignores the range for a chapter link). The Download tab and the Pipeline stop before anything starts and say to paste the series' link or untick "Only some chapters" (`check_chapter_range_fits_link` in `MangaDexDownloaderView.py`). The same for a comix.to chapter link.
- [x] Real check: Translate 3 chapters of Dragon Tofu with the local model (TranslateGemma 12B), the process killed during the 2nd: run again, the 1st was kept (0 s) and the others translated (3 min 7 s); a 3rd run kept all 3 in 0.8 s. The same with Images to Video on 2 chapters of Dragon Ball panels: the 1st kept, the 2nd made (57 s); a 3rd run kept both in 0.1 s (`benchmarks/long-runs.md`).
- [x] Tests (`tests/test_long_jobs.py`).
- [x] Test run: stop it halfway, run it again. Done with Eyeshield 21 (oneshot + ch. 1–3, the process killed while upscaling ch. 1) instead of Slam Dunk, and by growing Dragon Ball and Eyeshield 21 from 1 to 50 chapters in the same folder (`benchmarks/long-runs.md`).
- [x] Update ROADMAP #3 with the measured numbers, and the README.

## 7. How to test
| Test | How |
|---|---|
| Unit: skips finished chapters | Fake 3 chapter folders and a done file listing 1 → `process_image_folder` is called 2 times |
| Unit: a stopped chapter isn't marked done | `process_image_folder` raises an error on chapter 2 → the done file has only chapter 1 |
| Unit: the Pipeline keeps its folders when resume is on | Like `test_old_images_from_a_previous_run_are_not_used`, but with the setting on |
| Unit: Upscale keeps an upscaled chapter | Upscale a fake chapter twice → the second time nothing is upscaled and it says "kept"; change the sharpness (or the model, noise, height, width) → it's upscaled again; tick "Upscale again" → upscaled again |
| Unit: a stopped upscale isn't kept | Cancel (or fail) half-way → no `upscale-info.json`, so the next run does the chapter again |
| Unit: resume off = same as now | The existing `tests/test_pipeline.py` tests pass |
| Real | Slam Dunk vol. 1 through the Pipeline, cancel during Upscale, re-run → the download takes about 1 s per chapter, and done chapters are skipped. **Don't open Finder** (the tests block `open_directory`). |
| Long run | One batch of 5 volumes. Watch the time (it may slow down from heat, ROADMAP #11) and the free disk space. |

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | **Small–Medium:** about 20–30 lines plus tests, once specs 08 and 16 are done |
| Value | **High:** makes long runs safe to stop and restart |
| Time for the whole series (estimate) | Download 33 min + panels 31 min + upscale (Fast) 1.8 h ≈ **3 h**. A small comic file after Upscale adds ~2.9 h (spec 08 can cut that). With Best instead of Fast: ~5 h + comic files. |
| Risks | Changed settings between runs make a mixed result: done chapters aren't re-done. Heat slowdowns. MangaDex removing a licensed series mid-run. |

**Open questions for you:**
1. Should the resume checkbox be **on by default**? It's safer off, since it keeps the current "start fresh" behaviour.
2. Should resume also apply to the **single tabs**, or only the Pipeline? Pipeline only is simpler. (Pages to Panels already skips chapters on its own, and the Upscale skip above would too.)
3. For the series, do you want comic files after **Upscale only**? The Pipeline currently makes them after both steps, which doubles the time and space.
4. Is running in batches of volumes (e.g. 5 volumes at a time) OK, or do you want a single click for all 31 volumes?

## 9. Sources
- MangaDex rate limits: https://api.mangadex.org/docs/2-limitations/
- MangaDex chapter feed (used live): `https://api.mangadex.org/manga/319df2e2-e6a6-4e3a-a31c-68539c140a84/feed?translatedLanguage[]=en`
- mangadex-downloader docs: https://mangadex-dl.mansuf.link/en/stable/cli_ref/index.html
- mangadex-downloader 3.1.4 source (installed in `venv`): `format/raw.py` (resume/verify), `network.py` (429 handling), `main.py` (cover.jpg)
- [benchmarks/magi.md](../benchmarks/magi.md), [benchmarks/upscaling.md](../benchmarks/upscaling.md), [benchmarks/file-sizes.md](../benchmarks/file-sizes.md)
