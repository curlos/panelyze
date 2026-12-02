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
- **Thumbnails (2026-12-01):** a few pages, then a **"+N" card** in the same format. Clicking it shows the other pages **in the same row** (like a tweet with many images), not in Finder. The row **scrolls sideways inside its box**, so it fits a narrow window too. Count and size are tried by eye.
- **C is in (2026-12-01).** Flet's folder dialog picks one folder only (`FilePicker.get_directory_path` has no `allow_multiple`, unlike `pick_files`), so it's an **"Add another folder"** button after the first pick.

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
- Under the summary line: the **first few images** (in reading order, the same order the job uses), one row, then a **"+N pages" card** the same size as a thumbnail (e.g. 5 shown of 30 → "+25 pages"). Start with 5 and adjust by eye (try 3, 5, 10, bigger, smaller).
- **Which images (one rule, 2026-12-01):** the pages of the **first folder that has images** (the same walk as `get_image_folders`):

  | Picked folder | Thumbnails | Cards after them |
  |---|---|---|
  | Only images (one chapter) | Its first pages | **+N pages** (clickable) |
  | Images and subfolders | Its own images; the subfolders aren't opened | **+N pages** (clickable), then **+M folders** (a count, not clickable) |
  | Only folders (e.g. Dragon Ball ch. 1–500) | The first chapter's first pages, with a small "Chapter 1" (its folder name) label above | **+N pages** of that chapter (clickable), then **+499 chapters** (a count, not clickable) |

  The folders card is never opened in the row (folders can go on forever), but it's shown because the job does run on every subfolder. For picked images: those images. For .cbz/.zip: the first pages read from inside the first file (no full unpacking), then "+M comic files" when there are several.
- **Clicking "+N pages"** shows the rest in the same row, **up to 100 in all, the first 5 included** (weekly chapters are about 18–25 pages, monthly 30–50, so nearly every chapter is seen in full; long webtoon chapters cut into many images can pass 100). The card always says how many are really left: 10,000 images → 5 + "+9,995", then 100 + "+9,900 · Open folder"; 101 → 100 + "+1 · Open folder". Their small copies are made then, not when the folder is picked.
- **More than 100 (2026-12-01):** the last card becomes **"+9,900 · Open folder"** and opens the folder in Finder / File Explorer (for picked images or a .cbz: the folder they're in). No virtualized list and no endless clicking: a scrolling Flet row builds every tile it holds, and the row is for checking the input, not for browsing 10,000 images. (Tests don't open Finder.)
- **Tile shape from the images (2026-12-01):** the app reads the width and height of the images being shown (only the file's header, fast) and uses their **median shape** for every tile in the row: manga pages → portrait tiles, mostly 1920 × 1080 screenshots → widescreen tiles. Height fixed (start at about 120 px), shape kept between 1 : 2 (tall) and 2 : 1 (wide), so one odd strip can't break the row. Median, not the most common exact size, because pages are rarely exactly the same size.
- **What counts as an image:** exactly what the jobs use, so the preview shows what will be processed: `utils.IMAGE_EXTENSIONS` (.png .jpg .jpeg .webp) through `is_image_file` (hidden `._` files skipped), found with `get_image_folders`. Videos, text and anything else are ignored and not counted: **every "+N" counts images only**, the same ones the job will process (all 4 tabs find their pages through `construct_directory_structure`). "+M folders" / "+M chapters" counts only folders that have images (what the job runs on), not empty folders or folders of other files. Comic files (`COMIC_FILE_EXTENSIONS`: .cbz .zip .epub .pdf) show their first pages read from inside (PDFs drawn small with `pypdfium2`); .cbr (RAR) shows no thumbnails, only its name and summary, since it's only opened when the job runs. A PDF inside a picked folder is ignored, as by the jobs. A file that can't be read gets a plain grey tile; the preview never fails.
- **Small preview copies (about 240 px tall)**, made with Pillow (`thumbnail`, and `draft` for JPEGs) and **kept on disk** (keyed by the file's path and date changed, so the same folder opens instantly next time), never the full-size pages. Made **in the background**: the box shows at once and each tile fills in when its copy is ready, so the tab never freezes. Measured 2026-12-01 on the Mac: reading an image's size (for the tile shape) 0.03 ms (JPEG/PNG), 2 ms (WebP); a copy of a real Dragon Ball page (1560 × 2400 JPEG) about 6 ms; a worst-case 4K noise image 55 ms (JPEG), 117 ms (PNG), 394 ms (WebP).
- Refreshed whenever the input changes (`show_input`, `set_input_directory`); cleared by Clear.
- The row **scrolls sideways inside the input box** (`ft.Row(scroll=...)`), so it's the same in a narrow window; no hiding.
- **Any image size stays tidy (2026-12-01):** every thumbnail in a row is the **same tile** (the shape above) on a slightly darker background, with the image shrunk to fit inside it (`fit=CONTAIN`: never cropped or stretched). Manga pages nearly fill their tiles; panels (wide, tall, tiny) and any other images (screenshots, photos) get bars around them, so the row is always an even line of equal boxes. The "+N" card is the same tile. Not "same height, any width": one wide panel would fill the whole row.
- **Very tall images (webtoon strips, e.g. 600 × 17,600, 2026-12-01):** anything taller than 1 : 2 shows its **top part**, cut to the tile's shape, with a soft fade at the bottom to show it goes on. (Whole, it would be about 4 px wide in a 120 px tile.) The top holds the title and the first panels, so it's still clear which chapter it is. Wider than 2 : 1 (a panorama) is shown whole with bars, which stays readable. Only the preview copy is cut, never the file.
- **Where:** the 4 tabs with the shared input box (Translate, Pages to Panels, Upscale Images, Images to Video) and the **Pipeline**, which has its own input box (`PipelineView`, same three input kinds; nothing shown while its input is a link). So the row is one small reusable control used by both. Not Download (it only takes a link).
- Clicking a thumbnail: nothing at first (maybe "open the folder" later).

### B. Fill in only what was just downloaded
The user's rule: one chapter downloaded → just that chapter. Several → only those chapters if possible, else the series as today.

| Case | Filled in |
|---|---|
| **B1. One chapter downloaded** | That chapter's folder (`summary.folder` when it's a chapter folder), instead of climbing up to the series folder. Its output still goes to `<series>/<chapter>` (see "Output paths" in section 3) |
| **B2. Several chapters downloaded** | **Only those chapters**, with a new "several folders" input: `DownloadSummary` gets a `folders` list (the changed folders it already knows), and the input box shows e.g. "3 chapters of Shachou Tousaki Hoshi" (like "3 images from …" for picked images). At Submit, the job runs on just those, with the output still at `<series>/<chapter>` (a temporary folder like picked images would name it after the temp folder, so pass the list, or fix the output path as in B1) |
| Nothing new (already downloaded) | The chapter or series it's in, as today |
| A MangaDex list of several series | The Downloads folder, as today |

**Which tabs:** Pages to Panels, Upscale Images, Translate and Images to Video all get the download (B1 or B2), each only if its input wasn't picked by the user. `fill_in_later_tabs_input` already loops over those tabs; only the folder (or folders) it fills in changes. When a later job fills a tab too (e.g. Pages to Panels' output handed to Upscale), the newest one wins, as with any app-filled input.

Checked: Pages to Panels run on a **single chapter folder** does **not** name its output the same way (`Ch 1`, not `Shachou/Ch 1`), so B1 includes keeping the series name in the output path (and with it the already-split check).

### C. Pick several folders
- After a folder is picked, the box shows an **"Add another folder"** button. Each pick is added to the list (the same "several folders" input as B2), and the box shows e.g. "3 folders" with their names, and the thumbnails of the first one.
- The jobs run on just those folders, each with its output named as if it had been picked alone (B1's output path rule).
- Clear empties the list. Picking images or comic files replaces it, as today.

## 5. Files to change

| File | Change |
|---|---|
| `gui_classes/PickInputAndOutputDirectories.py` | A: the thumbnail row, filled from `show_input` / `set_input_directory`, hidden in `handle_clear_input_directory`, sized in `set_narrow`. B2/C: a list-of-folders input next to images and comic files, and C's "Add another folder" button |
| `utils.py` | A: `get_preview_images(input_directory="", image_paths=(), comic_paths=(), count=5)` → small thumbnail paths/bytes, reusing the image ordering `get_input_summary` and the jobs use. B1/B2: keep `<series>/<chapter>` output paths for a downloaded chapter (`get_relative_output_path` or its caller). B2: `DownloadSummary.folders` |
| `gui_classes/PipelineView.py` | A: the same thumbnail row under its input (folder, images, comic files) |
| `gui_classes/MangaDexDownloaderView.py` | B: `fill_in_later_tabs_input`: the chapter folder for one chapter, the folder list for several (it already fills all 4 tabs) |
| The job code of those 4 tabs (`JobView`) | B2/C: run on a list of folders, outputs named after the series and chapters |
| `download_from_mangadex.py`, `download_from_comix.py` | B2: pass the list of changed folders in `DownloadSummary` (Internet Archive and page URLs always save one folder) |
| `tests/test_gui.py`, `tests/test_utils.py`, `tests/test_mangadex_folders.py` | Thumbnails for each input type, "+N" shows the rest; one chapter → chapter folder; several → those chapters only; a folder the user picked is never replaced; several picked folders run as picked |

## 6. Steps
- [ ] 1. A: `get_preview_images` with small copies; tests for a folder of chapters, picked images, a .cbz.
- [ ] 2. A: the thumbnail row in `PickInputAndOutputDirectories` (refreshed on set/show, hidden on Clear, sideways scroll, the "+N" card that shows the rest); the same row in the Pipeline's input; check every tab by eye with pages, panels and odd-sized images (screenshots, a wide panorama), try a few counts and sizes, and time a big folder.
- [ ] 3. B1: one chapter downloaded → that chapter's folder (MangaDex and comix.to), with the output still at `<series>/<chapter>`; tests.
- [ ] 4. B2: `DownloadSummary.folders` (MangaDex, comix.to), the several-folders input, the 4 tabs' jobs running on just those with the same output paths; tests.
- [ ] 5. C: "Add another folder" on the same several-folders input; tests.
- [ ] 6. Tests (`-m "not e2e"`, then `-m e2e`).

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
- Pick 3 chapter folders with "Add another folder" → only those 3 are run, outputs under `<series>/<chapter>`.
- A folder with 1,000+ pages opens without a noticeable wait.

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | A: small–medium (~100 lines + tests). B1: small (the output path). B2: medium. C: small once B2's input exists |
| Value | Medium–High: fewer wrong-folder runs, a nicer-looking app, and the download → Pages to Panels handoff does what people expect |
| Risks | Slow tabs on big folders if thumbnails aren't small copies. B2 adds a fourth kind of input that every tab must handle |
| Open questions | None: thumbnail count and size are tried by eye while building (step 2) |
