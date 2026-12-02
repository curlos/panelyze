# Spec 49: Every panel and every line shown exactly once

Written 2026-11-30 on the Windows PC, from the user's report on Shachou to Sake to Hoshi. Planning only: no app code was changed. Takes over part A of [spec 35](35-panels-without-repeats-and-closer-shots.md) ("every text box in exactly one panel"); the user doesn't plan to build 35 itself.

**Built together with [spec 28](28-floating-bubbles-join-panel.md) and spec 35 part C in the `49-28-35c-panels-and-bubbles/` worktree (2026-12-01):** one plan, one review, one merge. Order: 28's model step first (add the speaker parts, check panels are unchanged), then 49, then the rest of 28, then 35 part C. 28's speaker links can help decide which panel a line belongs to (steps 3–4).

## 1. Summary
Shachou's artist often draws characters across panel borders (ch. 1 and 3; Kishimoto across two panels in ch. 40 and 41). On those pages Pages to Panels can **lose a whole panel**, and the "Show full characters" setting "fixes" it by making another panel huge, which **cuts and repeats text**.

The goal: **every panel and every line of text in exactly one panel image.** Nothing lost, nothing cut, nothing shown twice.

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
| **4. Growing never cuts text** | In `get_grown_panels`, after a panel grows for a **character**: if its new edge cuts a text box, grow to fit that text too if it's this panel's own, or don't make that growth if the text belongs to another panel (would show twice) | With "Show full characters" on, no more cut or repeated lines |
| **5. A check after every chapter** | Count text boxes in no panel image and in 2+; print it to the Log ("page 4: 2 lines in no panel") when it's not 0 | Problems show up in the Log instead of silently |

**Also bring back panels with no lost text (the user's call, 2026-11-30): every panel must be seen, not only read.** The building panel (top right) loses no text but must still be shown whole. After steps 1–3:

| Step | What | On page 04 |
|---|---|---|
| **2b. Find lost art** | A dropped box scoring ≥ 0.2 whose area is partly in **no** output image (more than a set share, e.g. 20%; tune on the test pages) | The building: x 975–1032 of it is in no image (~27%) |
| **2c. Not a duplicate** | Skip a box that mostly **covers 2 or more kept panels** (it's their union, like the 0.34 middle + bottom box), and boxes already shown elsewhere | The 0.34 box is skipped; the building is kept |
| **2d. Clean edges** | Where a kept panel's box reaches into the brought-back one (the top-row box runs to x = 975 over the building, whose border is at ≈ 818), move that edge back to the brought-back panel's edge, unless that cuts text or a character's head; otherwise leave the overlap | The top-row image ends at the building's border; the building is its own image |

**Be safe:** a wrong box brought back shows art twice, which is better than losing art, but it should be rare. Each brought-back panel is printed in the Log ("page 4: brought back 2 panels Magi left out"), so the test runs show every one of them, and the before/after script (section 5) counts them per chapter.

**"Show full characters" stays (the user's call, 2026-11-30):** sometimes every bubble is shown but a character's head is cut, and the setting fixes that. With the boss panel back, her body belongs to her own panel, so the bottom panel shouldn't need to swallow the middle row anymore; check on the test pages that the setting now grows panels only a little and never cuts or repeats text (step 4).

**Judged by eye (the user's call, 2026-12-01):** the rules above are a starting point; the user decides from the images. Their aim: every panel shows up **whole once**, and where two panels overlap, the overlapping part is cut from whichever image it fits worse in (not always the brought-back one), since it was already seen. A part in the middle of a panel can't be cut out of a rectangle, so it may show twice. After the build, give the user **before/after comparison images** of every changed page (page 04, the pages below, ch. 3, 40, 41), with the setting off and on; they'll prompt further from those. Also test:
- Ch. 2 page 1: the boss runs from the top panel down the middle one. With the setting on, the top panel shouldn't swallow the middle row's bubbles whole (step 4 as written only catches text that's **cut**, not text taken in whole).
- Ch. 40 page 1: Kishimoto's legs run into the bottom panel. With the setting on, the top panel shouldn't swallow the bottom panel and "OH, KISHIMOTO-KUN".

Rejected: lowering the 50% overlap rule for everything (brings back the real duplicates, like the 0.34 middle + bottom box); raising "Show full characters" growth (that's what cuts and repeats text now).

## 4. Files to change
| File | Change |
|---|---|
| `magi.py` | `find_panels`: steps 1–3 after `_get_indices_of_panels_to_keep` (needs the dropped boxes and scores, which are already in `boxes` / `batch_scores`). `get_grown_panels`: step 4. A `count_text_per_panel(panels, texts)` helper for step 5, also used by the tests. The webtoon path (`find_webtoon_panels`) only if the test pages show the same problem there |
| `tests/test_panel_growth.py` (or a new `tests/test_lost_panels.py`) | Page 04's boxes as a fixed test (the table in section 2, no model needed): the boss panel comes back, every text box in exactly one panel, with the setting on and off. Existing growth tests still pass |
| `benchmarks/test-chapters.md` | The test chapters below |

## 5. Steps
- [ ] 1. Download Shachou to Sake to Hoshi ch. 1, 2, 3, 40 and 41 into the spec's folder; add them to `benchmarks/test-chapters.md`.
- [ ] 2. A script (from the one used for section 2) that runs `find_panels` on a chapter with the setting off and on and prints, per page, lost / cut / twice text boxes. Run it before any change: the "before" numbers.
- [ ] 3. Steps 1–3 (bring back the lost panel, trimmed); fixed-box tests.
- [ ] 3b. Steps 2b–2d (bring back panels with lost art, not duplicates; clean edges); fixed-box tests with page 04's building.
- [ ] 4. Step 4 (growing never cuts or repeats text); tests.
- [ ] 5. Step 5 (the Log line).
- [ ] 6. Run the script again on all 4 chapters, with the setting off and on: lost and cut text 0, twice 0 or explained, every brought-back panel listed. Look at the changed pages' images by eye (page 04 with the boss and the building, ch. 3, Kishimoto in ch. 40/41).
- [ ] 7. One other series as a check that nothing got worse (e.g. One Piece ch. 567 from spec 13's tests): the panel count shouldn't change on normal pages.
- [ ] 8. Tests (`-m "not e2e"`, then `-m e2e`).

## 6. Size, value, risks, open questions
| | |
|---|---|
| Size | Medium: ~100–150 lines in `magi.py` + tests and the check script |
| Value | High: lost dialogue is the worst Pages to Panels mistake (the reader and the voice miss lines). Pages like this are common in Shachou and in any manga with characters over panel borders |
| Risks | A wrong box brought back (a duplicate) shows art twice: step 2c skips boxes that are just several kept panels together, and every brought-back panel is in the Log. Trimming (steps 3 and 2d) can cut a character a little; text matters most, then whole panels |
| Decided (2026-11-30) | "Show full characters" stays. Panels are brought back for lost art too, not only lost text |
| Open questions | The share of a box that must be in no image before it's brought back (20%?): tune on the test pages |
