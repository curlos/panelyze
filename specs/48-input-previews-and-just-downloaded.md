# Spec 48: Show the picked images, and only what was just downloaded

Written 2026-11-30 on the Windows PC, from the user's ideas while reviewing specs. Planning only: no app code was changed. Two parts about the input box at the top of every tab (Pages to Panels, Upscale Images, Translate, …): what it **shows** (A) and what the app **fills in** after a download (B).

## 1. Summary

| Part | What | Why |
|---|---|---|
| A | **A row of small thumbnails** of the picked images under the input's name and summary line, in every tab | You see right away that it's the right chapter (not after a 10-minute job), and the tabs look less like a form |
| B | **After a download, fill in only what was just downloaded**, not the whole series | Today, downloading Shachou ch. 1 fills Pages to Panels with the series folder, so it shows all 5 chapters downloaded so far |

## Decisions (2026-11-30)
- **B2 is in.** Several chapters downloaded → exactly those chapters, never the whole series. The user's example: with 700 One Piece chapters already downloaded, downloading 3 more and then upscaling must upscale those 3, not all 703.
- **Every tab that takes pages gets the "just downloaded" fill-in**, not only Pages to Panels: **Pages to Panels, Upscale Images, Translate and Images to Video**. The same rule everywhere: only when the user hasn't picked something there themselves (`input_was_filled_in_by_app`).

## 2. Is it doable?
**A: yes, small–medium.** One shared control in `PickInputAndOutputDirectories`, so every tab gets it at once. **B1 (one chapter): yes, tiny.** **B2 (several chapters, exactly those): yes, medium**; needs a "several folders" input that doesn't exist yet (section 4), in 4 tabs.

## 3. What's already true (checked 2026-11-30 on `main`)

| What | Where | Note |
|---|---|---|
| The input box | `gui_classes/PickInputAndOutputDirectories.py`: `set_input_directory` (folder), `pick_input_images_result` (images), `pick_input_comic_files_result` (.cbz/.zip), all end in `show_input` / `refresh_input_summary` | One place for every tab. Shows a name and a summary line (`utils.get_input_summary`), no images |
| Narrow windows | `set_narrow` in the same file | The thumbnails must fit or hide there |
| Download → Pages to Panels | `MangaDexDownloaderView.fill_in_panel_by_panel_input` | Takes the **first folder under the Downloads folder** that the download is in (the series folder), or the newest subfolder. Only when the user hasn't picked a folder there themselves (`input_was_filled_in_by_app`) |
| What the download reports | `utils.DownloadSummary(text, folder)` | MangaDex, one chapter: `folder` = **that chapter's folder** (`download_from_mangadex.py:310`). Several: `os.path.commonpath` of the changed folders (the series folder). Nothing new: the folder it's in. comix.to: its own `folder` (`download_from_comix.py:396, 455, 563`): check what it is for one chapter |
| Already-split chapters are kept | `MagiPanelByPanelView.get_already_split_summary` | Picking the series folder doesn't redo old chapters ("1 of 2 chapters was already split (kept)"), but chapters downloaded earlier and never split **are** split too, and the box shows them all |
| The Pipeline's own handoff | `JobView` (around line 118) fills the next step with the previous step's output | Not changed by B: in the Pipeline each step already gets just its own output |

## 4. Recommended approach

### A. Thumbnails
- Under the summary line: the **first 5 images** (in reading order, the same order the job uses), about **90 px tall**, one row, then "+92 more" when there are more.
- For a folder of chapters: the first pages of the first chapter. For picked images: those images. For .cbz/.zip: the first pages read from inside the first file (no full unpacking).
- **Small preview copies**, made with Pillow (`thumbnail`) into a temp folder or as base64, never the full-size pages (a 4K page × 5 would make the tab slow to open). Made off the UI thread if it's slow on a big folder.
- Refreshed whenever the input changes (`show_input`, `set_input_directory`); cleared by Clear.
- Narrow window: 2–3 thumbnails, or none. Decide by eye.
- Clicking a thumbnail: nothing at first (maybe "open the folder" later).

### B. Fill in only what was just downloaded
The user's rule: one chapter downloaded → just that chapter. Several → only those chapters if possible, else the series as today.

| Case | Filled in |
|---|---|
| **B1. One chapter downloaded** | That chapter's folder (`summary.folder` when it's a chapter folder), instead of climbing up to the series folder |
| **B2. Several chapters downloaded** | **Only those chapters**, with a new "several folders" input: `DownloadSummary` gets a `folders` list (the changed folders it already knows), and the input box shows e.g. "3 chapters of Shachou Tousaki Hoshi" (like "3 images from …" for picked images). At Submit, the job runs on just those (the same way picked images are copied to a temporary folder today, or by passing the list; pick whichever keeps the output named after the series and chapters) |
| Nothing new (already downloaded) | The chapter or series it's in, as today |
| A MangaDex list of several series | The Downloads folder, as today |

**Which tabs:** Pages to Panels, Upscale Images, Translate and Images to Video all get the download (B1 or B2), each only if its input wasn't picked by the user. `fill_in_panel_by_panel_input` becomes one `fill_in_downloaded_input` that loops over those tabs' pickers. When a later job fills a tab too (e.g. Pages to Panels' output handed to Upscale), the newest one wins, as with any app-filled input.

Check first that Pages to Panels run on a **single chapter folder** names its output the same way as when that chapter is run from the series folder (series name in the output path, already-split check still works). If not, B1 needs that fixed too.

## 5. Files to change

| File | Change |
|---|---|
| `gui_classes/PickInputAndOutputDirectories.py` | A: the thumbnail row, filled from `show_input` / `set_input_directory`, cleared in `clear_input`, sized in `set_narrow`. B2: a list-of-folders input next to images and comic files |
| `utils.py` | A: `get_preview_images(input_directory="", image_paths=(), comic_paths=(), count=5)` → small thumbnail paths/bytes, reusing the image ordering `get_input_summary` and the jobs use. B2: `DownloadSummary.folders` |
| `gui_classes/MangaDexDownloaderView.py` | B: `fill_in_panel_by_panel_input` → `fill_in_downloaded_input`: the chapter folder for one chapter, the folder list for several, for Pages to Panels, Upscale, Translate and Images to Video |
| The job code of those 4 tabs | B2: run on a list of folders (or the temporary folder it's copied to) |
| `download_from_mangadex.py`, `download_from_comix.py`, `download_from_internet_archive.py`, `download_pages_from_url.py` | B2: pass the list of changed folders in `DownloadSummary` |
| `tests/test_gui.py`, `tests/test_utils.py`, `tests/test_mangadex_folders.py` | Thumbnails for each input type; one chapter → chapter folder; several → those chapters only; a folder the user picked is never replaced |

## 6. Steps
- [ ] 1. B1: one chapter downloaded → that chapter's folder (MangaDex and comix.to); check the output naming (section 4); tests.
- [ ] 2. B2: `DownloadSummary.folders` from every downloader, the several-folders input, the 4 tabs' jobs running on just those; tests.
- [ ] 2b. Fill in Pages to Panels, Upscale, Translate and Images to Video (only the ones the user didn't pick themselves); tests.
- [ ] 3. A: `get_preview_images` with small copies; tests for a folder of chapters, picked images, a .cbz.
- [ ] 4. A: the thumbnail row in `PickInputAndOutputDirectories`, narrow mode; check every tab by eye (and how long a big folder takes to show).
- [ ] 5. Tests (`-m "not e2e"`, then `-m e2e`).

## 7. How to test it
- Download one chapter of a series that already has other chapters downloaded → Pages to Panels shows only that chapter, and its thumbnails.
- Download 3 chapters → only those 3 (B2) or the series (fallback).
- Pick a folder yourself in Pages to Panels, then download → your folder is kept.
- Every tab: pick a folder, images, a .cbz; the thumbnails match; Clear removes them; a narrow window still fits.
- A folder with 1,000+ pages opens without a noticeable wait.

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | A: small–medium (~80 lines + tests). B1: tiny. B2: medium |
| Value | Medium–High: fewer wrong-folder runs, a nicer-looking app, and the download → Pages to Panels handoff does what people expect |
| Risks | Slow tabs on big folders if thumbnails aren't small copies. B2 adds a fourth kind of input that every tab must handle |
| Open questions | 1. Thumbnail count and size (5 × 90 px?). (B2 and which tabs: decided, see the top.) |
