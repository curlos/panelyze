# Spec 60: Better defaults, the full log in one click, volume covers, "already done" made clear, and the window size

Written 2026-12-08 on the Windows PC, after a Pipeline run of Shachou to Sake to Hoshi (69 chapters). Reviewed against the code and updated 2026-12-10 with the user's answers.

## 1. Why
- **Defaults:** the user forgot to turn on comic files, so the 69 chapters came out as images only. Running the job again with comic files on made them in 1 minute, because kept chapters still get their `.cbz` (`UpscaleImagesView.py`, "Already upscaled (kept)"). The rule for every default (user, 2026-12-10): **the best for speed and quality, for someone who never opens Settings.**
- **The log:** copying the Log panel to share a long run didn't get everything. The panel only keeps the last 2,000 lines (`MAX_LINES_IN_APP` in `AppOutput.py`). The whole run is in `panelyze.log`, but only Settings → "Open Current Log" opens it, and nothing in the Log panel says so.
- **The series cover:** MangaDex saves `cover.jpg` in the series folder. Any folder with loose images is an item of its own (`construct_directory_structure` in `utils.py`; `get_run_chapter_names` in `PipelineView.py` returns nothing then), so the cover was split into panels, "upscaled", and saved as an extra `Shachou to Sake to Hoshi.cbz` with one image (514 KB), with `panel_1.png`, `panel_1.webp`, `panels-info.json` and `upscale-info.json` left in the series folders. It happens in the single tabs too, not only the Pipeline.
- **The cover options do nothing.** "Use Chapter Cover" and "Use Volume Cover" are passed to mangadex-downloader as `--use-chapter-cover` / `--use-volume-cover`, but the library only uses them in its volume and single-file formats. Panelyze downloads one folder per chapter (the library's `raw` format), whose code never reads them (`mangadex_downloader/format/raw.py`; the library's own help in `cli/args_parser.py`).
- **"Already done" is invisible.** Every tab skips a chapter done before from the same input with the same settings (the `*-info.json` files), and still makes its comic file with today's comic file setting. Even the user didn't know comic files would be made on a second run.
- **The window** opens at 1100×750 (`DEFAULT_WINDOW_WIDTH/HEIGHT` in `gui.py`), not centered, and forgets its size. 750 px plus the taskbar doesn't fit a 1366×768 laptop.

## 2. What

### a. New defaults (`DEFAULT_SETTINGS` in `panelyze/default_settings.py`)
| Setting | Today | New |
|---|---|---|
| Sharpness (`sharpness`) | 2560 (1440p) | **1920 (1080p)**: faster, and sharp on phones, tablets and 1080p screens (measured first, step 2) |
| Also save each chapter as a .cbz file (`save_as_cbz`) | `""` (off) | **`"full"`** (step 2: for the upscaled 1080p panels most people read, Small saves under 1% and takes 30 s more a chapter) |
| Volume covers (`use_volume_cover`, see 2b) | off (and did nothing) | **on** |
| Use Chapter Cover (`use_chapter_cover`) | off (did nothing) | **removed** (see 2b) |
| No Group Name (`no_group_name`) | off | **removed** (see 2c) |

**Every other default, reviewed (2026-12-10): kept.**

| Tab | Setting (today) | Why it stays |
|---|---|---|
| All | Start tab Download; output folders empty (the Panelyze folder) | A new user has nothing to split yet, and one folder per tool keeps files apart |
| All | Keep only the comic files (`keep_only_comic_files`): off | Deletes images. With comic files on by default, it must stay something you choose |
| Download | Chapter titles in folder names on; replace existing, no oneshots, page and chapter ranges off; newest upload; web page images ≥ 600 px | Whole chapters with readable names, nothing overwritten or left out, and no icons or ads from web pages |
| Translate | English, honorifics kept, Ollama (free, on this computer), Bubble Sans, page image sent, not again | The only free translator, and no key needed. The page image helps with who's speaking |
| Pages to Panels | Reading direction auto (from MangaDex); group by page, show full characters, skip side text off; split tall panels on; not again | Show full characters makes a panel take a lot of the next one (Shachou ch. 40 p. 17, `benchmarks/panel-cropping.md`). Skip side text is only for series with notes in the margins |
| Upscale | Smoothing Light (`noise_level` 0); Best; not again | Light keeps dot shading, which stronger levels smooth away (`SMOOTHING_LEVELS` in `utils.py`). Best looks the best, and 1080p makes it faster |
| Images to Video | 1080p, 16:9, mp4; the free Edge voice with a 0.5 s pause after it, at least 3 s per panel; reading speed 150 wpm and 5 s fixed time (both off, since the voice sets the time); highlight text boxes off; temporary files cleaned up | People expect sound in a video. 1080p matches the 1080p Sharpness |
| Voice | Edge; en-US Aria, no style, medium speed and pitch, volume x-loud | Kept loud on purpose: at normal volume the user could barely hear it in an earlier test |

- A default is only used when the setting was never saved (`storage.get(key) is None`). Someone who changed a setting keeps their choice; "Reset All Settings" gives the new defaults.
- Update the comment next to each default (`sharpness`'s says 1440p), the "?" help text that names one, and the README.
- `JOB_BENCHMARKS["upscale"]` in `gpu_detection.py` ("Shachou ch. 3's 96 panels at 1440p") feeds the GPU question: kept as it is (it says 1440p, and what it shows is the GPU against the CPU, which 1080p doesn't change; re-measuring the CPU would take ~40 min).
- Tests that check a default: `tests/test_gui.py` (`test_upscaled_images_are_1440p_sharp_by_default`), `tests/test_pipeline.py` (`None` → "1440p").
- Image formats, for the Full vs Small question: Download keeps the site's format (MangaDex often PNG), Pages to Panels always saves PNG (`magi.py`), Translate keeps its input's, Upscale always saves WebP. Small (WebP 85, at most 2048×2732) took Shachou ch. 3's PNG pages from 27.4 to 8.8 MB, but its upscaled WebP panels only from 44.8 to 37.7 MB.

**Measured (step 2, 2026-12-10):** Shachou ch. 3, 3.5 and 4 (193 panels) with Best took 267 s and 84.7 MB at 1080p, against 486 s and 130.4 MB at 1440p: 1.8× faster, 35% smaller (`benchmarks/upscaling.md`). On ch. 3, Small comic files are 3–5× smaller for PNG pages and panels and look the same, but save under 1% on the upscaled 1080p panels and take 30 s more (`benchmarks/file-sizes.md`).

![The president's eye from a Shachou panel, as downloaded, at 1080p and at 1440p, at an iPad Pro's full-screen size](../benchmarks/images/default-sharpness/1-ipad-eye-1080p-vs-1440p.webp)
*At an iPad Pro's full-screen size: 1080p is clean, a touch softer than 1440p, which is a little crisper in the hatching.*

![The whole Shachou panel at 1080p and at 1440p, at the size you read it](../benchmarks/images/default-sharpness/2-whole-panel-1080p-vs-1440p.webp)
*The same panel, whole, at reading size: 1080p and 1440p look the same. A phone screen is about 1080–1290 px wide, so it can't show 1440p's extra pixels; an iPad shows a whole panel at about 1640–2048 px, where the two differ by about 3% of a pixel's brightness on average (8 of 255). The difference above only shows when you zoom in.*

![A downloaded Shachou page zoomed 2×, in a Full and a Small comic file](../benchmarks/images/default-sharpness/3-cbz-full-vs-small-page.webp)
*A downloaded page zoomed 2×: Small (0.34 MB) looks the same as Full (0.77 MB).*

### b. Volume covers (MangaDex)
Checked on Dragon Ball (Official Colored) ch. 1–50 in the library's own volume format (2026-12-10): "Use Volume Cover" gives the real volume covers (4 for ch. 1–50); "Use Chapter Cover" makes a title card (the volume cover blurred and darkened, with the chapter's title written on it), not art, so it isn't kept.

- **Volume covers (on by default):** after a MangaDex download, Panelyze adds the volume's cover as the first page of **the volume's first chapter only** (user, 2026-12-10), like opening a printed volume (`add_volume_covers` in `download_from_mangadex.py`). Like the library's own `get_volume_cover`, it takes the cover in the download language, else the original language, else any, but it asks MangaDex's API itself (`/cover`), so nothing of the library has to be set up in the app. A volume with no cover gets none (the series cover is already `cover.jpg`). The volume's first chapter comes from MangaDex's chapter list in the download language (`/manga/<id>/aggregate`), not from what this run downloaded, so the same chapter gets it every time. A chapter with no volume, and a MangaDex list (several series), get none. Also for chapters that were already downloaded, so turning it on and pasting the link again adds them.
- The cover is saved as `000-volume-cover.jpg` (or `.png`), which sorts before the library's pages (`00.png`, `01.png`, …) both in Panelyze's order (by number) and in Windows Explorer (the first name, `0-volume-cover`, came after `00.png` there, the user saw, 2026-12-10). No name sorts first in a plain letter-by-letter order too, but inside a comic file the pages are numbered again (0001, 0002, …), so reader apps keep it first. It's added only when it's missing (a second download doesn't add it twice). The "is this download whole" check (`is_download_intact`) counts at least the pages it saved, so the extra page doesn't upset it.
- A cover in another language is still added (user, 2026-12-10): the art is what matters, not the words on it.
- Known: a scanlation that already starts its first chapter with the volume cover shows it twice (Dragon Ball (Official Colored), whose every volume opens with its cover, e.g. ch. 1 and ch. 14; Shachou ch. 1, where MangaDex only has the Japanese covers, so it's the Japanese cover then the English one).

What it looks like (made with Panelyze's own `add_volume_covers`):

![Yotsuba&! Vol. 3 Ch. 15 today (the magazine title page first) and with spec 60 (the color Vol. 3 cover added before it)](../benchmarks/images/volume-covers/1-yotsuba-vol-3-first-chapter.webp)
*Yotsuba&! Vol. 3 Ch. 15: today it opens on the black-and-white magazine title page; with spec 60 the color Vol. 3 cover comes first.*

On Shachou (the user's own download):

![Shachou Vol. 7 Ch. 43 with the Vol. 7 cover added first, and Vol. 7 Ch. 44 unchanged](../benchmarks/images/volume-covers/2-shachou-vol-7-first-and-second-chapter.webp)
*Vol. 7 Ch. 43 (the volume's first chapter) gets the Vol. 7 cover; Ch. 44 is unchanged.*

The folders, Shachou in a Pipeline run (Download, Pages to Panels, Upscale):

```
Today                                         With spec 60
1-downloads/Shachou to Sake to Hoshi/         1-downloads/Shachou to Sake to Hoshi/
  cover.jpg                                     cover.jpg
  Vol. 1 Ch. 1 - Boss and The Park/             Vol. 1 Ch. 1 - Boss and The Park/
    00.png 01.png ...                             <Vol. 1 cover> 00.png 01.png ...
  Vol. 2 Ch. 8 - Boss and The Patience/         Vol. 2 Ch. 8 - Boss and The Patience/
    00.png 01.png ...                             <Vol. 2 cover> 00.png 01.png ...
3-panels/Shachou to Sake to Hoshi/            3-panels/Shachou to Sake to Hoshi/
  panel_1.png  panels-info.json  (the cover)    (no loose files)
  Vol. 1 Ch. 1 - .../                           Vol. 1 Ch. 1 - .../
4-upscaled-images/                            4-upscaled-images/
  Shachou to Sake to Hoshi.cbz  (cover only)    (no cover .cbz)
  Shachou to Sake to Hoshi/                     Shachou to Sake to Hoshi/
    panel_1.webp  upscale-info.json               (no loose files)
    Vol. 1 Ch. 1 - ....cbz                        Vol. 1 Ch. 1 - ....cbz  (on by default)
    Vol. 1 Ch. 1 - .../                           Vol. 1 Ch. 1 - .../
```
- **The "chapter cover" title card is removed** (user, 2026-12-10): it isn't art, it would be split into panels, upscaled and read aloud, and the chapter title is already in the folder name. "Use Chapter Cover" goes, "Use Volume Cover" becomes "Volume covers" with a "?" help, and neither is passed to the library any more.
- comix.to, the Internet Archive and web pages have no volume covers; the setting is MangaDex only (said in its help).

### c. Download settings checked (2026-12-10)
Each Download setting was checked against the library's code:
- Work as described: Language, chapter titles in folder names, Download again (`--replace`), No Oneshot Chapters, Start/End Chapters, Start/End Pages (the same page range in every chapter; kept, user 2026-12-10), the upload choice (the library keeps the first upload it sees of each chapter, sorted by upload date), web page minimum size.
- **No Group Name is removed:** the group name is never in Panelyze's folder names (both chapter folder templates leave it out), so it only changed the log's wording. With a preferred group picked it made the download fail ("--group cannot be used together with --no-group-name", `mangadex_downloader/cli/url.py`).
- Every other setting in `DEFAULT_SETTINGS` is read by the code (the voice style is only shown for Azure, which uses it).
- **New: Start/End Volume (MangaDex only)** (user, 2026-12-10): download "Vol. 1 to 3" without looking up their chapter numbers, which MangaDex's site can't do either. A "Only some volumes" checkbox with a Start Volume / End Volume row, like "Only some pages" (`get_start_and_end_row` in `SettingsMangaDexDownloader.py`), passed as the library's `--start-volume` / `--end-volume`. New settings `use_start_and_end_volumes` (off), `start_volume`, `end_volume` (empty). Like the chapter range: refused for a link to one chapter (`check_chapter_range_fits_link`), and shown in the Pipeline's summary (`PipelineView.py`, "volumes 1 to 3"). Used together with a chapter range, a chapter must be in both.
- The library's other options were looked at and left out: search by name (MangaDex's own site searches better), the series info file (`--create-manga-info`), lower-quality images (`--use-compressed-image`, bad for upscaling), its own `.cbz` (Panelyze makes its own), login and "unread only", proxy and network options, every group's upload (`--group all`), progress bar and log options.

### d. "Open the full log" in the Log panel
- A second icon button next to Copy in the Log panel's header (`TerminalOutput.py`): **"Open the full log"**. It opens `panelyze.log` (`LOG_FILE_PATH`) the way Settings → "Open Current Log" does (`AppSettingsView.open_log_file`, which calls `open_directory`), not `AppOutput.open_log_file` (that one opens the log for writing).
- The Copy button's tooltip says it copies the last 2,000 lines, and to use "Open the full log" for all of it.

### e. Say what was already done, after the run
No line before the run (user, 2026-12-10); the job says it when it finishes:
- **The finished line** names the kept chapters as today, and adds the comic files made for them now: "Already upscaled (kept): 69 chapters. Their comic files were made now." or "Upscaling finished! 68 of 69 chapters were already upscaled (kept). Their comic files were made now." This is the case the user hit: images made with comic files off, then the job run again with them on. In every tab with a "… again" setting (`get_finished_text` in `JobView.py`, counted by `save_comic_file`).
- **The Pipeline:** its finished line only gives the times, so the list of steps under Run says it: "✓ Upscale Images 4m 27s · 68 already done (kept), comic files made now" (`get_kept_note`).
- **The Download tab:** "Nothing new to download: it's already in the folder. · 12 comic files made now" (only when nothing new was downloaded: with comic files on by default, saying it after every download would be noise).
- **The "… again" checkboxes' "?" help** says it in plain words: a chapter already done with the same input and settings is skipped, changing a setting redoes it, and comic files are still made for kept chapters, so turning comic files on and running again is how to add them later.
- The README already says how a job carries on when it's run again ("What it does"): it gets the same few sentences there, and its comic file line says they're on by default. (There's no `docs/GUIDE.md`.)

### f. The series cover isn't made into its own item
- When a folder has chapter folders, the loose images right in it (`cover.jpg`) aren't an item: no panels, no upscaled copy, no one-image `.cbz`. Fixed once in `construct_directory_structure`, so every tab and the Pipeline (`get_run_chapter_names`) get it. A single chapter (only images, no folders) is done as before.

### g. "Zip the comic files" button (not by default)
- After a job with two or more comic files (made now or already up to date), a **"Zip the comic files"** button next to the finished title (`ProgressPanel.show_action`) makes one `<series>.zip` of that run's `.cbz` files (next to the series folder; `zip_comic_files` in `utils.py`), to move a whole series in one file. In the Download tab, after the download. In a Pipeline, at the very end, with the comic files of the step that made them (the last image step, or the Download step when there's none). Only the comic files that are there count (e.g. not for kept chapters with comic files off). After a download, only that download's chapters (new or already there), not older ones in the series folder, and never the whole downloads folder (a MangaDex list of several series). The zip is named after the folder the comic files are in, so comic files of several series (a list run through the Pipeline) make e.g. "4-upscaled-images.zip". Only when clicked: a `.cbz` is already a zip of images, so a second zip is about as big (~2.7 GB for Shachou's 69 chapters).
- Stored (no compression, like the `.cbz` files), written to a `.tmp` first like `save_folder_as_cbz`, with progress, and it can be cancelled. Opens the folder with the zip selected when done.

### h. The window size
- First launch: **1200×800** (VS Code's size for a new window), centered (`page.window.center()`), never bigger than the screen's free area. On Windows the free area comes from `SystemParametersInfo` (a few lines of `ctypes`); Macs are at least 1440×900, so 800 tall fits.
- After that it **opens at the size it was last left at** (user, 2026-12-10): saved a second after it stops changing (`save_window_size` in `gui.py`, from `page.on_resized`), centered and capped to the screen. A window left maximized or full screen saves the screen's size, so it opens about that big again (simpler than keeping the maximized state itself, which Flet only reports through the window buttons' own handler). The position isn't restored: a monitor that's gone could leave the window off-screen.
- What others do: VS Code opens at 1200×800 (1440×900 with a folder) and remembers; Chrome and Edge fill most of the screen and remember; Electron's default is 800×600, centered.

### i. "Reset All Settings" keeps the API keys and asks first (user, 2026-12-10)
- It used to delete the Gemini, ChatGPT and Claude keys (`translate_api_keys` is in `DEFAULT_SETTINGS`) but keep the Azure key and region (they aren't), and reset with one click. Now every API key is kept (`SETTINGS_KEPT_ON_RESET`): a reset is for settings that went wrong, not for forgetting accounts, and a key often can't be seen again on the site that made it. Its text says "Your API keys (Translate and Azure) are kept."
- It asks first ("Reset all settings? ... This can't be undone."), with Cancel. The button stays red: it can't be undone, even though nothing is deleted.

### j. The ranges together, and "Only some volumes" means only those volumes (user, 2026-12-10)
- "Only some chapters", "Only some volumes" and "Only some pages" are together, in that order, near the top of the Download settings. Chapters is also shown for Comix; volumes and pages only for MangaDex.
- The downloader always adds the chapters with no volume yet (`mangadex_downloader/chapter.py`: its volume range only checks a volume that's a number), so "volumes 7 to 7" on Shachou also downloaded ch. 70. Panelyze now looks up those volumes' chapters on MangaDex (`/aggregate`) and gives them as a chapter range too, inside the user's own chapter range if there is one (`limit_chapters_to_volumes`): volume 7 → ch. 43 to 49, so ch. 70 is left out. Without internet, the downloader's own volume range still applies.
- The "Add volume covers" help picture shows the next chapter too (unchanged), and the cover is named `000-volume-cover` (see b).
- Ranges at 0: the downloader treated a 0 as "no range" (so "chapters 0 to 0" downloaded everything) and let chapters with no number (oneshots) through any chapter range. `use_ranges_that_start_or_end_at_0` (`run_mangadex.py`) fixes both: chapter 0 and volume 0 are kept only by ranges that include 0, and a chapter range leaves out unnumbered chapters, like Comix already did. Pages count from 1.
- The Options section lists MangaDex's own options first (Add volume covers, Include Chapter Title in Folder Names, No Oneshot Chapters) and "Download again even if already downloaded" last (user, 2026-12-10). The ranges' checkboxes have no gap between them.
- The "Which upload" picture shows all three choices on Kaguya-sama ch. 200 (no Yotsuba&! chapter has three English uploads): TOOR Scans (the newest), alt.ver. (the first) and Zaibatsu, with a screenshot of Zaibatsu's MangaDex group page and its link (approved by the user, 2026-12-10).
- "This group's" now also downloads the chapters that group skipped, from another group (the newest upload), as its help always said. Panelyze asked the downloader for that ("--group-nomatch-behaviour fallback"), but the downloader still left those chapters out (`mangadex_downloader/chapter.py`, "_check_chapter"), so `use_other_uploads_for_chapters_the_group_skipped` (`run_mangadex.py`) picks the uploads itself. Checked on Kaguya-sama ch. 199–201 with Zaibatsu: ch. 199 from Jaimini's Box (Zaibatsu skipped it), ch. 200 and 201 from Zaibatsu.
- "Reset All Settings" no longer scrolls the Settings page up to Storage's Ollama models: showing Settings re-measures Storage, which took its model rows away until they were found again, so the page got shorter for a moment. The last rows and sizes now stay until the new ones are ready.
- "Zip the comic files" is offered after a download in the Download tab and after a Pipeline run too (it was only in Translate, Pages to Panels, Upscale and Images to Video). A Pipeline with no image step (only Download, or Download and Images to Video) now makes the comic files in its Download step, like the Download tab ("… · 2 comic files made now" when nothing new was downloaded); before, it made none.
- Comix downloads (user's test, 2026-12-10, Slam Dunk ch. 271–273): a chapter after the first often stopped being drawn after a few pages, and each stuck page waited 30 s until a 3-minute deadline (6 stuck pages, then the chapter failed). In `comix_downloader/src/api/comix.py` (Panelyze patches): each chapter is read in a new browser, a stuck page waits about 15 s, 3 stuck pages in a row end the try, and a chapter that didn't come whole is tried once more in a new browser. Stop stops between pages, not after the whole chapter. Before: 2 of 3 chapters in 213 s; after: 3 of 3 in 113 s. The Status view names the chapter being read ("2 of 3: Chapter 272: Desperate Defense") instead of only "Chapter 2 of 3".
- After "Zip the comic files", File Explorer opened Documents instead of the zip's folder when its name had a space ("Slam Dunk.zip"): `reveal_in_file_manager` (`utils.py`) now quotes only the path. The "This group's" choice reads "This group's (the newest when the group doesn't have a chapter):".
- Help pictures: the "Click to see it at full size" tooltip is gone (the line under the picture says it). Every help picture is at least as wide as the dialog (1140 px; a test checks it): a narrower one was shown small with empty space above and below, so the No Oneshot Chapters picture now has its two cards side by side and the narrow ones got a wider background.

## 3. Open questions
None left.

Answered 2026-12-10: `.cbz` Full by default (step 2: Small looks the same, but saves under 1% on the upscaled 1080p panels, `benchmarks/file-sizes.md`); comic files on by default; voice volume stays x-loud; volume covers in the volume's first chapter only, in any language; Start/End Volume added; the title card and No Group Name removed; Start/End Pages kept; "already done" told after the run only; the window remembers its size.

## 4. Test chapters
- Shachou to Sake to Hoshi ch. 3–4 and the series cover (MangaDex `https://mangadex.org/title/7991e715-40ae-4c3e-b0e0-aa8bee90ece7`), as in spec 53.
- Dragon Ball (Official Colored) ch. 1–50, first page only (MangaDex `https://mangadex.org/title/af0527c1-8734-4498-b128-7090340bc10d`): the cover demo above.

## 5. Steps
- [x] 1. The user answers the open questions (all but the `.cbz` size, decided in step 2).
- [x] 2. Measure 1080p vs 1440p (Best, Shachou ch. 3–4: time and look), and Full vs Small `.cbz` (size and pictures) → `benchmarks/upscaling.md`, `benchmarks/file-sizes.md`; re-measure `JOB_BENCHMARKS["upscale"]` at 1080p.
- [x] 3. The new defaults, their comments and help text; tests that check a default are updated.
- [x] 4. Volume covers added to each volume's first chapter after a MangaDex download; "Use Chapter Cover" and "No Group Name" removed; tests (added first, only once, only the volume's first chapter, none without a volume, the download check ignores it, no `--use-*-cover` / `--no-group-name` passed).
- [x] 4b. Start/End Volume (MangaDex): settings, the row in the Download settings with its "?" help, the library arguments, the one-chapter-link check and the Pipeline summary; tests.
- [x] 5. "Open the full log" button and the Copy tooltip; a test that it opens `LOG_FILE_PATH`.
- [x] 6. The finished line about kept chapters' comic files (every tab and Download), the "… again" help text and the README paragraph; tests.
- [x] 7. Loose images aren't an item when the folder has chapter folders (every tab and the Pipeline); tests for a series with a cover and for a single chapter.
- [x] 8. The window: 1200×800 centered on first launch, then the last size (a maximized window comes back at the screen's size), capped to the screen; tests of the size math.
- [x] 9. "Zip the comic files" button after a job; tests that the zip holds exactly that run's `.cbz` files and no `.tmp` is left after a cancel.
- [x] 10. Real run: download Shachou ch. 7–8 (ch. 8 is Vol. 2's first chapter) with the new defaults and run the Pipeline: the volume cover in the volume's first chapter, a `.cbz` per chapter, no cover-only `.cbz`, and the full log opens from the Log panel. Turn comic files off, run, turn them on and run again: the finished line says the chapters were kept and their comic files made now. Before | after pictures; rows in `benchmarks/test-chapters.md`.
- [x] 10b. "Reset All Settings": the API keys kept, a confirmation first; tests.
- [x] 10c. The three ranges together; "Only some volumes" leaves out the chapters with no volume; the cover sorts first in Explorer; the volume cover help shows the next chapter; tests.
- [x] 10d. Help pictures for Only some chapters, Only some volumes, Only some pages, Include Chapter Title in Folder Names, No Oneshot Chapters and Which upload (all six approved by the user, 2026-12-10, spec 51's rule), with their "?" and lines; Which upload's "?" is next to its group label. Shachou ch. 7 was avoided (its first pages show Reina undressed).
- [x] 11. Review subagent, fix, tests (the fast tests, and the real Pipeline run of step 10).
