# Spec 63: Group chapters by volume (an option)

Written 2026-12-10 on the Windows PC, while reviewing spec 61 (user, 2026-12-10). Planning only: no app code was changed. A small spec, built after [spec 61](61-comic-files-for-reader-apps.md).

## 1. Why
A finished series has dozens of chapters. In Panels (which has no volumes, it only names a file after itself) that's a long list; a printed volume is the unit people know. MangaDex says which volume each chapter is in (Shachou: Vol. 1 is ch. 1–7.5, Vol. 2 is ch. 8–14).

## 2. What (one setting, off by default)
- **Image folders grouped by volume**, like panels grouped into page folders: `Shachou/Vol. 1/Vol. 1 Ch. 1 - …/`, `Shachou/Vol. 2/Vol. 2 Ch. 8 - …/`. The steps already handle a folder level between the series and its chapters (`Series/Vol 1/Ch 1`, see `get_relative_output_path` in `utils.py`), to check.
- **One comic file per volume**: `Comic Files/Shachou/Vol. 1.cbz` holds ch. 1–7.5 in order, starting with the volume cover (spec 60's volume covers). Inside, one `ComicInfo.xml` with `Volume` and no `Number`.
- **Chapters with no volume** go in a `No volume` folder (and `No volume.cbz`), so every chapter is in a group.

## 3. To find out first
- **What "no volume" is on MangaDex:** look at a few dozen series (ongoing and finished, popular and small). Is it only the newest chapters (not in a printed volume yet), also oneshots and extras, or whole series nobody filled in? That decides whether `No volume` is enough, or whether e.g. a finished series with no volumes should stay as chapters.
- **A volume file when only some of its chapters are downloaded** (or redone): rebuild it each time any of its chapters changes, and say in the finished line it's partial?
- **How the reader apps show a volume file** (Panels, Kavita): its name, cover and order.

## 4. Steps
- [ ] 1. The "no volume" survey (3); the user decides.
- [ ] 2. The setting, and the download putting chapters in volume folders; every step keeps them; tests.
- [ ] 3. One comic file per volume (with `No volume`); tests.
- [ ] 4. Real check: Shachou Vol. 1–2 through the Pipeline, opened in Panels.
- [ ] 5. Review subagent, fix, tests.
