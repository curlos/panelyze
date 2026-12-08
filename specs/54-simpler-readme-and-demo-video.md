# Spec 54: A simpler README, new pictures and a demo video

Written 2026-12-06. **Status: not started yet (re-checked 2026-12-08).** [Spec 32](32-windows-app.md) is merged, so it can start now. It already changed the README (the tagline, the Windows steps, Download everything, one window at a time).

## 1. Why
- **The README is too long and hard to read:** 2,807 words (2,724 before spec 32), one long paragraph per feature, plus details few readers need (reading-direction rules, translator choices, the long-paths registry command, log file names, the "Tested on" table).
- **Its pictures are about two years old:** One Piece pages and screenshots from before most of today's tabs (Translate, Upscale, Pipeline, Settings).
- **A demo video is planned**, and it should use the same manga and the same shots as the README.

## 2. What other repos do (checked 2026-12-06)

| README | Words | Pictures | At the top |
|---|---|---|---|
| Mihon | 329 | badges only | Logo, one line, Download, a short feature list |
| Koharu (~7k stars, the closest translator app) | ~700 | 1 screenshot | Downloads badge, links, one screenshot, 11 one-line features linking to its docs; then GPU support by brand, the models used, install (`winget` / `brew`) |
| BallonsTranslator | 434 | 20 (mostly GIFs) | One screenshot, then features |
| Kavita | 755 | 24 | Screenshots, then features |
| comic-translate (the closest to Panelyze) | 849 | 20 | One screenshot, then 7 before / after pairs |
| Upscayl | 1,064 | 13 | One before / after banner, then the downloads |
| **Panelyze today** | **2,807** | 9, old | One long paragraph per feature |
| manga-image-translator | 6,835 | 15 | The one people find unreadable |

**What the good ones have in common:**
- One picture near the top shows the idea in 3 seconds.
- Each feature gets one line and one before / after picture.
- The install steps are short.
- A badge or two at the top (latest release, total downloads): Upscayl, Koharu and chaiNNer all have a downloads badge.

**Copyrighted manga in README pictures is normal in this space:**
- comic-translate shows Frieren, and others show published manga and Twitter artists' pages.
- The downloaders show what they download: mangadex-dl's example is Yotsuba&!, and mangal's screenshot lists Chainsaw Man.
- Mihon (after Tachiyomi's shutdown, which was over piracy sources, not pictures) shows none.
- Downloaders add a disclaimer, like mangadex-downloader's "not affiliated with MangaDex".

## 3. The manga: Slam Dunk
Picked 2026-12-06. The choice had to be:
- nothing explicit;
- easy to understand at a glance;
- visually stunning;
- downloadable from MangaDex, so the Download tab can be shown with the same manga.

Checked through the MangaDex API on 2026-12-06 (English chapters whose pages are on MangaDex itself):

| Manga | English chapters | Rating | Fit |
|---|---|---|---|
| **Slam Dunk** (`319df2e2-e6a6-4e3a-a31c-68539c140a84`) | 291 (the whole series) | safe | ✅ Basketball, clear at a glance; the late chapters' art is stunning |
| Yotsuba&! | 140 | safe | Cute and clear, but quiet |
| Hunter x Hunter | 415 | suggestive | Gets violent |
| Chainsaw Man | 98 | suggestive | Gore |
| Vagabond | 114 | erotica | Nudity, gore |
| One Piece, Dragon Ball, Frieren, Haikyuu!!, Spy x Family, Demon Slayer, Naruto, Bleach, ... | 0–1 | | Not available |

**MangaDex has no Japanese pages** for any of these, or for any of the 25 series checked. Among the most-followed manga, only 4 small titles have any. So:
- **Download → Split into panels → Upscale → Video** come from one English Slam Dunk chapter on MangaDex: one link, one Pipeline run, all on screen.
- **Translate (Japanese → English)** uses a Japanese Slam Dunk chapter brought in with **Import** (a `.cbz` or PDF of a volume the user owns), which shows Import too.
  - **The fallback**, if there's no Japanese copy: translate the English chapter into Spanish (same link, less impressive).
- **Black and white**, plus one color page (a chapter opener) for the top picture and the video's thumbnail:
  - Black and white is what manga is, and shows the translation and MangaJaNai's clean halftone best.
  - Color stands out in a feed.
- **Show MangaDex as the source**, not comix.to (unofficial), in the pictures and the video. The text can still list comix.to.

## 4. The new README (about 600–800 words)
1. **The top stays:** logo, "Turn any manga into phone-sized panels.", the two download buttons. **Add 2–3 badges** under them (latest release, total downloads, Mac + Windows).
2. **One hero picture:** a full page next to its panels in a phone frame.
3. **What it does:** 6 rows, each one line and one before / after picture:
   - **Download:** the Download tab with Slam Dunk's chapter list.
   - **Translate:** a Japanese page next to the same page in English.
   - **Split into panels:** a page and its panels in reading order.
   - **Upscale:** a zoomed crop, before and after.
   - **Videos:** a 9:16 frame, or a short GIF.
   - **Pipeline ("click once"):** the Pipeline tab with every step ticked.
4. **Install:** Mac and Windows, 3 short steps each, plus one line linking to [DEVELOPING.md](../DEVELOPING.md) to run from source. Windows' GPU PyTorch question (today a long step 4) moves to the guide.
5. **Good to know**, 3–4 lines:
   - free for personal use;
   - the GPU in one line;
   - a link to the guide;
   - a disclaimer: *"Panelyze isn't affiliated with MangaDex or any site it downloads from. Download only what you're allowed to."*
6. **Problems, license, thanks:** kept short.
   - **There's no `LICENSE` file yet** (spec 45 A adds one), so today's License section only covers FFmpeg. ❓ **Decision for the user:** which license for Panelyze's own code. Until there is one, the README only lists the model licenses and FFmpeg.

**Everything else moves (not deleted)** into a new `docs/GUIDE.md`, linked from the README: Tested on, GPUs, long paths, logs, shortcuts, translator choices, reading direction, .cbz files, Stop / resume. Where a setting has a "?" picture from [spec 51](51-setting-help-dialogs.md), the guide reuses that picture instead of making a new one.

## 5. Pictures
- **Every picture is the real app's output:**
  - made from source into `~/Documents/Panelyze/54-simpler-readme-and-demo-video/`;
  - the chapters used are added to `benchmarks/test-chapters.md`.
- **Stored in the repo as WebP** (about 80 quality) in `assets/readme/`, instead of GitHub attachments, so they're updated with the code. (Rule 11's `benchmarks/images/<topic>/` is for a spec's before / after comparisons; README pictures go here.)
- **Each one checked by eye** (rule 11).
- **Screenshots are of the current app,** with every tab showing.

## 6. The demo video (planned)
- **The same chapters and shots as the README,** in the order of the "click once" story:
  1. paste the MangaDex link and pick chapters;
  2. the Pipeline running;
  3. the panels on a phone;
  4. the upscale before / after;
  5. the made video;
  6. a short cut to Translate on the imported Japanese chapter.
- **Length and platform:** to decide (e.g. 60–90 s for YouTube, plus a 9:16 cut).
- **How it gets into the README:** an mp4 saved in the repo only shows as a link. To play on the page, drag the mp4 into GitHub's editor (a `user-attachments` link, like Upscayl's demo), which caps the file size, so keep it short and compressed; or a thumbnail linking to YouTube for a longer cut. ❓ **Decision for the user:** which one. Until it's recorded, the README has a `<!-- demo video -->` placeholder under the hero picture.
- **Maybe also a 5–10 s clip** (GIF or mp4) of one page splitting into its panels, for the hero spot.
- **The disclaimer** goes in the video's description.

## 7. Steps
- [x] Spec 32 merged to `main` (2026-12-08).
- [ ] Decide the license (§4.6) and how the video is hosted (§6).
- [ ] Download a late English Slam Dunk chapter (and a color opener) from MangaDex; get a Japanese chapter to import.
- [ ] Run the Pipeline on it. Make the pictures and screenshots, check each by eye, and save them in `assets/readme/`.
- [ ] Rewrite the README (§4); move the rest into `docs/GUIDE.md`, and fix links to the moved sections (DEVELOPING.md, specs, the app's "?" help if any point at the README).
- [ ] Plan the demo video's shots (§6) and record it.
- [ ] Review (rule 10), then report.
