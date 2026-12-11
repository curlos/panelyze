# Spec 61: Comic files that reader apps understand

Written 2026-12-10 on the Windows PC, while reviewing spec 60. Checked against the code and the apps' docs on 2026-12-10, then cut down to what's needed (user, 2026-12-10).

## 1. Why
Spec 60 turns comic files on by default, so most people will read Panelyze's chapters in a reader app (Panels on the iPad, Mihon on Android). Today each `.cbz` sits next to its chapter's image folder, so moving a series means picking 61 files out of 122.

## 2. What we found
- **Panels ignores `ComicInfo.xml`** (tested 2026-12-10 on the iPad, default settings): two copies of Shachou ch. 3, one with only right to left, one with series, volume, chapter, title, author and summary, both showed only their file names. Panels names a chapter after its file and a collection after its folder.
- **Kavita reads all of it** (tested 2026-12-10, Kavita 0.9.1.4 run locally, default settings, on real Shachou ch. 1, 1.5, 2, 8 and 9 from MangaDex). With today's comic files it already groups the series and Volumes 1 and 2 from the file names, but shows no chapter titles, description, writer, genres or tags. With the full `ComicInfo.xml` it also shows the English title, year, description, writer, genres (Comedy, Romance, Slice of Life), tags (Office Workers) and each chapter's title. It used the first page of Vol. 1 (the volume cover) as the series cover, not `cover.jpg`.

  ![Kavita's series page before and after: with spec 61's ComicInfo.xml it shows the English title, year, description, writer, genres and tags](../benchmarks/images/comic-files/2-kavita-series-page-before-after.webp)
  *Before | after in Kavita 0.9.1.4, Shachou ch. 1–9: the same comic files without and with spec 61's `ComicInfo.xml`. The writer, genres, tags, description, English title and year come from MangaDex.*
- **Other apps** (their docs): Komga reads the same fields and uses `cover.jpg`; Mihon names chapters after their files and reads `cover.jpg` and `details.json`.
- So the file names (already good: "Vol. 1 Ch. 3 - Boss and The Panda") and the folder matter most; the extra info fills in the series page in Kavita and Komga.

## 3. What
### a. A "Comic Files" folder
![Before and after: the comic files next to each chapter, then all in one Comic Files folder with the series cover and details.json](../benchmarks/images/comic-files/1-output-folder-before-after.webp)
*Before | after: Shachou ch. 17–18 from the Download tab. The comic files move out of the image folders into one `Comic Files/<series>` folder, with the series' `cover.jpg` and Mihon's `details.json`; each chapter keeps a `series-info.json` from MangaDex.*

Each tab saves its comic files in `<tab output>/Comic Files/`, laid out like the images:

```
4-upscaled-images/
  Comic Files/                  ← drag this, or the series inside, to the iPad, Drive or a phone
    Shachou to Sake to Hoshi/
      Vol. 1 Ch. 3 - Boss and The Panda.cbz
  Shachou to Sake to Hoshi/     ← images, as now
    Vol. 1 Ch. 3 - Boss and The Panda/
```

- **One rule:** `<tab output>/Comic Files/<the chapter's path in the output>.cbz`, from one helper, `get_comic_file_path` in `utils.py`, used everywhere a `.cbz` path is built today.
- **Shown when done:** the finished line names the folder (e.g. "· 3 comic files in Comic Files/Shachou"). The tab (or the Pipeline) still opens the images, which are nicer to look through; with "Keep only the comic files" (no images left) it opens the Comic Files folder instead (user, 2026-12-11).
- **Old comic files** next to a chapter (made before this spec) are moved into Comic Files once; an up-to-date one isn't redone, an older one is made again there.
- **Never read as input:** already true (a picked folder's `.cbz` files aren't opened). A test checks it.
- **The "Zip the comic files" button (spec 60) goes:** one drag now moves a series.
- File names stay as they are (with the series in them too, a long title passes Windows' 260-letter path limit).

### b. A little more in `ComicInfo.xml`, from the folder names
Next to what's there (right to left, one panel at a time), `get_comic_info` adds what the folder names give, and nothing else:
- `Series`: the series folder's name (none for a chapter with no series folder, e.g. a web page).
- `Volume`, `Number`, `Title`: from "Vol. 1 Ch. 3 - Title", "Ch. 3 - Title", "Ch. 3.5 - Extras" (number 3.5). A name it doesn't understand gives only `Series`.
- Built with ElementTree, so `&` in a title can't break it.

### c. Author, description and cover from MangaDex (user, 2026-12-10: as many apps as possible)
- The MangaDex download already asks MangaDex about the series for the reading direction (`get_reading_direction_from_mangadex`). Adding `includes[]=author&includes[]=artist` to that request (as the downloader does) gives everything else too. The whole answer is saved as it comes, as `series-info.json` in every chapter folder of the download (a few KB, ready for later uses), and the Panels, Upscale and Translate tabs copy it on to their output, with the series' `cover.jpg` (`JobView.pass_on_series_info`, one place instead of one per step).
- `get_comic_info` writes only the standard fields from it: `Series` (the full title), `LocalizedSeries` (the English title), `Summary` (English description), `Writer` (authors), `Penciller` (artists), `Genre` (genre tags), `Tags` (theme tags), `Year`, `Web` (the series link). All checked in Kavita (2).
- The download's `cover.jpg` (the series' cover; each chapter's cover is its first page in every app) is copied into the Comic Files series folder, with a `details.json` next to it for Mihon (title, author, artist, description, genre). Each tab passes the cover on along the image series folders (`2-panels/Shachou/cover.jpg`, ...); a series folder holding only `cover.jpg` (after "Keep only the comic files") isn't an item.
- Chapters already done (kept) don't get `series-info.json` passed on, so their comic files keep the shorter `ComicInfo.xml` until they're made again. `Series` is MangaDex's title when it's known, else the folder name: if those differ (e.g. a `:` the folder can't hold), a reader app may show a series split in two until every chapter has `series-info.json` (the next MangaDex download of the series writes it to every chapter).

### Not doing
comix.to series info. Panels doesn't use any of this (it reads only the file name), but Komga, Kavita and Mihon do.

## 4. Steps
- [x] 1. Decide what's needed (Panels test above).
- [x] 2. `get_comic_file_path` and the Comic Files folder in every tab, "Keep only the comic files" and the Pipeline's clean-up (`delete_images_kept_in_comic_files`); old comic files moved in; the finished line names it (opened instead of the images only with "Keep only the comic files"); the zip button removed; tests updated.
- [x] 3. `get_comic_info` adds 3b; tests (with and without a volume, 1.5, "Ch. None", "Ch. 784 -" (Windows drops the trailing space), `&` in a title, a chapter with no series folder).
- [x] 3b. `series-info.json` from MangaDex, copied by each step (`JobView.pass_on_series_info`), used by `get_comic_info`; `cover.jpg` and `details.json` in the Comic Files series folder (3c); tests.
- [x] 4. Real check: Shachou through the Download tab and the Pipeline; the Comic Files series folder opened in Panels on the iPhone and iPad (names, order, right to left): good (user, 2026-12-11). A before | after picture of the output folder (3a).
- [x] 5. Review subagent, fix, tests.
