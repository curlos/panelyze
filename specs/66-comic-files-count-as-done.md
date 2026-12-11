# Spec 66: A chapter kept only as a comic file counts as done

Written 2026-12-11 on the Windows PC (user, after spec 61's test: Shachou ch. 17–18 with "Keep only the comic files", run twice). Planning only: no app code was changed. Follows [spec 61](61-comic-files-for-reader-apps.md) (comic files in a "Comic Files" folder).

## 1. Why
With "Keep only the comic files", the images are deleted once a chapter's comic file is made. Running it again then does everything again: the download downloads the chapters again (their pages are gone), and every step after it sees new pages, so it splits, upscales and translates them all again, only to make the same comic files. The user: "we already have the comic book files", so it shouldn't.

Today:
- **A tab** (Translate, Pages to Panels, Upscale, Video) already skips a chapter whose comic file is newer than its input images (`JobView.is_kept_as_comic_file`), but its input is gone too when the Pipeline deleted it.
- **The Download tab and the Pipeline's Download step** download a chapter again when its pages are missing (the downloaders check their own files).
- **The Pipeline** says so on purpose: "Running the Pipeline again does every chapter again" (`delete_images_kept_in_comic_files`).

## 2. What
- Only when comic files are on (the "Save as comic files" setting): a chapter that already has its comic file in the Comic Files folder counts as done, as a cache, the same as the images do today.
- **Download** (tab and Pipeline step): a chapter with its comic file in Comic Files isn't downloaded again; the finished line says "Already done (kept as comic files): N chapters".
- **Pipeline:** a chapter with its comic file in the last image step's Comic Files folder isn't downloaded or run through any step again.
- **The other tabs:** a chapter whose comic file is in the tab's Comic Files folder is kept even when its input images are gone (e.g. picked again after a keep-only Pipeline).
- "Download again" / "Split into panels again" (the tabs' redo settings) still redo it.
- Comic files off: as today (the images are the cache).

## 3. To find out first
- How to tell the MangaDex downloader (and comix.to, a web page, Internet Archive) to skip chapters: its own options (a chapter range, an ignore list) or Panelyze leaving those chapters out of what it asks for. The chapter names come from the folder names (`Vol. 1 Ch. 17 - Title`), the same as the comic file names.
- A chapter changed on MangaDex since (a new version): how the images cache handles it today, and the same for comic files.

## 4. Steps
- [ ] 1. Find out (3); check with the user.
- [ ] 2. Download (tab and Pipeline step) skips chapters kept as comic files; tests.
- [ ] 3. The Pipeline and the other tabs; tests.
- [ ] 4. Real check: Shachou ch. 17–18 with keep-only, run twice: the second run downloads and runs nothing.
- [ ] 5. Review subagent, fix, tests.
