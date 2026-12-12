# Spec 64: Hide repeated text, show characters whole, keep bubbles with their speaker

Written 2026-12-10 and built 2026-12-11 on the Windows PC. It started as "hide repeated text"; after looking at the pictures, the user widened it to three settings of Pages to Panels. Follows [spec 49](49-every-panel-and-line-once.md) ("every panel and line shown once") and [spec 28](28-floating-bubbles-join-panel.md) (the same speaker idea for webtoons, always on there).

| Setting | Default | What it does |
|---|---|---|
| **Hide repeated text** | on | A line shown in several images is read once; its letters are erased everywhere else |
| **Keep speech bubbles with their speaker** (new) | on | The panel of whoever says a line grows to hold its bubble, for manga and comics |
| **Show full characters** (changed, now on by default) | on | A character cut across panels is shown whole: a panel grows, or they get an extra image |

With all three off, the panels are exactly `main`'s.

## Before and after

**One Piece Vol. 24 Ch. 225 page 8:** Nami's "…What did you just say!?" was read over Luffy's hand, then again cut off. Now it's read once, with her.

![One Piece ch. 225 page 8 before and after](../benchmarks/images/hidden-text/5-one-piece-ch225-page8-line-with-its-speaker.webp)

**Kamisama Hajimemashita Ch. 2 page 19, "Show full characters" off and on:** her head's panel grows to show all of her. No extra image repeats her.

![Kamisama ch. 2 page 19, setting off and on](../benchmarks/images/hidden-text/6-kamisama-ch2-page19-panel-grows.webp)

**Shachou to Sake to Hoshi Vol. 3 Ch. 17 page 00, image 2** (the woman's own image): the lines of images 1, 3 and 4 are emptied in it.

![Shachou Vol. 3 Ch. 17 page 00, image 2 before and after](../benchmarks/images/hidden-text/1-shachou-ch17-page00-full-character.webp)

**Page 13, image 2:** her captions stay in the panels they belong to and are emptied in her image.

![Shachou Vol. 3 Ch. 17 page 13, image 2 before and after](../benchmarks/images/hidden-text/2-shachou-ch17-page13-own-panel-keeps-its-lines.webp)

**Page 14, image 2** ("Show full characters" off): the next panel's bubble, cut at the right edge, is emptied.

![Shachou Vol. 3 Ch. 17 page 14, image 2 before and after](../benchmarks/images/hidden-text/3-shachou-ch17-page14-cut-bubble.webp)

**Fruits Basket ch. 2 page 15:** "NO PROBLEM! I'LL JUST…", cut at the bottom edge, is gone; it's read whole in the next image.

![Fruits Basket ch. 2 page 15 before and after](../benchmarks/images/hidden-text/4-fruits-basket-page15-cut-bubble.webp)

## 1. Why
- **Text read twice.** A panel is cut from the page as a rectangle, so it can show half of the next panel's bubble, or all of it. The reader's eye goes to the text, tries to finish the half-words, and reads the line again.
- **Lines read with the wrong character.** A bubble drawn over a panel's edge is often whole only in the panel next to its speaker's. On a full page its tail shows who's talking; one panel at a time, the reader takes whoever is shown.
- **"Show full characters" broke the reading order.** It grew panels over others and trimmed them, so lines left their own panel (Shachou Ch. 17 page 00: "WELL, I'M PLEASED…" was read in the woman's image). It moved 37 lines in 6 chapters.

## 2. What (`panelyze/magi.py`)
**Hide repeated text**
- Each dialogue line stays in **the first image, in reading order, that shows it whole** (at least 95%: `get_text_home`). A character's own image only keeps it if no panel does. "The smallest image" came first, but it made 10 lines in 7 chapters be read too late (Ouran ch. 2 page 34).
- In every other image it reaches into, cut or whole, its letters are erased and the bubble stays, empty (`get_hidden_texts`, `get_page_with_texts_blanked`). This reuses Translate's text erasing: the bubble's own paper color, or a caption's flat color.
- Never erased: a line no image shows whole; text on the art (LaMa would make up art, and it's slow); sound effects and signs; a line overlapping one the image keeps (Magi can find the same words in a short box and a longer one, and erasing one erases both); and erasing that reaches further than half the line's size past it is undone (a light screentone taken for a bubble).
- Faded and blurred letters were tried too: faded ones are still read twice, and blurred ones look censored (the user's call: empty).

**Keep speech bubbles with their speaker**
- When the panel that holds both the speaker and the bubble's tail (Magi's guesses) cuts the text, it grows to hold it, with 12 pixels of space, or none if there's no room. "Hide repeated text" then keeps the line there (`speaker_lines`, from `show_lost_content`).
- Nothing happens if the line is already whole in a panel with its speaker, or if growing would take more than `PANEL_GROWTH_LIMIT` of another panel, cut another line or move one to another image.
- Off: the line is read in the first panel that shows it whole.

**Show full characters** (on by default: the user's call, "I need at least one image showing the full body")
- Each character not whole in one image is shown whole, with as few repeated images as possible (the user: "no near-copies"). In turn:
  1. A panel holding at least 90% of them, only cut at its edge, grows to show them whole (Holyland ch. 2 pages 14 and 18: the tops of heads).
  2. Else, a panel their own image would mostly repeat (at least 70% of the image is in it) or would hold whole (at least 90% of the panel is in the image) grows instead, however much it takes of the others (Mieruko-chan ch. 39 page 34, Ouran ch. 2 page 50, Kamisama ch. 2 page 19).
  3. Else, an image mostly inside someone else's own image grows that one to hold both (Shachou ch. 1 page 5: two people side by side).
  4. Else they get an image of their own, flagged in `full_character_panels`.
- A panel grown for a character never changes where a line is read: every line is still read in the image it was read in before (`kept_lines`, from `show_lost_content`, see `get_line_panels`), and "Hide repeated text" empties its copy in the grown panel.
- Someone Magi found twice is shown once (the biggest box goes first), and a character's own image never grows to hold another panel.
- Webtoons are as before.

**The voice follows:** the Pipeline's text file puts each line in the image that keeps it, by the same rule and the same `speaker_lines`.

## How each setting decides, in pictures

Made with throwaway scripts on spec 64's test chapters (not kept in the repo); the counts can be checked again with `panels_check.py settings`.

Each picture shows the page with "Show full characters" or "Keep speech bubbles with their speaker" off and on. A pink "Considered, but not used" row shows what the app looked at and dropped (red X).

### Hide repeated text
Lines read in images 2 and 4 show up again, cut off, in images 3 and 5. With the setting on, those copies are empty (the help picture, Shachou Ch. 17 p. 21).

![Hide repeated text, off and on](../assets/help/hide-repeated-text.webp)

### Show full characters: 4 steps, in this order
**1. A panel holding 90%+ of the character grows a little** (Holyland ch. 2 p. 18: only the top of her head was cut). Not used: an extra image of her.

![Step 1](../benchmarks/images/hidden-text/7-full-characters-step1-panel-grows-a-little.webp)

**2. A panel her extra image would mostly repeat grows instead** (Mieruko-chan ch. 39 p. 34). Not used: an extra image that would be nearly a copy of panel 2.

![Step 2](../benchmarks/images/hidden-text/8-full-characters-step2-no-near-copy.webp)

**3. Two people who'd get nearly the same extra image share one** (Shachou ch. 40 p. 17). Not used: one extra image each.

![Step 3](../benchmarks/images/hidden-text/9-full-characters-step3-two-people-one-image.webp)

**4. Otherwise, an extra image of her own** (Shachou Vol. 3 Ch. 17 p. 1): Magi's box around her, 12 px of margin, widened so no bubble is cut in half, placed in reading order. Not used: growing her panel (only 59% of her is in it, under step 1's 90%).

![Step 4](../benchmarks/images/hidden-text/10-full-characters-step4-image-of-her-own.webp)

### Keep speech bubbles with their speaker: when it acts and when it doesn't
Out of 698 lines with a speaker in 7 test chapters: 678 were already whole with their speaker (case 2), 8 moved (case 1), 9 had no panel holding both the speaker and the tail (case 4), 2 couldn't grow (case 3), and 1 wasn't in its speaker's panel at all.

**1. The speaker's panel cuts the line: it grows to hold it** (One Piece ch. 225 p. 8: Nami's line).

![Case 1](../benchmarks/images/hidden-text/11-speaker-case1-line-moves.webp)

**2. The line is already whole in its speaker's panel: nothing changes** (Sasayaku ch. 57 p. 1).

![Case 2](../benchmarks/images/hidden-text/12-speaker-case2-already-with-speaker.webp)

**3. The speaker's panel can't grow** (it would take too much of the next panel, cut another line, or move one): the line stays where it is (Shachou Vol. 3 Ch. 17 p. 16). Not used: his panel grown to hold it.

![Case 3](../benchmarks/images/hidden-text/13-speaker-case3-cant-grow.webp)

**4. No panel holds both the speaker and the bubble's tail: nothing changes** (Shachou Vol. 3 Ch. 19 p. 7). Magi's speaker guess alone is wrong too often.

![Case 4](../benchmarks/images/hidden-text/14-speaker-case4-no-speaker-and-tail.webp)

## 3. Results (2026-12-12)
123 chapters (3,463 pages, 24,781 lines of dialogue): the 60 of the first round, then 60 chapters of 30 series never tested before (action, horror, fantasy, sci-fi, romance, comedy, sports, 4-koma, from 1966 to 2019) and 3 public domain Western comics, read left to right. 2 are webtoons, left as they are.

| Check | Result |
|---|---|
| Pages cut differently from `main` with the three settings off | **0** |
| Lines missing, with any of the settings | **0** |
| Letters of a kept line changed | **0** |
| Lines read in another panel because of "Show full characters" | **0** |
| Other lines moved by the speaker setting | **0** |
| Repeats found | 1,481: 1,234 erased, 247 left (text on the art, mostly) |
| Lines moved to their speaker | 45 |
| Characters given an image / panels grown for one | 65 / 166 |

- **Who's speaking:** the user checked all 45 moves by eye: 44 right. The wrong one is Ouran ch. 2 page 34 ("I don't mind…"), where the bubble sits on a border next to another character. It's read one panel late, and nothing in Magi's result tells it apart from the right ones. The answers are in [benchmarks/speaker-moves.json](../benchmarks/speaker-moves.json), and the check says if a change moves any of them.
- **Blind reading test:** a Claude agent ranked 20 pages, each cut three ways in a shuffled order, without knowing what was tested. The speaker setting on was the best on 15 pages, and `main` the worst on 13. Only pages with a moved line were used.
- **No near-copies:** no extra image is 70% or more the same as another image. Before the growth rules there were 22 of 146.
- **Known limits (the user's call: accept them):**
  - Magi sometimes takes two drawings of one person in two panels for one body, and the extra image then joins pieces of both (Boys Over Flowers ch. 127 page 7).
  - An empty bubble can come before its line, when the line is read in the next image (Koibito Miman ch. 41 page 31, One Piece ch. 225 page 8).
  - A grown panel can get big on a busy page (Mezametara ch. 2 page 2), and a crowded page can still show someone twice (Ouran ch. 2 page 50).
  - Magi sometimes finds fewer panels than drawn (Magus' Bride ch. 2 page 5); that's panel finding, not this spec.

Run it again with `python benchmarks/scripts/panels_check.py settings <label>`.

## 4. Steps
- [x] 1. Test chapters in the spec's folder, listed in `benchmarks/test-chapters.md`.
- [x] 2. "Hide repeated text": which lines to erase where, the erasing, the setting (on by default).
- [x] 3. "Show full characters": a panel grows, or an image of their own; no near-copies; on by default.
- [x] 4. "Keep speech bubbles with their speaker": the setting (on by default), tests.
- [x] 5. The Pipeline's text file and review line; the help dialogs and their pictures.
- [x] 6. Every chapter checked with `panels_check.py settings`; pictures checked by eye.
- [x] 7. Before | after pictures here and in `benchmarks/panel-cropping.md`.
- [x] 8. Tests, the review subagent, fixes.
- [x] 9. The user checked the 25 new speaker moves: all right (so 44 of all 45; the wrong one is from the first 20).
