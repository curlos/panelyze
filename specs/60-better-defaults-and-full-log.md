# Spec 60: Better defaults, the full log in one click, visible caching, and the series cover

Written 2026-12-08 on the Windows PC, after a Pipeline run of Shachou to Sake to Hoshi (69 chapters).

## 1. Why
Three things came up in one run:
- **Defaults:** the user forgot to turn on comic files, so the 69 chapters came out as images only. Running the job again with comic files on made them in 1 minute: kept chapters still get their `.cbz` (see `UpscaleImagesView.py`, "Already upscaled (kept)"). But comic files, covers and a faster Sharpness should just be the defaults.
- **The log:** copying the Log panel to share a long run didn't get everything. The panel only keeps the last 2,000 lines (`MAX_LINES_IN_APP` in `AppOutput.py`). The whole run is already saved to `panelyze.log`, but only Settings → "Open Current Log" opens it, and nothing in the Log panel says so.
- **The series cover:** MangaDex saves `cover.jpg` in the series folder. The Pipeline treats it as an item of its own on purpose (`get_run_chapter_names` in `PipelineView.py`), so it was split into panels, "upscaled", and saved as an extra `Shachou to Sake to Hoshi.cbz` with one image (514 KB), next to the series folder, with `panel_1.png`, `panel_1.webp`, `panels-info.json` and `upscale-info.json` left in the series folders.

## 2. What

### a. New defaults (`DEFAULT_SETTINGS` in `panelyze/default_settings.py`)
| Setting | Today | New |
|---|---|---|
| Sharpness (`sharpness`) | 2560 (1440p) | **1920 (1080p)**: faster, and sharp on phones and most monitors |
| Also save each chapter as a .cbz file (`save_as_cbz`) | `""` (off) | **`"full"`** (see the open question) |
| Use Chapter Cover (`use_chapter_cover`) | off | **on** |
| Use Volume Cover (`use_volume_cover`) | off | **on** |

**Every other default, reviewed (2026-12-10): keep them all.** The test for each was "would a new user be happy with it untouched?"

| Tab | Setting (today) | Why it stays |
|---|---|---|
| All | Start tab Download; output folders empty (the Panelyze folder) | A new user has nothing to split yet, and one folder per tool keeps files apart |
| All | Keep only the comic files (`keep_only_comic_files`): off | Deletes images. With comic files now on by default, it must stay something you choose |
| Download | Chapter titles in folder names on; group name, replace existing, no oneshots, page and chapter ranges off; newest upload; web page images ≥ 600 px | Whole chapters with readable names, nothing overwritten or left out, and no icons or ads from web pages |
| Translate | English, honorifics kept, Ollama (free, on this computer), Bubble Sans, page image sent, not again | The only free translator, and no key needed. The page image helps with who's speaking |
| Pages to Panels | Reading direction auto (from MangaDex); group by page, show full characters, skip side text off; split tall panels on; not again | Show full characters makes a panel take a lot of the next one (Shachou ch. 40 p. 17, `benchmarks/panel-cropping.md`). Skip side text is only for series with notes in the margins |
| Upscale | Smoothing Light (`noise_level` 0); Best; not again | Light keeps dot shading, which stronger levels smooth away (compared on One Piece ch. 784 and Shachou ch. 3, `SMOOTHING_LEVELS` in `utils.py`). Best looks the best, and 1080p (above) makes it faster (how much is measured in step 2) |
| Images to Video | 1080p, 16:9, mp4; the free Edge voice with a 0.5 s pause after it, at least 3 s per panel; reading speed 150 wpm and 5 s fixed time (both off, since the voice sets the time); highlight text boxes off; temporary audio and highlighted images cleaned up | People expect sound in a video. 1080p now matches the 1080p Sharpness, so panels aren't upscaled past what the video shows |
| Voice | Edge; en-US Aria, no style, medium speed and pitch, volume x-loud | A natural voice at normal speed. Volume x-loud is the one to check by ear (too loud or clipped?) during spec 55's hand test |

The Pipeline's steps aren't saved settings: they start unticked each time, so there's nothing to change there.

- A default is only used when the setting was never saved (`storage.get(key) is None`). Someone who already changed a setting keeps their choice; "Reset All Settings" gives the new defaults.
- Update the comments next to each default, the "?" help text that names a default, and the README / `docs/GUIDE.md` if they name one.
- Measure first: Shachou ch. 3–4 at 1080p vs 1440p with Best (time, and how it looks on the iPad), so the change rests on numbers (`benchmarks/upscaling.md`).

### b. "Open the full log" in the Log panel
- A second icon button next to Copy in the Log panel's header (`TerminalOutput.py`): **"Open the full log"**. It opens `panelyze.log` (`LOG_FILE_PATH`), the whole run as a text file, like Settings → "Open Current Log" (same code: `open_log_file`).
- The Copy button's tooltip says it copies the last 2,000 lines, and to use "Open the full log" for all of it.

### c. Make the skipping of finished chapters visible
Every tab already skips a chapter done before from the same input with the same settings (the `*-info.json` files), and still makes its comic file with today's comic file setting. Even the user (who made the app) didn't know the comic files would be made on a second run. Today this only shows as "Already upscaled (kept)" lines in the Log and in the finished line ("68 of 69 chapters were already upscaled (kept)"). Make it visible in the app:
- **Before the run**, under the input box (next to the input preview): "**12 of 69 chapters are already done** with these settings and will be skipped. Tick '… again' to redo them." Checked with the same `*-info.json` test the job uses, so it can't disagree with the job.
- **The finished line** says what was still done for the kept chapters: "68 chapters were already upscaled (kept); their comic files were made now."
- **The "… again" checkboxes' "?" help** (spec 51) says it in plain words: a chapter already done with the same input and settings is skipped, changing a setting redoes it, and comic files are still made (or remade) for kept chapters, so turning comic files on and running again is how to add them later.
- `docs/GUIDE.md` gets the same short paragraph ("Running a job again").

### d. The series cover isn't made into its own item
- When the input folder has chapter folders, `cover.jpg` (and other images right in it) aren't worked on as an item: no panels, no upscaled copy, no one-image `.cbz`. A single chapter (only images, no folders) is still done as before.
- With the cover options on by default (a), each chapter and volume already starts with its cover.

### e. "Zip the comic files" button (not by default)
- After a job that made comic files, a **"Zip the comic files"** button next to the finished line makes one `<series>.zip` of that run's `.cbz` files (next to the series folder), to move a whole series in one file. Only when clicked: not by default, since a `.cbz` is already a zip of images (a second zip is about as big, e.g. ~2.7 GB for Shachou's 69 chapters, and would double the disk used on every run).
- Stored (no compression, like the `.cbz` files), written to a `.tmp` first like `save_folder_as_cbz`, with progress, and it can be cancelled. Opens the folder with the zip selected when done.

## 3. Open questions
1. `.cbz` size by default: **Full** (the images as they are; my pick) or **Small** (WebP for phones and tablets, about 3× smaller for PNG pages, but barely smaller for upscaled WebP panels: 44.8 → 37.7 MB for Shachou ch. 3)?
2. Any more defaults to change? My review (section a) keeps all the others, including "Keep only the comic files" and "Show full characters" off. Say if you disagree with any row.
3. The series cover: skip it (2d), or keep it but as one cover image next to the comic files instead of a one-page `.cbz`?

## 4. Test chapters
Shachou to Sake to Hoshi ch. 3–4 and the series cover (MangaDex `https://mangadex.org/title/7991e715-40ae-4c3e-b0e0-aa8bee90ece7`), as in spec 53.

## 5. Steps
- [ ] 1. The user answers the open questions.
- [ ] 2. Measure 1080p vs 1440p (Best, ch. 3–4): time and look.
- [ ] 3. The new defaults, their comments and help text; tests that check a default are updated.
- [ ] 4. "Open the full log" button and the Copy tooltip; a test that it opens `LOG_FILE_PATH`.
- [ ] 5. "N of M chapters are already done" under the input box, the finished line about kept chapters' comic files, the "… again" help text and the guide paragraph; tests that the count matches what the job skips.
- [ ] 6. The Pipeline skips the series cover when there are chapter folders; tests for a series with a cover and for a single chapter.
- [ ] 6b. "Zip the comic files" button after a job; tests that the zip holds exactly that run's `.cbz` files and no `.tmp` is left after a cancel.
- [ ] 7. Real run: download Shachou ch. 3–4 with the new defaults and run the Pipeline: chapter and volume covers in the chapters, a `.cbz` per chapter, no cover-only `.cbz`, and the full log opens from the Log panel. Run it again: the input box says both chapters are already done, and the finished line says so.
- [ ] 8. Review subagent, fix, tests (fast and end-to-end).
