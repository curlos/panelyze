# Spec 49: Every panel and every line shown exactly once

Written 2026-11-30 on the Windows PC, from the user's report on Shachou to Sake to Hoshi. Planning only: no app code was changed. Takes over part A of [spec 35](35-panels-without-repeats-and-closer-shots.md) ("every text box in exactly one panel"); the user doesn't plan to build 35 itself.

**Built together with [spec 28](28-floating-bubbles-join-panel.md) and spec 35 part C in the `49-28-35c-panels-and-bubbles/` worktree (2026-12-01):** one plan, one review, one merge. Order: 28's model step first (add the speaker parts, check panels are unchanged), then 49, then the rest of 28, then 35 part C. 28's speaker links can help decide which panel a line belongs to (steps 3–4).

## Before and after

**Shachou ch. 1 page 4:** Magi left out the boss's panel and the building (2 lines in no image). Both are back.

![Shachou ch. 1 page 4, before and after](../benchmarks/images/lost-panels/1-shachou-ch1-page4-boss-back.webp)

**Trigun ch. 2 page 21:** 2 lines of the small bottom-right panel were in no image (red). They are now in their own image (2).

![Trigun ch. 2 page 21, before and after](../benchmarks/images/lost-panels/2-trigun-page21-lost-lines.webp)

**"Show full characters", Kamisama Hajimemashita ch. 2 page 18:** off, the girl with the briefcase is cut between images 3 and 5. On, image 3 shows her whole, and image 5 stops before her.

![Kamisama Hajimemashita ch. 2 page 18, setting off and on](../benchmarks/images/lost-panels/3-kamisama-page18-full-characters.webp)

**"Show full characters", Shachou ch. 40 page 17:** off, the two people standing on the right are cut into 3 rows. On, image 3 is the woman whole and image 4 the man whole, but image 2 (the pair down to the waist) and some bubbles (purple) are shown twice: the side effect the setting's help warns about.

![Shachou ch. 40 page 17, setting off and on](../benchmarks/images/lost-panels/8-shachou-ch40-page17-full-characters.webp)

**"Skip text outside panels", Tonikaku Kawaii ch. 2 page 2:** off, the Japanese note down the right margin is its own image (1). On, it's left out, and the 5 panels are the same.

![Tonikaku Kawaii ch. 2 page 2, setting off and on](../benchmarks/images/lost-panels/7-tonikaku-ch2-page2-margin-note-skipped.webp)

**"Show full characters" shows each character whole as Magi boxed her, and Magi sometimes boxes only part of a person** (left: the images with the setting on; right: Magi's character boxes in orange). Girls' Last Tour ch. 2 page 13: the sleeping girl is two boxes, her top half (image 1) and her legs (image 4).

![Girls' Last Tour page 13, Magi's two boxes for one girl](../benchmarks/images/lost-panels/4-magi-box-girls-last-tour-page13.webp)

Hunter x Hunter ch. 3 page 9: Magi's box for the man in panel 2 stops above the bottom of his shoe.

![Hunter x Hunter page 9, Magi's box stops above his shoe](../benchmarks/images/lost-panels/5-magi-box-hunter-x-hunter-page9.webp)

Chainsaw Man ch. 3 page 3: Makima has a box to her knees (image 3) and a whole one, shown in the big image 4.

![Chainsaw Man page 3, Makima's two boxes](../benchmarks/images/lost-panels/6-magi-box-chainsaw-man-page3.webp)

## 1. Summary
Shachou's artist often draws characters across panel borders (ch. 1 and 3; Kishimoto across two panels in ch. 40 and 41). On those pages Pages to Panels can **lose a whole panel**, and the "Show full characters" setting "fixes" it by making another panel huge, which **cuts and repeats text**.

The goal: **every panel and every line of text in exactly one panel image.** Nothing lost, nothing cut, nothing shown twice.

**Shown twice on purpose (checked 2026-12-01):** some lines can't avoid 2 images: a bubble split between two panels is shown whole in the first and cut in the second (`get_grown_panels`), and an overlap in the middle of a panel can't be cut out of a rectangle (2d). The voice only skips a long repeat (3+ words or 15+ characters) from the image **just before** (`remove_lines_said_in_the_image_before`, `VideoCreatorFromImages.py`), when Images to Video reads the panels itself (the Pipeline's text file gives each line to one panel, so it never repeats). So a line may be in 2 images only if they're **next to each other in reading order**; the check (step 5) reports any other repeat.

## 2. What happens today (measured 2026-11-30, Shachou ch. 1 page 04, 1127×1600)
The page has 4 panels: the top row (2 panels: the office, and the building), the middle row (left: the office, right: **the boss grabbing the junior**, with "THEN STAY AT HOME!" and "IF YOU DON'T WANT TO BE HERE,"), and the bottom panel. The boss's body runs from the middle row down into the bottom panel.

**Magi finds the boss panel, then throws it away.** Its raw panel boxes, best score first:

| Score | Box | Covered by panels already kept | Result |
|---|---|---|---|
| 0.61 | [85, 93, 938, 453] (top row) | 0% | kept |
| 0.60 | [818, 99, 1032, 453] (the building) | 56% | **dropped** |
| 0.54 | [88, 992, 1019, 1505] (bottom) | 0% | kept |
| 0.36 | [87, 472, 526, 967] (middle left) | 0% | kept |
| 0.34 | [73, 470, 1031, 1504] (middle + bottom together) | 70% | dropped (correctly: a duplicate) |
| **0.32** | **[395, 472, 1033, 1511] (the boss panel, down to her feet)** | **58%** | **dropped** |

The filter is Magi's own `_get_indices_of_panels_to_keep` (`magi_model/processing_magiv2.py:95`): a box more than **50% covered** by the boxes already kept is skipped. It assumes panels are rectangles that barely overlap; a character drawn across two panels breaks that. It runs before our code, so `remove_junk_panels` never sees it (no "Left out … panels" in the log).

**What the user gets** (text boxes per panel image):

| Setting | Panels | Text |
|---|---|---|
| Off (default) | 3: top row, middle left, bottom | **2 lines lost**: "THEN STAY AT HOME!" and "IF YOU DON'T WANT TO BE HERE," are in no image (a video skips them) |
| "Show full characters" on | 3: the bottom panel grows up to y = 510 to fit the boss's body, taking in the whole middle row | **2 lines cut** at the new top edge ("THEN STAY AT HOME!" 88% inside, "IF YOU…" 95%), **3 lines twice** ("EEEK!", "…", "FWIP…") and 2 mostly twice ("SHE'S GOT SOME GUTS…" 96%, "SHE'S GONE BERSERK…" 89%) |

Why the text gets cut with the setting on: `get_grown_panels` (`magi.py:392`) grows panels for **text first, then characters**, so a character growth can stop just short of a bubble, and nothing checks the text again afterwards.

The building panel (0.60, dropped) loses no text; it half shows inside the top-row image because that box reaches into it.

## 3. Recommended approach
All the coordinates are already there: every candidate panel box with its score, every text box, every character box (`find_panels`, `magi.py:1117`, does one detection pass for all of them).

| Step | What | On page 04 |
|---|---|---|
| **1. Find lost lines** | After Magi's filter, the text boxes that are in no kept panel (less than half inside any) | The boss's 2 lines |
| **2. Bring their panel back** | Among the dropped boxes scoring ≥ `PANEL_DETECTION_THRESHOLD` (0.2) that hold a lost line, keep the one **least covered by the kept panels** (then the higher score). Real duplicates hold no lost text, so they stay out. Use our own copy of the filter (or a step right after it) rather than editing `magi_model/`, which is Magi's code | The 0.32 box comes back (58% covered), not the 0.34 one (70%) |
| **3. Don't take another panel's text** | A brought-back box is trimmed so it holds no text that's already in a kept panel (move the edge that's past it: here the bottom edge goes up above "BOSS!" at y ≈ 1061) | The boss panel shows her and her 2 lines; "BOSS!" and "BAM!" stay in the bottom panel |
| **4. Growing never cuts text** | In `get_grown_panels`, when a panel grows for a **character**: if its new edge cuts text, grow to fit that text whole too. With the setting **off** (growth within the limit), a growth that newly covers any part of a text box that belongs to **another** panel (cut **or whole**) isn't made. With it **on**, it is: the whole character is shown even if another panel's lines are shown again (the user's call, 2026-12-02: blocking it made "on" change only 1 page in 136) | No more cut lines; with the setting on, lines may repeat to show a whole character |
| **5. A check after every chapter** | On the **final** panels (after `split_tall_panel` and `remove_junk_panels` in `get_panels_using_local_cpu`), count **dialogue** text boxes (spec 28's `is_this_text_a_dialogue`, so sound effects don't fill the Log) in no panel image, cut, or in 2 images not next to each other; print it to the Log ("page 4: 2 lines in no panel") when it's not 0 | Problems show up in the Log instead of silently |

**Also bring back panels with no lost text (the user's call, 2026-11-30): every panel must be seen, not only read.** The building panel (top right) loses no text but must still be shown whole. After steps 1–3:

| Step | What | On page 04 |
|---|---|---|
| **2b. Find lost art** | A dropped box scoring ≥ 0.2 whose area is partly in **no** output image (more than a set share, e.g. 20%; tune on the test pages) | The building: x 975–1032 of it is in no image (~27%) |
| **2c. Not a duplicate** | Skip a box that mostly **covers 2 or more kept panels** (it's their union, like the 0.34 middle + bottom box), or that is mostly one kept panel (a bigger copy of it). A small kept panel inside it (an inset) doesn't count | The 0.34 box is skipped; the building is kept |
| **2d. Clean edges** | Where a kept panel's box reaches into the brought-back one (the top-row box runs to x = 975 over the building, whose border is at ≈ 818), move that edge back to the brought-back panel's edge (or the brought-back panel's edge, whichever keeps more of its panel), unless that cuts dialogue or leaves less than half of the panel; otherwise leave the overlap. Character heads aren't checked: the growth for characters afterwards (step 4) fits them again where it can | The top-row image ends at the building's border; the building is its own image |

**Be safe:** a wrong box brought back shows art twice, which is better than losing art, but it should be rare. Each brought-back panel is printed in the Log ("page 4: brought back 2 panels Magi left out"), so the test runs show every one of them, and the before/after script (section 5) counts them per chapter.

**"Show full characters" stays (the user's call, 2026-11-30):** sometimes every bubble is shown but a character's head is cut, and the setting fixes that. With the boss panel back, her body belongs to her own panel, so the bottom panel shouldn't need to swallow the middle row anymore; check on the test pages that the setting never cuts text (step 4). It may repeat lines: that's its point (2026-12-02).

**Judged by eye (the user's call, 2026-12-01):** the rules above are a starting point; the user decides from the images. Their aim: every panel shows up **whole once**, and where two panels overlap, the overlapping part is cut from whichever image it fits worse in (not always the brought-back one), since it was already seen. A part in the middle of a panel can't be cut out of a rectangle, so it may show twice. After the build, give the user **before/after comparison images** of every changed page (page 04, the pages below, ch. 3, 40, 41), with the setting off and on; they'll prompt further from those. Also test:
- Ch. 2 page 1: the boss runs from the top panel down the middle one. With the setting on, the top panel takes the middle row's bubbles whole, never cut.
- Ch. 40 page 1: Kishimoto's legs run into the bottom panel. With the setting on, the top panel shows them, with "OH, KISHIMOTO-KUN" whole.
- **Later idea (the user's, 2026-12-02):** with the setting on, blank out a bubble in an image when it was already shown in an earlier one, so the character is whole and nothing repeats (spec 35's "paint over" alternative). Its own spec.

**Nothing left out (the user's call, 2026-12-03): 0 lost panels, lines and characters, even if something then shows twice.** On 22 chapters of 17 series (576 pages), steps 1–5 still left 7 dialogue lines and 12 characters in no image: panels Magi saw with a score under 0.2 (Kingdom ch. 827 p. 14's "WHAT?!"), text printed in the gap between panels (Gachiakuta ch. 174 p. 12), and thin or inset panels Magi never boxed alone (One Piece ch. 567 p. 11, Hunter x Hunter ch. 3 p. 16, Kimi ni Todoke ch. 2 p. 19 and 27). So, as the very last step (on the final panels, before the Log check), for each dialogue line not whole in any image and each character the images together show less than half of (ignoring specks smaller than `LOST_CHARACTER_MIN_SIZE`), lines first and then characters, each in the order Magi found them:

| Step | What | Fixes |
|---|---|---|
| **6a. A box Magi barely saw** | The smallest panel box Magi scored at least `LOST_PANEL_MIN_SCORE` (0.1) that holds it (a line whole, a character at least half), cuts no line and is mostly not in any image yet. It's added as an image | Kingdom p. 14 (0.13, exactly the small panel) |
| **6b. Grow an image** | Else an image grows to hold it whole: the images are tried nearest first, and the first whose growth takes at most `PANEL_GROWTH_LIMIT` of every other image and cuts no dialogue grows (the user's call, 2026-12-03: trying only the nearest gave text-only images where the next panel could hold the line) | Gachiakuta p. 12, Fullmetal Alchemist ch. 2 p. 25, Skip Beat ch. 2 p. 27, Kimi p. 41 |
| **6c. Its own image** | Else it gets its own image: the line (with room for its bubble) or the character | Skip Beat ch. 2 p. 27, One Piece p. 11 |

A character drawn across panels, like someone standing across every row (Shachou ch. 40 p. 17, Hunter x Hunter ch. 3 p. 10), is already shown in pieces, so it isn't added again: a first try that counted only the single image holding most of it added tall images repeating half the page there (the review, 2026-12-03). Showing it whole is "Show full characters". Boxes count only inside the page, as the images are cut. A new image goes in reading order among the others, which keep their order. The Log names each page ("page 14: showed 1 line and 1 character that were in no panel"). A page where Magi found no panel at all but has lines or characters (a cover, an afterword) is shown whole, not as one small image per line (the review, 2026-12-03). Webtoons keep their own safety net (`get_webtoon_safety_net`), and the Log check (step 5) skips them: a webtoon window doesn't say which text is dialogue, so spec 28's joins are measured with the check script instead. Only dialogue counts as a line, as in step 5: a sound effect or a caption in the page margin isn't added.

**Drawing in no image (the user's call, 2026-12-03).** Then each box Magi barely saw as a panel (score at least 0.1) is checked for drawing no image shows (`get_drawing_in_no_image`): at least `LOST_DRAWING_MIN_SHARE` (10%) of the box in no image, and at least `LOST_DRAWING_MIN_DETAIL` (10%) of that part drawing. "Drawing" is our own test, not Magi's (`get_detail`): a pixel much lighter or darker than the one beside it (ink lines, text, screentone), so blank paper and any flat color (a black page around flashback panels) count as empty. Slivers thinner than `LOST_DRAWING_MIN_THICKNESS` (1% of the page's width) don't count: they're a panel's border just past an image's edge (Hunter x Hunter ch. 3 p. 16 got a repeat of Leorio's strip without this). Only the box around the missing drawing is shown, not Magi's whole box, which often spans several panels (Ashita no Joe ch. 2 p. 14's "HYAAH!!" panel and Kamisama Hajimemashita ch. 2 p. 18's face were lost because Magi's only boxes there held other panels' lines). It's shown as in 6b, but an image may grow by at most `LOST_DRAWING_MAX_GROWTH` (50%) of its own size for it: anything bigger is likely a separate panel. Or else it's its own image, widened to hold any text it would cut (Shimeji Simulation ch. 2 p. 10's credits), unless that image would show a line again that's already shown (Horimiya ch. 2 p. 11 repeated 3 lines without this). In 6b and here, an image may grow over a line it already cut (Skip Beat! ch. 2 p. 1 and Kamisama p. 16 got tiny images of their own without this); only a line it would newly cut stops it. On the 22 chapters, the parts no image showed were 21–32% drawing where art was really missing (Fullmetal Alchemist ch. 2 p. 18, the bottom of a tall panel where the art fades; Kimi p. 41, hair at the page's edge) and 0–2.6% in blank margins, gutters and black bars. Lines Magi never found can't be checked: with the line hidden from Magi's results, panels with a character or drawing in them are still caught (Kingdom p. 14 by the soldier), but text alone in a gap isn't (Gachiakuta p. 12's caption).

**After the user's review of the 28 new series (2026-12-03).**
- **Magi sees the page in gray** (`get_gray_page`), the way its own README opens pages: color pages scored lower (One Piece p. 10's strip: 0.1 in color, 0.26 in gray). Images are still cut from the color page. On the black-and-white chapters it changes nothing; on color ones it moves edges a little.
- **Any part of a character in no image is shown**, feet too: each character's box is checked for drawing in no image like a box Magi barely saw, with a smaller share (`LOST_CHARACTER_DRAWING_MIN_SHARE`, 2%), as a character's box is tight around it (Kamisama p. 18's girl lost her mouth and chin, 5% of her box; Ouran ch. 2 p. 33's boy his mouth and neck). Our test can't tell a face from a shoe or a background; Magi's character boxes are what tell it where characters are. Background outside every box isn't checked (Holyland p. 10's window: the user's call, it doesn't matter).
- **A box Magi barely saw that cuts a line is widened to hold it** before 6a checks it, and a box Magi left out that's around several kept panels and mostly inside them (`LOST_LINE_BOX_MAX_COVERED`, 75%) no longer comes back for a lost line (Trigun ch. 2 p. 21: Magi's box around the big panel and the top right one, 92% inside them, came back instead of the small bottom-right panel, which cut a bubble by a few pixels). A box mostly in no panel still does (Ouran p. 33: 53%; Shachou ch. 1 p. 4's boss: 58%).
- **Titles are shown.** Text in no image right above an image (within `TITLE_MAX_GAP`, 5% of the page's height, over the image's width) makes that image grow to hold it: Tomo-chan's strip titles, Death Fate's "page 2 Power". Magi was trained to call titles and page numbers not dialogue (the Magi v2 paper), so they were shown only where it got that wrong. Side notes and page numbers aren't above an image.
- **New setting, "Skip text outside panels, except titles (for series with notes in the margins)"**, off by default. In some series the side margins are full of notes and blurbs Magi boxes as panels (Tonikaku Kawaii's, 5% of the page wide; Yotsuba to!'s, 6-7%). With it on, an image narrower than `SIDE_TEXT_MAX_WIDTH` (10% of the page), mostly left or right of the wider images, is dropped, and a lost line or drawing there isn't shown. A bubble between or beside panels still is (Kamisama ch. 2: nothing changed), and so is a title. A character or drawing in the side margin isn't shown either. The risk: a real panel narrower than 10% of the page at its side is dropped too; the setting is off by default, for series where that doesn't happen. Magi's speaker and tail links can't tell the two apart: it gives almost every line a speaker, titles too, and most lost bubbles have no tail.
- **"Show full characters" works at the end now, on manga pages** (webtoon windows still grow as before). Panels grow for characters only within the limit, as with it off. Then each character not whole in one image makes the nearest image grow if that takes little of the others, or else gets an image of its own (wide enough for any text it cuts) in reading order, replacing any image almost all inside it. The images beside hers are trimmed so they don't show her again, moved back out past any text or other character the trim would cut, and only when what they lose is mostly (`TRIM_MIN_INSIDE`, 80%) in her image and every text and character in it is whole in hers (`get_trimmed_off`). An image almost all inside hers is dropped on the same terms. Kamisama p. 18: the girl with the briefcase is image 3, whole, and the bottom image stops past the kids. Before, the bottom image grew over half the page. With it on, lines shown in two images apart went from 127 to 53 on the chapters tested at the time (an earlier run, before the last changes). A character even a little outside every image (Holyland p. 2's man in the hat: 6%, his foot in the panel below) still gets a tall image of her own, read before the 7-Eleven panel. A rule giving one only when more than 15% of her is outside was tried (13 pages on the 60 chapters, tidier) and dropped: with the setting on, every character is shown whole, feet and hands too; cutting a little off is what turning it off is for (the user's call). When a character runs across a panel border (Oshi no Ko ch. 3 p. 17), she still gets a tall extra image (the user's call: Oshi no Ko's is fine). "Whole" means whole as Magi boxed her, and Magi sometimes boxes part of a person (checked 2026-12-03): Girls' Last Tour p. 13's sleeping girl is two boxes (top half, legs), each shown whole in its own image; Hunter x Hunter ch. 3 p. 9's box stops above his shoe; Chainsaw Man ch. 3 p. 3's Makima has a box to her knees (image 3) and a whole one (shown in image 4). Joining stacked boxes or adding room below the feet was considered and left out (the user's call): both guess at the art and make bigger images and more repeats.
- Not changed: images that are mostly inside other images (Kamisama p. 16's top strip). About 50 pages have one, most of them a close-up drawn inside a bigger panel, so dropping them would lose more than it saves.
- Ideas for later (the user's): cutting one of Magi's panels by who's in it (Skip Beat! p. 4: him smoking, her reply, his face with his bubbles), closer to spec 28; and a panel Magi never boxed being read first (Holyland p. 2's building).

Rejected: lowering the 50% overlap rule for everything (brings back the real duplicates, like the 0.34 middle + bottom box); raising "Show full characters" growth (that's what cuts and repeats text now).

## 4. Files to change
| File | Change |
|---|---|
| `magi.py` | `find_panels`: steps 1–3 (and 2b–2d) in a plain function `bring_back_lost_panels(...)` called after `_get_indices_of_panels_to_keep` (needs the dropped boxes and scores, which are already in `boxes` / `batch_scores`), so the fixed-box tests need no model. `get_grown_panels`: step 4. `get_text_problems(panels, texts)` for step 5 (also used by the tests and the check script), with `report_text_problems` called in `get_panels_using_local_cpu`. **Off for webtoons:** `find_webtoon_panels` calls `find_panels` for each window, where text in the gaps is normal (spec 28's job), so it passes a flag that skips steps 1–3 |
| `tests/test_panel_growth.py` (or a new `tests/test_lost_panels.py`) | Page 04's boxes as a fixed test (the table in section 2, no model needed): the boss panel comes back, every text box in exactly one panel, with the setting on and off. Existing growth tests still pass |
| `benchmarks/test-chapters.md` | The test chapters below |
| `gui_classes/SettingHelp.py` (new), `WrappingCheckbox.py`, `assets/help/`, `build_mac_app.sh` | A "?" after the harder settings ("Show full characters", "Skip text outside panels", "Split very tall panels", "Split into panels again", and Images to Video's "Highlight Text Boxes") opens a dialog with a picture of a real page, off and on, and a few plain lines (the user's call, 2026-12-03: hard to understand from the label alone). Each picture is about 70–300 KB, bundled in the Mac app. This grew into its own spec: [spec 51](51-setting-help-dialogs.md). |

## 5. Steps
- [x] 1. Download Shachou to Sake to Hoshi ch. 1, 2, 3, 40 and 41 into the spec's folder; add them to `benchmarks/test-chapters.md`.
- [x] 2. A script (from the one used for section 2) that runs `find_panels` on a chapter with the setting off and on and prints, per page, lost / cut / twice text boxes. Run it before any change: the "before" numbers.
- [x] 3. Steps 1–3 (bring back the lost panel, trimmed); fixed-box tests.
- [x] 3b. Steps 2b–2d (bring back panels with lost art, not duplicates; clean edges); fixed-box tests with page 04's building.
- [x] 4. Step 4 (growing never cuts text; with the setting off, never takes another panel's text); tests.
- [x] 5. Step 5 (the Log line).
- [x] 6. Run the script again on all 5 chapters, with the setting off and on: lost and cut text 0, twice only in images next to each other, every brought-back panel listed. Look at the changed pages' images by eye (page 04 with the boss and the building, ch. 3, Kishimoto in ch. 40/41).
- [x] 7. One other series as a check that nothing got worse (e.g. One Piece ch. 567 from spec 13's tests): the panel count shouldn't change on normal pages.
- [x] 8. Tests (`-m "not e2e"`, then `-m e2e`).
- [x] 9. Step 6 ("Nothing left out"): `show_lost_content` with fixed-box tests (6a, 6b, 6c, a speck ignored, reading order).
- [x] 10. Run the 22 chapters again: 0 lost lines and characters with the setting off and on; count the images added. Before/after images of every page that changed.
- [x] 11. Tests (`-m "not e2e"`, then `-m e2e`).
- [x] 12. Drawing in no image, and growing the nearest image that can (not only the nearest): fixed-box tests; run the 22 chapters and 28 more series again; before/after images of every page that changed.
- [x] 13. Tests (`-m "not e2e"`, then `-m e2e`). The comix.to download test fails: the site didn't give the chapter.
- [x] 14. The user's review: gray pages for Magi, any part of a character in no image, widened boxes and boxes around kept panels, titles, "Skip text outside panels", "Show full characters" at the end. Fixed-box tests; run every chapter again; before/after images of every page that changed.

## 6. Size, value, risks, open questions
| | |
|---|---|
| Size | Medium: ~100–150 lines in `magi.py` + tests and the check script |
| Value | High: lost dialogue is the worst Pages to Panels mistake (the reader and the voice miss lines). Pages like this are common in Shachou and in any manga with characters over panel borders |
| Risks | A wrong box brought back (a duplicate) shows art twice: step 2c skips boxes that are just several kept panels together, and every brought-back panel is in the Log. Trimming (steps 3 and 2d) can cut a character a little; text matters most, then whole panels |
| Decided (2026-11-30) | "Show full characters" stays. Panels are brought back for lost art too, not only lost text |
| Decided on the test pages (2026-12-01) | **30%** of a box in no image before it's brought back (`LOST_ART_MIN_SHARE`): real panels Magi left out had 40–49% (the building, One Piece ch. 567 page 14's middle panel, a strip of background in Shachou ch. 2 page 19); a strip along the top of a panel already kept (ch. 3 page 21) had 26% and split that panel in two at 20%. Trims (steps 3 and 2d) only count **dialogue** (a sign like "Izutsu Printing" is art and can be cut), and a trim never leaves less than half of a panel. |
| Still open | Shachou ch. 1 page 6: Magi's own box for the tall man covers the whole small panel at the bottom left, so its 4 lines are in images 2 and 4 (there before this spec too; trimming panels Magi kept is spec 35 part A's idea) |
