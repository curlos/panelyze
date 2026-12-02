# Spec 48: Show the picked images, and only what was just downloaded

Written 2026-11-30 on the Windows PC, from the user's ideas while reviewing specs. Planning only: no app code was changed. Three parts about the input box at the top of every tab (Pages to Panels, Upscale Images, Translate, …): what it **shows** (A), what the app **fills in** after a download (B), and picking **several folders** (C).

## 1. Summary

| Part | What | Why |
|---|---|---|
| A | **A row of small thumbnails** of the picked images under the input's name and summary line, in every tab | You see right away that it's the right chapter (not after a 10-minute job), and the tabs look less like a form |
| B | **After a download, fill in only what was just downloaded**, not the whole series | Today, downloading Shachou ch. 62 a week after ch. 1–50 fills Upscale (and every other later tab) with the series folder, so it would upscale all 51 chapters |
| C | **Pick several folders** without picking a parent folder that holds them | Run a job on e.g. 3 chapters that sit among 50 others. Uses the same "several folders" input as B2 |

## Decisions (2026-11-30, 2026-12-01)
- **B2 is in.** Several chapters downloaded → exactly those chapters, never the whole series. The user's example: with 700 One Piece chapters already downloaded, downloading 3 more and then upscaling must upscale those 3, not all 703.
- **Every tab that takes pages gets the "just downloaded" fill-in**, not only Pages to Panels: **Pages to Panels, Upscale Images, Translate and Images to Video**. The same rule everywhere: only when the user hasn't picked something there themselves (`input_was_filled_in_by_app`). (Checked 2026-12-01: this part is already done on `main`, see section 3.)
- **Build order: A first, then B, then C** (2026-12-01).
- **Thumbnails (2026-12-01):** a few pages, then a **"+N" card** in the same format. Clicking it shows the other pages **in the same row** (like a tweet with many images), not in Finder. (Changed after building, 2026-12-01: every card opens Finder; see section 4.) The row **scrolls sideways inside its box**, so it fits a narrow window too. Count and size are tried by eye.
- **C is in (2026-12-01).** Flet's folder dialog picks one folder only (`FilePicker.get_directory_path` has no `allow_multiple`, unlike `pick_files`), so it's an **"Add more folders"** button after the first pick.

## 2. Is it doable?
**A: yes, small–medium.** One shared control in `PickInputAndOutputDirectories`, so every tab gets it at once. **B1 (one chapter): yes, small**: picking the chapter folder is one line, but the output path must keep the series name (section 3). **B2 (several chapters, exactly those): yes, medium**; needs a "several folders" input that doesn't exist yet (section 4), in 4 tabs.

## 3. What's already true (checked 2026-11-30, re-checked 2026-12-01 on `main`)

| What | Where | Note |
|---|---|---|
| The input box | `gui_classes/PickInputAndOutputDirectories.py`: `set_input_directory` (folder), `pick_input_images_result` (images), `pick_input_comic_files_result` (.cbz/.zip), all end in `show_input` / `refresh_input_summary` | One place for every tab. Shows a name and a summary line (`utils.get_input_summary`), no images |
| Narrow windows | `set_narrow` in the same file | The thumbnails must fit or hide there |
| Clear | `handle_clear_input_directory` in the same file | The Clear button. (`clear_input` only resets the values, and runs at the start of every pick) |
| Download → later tabs | `MangaDexDownloaderView.fill_in_later_tabs_input` | **Already fills all 4 tabs** (`LATER_TABS`: Translate, Pages to Panels, Upscale Images, Images To Video) through `JobView.fill_in_tab_input`, which keeps a folder the user picked (`input_was_filled_in_by_app`). But it climbs up to the **first folder under the Downloads folder** that the download is in (the series folder), or the newest subfolder |
| What the download reports | `utils.DownloadSummary(text, folder)` | MangaDex, one chapter: `folder` = **that chapter's folder** (`download_from_mangadex.py:310`). Several: `os.path.commonpath` of the changed folders (the series folder). Nothing new: the folder it's in. comix.to: one new chapter → **that chapter's folder** too (`download_from_comix.py:555`), several → the series folder. Internet Archive and page URLs (`download_from_internet_archive` / `download_web_page` in `MangaDexDownloaderView.py`): always one folder |
| Output paths | `utils.get_relative_output_path` | Relative to the input's **parent**: the series folder in → `Shachou/Ch 1`; the chapter folder in → just `Ch 1`. So running on a chapter folder loses the series name, and the already-split check doesn't find splits made from the series folder |
| Already-split chapters are kept | `MagiPanelByPanelView.get_already_split_summary` | Picking the series folder doesn't redo old chapters ("1 of 2 chapters was already split (kept)"), but chapters downloaded earlier and never split **are** split too, and the box shows them all |
| The Pipeline's own handoff | `JobView` (around line 118) fills the next step with the previous step's output | Not changed by B: in the Pipeline each step already gets just its own output |

## 4. Recommended approach

### A. Thumbnails
- Under the summary line: the **first few images** (in reading order, the same order the job uses), one row, then a **"+N pages" card** the same size as a thumbnail (e.g. 5 shown of 30 → "+25 pages"). Start with 5 and adjust by eye (try 3, 5, 10, bigger, smaller). **Picked while building (2026-12-01): 5 tiles, 120 px tall.** 3 said too little, 10 ran past a normal window's width, 90 px was hard to read and 160 px took too much height.
- **Which images (one rule, 2026-12-01):** the pages of the **first folder that has images** (the same walk as `get_image_folders`):

  | Picked folder | Thumbnails | Cards after them |
  |---|---|---|
  | Only images (one chapter) | Its first pages | **+N pages** (clickable) |
  | Images and subfolders | Its own images; the subfolders aren't opened | **+N pages** (clickable), then **+M folders** (a count, not clickable) |
  | Only folders (e.g. Dragon Ball ch. 1–500) | The first chapter's first pages, with a small "Chapter 1" (its folder name) label above | **+N pages** of that chapter (clickable), then **+499 chapters** (a count, not clickable) |

  The folders card is never opened in the row (folders can go on forever), but it's shown because the job does run on every subfolder. For picked images: those images. For .cbz/.zip: the first pages read from inside the first file (no full unpacking), then "+M comic files" when there are several.
- **Clicking the cards (changed 2026-12-01, after building):** every card opens Finder / File Explorer instead of showing more in the row: 5 thumbnails are enough to tell it's the right input, and Finder is better for anything more. "+25 images" opens the folder the images shown are in; "+3 folders" opens the picked folder; "+2 comic files" opens the folder they're in; with several folders added one by one (they can be anywhere), "+3 folders" opens the box's list of them instead. (Tests don't open Finder.)
- **Words (changed 2026-12-01):** "images" and "folders", not "pages" and "chapters", in the cards and in the line above them ("3 folders · 87 images"; comic files: "2 comic files · 30 images"): the input can be panels (Upscale after Pages to Panels), screenshots or anything else.
- **Folder order (changed 2026-12-01):** folders are sorted with numbers as numbers (`natural_sort_key`, as the images already were): "Vol. 8" before "Vol. 11", "Ch 2" before "Ch 10", "Ch 1.5" between 1 and 2. Before, alphabetically, so "Vol. 11 Ch. 134" came before "Vol. 8 Ch. 93". This also changes the order the jobs run chapters in.
- **Tile shape from the images (2026-12-01):** the app reads the width and height of the images being shown (only the file's header, fast) and uses their **median shape** for every tile in the row: manga pages → portrait tiles, mostly 1920 × 1080 screenshots → widescreen tiles. Height fixed (start at about 120 px), shape kept between 1 : 2 (tall) and 2 : 1 (wide), so one odd strip can't break the row. Median, not the most common exact size, because pages are rarely exactly the same size.
- **What counts as an image:** exactly what the jobs use, so the preview shows what will be processed: `utils.IMAGE_EXTENSIONS` (.png .jpg .jpeg .webp) through `is_image_file` (hidden `._` files skipped), found with `get_image_folders`. Videos, text and anything else are ignored and not counted: **every "+N" counts images only**, the same ones the job will process (all 4 tabs find their pages through `construct_directory_structure`). "+M folders" / "+M chapters" counts only folders that have images (what the job runs on), not empty folders or folders of other files. Comic files (`COMIC_FILE_EXTENSIONS`: .cbz .zip .epub .pdf) show their first pages read from inside (PDFs drawn small with `pypdfium2`); .cbr (RAR) shows no thumbnails, only its name and summary, since it's only opened when the job runs. A PDF inside a picked folder is ignored, as by the jobs. A file that can't be read gets a tile with a broken-image icon and "Can't be read", and a yellow line under the row names every image in the input that can't be opened (only their headers are read, about 0.03 ms each): a job stops with an error at the first one (checked 2026-12-01 with Pages to Panels), so it's said before it runs. **Skipped (changed 2026-12-02):** images that can't be opened at all are certain to fail in every tab, so the jobs skip them (`JobView.start_job` checks each image's header, and `list_images`, which Pages to Panels and Images to Video read, leaves them out) and the finished line says "Skipped 17 images that can't be read (…)". Anything else that goes wrong (no space or memory left, a model that won't download) still stops the job, as every chapter after it would fail too. The tile and the line say why, from the file's first bytes: "HEIC photo" (an iPhone photo, even when it's named .png: found 2026-12-02 in a real folder of 17 of them; Pillow can't read HEIC, so convert them first), "Empty file", or "Can't be read" (damaged or not really an image). Reading HEIC (`pillow-heif`) would be its own spec. The preview never fails.
- **Small preview copies (about 240 px tall)**, made with Pillow (`thumbnail`, and `draft` for JPEGs) and **kept in memory only** (changed 2026-12-02: never on disk, so nothing grows or is left behind after an uninstall, and nothing to show in Settings → Storage; keyed by the file's path and date changed, at most 500 copies of about 17 KB, the oldest dropped first; the 4 tabs share them, so a download's 5 thumbnails are made once), never the full-size pages. Made **in the background**: the box shows at once and each tile fills in when its copy is ready, so the tab never freezes. Measured 2026-12-01 on the Mac: reading an image's size (for the tile shape) 0.03 ms (JPEG/PNG), 2 ms (WebP); a copy of a real Dragon Ball page (1560 × 2400 JPEG) about 6 ms; a worst-case 4K noise image 55 ms (JPEG), 117 ms (PNG), 394 ms (WebP).
- Refreshed whenever the input changes (`show_input`, `set_input_directory`); cleared by Clear.
- The row **scrolls sideways inside the input box** (`ft.Row(scroll=...)`), so it's the same in a narrow window; no hiding.
- **Any image size stays tidy (2026-12-01):** every thumbnail in a row is the **same tile** (the shape above) on a slightly darker background, with the image shrunk to fit inside it (`fit=CONTAIN`: never cropped or stretched). Manga pages nearly fill their tiles; panels (wide, tall, tiny) and any other images (screenshots, photos) get bars around them, so the row is always an even line of equal boxes. The "+N" card is the same tile. Not "same height, any width": one wide panel would fill the whole row.
- **Very tall images (webtoon strips, e.g. 600 × 17,600, 2026-12-01):** anything taller than 1 : 2 shows its **top part**, cut to the tile's shape, with a soft fade at the bottom to show it goes on. (Whole, it would be about 4 px wide in a 120 px tile.) The top holds the title and the first panels, so it's still clear which chapter it is. Wider than 2 : 1 (a panorama) is shown whole with bars, which stays readable. Only the preview copy is cut, never the file.
- **The Status view names the folder (added 2026-12-02):** "1 of 4: Vol. 2 Ch. 8 - Boss and The Patience · 16 of 25 pages" instead of "Chapter 1 of 4 · …" (it's often not a chapter, and with folders from different places the number alone doesn't say which); one folder: just its name; names past 60 characters are cut with "…", at the last space so no word is cut in half. Each tab keeps its own word for what's counted (pages for Pages to Panels and Translate, images for Upscale and Images to Video). A download's progress, which has no folder name, is unchanged.
- **Shortcuts that loop (fixed 2026-12-02, older than this spec):** a symlink to a folder is followed, but never into a real folder already looked in (`os.path.realpath`), so one pointing back up to the series no longer turns one chapter into 33 (where macOS stops), and two shortcuts to one folder don't do it twice. On Windows, symlinks and junctions resolve the same way (not tried there). Mac aliases and Windows .lnk shortcuts are files, so they were never followed.
- **Which output folder opens after a job (changed 2026-12-01):** one chapter of a series → that chapter's results (`Panels/Dragon Ball/Ch 134`); several chapters of one series → the series' (`Panels/Dragon Ball`); several folders from different places → the whole output folder (`Panels`). A whole picked folder: as before. Same for all 4 tabs (Images to Video: the folder its video is in).
- **Where:** the 4 tabs with the shared input box (Translate, Pages to Panels, Upscale Images, Images to Video) and the **Pipeline**, which has its own input box (`PipelineView`, same three input kinds; nothing shown while its input is a link). So the row is one small reusable control used by both. Not Download (it only takes a link).
- Clicking a thumbnail: nothing at first (maybe "open the folder" later).

### B. Fill in only what was just downloaded
The user's rule: one chapter downloaded → just that chapter. Several → only those chapters if possible, else the series as today.

| Case | Filled in |
|---|---|
| **B1. One chapter downloaded** | That chapter's folder (`summary.folder` when it's a chapter folder), instead of climbing up to the series folder. Its output still goes to `<series>/<chapter>` (see "Output paths" in section 3) |
| **B2. Several chapters downloaded** | **Only those chapters**, with a new "several folders" input: `DownloadSummary` gets a `folders` list (the changed folders it already knows), and the input box shows e.g. "Shachou Tousaki Hoshi: Ch 61, Ch 62, Ch 63" (the first 3 names, then "and N more") with "3 chapters · 60 pages" under it. At Submit, the job runs on just those, with the output still at `<series>/<chapter>` |
| Nothing new (already downloaded) | **Changed 2026-12-01:** what the link asked for, as if it had been downloaded: ch. 1.5 again → just ch. 1.5 (not the series it's in). A link that asks for some new and some already-there chapters gets both. MangaDex says which chapters it skipped ("'Ch. 1.5' is verified"), comix.to keeps its own list. All of a series' chapters → the series, as for a first download |
| A MangaDex list of several series | The newest series folder, as today (checked 2026-12-01: the code never used the Downloads folder itself), now with only its new chapters |

**Which tabs:** Pages to Panels, Upscale Images, Translate and Images to Video all get the download (B1 or B2), each only if its input wasn't picked by the user. `fill_in_later_tabs_input` already loops over those tabs; only the folder (or folders) it fills in changes. When a later job fills a tab too (e.g. Pages to Panels' output handed to Upscale), the newest one wins, as with any app-filled input.

Checked: Pages to Panels run on a **single chapter folder** does **not** name its output the same way (`Ch 1`, not `Shachou/Ch 1`), so B1 includes keeping the series name in the output path (and with it the already-split check).

**How it was built (2026-12-01):** B1 and B2 are the same input. The input folder stays the series folder (so output paths, the already-split check and the handoff to the next tab are unchanged), and a new `input_folders` list says which chapters inside it the job runs on (`get_image_folders(input_directory, only_folders)`). One chapter downloaded is a list of one. When the download is every chapter of the series (a first download), the list is left empty and the box shows the series as before. A job's handoff to the next tab passes the same chapters of its output, so Pages to Panels on ch. 62 fills Upscale with ch. 62's panels, not the whole series'.

### C. Pick several folders
- After a folder is picked, the box shows an **"Add more folders"** button (under the thumbnails). Each pick is added to the list (the same "several folders" input as B2), and the box shows their names like B2 ("Shachou: Ch 1, Ch 5, Ch 9", "3 chapters · 9 pages"), and the thumbnails of the first one.
- The jobs run on just those folders, **each named from the folder it's in, like a downloaded chapter** (changed 2026-12-02, `get_named_image_folders`): chapters of one series → `<series>/<chapter>`; folders from far apart → each its own `<the folder it's in>/<its name>` (`Panels/Shachou/Vol. 2 Ch. 8` and `Panels/Documents/PG Tallgeese`, never the long path between them, as before when they were named from the folder they all share). A chapter picked by hand so lands where its download would, and the already-split check finds it. Folders on different drives (Windows) still can't be added together (the box is named from the folder they share). A folder inside one already picked isn't added again, and adding the folder they're all in replaces them.
- Clear empties the list. Picking images or comic files replaces it, as today.
- **The cards have icons (2026-12-02):** an image, a folder or a book (comic files) next to the word, like the pick buttons above (on a narrow tile, e.g. webtoon strips, the icon goes above the word). **Each folder row has a 📁 button** that opens it in Finder. **The list shows the first 10 folders**, with no scrollbar of its own (the tab already scrolls), then "and 9,990 more folders": each row shown is built, so thousands would slow the app. **Folders are sorted by number however they were picked** (Vol. 1 Ch. 6 before Vol. 11 Ch. 134): the order the job runs them in.
- **Picking several at once (added 2026-12-02):** "Pick Input Folder" and "Add more folders" (renamed from "Add another folder") take several folders side by side at once (⌘/Ctrl- or Shift-click Ch 27–29). Mac: the Mac's folder picker (AppleScript `choose folder with multiple selections allowed`, see `open_picker`). Windows: Windows' own folder picker (`IFileOpenDialog` with `FOS_PICKFOLDERS | FOS_ALLOWMULTISELECT`, opened through `ctypes`, see `pick_folders_on_windows`), as Flet's picks only one; written on the Mac, **tried on the Windows PC on 2026-12-02 and it works** (5 folders Ctrl-clicked at once, all 5 returned). If it can't open, Flet's one-folder picker is used, as before. "Add more folders" is still needed for folders from different places, and to add to what's there (e.g. after a download). The "Save to" folder button still picks one folder.
- **Taking one out (added 2026-12-01):** with 2 or more folders, "Show all N folders" opens a list of them (it scrolls after about 6), each with an ✕. The name only ever lists 3 ("… and 47 more"), so 50 folders keep a short box. Taking one out keeps the others' output names; the last one left stays "Shachou: Ch 62" (output still `<series>/<chapter>`). A list the user changed counts as picked by them, so a download doesn't replace it. This works on a download's chapters too.
- The thumbnails' cards say "+N images" for picked images (like the line above them), "+N pages" otherwise.

## 5. Files to change

| File | Change |
|---|---|
| `gui_classes/InputPreviewRow.py` (new) | A: the thumbnail row, used by the input box and the Pipeline |
| `gui_classes/PickInputAndOutputDirectories.py` | A: the thumbnail row, filled from `show_input` / `set_input_directory`, hidden in `handle_clear_input_directory` (it scrolls sideways, so `set_narrow` needs nothing). B2/C: `input_folders` (only these folders inside the input folder), and C's "Add more folders" button |
| `utils.py` | A: `get_input_preview` (which pages, the label and the "+M" card, in the jobs' order), `get_preview_image` (the small copy, kept in memory), `get_page_size`, `get_preview_tile_ratio`. B: `get_image_folders(..., only_folders)` (also used by the summary and the output-folder check), `DownloadSummary.folders` |
| `gui_classes/PipelineView.py` | A: the same thumbnail row under its input (folder, images, comic files), with lighter tiles since it's on the page itself, not in a box |
| `gui_classes/MangaDexDownloaderView.py` | B: `fill_in_later_tabs_input`: the chapter folder for one chapter, the folder list for several (it already fills all 4 tabs) |
| The job code of those 4 tabs (`JobView`, `TranslateView.start_job`, `MagiPanelByPanelView.get_already_split_summary`) | B2/C: run on `only_folders` inside the input folder, outputs named after the series and chapters, and pass the same chapters of the output to the next tab |
| `download_from_mangadex.py`, `download_from_comix.py` | B2: pass the list of changed folders in `DownloadSummary` (Internet Archive and page URLs always save one folder) |
| `tests/test_gui.py`, `tests/test_utils.py`, `tests/test_mangadex_folders.py` | Thumbnails for each input type, "+N" shows the rest; one chapter → chapter folder; several → those chapters only; a folder the user picked is never replaced; several picked folders run as picked |

## 6. Steps
- [x] 1. A: `get_input_preview` and `get_preview_image` with small copies; tests for a folder of chapters, picked images, a .cbz.
- [x] 2. A: the thumbnail row in `PickInputAndOutputDirectories` (refreshed on set/show, hidden on Clear, sideways scroll, the "+N" card that shows the rest); the same row in the Pipeline's input; check every tab by eye with pages, panels and odd-sized images (screenshots, a wide panorama), try a few counts and sizes, and time a big folder.
- [x] 3. B1: one chapter downloaded → that chapter's folder (MangaDex and comix.to), with the output still at `<series>/<chapter>`; tests.
- [x] 4. B2: `DownloadSummary.folders` (MangaDex, comix.to), the several-folders input, the 4 tabs' jobs running on just those with the same output paths; tests.
- [x] 5. C: "Add more folders" on the same several-folders input; tests.
- [x] 6. Tests (`-m "not e2e"`, then `-m e2e`).

## 7. How to test it
- Download one chapter of a series that already has other chapters downloaded → every later tab shows only that chapter, and its thumbnails; Pages to Panels' output lands in `<series>/<chapter>`.
- Download 3 chapters → only those 3 (B2) or the series (fallback).
- Pick a folder yourself in Pages to Panels, then download → your folder is kept.
- Every tab and the Pipeline: pick a folder, images, a .cbz, a folder of panels, and a few random desktop images of very different sizes; the thumbnails match and line up as equal tiles; a folder of 1920 × 1080 images gets widescreen tiles;
- A folder with images and subfolders → its own images, "+N pages", "+M folders". A series folder of chapters → the first chapter's pages, its label, "+N chapters".
- A webtoon chapter of tall strips (e.g. 600 × 17,600) → tall tiles showing the top of each strip, with the fade.
- A folder with a video, a .txt and a PDF among its pages → only the pages are shown and counted. A broken .jpg → a grey tile.
- A folder of 30 images: one "+25" click shows all 30. A folder of 10,000: 5, then 100, then "+9,900 · Open folder" opens it; "+N" shows the rest in the row; Clear removes them; a narrow window still fits (the row scrolls).
- Download ch. 62 of a series with ch. 1–50 already there → Upscale, Translate and Pages to Panels show only ch. 62.
- Pick 3 chapter folders with "Add more folders" → only those 3 are run, outputs under `<series>/<chapter>`.
- A folder with 1,000+ pages opens without a noticeable wait.

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | A: small–medium (~100 lines + tests). B1: small (the output path). B2: medium. C: small once B2's input exists |
| Value | Medium–High: fewer wrong-folder runs, a nicer-looking app, and the download → Pages to Panels handoff does what people expect |
| Risks | Slow tabs on big folders if thumbnails aren't small copies. B2 adds a fourth kind of input that every tab must handle |
| Open questions | None. (Thumbnails: 5 at 120 px, picked by eye in step 2.) |
