# Spec 61: Comic files that reader apps understand

Written 2026-12-10 on the Windows PC, while reviewing spec 60. To be built later in its own worktree (user, 2026-12-10).

## 1. Why
Spec 60 turns comic files on by default, so most people will read Panelyze's chapters in a reader app (Panels on iPhone and iPad, Mihon on Android, Komga or Kavita on a home server). Today each `.cbz` carries almost nothing about itself: its `ComicInfo.xml` (`get_comic_info` in `utils.py`) only says right to left (manga) and one panel at a time (panels). There's no series name, volume, chapter number, title, author or description. The series cover only sits in the download folder, not next to the comic files a Pipeline makes. So a reader app shows bare file names, and some can't group the chapters into a series at all.

## 2. What the apps expect (their docs, read 2026-12-10)
| App | Layout it expects | Series name from | Series cover | Info it reads | Panelyze today |
|---|---|---|---|---|---|
| Mihon (local source, [docs](https://mihon.app/docs/guides/local-source/), [advanced](https://mihon.app/docs/guides/local-source/advanced)) | `<Series>/<chapter>.cbz`, one per chapter | the folder | `cover.jpg` in the series folder | `details.json` in the series folder (title, author, artist, description, genre, status); the chapter title is the file name | Works, but no cover next to the files, and no description |
| Komga ([scan](https://komga.org/docs/guides/scan-analysis-refresh), [artwork](https://komga.org/docs/guides/local-artwork-assets)) | a folder per series, a file per book | the folder, or `Series` in `ComicInfo.xml` | `cover.jpg` (or folder/poster) in the series folder | `ComicInfo.xml`: Series, Volume, Number, Title, Summary, Writer…; `Manga` = right to left | Works, but out of order and with no info without `Number`/`Title` |
| Kavita ([files](https://wiki.kavitareader.com/guides/scanner/managefiles/), [manga](https://wiki.kavitareader.com/guides/scanner/manga/), [metadata](https://wiki.kavitareader.com/guides/metadata/comics/)) | `<Series>/<Series> Vol. 1 Ch. 1.cbz` | **the file name** (or `Series` in `ComicInfo.xml`) | image named `cover` | `ComicInfo.xml`: Series, Volume, Number, Title, Summary, Writer, Format… | **Can't group them**: "Vol. 1 Ch. 1 - …" has no series name |
| Panels ([guides](https://guides.panels.app/libraries/how-libraries-work)) | a library folder; "folders inside a library become collections" | the folder | not documented | not documented (no `ComicInfo.xml`, no right to left mentioned) | Imports fine; names, order and right to left to check on the iPad |

All of them take one `.cbz` per chapter, which Panelyze already makes.

## 3. What
### a. A full `ComicInfo.xml` in every `.cbz`
Next to what's there (`Manga`, `Pages`), add what's known:
- From the chapter folder's name ("Vol. 2 Ch. 8 - Boss and The Patience"): `Series` (the series folder), `Volume`, `Number` (8, or 1.5), `Title`.
- From MangaDex (MangaDex downloads only): `Summary` (description), `Writer`, `Penciller`, `Genre` (tags), `LanguageISO`, `Web` (the series link).
- Fields Panelyze doesn't know are left out, never guessed.

### b. The series info travels with the chapters
- The MangaDex download already asks MangaDex about the series for the reading direction (`get_reading_direction_from_mangadex` in `download_from_mangadex.py`). The same answer gives title, description, authors and tags. It's saved as `series-info.json` next to each chapter's images, like `reading-direction.txt` (`READING_DIRECTION_FILE_NAME`).
- Each step copies it to its output the way it copies `reading-direction.txt` (`magi.py`, `copy_panel_text` in `UpscaleImagesView.py`, Translate), so the last step's `.cbz` still has it.
- comix.to, the Internet Archive and web pages: only what the folder names give (series, volume, chapter, title).

### c. The series cover next to the comic files
- A step that makes comic files copies the series' `cover.jpg` into the series folder of its output (where the `.cbz` files are), so Mihon, Komga and Kavita show it. With spec 60 (2f), that `cover.jpg` is never worked on as an item.
- Mihon: a `details.json` next to it, from the series info (title, author, artist, description, genre).

### d. File names (open question)
Kavita groups by the file name, so "Vol. 1 Ch. 1 - Boss and The Park.cbz" has no series. With `Series` in `ComicInfo.xml` (a), Kavita should group them anyway; checked in step 5 before any renaming.

### e. The comic files in their own folder, next to the images (user, 2026-12-10)
Today each `.cbz` sits next to its chapter's image folder, so moving a series (e.g. to Google Drive) means picking 61 files out of 122 entries. Instead, each tab saves its comic files in a folder of their own, next to the series' image folder, named after the series:

```
4-upscaled-images/
  Shachou to Sake to Hoshi/                 ← images, as now
  Shachou to Sake to Hoshi (comic files)/   ← only the .cbz files (and cover.jpg, details.json from c)
```

- **Not hidden:** both start with the series name, so Explorer and Finder sort them side by side. A file manager only shows the folder it opens (it doesn't expand subfolders), so the app also says and shows where they went: the finished line names the folder ("61 comic files saved in Shachou to Sake to Hoshi (comic files)"), and its open-folder button opens that folder when the run made comic files.
- **One drag to move a series**, and the folder is already the "series folder with one `.cbz` per chapter" that Mihon, Komga and Kavita expect (with c's `cover.jpg` and `details.json`).
- **Not a "Comic files" folder inside the series folder:** with chapters named "Ch. 1…" it sorts after them, at the bottom, and dragged to Drive it's just called "Comic files".
- **What must keep working:**
  - The "already done" checks (`is_comic_file_up_to_date`, `is_kept_as_comic_file` in `JobView.py`, `delete_images_kept_in_comic_file`) look for the `.cbz` in the new folder.
  - A `.cbz` already next to its chapter (made before this spec) still counts, so nobody's chapters are redone or their comic files made twice.
  - "Keep only the comic files" and the Pipeline's last step put them there too.
  - The new folder is never read as input: Panelyze reads `.cbz` files as input (`COMIC_FILE_EXTENSIONS`), so picking the tab's output folder must not treat the comic files as chapters to work on.
- **The "Zip the comic files" button (spec 60) goes:** its main use was moving a series at once.

## 4. Open questions
1. File names: keep "Vol. 1 Ch. 1 - Title.cbz" (shorter; the series is in the folder and in `ComicInfo.xml`), or "Shachou to Sake to Hoshi Vol. 1 Ch. 1 - Title.cbz" (what Kavita's docs ask for, but long, and Windows' 260-letter path limit is already close, see `MAX_TITLE_LETTERS`)? My pick: keep, unless step 5 shows Kavita still can't group them.
2. Extras ("Ch. 1.5 - Extras"): number 1.5 (in order, between Ch. 1 and 2), or marked as Specials (Kavita shows them apart)? My pick: 1.5, as MangaDex lists them.
3. The comic files folder's name (3e): "Shachou to Sake to Hoshi (comic files)" sits next to the images and is easy to see, but Mihon and Komga take a series' name from its folder, so they could show "(comic files)" in the title (Mihon's `details.json` title should override it; Komga to check). The other way: `4-upscaled-images/Comic files/Shachou to Sake to Hoshi/`, a clean series name, but one more folder down. My pick: the "(comic files)" folder, unless step 5 shows the apps keep the suffix.

## 5. Steps
- [ ] 1. The user answers the open questions.
- [ ] 2. `series-info.json` saved by the MangaDex download, and copied by each step; tests.
- [ ] 3. `get_comic_info` writes the fields in 3a from the folder name and `series-info.json`; tests (a MangaDex chapter, a comix.to chapter, a chapter with no volume, Ch. 1.5, XML special characters like `&` in a title).
- [ ] 4. `cover.jpg` and `details.json` next to the comic files; tests.
- [ ] 4b. The comic files folder (3e) in every tab, "Keep only the comic files" and the Pipeline; the finished line names it and opens it; the old `.cbz` next to a chapter still counts as done; the folder isn't read as input; the "Zip the comic files" button removed; tests.
- [ ] 5. Real check: Shachou ch. 3–4 through the Pipeline; the comic files folder dragged to Google Drive in one go; the `.cbz` files opened in Panels on the iPad (names, order, cover, right to left) and, if one is at hand, Mihon. Screenshots as before | after pictures.
- [ ] 6. Review subagent, fix, tests.
