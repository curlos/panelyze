# Panel cropping: keeping speech bubbles and characters whole

Magi finds each panel's **border**. But many artists draw speech bubbles and characters right over the border, so a crop that follows the border cuts them off. This is how Panelyze's crops were fixed, tested on **25 chapters from 17 series (593 pages, 2,639 panels)** across every major manga style.

![Before and after on Shachou ch. 3](images/panel-cropping/1-before-and-after.jpg)

## The result

| | Before | Now |
|---|---|---|
| Crop | The panel border only | The border, grown to fit the panel's own speech bubbles and characters |
| Speech bubbles sticking out of a panel | Cut off | Kept whole (unless that would take more than 30% of another panel) |
| Characters sticking out of a panel | Cut off | Kept whole (same 30% limit) |
| Speech bubble split between two panels | Cut in both | **Always shown whole in one of them**, even past the 30% limit: the reader needs the words |
| Next panel's dialogue pulled into a crop by a character | Never | **Never** (0 times in the tested chapters) |
| Japanese captions in the page margin | Ignored | Still ignored (the 30% limit skips them) |
| Time (Shachou ch. 3, 27 pages) | 11.0 s to find the panels | **11.3 s to find, grow and save them all**: the text and characters come from the same Magi pass, so growing is nearly free |
| Optional setting | — | **"Show full characters"**: always fits the whole character, even if it takes a lot of another panel |
| 4-koma (comic strips) | Read row by row, which mixed up the strips | New **"4-koma"** reading order: each strip top to bottom, right strip first |

**How it works:** Magi's one detection pass already finds the panels, the text and the characters. Each piece of text and each character belongs to the panel it overlaps most. If it sticks out, the panel grows to fit it, but only if that takes no more than **30%** of any other panel. That keeps a crop from swallowing the next panel and its dialogue. The code is `get_grown_panels` in [panelyze/magi.py](../panelyze/magi.py).

## How the rule was found

| Step | Tried | Tested on | Result |
|---|---|---|---|
| 1 | **A:** grow to fit text. **B:** A + characters. **C:** a fixed 20 px margin. **D:** today's crop. | Shachou ch. 3 | A fixes bubbles. B also fixes characters, but sometimes swallows whole neighboring panels (up to +85%). C pulls in neighbors on tight layouts. |
| 2 | **E:** characters only grow into blank space no other panel shows | Shachou ch. 3 | Very tight, but almost the same as A: the character part rarely helped |
| 3 | B with a **limit**: 30%, 50%, 70%, 80%, 90% of another panel, and no limit | Shachou ch. 3–7, Dragon Ball ch. 93, One Piece ch. 567 | 30% and 50% never pulled in other panels' text. 70% and up did (13–34 times). |
| 4 | 30%, 50%, 70% and no limit | **25 chapters, 17 series** | Only 30% never pulled in another panel's text through a character. 50% did once (Chainsaw Man). |
| 5 | The same 30% limit on the text rule too | The 7 chapters where text was a problem | Fixed every margin caption that swallowed a neighboring panel (+111–130% before) |
| 6 | 40% instead of 30%, to show a few more full characters | The 10 chapters where the limit mattered | 40% on text brought the margin captions back. 40% on characters showed 2 more full characters, but in both the extra art was already shown in a neighbor panel. **Kept 30% for both.** |
| 7 | Always show dialogue split between two panels whole in one of them, in the first panel in reading order | Skip Beat, Uzaki-chan, Fruits Basket, Oshi no Ko | 3 bubbles that were cut in both panels are now whole. Titles running down 3+ panels are still left out. |
| 8 | 4-koma reading order | Bocchi the Rock ch. 2 | Strips now read in order |

### Step 1: four ways to crop (Shachou ch. 3)

![Options A to D](images/panel-cropping/2-options-a-to-d.jpg)

### Step 2: B grows a lot, E stays tight

On the panels where B grows most, it pulls in big parts of other panels and shows the same character more than once. E leaves those panels as they are.

![B vs E](images/panel-cropping/3-option-b-vs-e.jpg)

### Step 3: limits on 7 chapters

Times another panel's speech bubble got pulled into a crop:

| Chapter | 30% | 50% | 70% | 80% | 90% | No limit |
|---|---|---|---|---|---|---|
| Shachou ch. 3 | 0 | 0 | 5 | 5 | 6 | 6 |
| Shachou ch. 4 | 0 | 0 | 0 | 0 | 3 | 5 |
| Shachou ch. 5 | 0 | 0 | 2 | 2 | 2 | 7 |
| Shachou ch. 6 | 0 | 0 | 0 | 2 | 8 | 8 |
| Shachou ch. 7 | 0 | 0 | 6 | 8 | 8 | 8 |
| Dragon Ball ch. 93 | 0 | 0 | 0 | 0 | 0 | 0 |
| One Piece ch. 567 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **0** | **0** | **13** | **17** | **27** | **34** |

Shachou's artist draws characters out of panels all the time. Dragon Ball and One Piece keep everything inside the panel, so the limit makes no difference for them.

![Limits on 7 chapters](images/panel-cropping/4-limits-7-chapters.jpg)

### Step 4: 25 chapters, 17 series

| | 30% | 50% | 70% | No limit |
|---|---|---|---|---|
| Panels cropped differently than at 30% | — | 4 | 9 | 23 |
| Times a **character** pulled in another panel's text | **0** | 1 | 17 | 52 |

What 50% changes compared to 30%, across all 2,639 panels:

| Panel | Effect |
|---|---|
| Shachou ch. 3, page 19 panel 3 | ✅ Shows his face (just hands at 30%) |
| Shachou ch. 7, page 03 panel 2 | ✅ Shows his face |
| Ao Haru Ride ch. 2, page 32 panel 2 | ➖ Adds a girl's legs and the edge of the next panel |
| Chainsaw Man ch. 3, page 03 panel 2 | ❌ Pulls in the next panel and its dialogue |

![Limits on 25 chapters](images/panel-cropping/5-limits-25-chapters.jpg)

Every chapter, with the times another panel's text got pulled into a crop (before the text-rule fix in step 5):

| Chapter | Style | Pages | Panels | 30% | 50% | 70% | No limit | Panels that differ |
|---|---|---|---|---|---|---|---|---|
| Ao Haru Ride ch. 2 | Shoujo | 47 | 212 | 1 | 1 | 1 | 1 | 1 |
| Bocchi the Rock ch. 2 | 4-koma | 10 | 60 | 0 | 0 | 0 | 0 | 0 |
| Chainsaw Man ch. 3 | Action | 24 | 111 | 0 | 1 | 1 | 4 | 2 |
| Chainsaw Man ch. 8 | Action | 18 | 47 | 0 | 0 | 0 | 1 | 1 |
| Dragon Ball ch. 93 | Classic shonen (color) | 16 | 83 | 0 | 0 | 0 | 0 | 0 |
| Fruits Basket ch. 2 | Shoujo (90s) | 30 | 149 | 1 | 1 | 1 | 2 | 2 |
| Fullmetal Alchemist ch. 2 | Shonen | 39 | 173 | 0 | 0 | 0 | 0 | 0 |
| Gachiakuta ch. 174 | Action | 21 | 64 | 0 | 0 | 0 | 0 | 0 |
| Horimiya ch. 2 | Rom-com | 28 | 128 | 2 | 2 | 2 | 2 | 0 |
| Hunter x Hunter ch. 3 | Classic shonen | 20 | 120 | 0 | 0 | 0 | 6 | 1 |
| Kimi ni Todoke ch. 2 | Shoujo | 51 | 232 | 8 | 8 | 8 | 9 | 1 |
| Kingdom ch. 827 | Seinen battle | 20 | 121 | 0 | 0 | 0 | 0 | 0 |
| One Piece ch. 567 | Shonen (color) | 17 | 97 | 0 | 0 | 0 | 0 | 0 |
| Oshi no Ko ch. 3 | Drama | 23 | 106 | 2 | 2 | 5 | 5 | 1 |
| Shachou ch. 3 | Rom-com, breaks panels | 27 | 97 | 0 | 0 | 5 | 6 | 3 |
| Shachou ch. 4 | Rom-com, breaks panels | 25 | 90 | 0 | 0 | 0 | 5 | 2 |
| Shachou ch. 5 | Rom-com, breaks panels | 26 | 83 | 0 | 0 | 2 | 7 | 2 |
| Shachou ch. 6 | Rom-com, breaks panels | 22 | 97 | 0 | 0 | 0 | 8 | 2 |
| Shachou ch. 7 | Rom-com, breaks panels | 25 | 94 | 0 | 0 | 6 | 8 | 4 |
| Skip Beat ch. 2 | Shoujo | 31 | 149 | 8 | 8 | 8 | 10 | 1 |
| Slam Dunk ch. 3 | Sports | 20 | 95 | 0 | 0 | 0 | 0 | 0 |
| Uzaki-chan ch. 2 | Rom-com, breaks panels | 9 | 37 | 1 | 1 | 1 | 1 | 0 |
| Uzaki-chan ch. 4 | Rom-com, breaks panels | 9 | 45 | 3 | 3 | 3 | 3 | 0 |
| Uzaki-chan ch. 6 | Rom-com, breaks panels | 9 | 46 | 2 | 2 | 2 | 2 | 0 |
| Vagabond ch. 2 | Seinen (color, painted) | 26 | 103 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **17 series** | **593** | **2,639** | **28** | **29** | **45** | **80** | **23** |

The 28 at 30% didn't come from characters. They came from the text rule, which had no limit yet (step 5).

### Step 5: Japanese captions in the margin

Magi finds *all* text, including untranslated Japanese captions and chapter titles printed in the page margin. Without a limit, the text rule grew panels to reach them and swallowed the panel next door (+111% to +130%):

![Margin captions before the fix](images/panel-cropping/6-margin-captions-before.jpg)

With the same 30% limit on the text rule:

| Chapter | Other panels' text pulled in, before | After | Biggest crop before | After |
|---|---|---|---|---|
| Uzaki-chan ch. 2 | 1 | **0** | +128% | +1% |
| Uzaki-chan ch. 4 | 3 | **0** | +111% | +15% |
| Uzaki-chan ch. 6 | 2 | **0** | +35% | 0% |
| Oshi no Ko ch. 3 | 2 | **0** | +130% | 0% |
| Skip Beat ch. 2 | 8 | **4** | +118% | +37% |
| Kimi ni Todoke ch. 2 | 8 | 8 | small slivers at the edge, under the limit | same |
| Shachou ch. 3 | 0 | 0 | every bubble fix kept | same |
| **Total** | **24** | **12** | | |

![Margin captions fixed on Skip Beat](images/panel-cropping/7-margin-captions-fixed.jpg)

The one trade-off: a speech bubble that sits across two panels stays cut if fitting it would take more than 30% of the other panel (Skip Beat page 13 panel 7). That's better than swallowing the neighbor.

### Step 6: why not 40%?

Only 4 panels in the 25 chapters change between 30% and 50%. Each one needs a different share of its neighbor panel, so a limit between them keeps some and not others:

| Panel | What a higher limit adds | Share of the neighbor it takes | Pulls in other text? |
|---|---|---|---|
| Ao Haru Ride ch. 2, page 32 panel 2 | The girl's legs | 35% | No |
| Shachou ch. 7, page 03 panel 2 | His face | 39% | No |
| Chainsaw Man ch. 3, page 03 panel 2 | Her full body | 44% | ❌ Yes, the next panel's dialogue |
| Shachou ch. 3, page 19 panel 3 | His face | 48% | No |

| Limit | Full characters gained over 30% | Next panel's dialogue pulled in |
|---|---|---|
| 30% | 0 | 0 |
| 40% | 2 | 0 |
| 45% | 2 | 1 |
| 50% | 3 | 1 |

40% was then checked on the 10 chapters where the limit mattered:

| 40% applied to | Result |
|---|---|
| Text and characters | ❌ Uzaki-chan ch. 2's margin caption came back (+128%), and Uzaki-chan ch. 6 pulled in 2 other panels' text |
| Characters only (text stays at 30%) | No extra text pulled in, and 2 more full characters. But a closer look showed both repeat art from a neighbor panel. |

| Panel | 30% | 40% for characters |
|---|---|---|
| Ao Haru Ride ch. 2, page 32 panel 2 | ✅ Clean, one moment | ❌ Adds the top of the next panel, so the two girls looking at each other appear twice. Magi's box for the girl ran into the panel below, so it wasn't really a character sticking out. |
| Shachou ch. 7, page 03 panel 2 | His hands only | 🟡 His full body, but his head is drawn breaking into the panel above, which already shows it |

One debatable win and one loss isn't worth a second setting, so both stay at **30%**: one number, and zero bad cases across all 25 chapters.

### Step 7: dialogue split between two panels is always shown whole

With the 30% limit, a bubble sitting right across the border between two panels could end up cut in **both**: its own panel couldn't grow that far, and the other panel didn't try. The reader then never sees the whole line. Now:

1. The bubble's own panel (the one it overlaps most) grows to fit it, within 30%.
2. If that's too much and the bubble is split between two panels, **the first of the two in reading order** shows it anyway, so the reader sees the whole line the first time they reach it. Reading order follows the Reading Direction setting: the right panel first for manga, the left for comics, and strip by strip for 4-koma.
3. Otherwise, the other panel it's in can fit it, within 30%.

Step 2 only applies to text split between exactly 2 panels and at least half inside them. A caption in the page margin is mostly outside the panels, and a chapter title running down the side of the page crosses 3 or more panels, so both are still left out.

The other panel still shows the part of the bubble inside its own border. Removing it would mean cutting that panel's own art or painting over it, so the line is shown whole once, plus a leftover piece.

| Panel | Before | Now |
|---|---|---|
| Skip Beat ch. 2, page 13 | "YOU JUST WANT TO GET NEAR TO REN!!" cut in both panels | ✅ Whole in panel 7, the first of the two |
| Fruits Basket ch. 2, page 16 | "AND, YOU NEED TO APOLOGIZE PROPERLY TO TOHRU." cut in both panels | ✅ Whole in panel 3, with the same speaker's other two lines |
| Uzaki-chan ch. 6, page 04 | "COME BACK, KITTYYYY!" cut in both panels | ✅ Whole in panel 4. It's mostly in blank space (only 34% inside panels), so step 3 places it. Lowering the "half inside" rule to 30% moved it to panel 2, its own scene, but also pulled in panel 3's "THERE IT IS!!!", so it stays at half. |
| Oshi no Ko ch. 3, page 00 | Chapter title down the side of the page, across 3 panels | ✅ Still left out (0%, not +130%) |

Which panel to use was compared on all 3 split bubbles:

| Bubble | First panel in reading order | Other panel | Picked |
|---|---|---|---|
| Skip Beat page 13 | Panel 7: takes 46% of panel 8 | Panel 8: takes 36% of panel 7 | Panel 7 (reading order) |
| Fruits Basket page 16 | Panel 3: takes 33% of panel 4 | Panel 4: takes 16% of panel 3 | Panel 3 (reading order) |
| Uzaki-chan page 04 | Panel 2: takes 33% | Panel 4: takes 8% | Panel 4 (mostly outside panels, so the 30% limit decides) |

![A split speech bubble shown whole](images/panel-cropping/9-split-bubble-shown-whole.jpg)

### Step 8: 4-koma reading order

4-koma pages are comic strips of 4 panels stacked top to bottom, read one strip at a time from the right. The manga order reads row by row, which zigzags between two different jokes. The new **"4-koma"** reading direction groups panels into columns and reads each one top to bottom. The video's text follows the same order.

![4-koma order before and after](images/panel-cropping/8-four-koma-order.jpg)

### Step 9: Picking the reading direction automatically

With the Reading Direction on **Automatic** (the new default), a MangaDex download saves the direction next to each chapter (`reading-direction.txt`), from the series' original language and format tags. Panel-By-Panel uses it, and still checks manga-order chapters for 4-koma pages, because MangaDex doesn't always tag them. Tested on the first 6 pages of each chapter, downloaded through the app (2026-11-20):

| Chapter | MangaDex says | Saved | Used | Correct? |
|---|---|---|---|---|
| Dragon Ball ch. 93 | ja | `rtl` | `rtl` | ✅ |
| Shachou ch. 3 | ja, no format tags | `rtl` | `rtl` | ✅ |
| Bocchi the Rock ch. 2 | ja, 4-Koma | `4koma` | `4koma` | ✅ |
| Bocchi Gaiden ch. 2 (normal pages) | ja, no format tags | `rtl` | `rtl` (the 4-koma check said no) | ✅ |
| Nán Hào Shàng Fēng ch. 3 | zh, Long Strip | `webtoon` | `webtoon` | ✅ One panel per image, stacked |
| Eleceed ch. 1 | ko, Long Strip | `webtoon` | `webtoon` | ✅ |
| The Rhodes Island Experiences ch. 1 | en, 4-Koma | `ltr` | `ltr`: the 2×2 grid read row by row | ✅ |
| Bocchi ch. 2 copied to a folder, nothing saved | – | – | `4koma` from the images | ✅ |
| Shachou ch. 3 copied to a folder, nothing saved | – | – | `rtl`, and the log says so | ✅ |
| The Breaker ch. 1 (Korean, page format) | ko, no format tags | `ltr` | `ltr`: each row read from the left | ✅ Used to be read right to left |
| Shen Yin Wang Zuo ch. 1 (Chinese, page format) | zh, Adaptation | `ltr` | `ltr`: each row read from the left | ✅ Used to be read right to left |

### Step 10: American, Western and French comics (left to right)

The first comics that aren't manga (2026-11-20, spec #17). Each was run through the Pipeline with "Left to right", and the panel order was checked by eye on a run of 20+ panels.

| Comic | Kind | How it got in | Pages | Panels | Time | Order |
|---|---|---|---|---|---|---|
| Absolute Batman #1 (DC's official preview) | Modern American, color | Page URL (Comic Book Club article) | 6 (incl. the article's banner) | 22 | 10 s | ✅ Right, including a page of 7 narrow panels with a caption in each |
| Pepper&Carrot, book 1 (CC-BY) | French webcomic, painted | PDF (82 pages) | 82 | 265 | 62 s | ✅ Right |
| Pirates Comics #1 (Hillman, 1950, public domain) | Golden Age American, printed color | Internet Archive link (.cbz) | 52 | 264 | 36 s | ✅ Right, including captions over the panel borders |

Western comics have the same kind of panel grids as classic manga, read the other way, so nothing needed changing. The page-URL download also keeps a big article banner as page 1 (it's bigger than the 600 px filter); it's split like any picture.

## What depends on the art style

| Style | Seen in | What happens | Status |
|---|---|---|---|
| Characters drawn out of panels | Shachou, Uzaki-chan | Characters and bubbles cross panel borders | ✅ Fixed by the growth rule |
| Japanese captions in the margin | Uzaki-chan, Oshi no Ko, Skip Beat | Untranslated side text is found as text | ✅ Skipped by the 30% limit |
| 4-koma | Bocchi the Rock | Strips read top to bottom, right first | ✅ New "4-koma" reading direction |
| Shoujo | Kimi ni Todoke, Ao Haru Ride, Skip Beat, Fruits Basket | The most text (350–770 text boxes per chapter), floating text, frameless panels. Crops sometimes catch a sliver of a neighbor's bubble at the edge. | 🟡 Minor |
| Action | Chainsaw Man, Gachiakuta, Kingdom | Full-page splash panels (up to 7 per chapter), two-page spreads (small on a phone), overlapping panels (up to 15 pairs) | 🟡 Spreads are hard to read on a phone |
| Panels inside panels | One Piece, Kingdom | 15–17 overlapping pairs, so some art shows up in two crops | 🟡 Minor |
| Classic layouts | Dragon Ball, Slam Dunk, Hunter x Hunter, FMA, Vagabond | Everything stays inside the panels | ✅ The limit makes no difference |
| Western comics (left to right) | Absolute Batman, Pepper&Carrot, Pirates Comics | Same grids as manga, read left to right | ✅ Right order (Step 10) |
| Text outside every panel | 22 of 6,354 text boxes (0.3%) | Gutter narration and side notes aren't in any crop | 🟢 Rare |
| Pages with no panels | Horimiya (2 pages) | Skipped. Both were blank pages. | ✅ Correct |
| Color pages | Dragon Ball, One Piece, Vagabond | Upscaled by the slower color model (IllustrationJaNai) | 🟡 See [Upscaling](upscaling.md) |
| Page resolution | 1,100 px (Fruits Basket, FMA) to 3,400 px (Vagabond) | Low-resolution scans gain the most from upscaling | 🟡 See [Upscaling](upscaling.md) |

## Panels and lines Magi left out (spec 49)

Panels Magi saw but dropped (a box drawn across other panels) are brought back, and a line in no image grows the nearest image or gets an image of its own. On 60 chapters (1,247 pages), no line is lost or cut, with "Show full characters" off or on. See [spec 49](../specs/49-every-panel-and-line-once.md).

**Shachou ch. 1 page 4:** Magi left out the boss's panel and the building (2 lines in no image). Both are back.

![Shachou ch. 1 page 4, before and after](images/lost-panels/1-shachou-ch1-page4-boss-back.webp)

**Trigun ch. 2 page 21:** 2 lines of the small bottom-right panel were in no image (red). They are now in their own image (2).

![Trigun ch. 2 page 21, before and after](images/lost-panels/2-trigun-page21-lost-lines.webp)

**"Show full characters", Kamisama Hajimemashita ch. 2 page 18:** off, the girl with the briefcase is cut between images 3 and 5. On, image 3 shows her whole, and image 5 stops before her.

![Kamisama Hajimemashita ch. 2 page 18, setting off and on](images/lost-panels/3-kamisama-page18-full-characters.webp)

**"Show full characters", Shachou ch. 40 page 17:** off, the two people standing on the right are cut into 3 rows. On, image 3 is the woman whole and image 4 the man whole, but image 2 (the pair down to the waist) and some bubbles (purple) are shown twice: the side effect the setting's help warns about.

![Shachou ch. 40 page 17, setting off and on](images/lost-panels/8-shachou-ch40-page17-full-characters.webp)

**"Skip text outside panels", Tonikaku Kawaii ch. 2 page 2:** off, the Japanese note down the right margin is its own image (1). On, it's left out, and the 5 panels are the same.

![Tonikaku Kawaii ch. 2 page 2, setting off and on](images/lost-panels/7-tonikaku-ch2-page2-margin-note-skipped.webp)

## Repeated text, whole characters and speakers (spec 64)

A panel image is a rectangle, so it can show a bubble of the next panel, cut at its edge or whole. See [spec 64](../specs/64-full-characters-once-and-no-repeated-text.md) for the rules of its three settings:
- **Hide repeated text** (on by default): each line is read in the first image that shows it whole, and its letters are erased in the others.
- **Keep speech bubbles with their speaker** (on by default, manga and comics): the speaker's panel grows to hold a bubble it cuts, and the line is read there.
- **Show full characters** (on by default): a character cut across panels is shown whole, by growing a panel when it would otherwise repeat one, or else in an image of their own. Lines stay where they're read.

One Piece ch. 225 page 8: Nami's line is read once, with her.

![One Piece ch. 225 page 8 before and after](images/hidden-text/5-one-piece-ch225-page8-line-with-its-speaker.webp)

Kamisama ch. 2 page 19, "Show full characters" off and on: her head's panel grows to show all of her.

![Kamisama ch. 2 page 19, setting off and on](images/hidden-text/6-kamisama-ch2-page19-panel-grows.webp)

Shachou Vol. 3 Ch. 17 page 00, image 2: the lines of images 1, 3 and 4 are emptied in the woman's image.

![Shachou Vol. 3 Ch. 17 page 00, image 2 before and after](images/hidden-text/1-shachou-ch17-page00-full-character.webp)

Shachou Vol. 3 Ch. 17 page 13, image 2: her captions stay in their own panels, not in her image.

![Shachou Vol. 3 Ch. 17 page 13, image 2 before and after](images/hidden-text/2-shachou-ch17-page13-own-panel-keeps-its-lines.webp)

Shachou Vol. 3 Ch. 17 page 14, image 2: the next panel's bubble cut at the edge is emptied.

![Shachou Vol. 3 Ch. 17 page 14, image 2 before and after](images/hidden-text/3-shachou-ch17-page14-cut-bubble.webp)

Fruits Basket ch. 2 page 15: a bubble cut at the bottom edge is gone.

![Fruits Basket ch. 2 page 15 before and after](images/hidden-text/4-fruits-basket-page15-cut-bubble.webp)

`python benchmarks/scripts/panels_check.py settings <label>`, on the 60 chapters of the first round and 63 new ones (30 manga series not tested before, and 3 Western comics):

| | Pages | Lines | Missing lines | Repeats erased | Repeats left | Lines moved to their speaker | Characters given an image | Panels grown for a character |
|---|---|---|---|---|---|---|---|---|
| First 60 | 1,514 | 11,697 | 0 | 558 | 103 | 20 | 34 | 75 |
| New 63 | 1,949 | 13,084 | 0 | 676 | 144 | 25 | 31 | 91 |

With the three settings off, every panel is cut as before.

<details>
<summary>Per chapter (2026-12-12, all three settings on except where a column says otherwise: "Repeats" and "Moved" with "Show full characters" off)</summary>

| Chapter | Pages | Lines | Missing | Repeats erased | Repeats left | Moved to their speaker | Characters given an image | Panels grown for a character |
|---|---|---|---|---|---|---|---|---|
| Akarui Kioku Soushitsu - Vol. 1 Ch. 5 | 17 | 193 | 0 | 2 | 4 | 0 | 0 | 0 |
| Akarui Kioku Soushitsu - Vol. 2 Ch. 16 | 15 | 143 | 0 | 0 | 0 | 0 | 0 | 0 |
| Akatsuki no Yona - Vol. 1 Ch. 2 | 41 | 279 | 0 | 20 | 1 | 0 | 0 | 4 |
| Akatsuki no Yona - Vol. 19 Ch. 110 | 30 | 215 | 0 | 2 | 0 | 0 | 0 | 0 |
| Ao Haru Ride - Vol. 1 Ch. 2 | 47 | 386 | 0 | 15 | 4 | 1 | 1 | 4 |
| Ashita no Joe - Vol. 1 Ch. 2 | 21 | 230 | 0 | 4 | 0 | 0 | 0 | 0 |
| Berserk - Vol. 23 Ch. 187 | 26 | 106 | 0 | 1 | 2 | 0 | 0 | 0 |
| Berserk - Vol. 3 Ch. 0.06 | 58 | 212 | 0 | 43 | 2 | 0 | 0 | 1 |
| Black Jack - Ch. 28 | 22 | 141 | 0 | 12 | 0 | 0 | 0 | 1 |
| Black Jack - Ch. 58 | 23 | 107 | 0 | 6 | 1 | 0 | 0 | 1 |
| Blaze - Ch. 2 | 38 | webtoon: left as it is | | | | | | |
| Bocchi the Rock! - Vol. 1 Ch. 2 | 10 | 149 | 0 | 0 | 0 | 0 | 0 | 1 |
| Boku no Kokoro no Yabai Yatsu - Vol. 1 Ch. 2 | 10 | 85 | 0 | 9 | 2 | 0 | 1 | 0 |
| Boushoku no Berserk ~Ore dake Level to Iu Gainen wo Toppa S… - Vol. 1  | 23 | 107 | 0 | 4 | 0 | 0 | 1 | 1 |
| Boys Over Flowers - Vol. 1 Ch. 2 | 42 | 286 | 0 | 34 | 7 | 0 | 6 | 0 |
| Boys Over Flowers - Vol. 20 Ch. 127 | 27 | 123 | 0 | 10 | 1 | 0 | 4 | 1 |
| CITY HUNTER - Vol. 1 Ch. 3 | 21 | 186 | 0 | 6 | 0 | 0 | 0 | 1 |
| CITY HUNTER - Vol. 19 Ch. 91 | 21 | 193 | 0 | 1 | 0 | 0 | 1 | 0 |
| Chainsaw Man - Vol. 1 Ch. 3 | 24 | 111 | 0 | 1 | 1 | 0 | 0 | 1 |
| Darwin's Game - Vol. 1 Ch. 2 | 47 | 209 | 0 | 15 | 0 | 1 | 0 | 1 |
| Darwin's Game - Vol. 15 Ch. 58 | 45 | 276 | 0 | 16 | 0 | 0 | 0 | 0 |
| Death Note & Fatestay night - DEATH FATE (Doujinshi) - Vol. 1 Ch. 2 | 25 | 275 | 0 | 6 | 0 | 0 | 0 | 0 |
| Dorohedoro - Vol. 1 Ch. 2 | 26 | 141 | 0 | 4 | 0 | 0 | 0 | 0 |
| Dragon Ball (Official Colored) - Vol. 8 Ch. 93 | 16 | 112 | 0 | 0 | 0 | 0 | 0 | 0 |
| Fruits Basket - Vol. 1 Ch. 2 | 30 | 332 | 0 | 39 | 4 | 0 | 0 | 3 |
| Fullmetal Alchemist - Vol. 1 Ch. 2 | 39 | 220 | 0 | 8 | 0 | 0 | 0 | 0 |
| Fuufu Ijou, Koibito Miman - Vol. 1 Ch. 2 | 31 | 255 | 0 | 31 | 5 | 3 | 1 | 3 |
| Fuufu Ijou, Koibito Miman - Vol. 7 Ch. 41 | 37 | 270 | 0 | 20 | 4 | 0 | 2 | 5 |
| Gachiakuta - Vol. 19 Ch. 174 | 21 | 73 | 0 | 5 | 3 | 1 | 0 | 0 |
| Gintama - Vol. 1 Ch. 2 | 26 | 213 | 0 | 17 | 4 | 0 | 0 | 3 |
| Gintama - Vol. 27 Ch. 236 | 20 | 279 | 0 | 9 | 1 | 0 | 0 | 1 |
| Girls' Last Tour - Shoujo Shuumatsu Ryokou ~IF~ Saijou-sou… - Ch. 2 | 35 | 229 | 0 | 27 | 7 | 0 | 2 | 2 |
| Gokushufudou - Vol. 16 Ch. 137 | 16 | 63 | 0 | 4 | 0 | 1 | 0 | 0 |
| Gokushufudou - Vol. 16 Ch. 144.5 | 18 | 69 | 0 | 4 | 0 | 0 | 0 | 0 |
| Golden Kamuy (Official Colored) - Vol. 1 Ch. 2 | 31 | 146 | 0 | 2 | 2 | 0 | 0 | 3 |
| Hellsing - Vol. 1 Ch. 2 | 30 | 146 | 0 | 5 | 0 | 0 | 0 | 2 |
| Hinamatsuri - Vol. 1 Ch. 2 | 38 | 241 | 0 | 1 | 0 | 0 | 0 | 1 |
| Holyland - Vol. 1 Ch. 2 | 21 | 164 | 0 | 13 | 2 | 0 | 0 | 5 |
| Horimiya - Vol. 1 Ch. 2 | 28 | 281 | 0 | 15 | 4 | 0 | 0 | 2 |
| Hunter x Hunter - Vol. 1 Ch. 3 | 20 | 213 | 0 | 7 | 0 | 0 | 1 | 1 |
| Isekai Ojisan - Vol. 1 Ch. 2 | 22 | 115 | 0 | 4 | 0 | 0 | 1 | 1 |
| Isekai Ojisan - Vol. 8 Ch. 41 | 25 | 193 | 0 | 10 | 2 | 2 | 0 | 1 |
| JoJo no Kimyou na Bouken Part 7 - Steel Ball Run Color-ban - Vol. 1 Ch | 29 | 164 | 0 | 6 | 2 | 0 | 0 | 3 |
| JoJo no Kimyou na Bouken Part 7 - Steel Ball Run Color-ban - Vol. 12 C | 55 | 342 | 0 | 10 | 1 | 0 | 1 | 1 |
| Jujutsu Kaisen - Vol. 17 Ch. 143 | 20 | 119 | 0 | 1 | 1 | 1 | 2 | 1 |
| Jujutsu Kaisen - Vol. 17 Ch. 144 | 21 | 132 | 0 | 6 | 0 | 1 | 1 | 2 |
| Kage no Jitsuryokusha ni Naritakute! - Vol. 1 Ch. 2 | 38 | 242 | 0 | 21 | 3 | 2 | 0 | 2 |
| Kage no Jitsuryokusha ni Naritakute! - Vol. 12 Ch. 47 | 32 | 191 | 0 | 5 | 0 | 1 | 0 | 0 |
| Kaguya-sama wa Kokurasetai Doujin-ban - Vol. 1 Ch. 2 | 20 | 118 | 0 | 11 | 2 | 0 | 0 | 2 |
| Kamisama Hajimemashita - Vol. 1 Ch. 2 | 31 | 268 | 0 | 18 | 7 | 2 | 0 | 4 |
| Kimi ni Todoke - Vol. 1 Ch. 2 | 51 | 635 | 0 | 55 | 10 | 1 | 0 | 4 |
| Kingdom - Ch. 827 | 20 | 241 | 0 | 9 | 0 | 0 | 0 | 2 |
| Kobayashi-san Chi no Maid Dragon Koushiki Anthology - Vol. 1 Ch. 5 | 13 | 111 | 0 | 2 | 0 | 0 | 1 | 3 |
| Koko and Kola #1 (Magazine Enterprises, 1946) - Issue | 52 | 526 | 0 | 3 | 0 | 0 | 0 | 0 |
| Kokou no Hito - Vol. 1 Ch. 2 | 29 | 157 | 0 | 0 | 0 | 0 | 0 | 0 |
| Kokou no Hito - Vol. 9 Ch. 86 | 16 | 25 | 0 | 0 | 0 | 0 | 0 | 0 |
| Komi-san wa Komyushou Desu. - Komyushou wa, Nayami Desu. (D… - Ch. 2 | 23 | 71 | 0 | 7 | 0 | 0 | 1 | 0 |
| Lucky☆Star - Hagan Isshou (Doujinshi) - Ch. 2 | 26 | 236 | 0 | 4 | 1 | 0 | 0 | 0 |
| March Comes in Like a Lion - Vol. 1 Ch. 2 | 18 | 262 | 0 | 16 | 8 | 0 | 0 | 3 |
| March Comes in Like a Lion - Vol. 8 Ch. 80 | 18 | 127 | 0 | 8 | 1 | 0 | 0 | 1 |
| Mezametara Saikyou Soubi to Uchuusen-mochi datta node, Ikko… - Vol. 1  | 37 | 234 | 0 | 10 | 0 | 3 | 1 | 2 |
| Mezametara Saikyou Soubi to Uchuusen-mochi datta node, Ikko… - Vol. 7  | 19 | 160 | 0 | 9 | 0 | 0 | 0 | 1 |
| Mieruko-chan - Vol. 1 Ch. 2 | 15 | 89 | 0 | 7 | 0 | 0 | 1 | 2 |
| Mieruko-chan - Vol. 7 Ch. 39 | 35 | 204 | 0 | 3 | 4 | 0 | 0 | 1 |
| My Secret Marriage 008 1954-07.Superior (Darwin-IA) - Issue | 36 | 349 | 0 | 0 | 35 | 0 | 1 | 0 |
| Nodame Cantabile - Vol. 24 Ch. 138 | 33 | 255 | 0 | 39 | 10 | 1 | 0 | 5 |
| Nodame Cantabile - Vol. 25 Ch. 143 | 32 | 293 | 0 | 34 | 4 | 0 | 1 | 5 |
| One Piece (Official Colored) - Vol. 24 Ch. 225 | 19 | 174 | 0 | 3 | 0 | 1 | 0 | 0 |
| One Piece (Official Colored) - Vol. 58 Ch. 567 | 17 | 112 | 0 | 7 | 0 | 1 | 0 | 1 |
| Otoyomegatari - Vol. 1 Ch. 2 | 40 | 268 | 0 | 5 | 0 | 1 | 1 | 1 |
| Otoyomegatari - Vol. 8 Ch. 48 | 23 | 223 | 0 | 5 | 4 | 0 | 0 | 0 |
| Ouran High School Host Club - Vol. 1 Ch. 2 | 51 | 573 | 0 | 38 | 18 | 1 | 1 | 9 |
| Phoenix - Vol. 12 Ch. 3.1 | 14 | 168 | 0 | 3 | 0 | 0 | 0 | 0 |
| Phoenix - Vol. 5 Ch. 6.4 | 58 | 236 | 0 | 12 | 0 | 0 | 0 | 4 |
| Reincarnation no Kaben - Vol. 1 Ch. 2 | 41 | 252 | 0 | 28 | 1 | 0 | 0 | 1 |
| Reincarnation no Kaben - Vol. 12 Ch. 62 | 20 | 230 | 0 | 18 | 4 | 0 | 0 | 5 |
| Rurouni Kenshin - Tokuhitsuban - Vol. 1 Ch. 2 | 32 | 225 | 0 | 17 | 1 | 0 | 1 | 3 |
| Saotome Senshu, Hitakakusu - Vol. 1 Ch. 4 | 16 | 83 | 0 | 3 | 0 | 1 | 0 | 0 |
| Saotome Senshu, Hitakakusu - Vol. 5 Ch. 52 | 14 | 58 | 0 | 0 | 0 | 0 | 1 | 0 |
| Sasayaku You ni Koi wo Utau - Vol. 12 Ch. 57 | 26 | 234 | 0 | 9 | 5 | 0 | 0 | 1 |
| Sasayaku You ni Koi wo Utau - Vol. 12 Ch. 62 | 52 | 386 | 0 | 9 | 0 | 0 | 0 | 3 |
| Satou-kun no Juunan Seikatsu - Vol. 1 Ch. 2 | 28 | 275 | 0 | 16 | 0 | 1 | 0 | 3 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 1 | 25 | 151 | 0 | 10 | 0 | 0 | 1 | 2 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 2 | 25 | 197 | 0 | 5 | 0 | 1 | 2 | 1 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 3 | 27 | 220 | 0 | 9 | 1 | 0 | 3 | 0 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 4 | 25 | 187 | 0 | 5 | 3 | 0 | 2 | 2 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 5 | 26 | 179 | 0 | 11 | 0 | 1 | 2 | 0 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 6 | 22 | 200 | 0 | 10 | 1 | 0 | 2 | 0 |
| Shachou to Sake to Hoshi - Vol. 1 Ch. 7 | 25 | 215 | 0 | 6 | 2 | 0 | 3 | 4 |
| Shachou to Sake to Hoshi - Vol. 2 Ch. 8 | 25 | 176 | 0 | 8 | 0 | 0 | 0 | 0 |
| Shachou to Sake to Hoshi - Vol. 3 Ch. 17 - Boss and The Boss | 22 | 184 | 0 | 13 | 1 | 2 | 2 | 1 |
| Shachou to Sake to Hoshi - Vol. 3 Ch. 18 - Boss and The Pride | 22 | 129 | 0 | 7 | 0 | 2 | 0 | 0 |
| Shachou to Sake to Hoshi - Vol. 3 Ch. 19 - Boss and The Sleeping Face | 24 | 132 | 0 | 5 | 0 | 1 | 1 | 1 |
| Shachou to Sake to Hoshi - Vol. 4 Ch. 27 - Boss and The Gossip | 21 | 168 | 0 | 3 | 0 | 0 | 1 | 0 |
| Shachou to Sake to Hoshi - Vol. 6 Ch. 40 | 21 | 153 | 0 | 4 | 0 | 1 | 2 | 1 |
| Shachou to Sake to Hoshi - Vol. 6 Ch. 41 | 21 | 137 | 0 | 6 | 0 | 0 | 0 | 0 |
| Shimeji Simulation - Vol. 1 Ch. 2 | 11 | 151 | 0 | 4 | 0 | 0 | 0 | 0 |
| Shuumatsu no Valkyrie - Vol. 1 Ch. 2.5 | 28 | 133 | 0 | 12 | 1 | 0 | 0 | 3 |
| Shuumatsu no Valkyrie - Vol. 16 Ch. 65 | 43 | 315 | 0 | 13 | 6 | 0 | 1 | 4 |
| Skip Beat! - Vol. 1 Ch. 2 | 31 | 509 | 0 | 38 | 14 | 1 | 1 | 2 |
| Slam Dunk! - Vol. 1 Ch. 3 | 20 | 137 | 0 | 13 | 3 | 0 | 0 | 1 |
| Superworld Comics #1 (Komos Publications, 1940) - Issue | 68 | 390 | 0 | 21 | 13 | 0 | 0 | 0 |
| Tate no Yuusha no Nariagari - Vol. 1 Ch. 2 | 41 | 284 | 0 | 4 | 1 | 0 | 2 | 3 |
| Tate no Yuusha no Nariagari - Vol. 16 Ch. 65 | 33 | 139 | 0 | 5 | 0 | 0 | 1 | 1 |
| The Ancient Magus' Bride - Vol. 1 Ch. 2 | 37 | 295 | 0 | 35 | 0 | 2 | 1 | 7 |
| The Ancient Magus' Bride - Vol. 11 Ch. 55.5 | 34 | 190 | 0 | 22 | 0 | 3 | 1 | 2 |
| Tomie - Vol. 1 Ch. 4 | 34 | 211 | 0 | 4 | 3 | 0 | 0 | 1 |
| Tomie - Vol. 2 Ch. 12 | 49 | 318 | 0 | 9 | 0 | 0 | 0 | 1 |
| Tomo-Chan Wa Onnanoko (Fan Colored) - Vol. 1 Ch. 2 | 14 | 181 | 0 | 0 | 1 | 0 | 0 | 0 |
| Tondemo Skill de Isekai Hourou Meshi - Vol. 1 Ch. 2 | 28 | 187 | 0 | 5 | 1 | 1 | 0 | 1 |
| Tondemo Skill de Isekai Hourou Meshi - Vol. 6 Ch. 32 | 28 | 170 | 0 | 6 | 2 | 1 | 0 | 0 |
| Tonikaku Kawaii - Vol. 1 Ch. 2 | 35 | 227 | 0 | 3 | 0 | 0 | 0 | 0 |
| Trigun - Vol. 1 Ch. 2 | 28 | 159 | 0 | 16 | 2 | 0 | 0 | 1 |
| Tsuredure Children (Official Colored) - Vol. 1 Ch. 2 | 10 | webtoon: left as it is | | | | | | |
| Uzaki-chan wa Asobitai! - Vol. 1 Ch. 4 | 9 | 159 | 0 | 1 | 1 | 0 | 0 | 0 |
| Uzumaki  Illegitimate - Vol. 3 Ch. 2 | 29 | 159 | 0 | 1 | 0 | 0 | 1 | 1 |
| Vagabond (Hong Kong Colored Version) - Vol. 1 Ch. 2 | 26 | 99 | 0 | 1 | 0 | 1 | 0 | 0 |
| Wotaku ni Koi wa Muzukashii - Vol. 1 Ch. 2 | 18 | 166 | 0 | 17 | 3 | 1 | 0 | 1 |
| Yankee JK Kuzuhana-chan - Vol. 1 Ch. 2 | 36 | 202 | 0 | 1 | 0 | 0 | 0 | 0 |
| Yankee JK Kuzuhana-chan - Vol. 18 Ch. 154 | 21 | 115 | 0 | 2 | 0 | 0 | 0 | 0 |
| Yotsuba to! - Vol. 1 Ch. 2 | 36 | 222 | 0 | 0 | 0 | 0 | 0 | 0 |
| Yuru Camp△ - Vol. 1 Ch. 2 | 29 | 207 | 0 | 2 | 2 | 0 | 0 | 0 |
| 【Oshi no Ko】 - Vol. 1 Ch. 3 | 23 | 213 | 0 | 8 | 1 | 0 | 1 | 0 |

</details>

## Test scale

| | |
|---|---|
| Chapters | 25 (5 Shachou, 3 Uzaki-chan, 2 Chainsaw Man, and one each from 14 more series) |
| Pages | 593 |
| Panels | 2,639 |
| Text boxes checked | 6,354 |
| Panel crops saved and compared | 10,576 (every chapter at every limit, to read through) |
| Comparison images made | 43 |
