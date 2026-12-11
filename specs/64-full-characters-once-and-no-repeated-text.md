# Spec 64: Show a full character once, and hide repeated text

Written 2026-12-10, widened 2026-12-11 on the Windows PC (user: "combine it with that spec", "make it a default setting too"). Planning only: no app code was changed. Follows [spec 49](49-every-panel-and-line-once.md) ("every panel and line shown once", which built today's "Show full characters").

## 1. Why
Two things show the reader the same thing twice:
- **Cut-off text.** A panel image is cut from the page as a rectangle, so it can hold part of a speech bubble that belongs to the next panel. The line is shown whole in its own panel and cut off in this one, and the reader stops on a half-sentence.
- **"Show full characters"** (off by default) shows a character drawn across 2 or more panels whole, but to do it it grows or trims the panels around her and can repeat whole bubbles (spec 49's Shachou ch. 40 p. 17 picture). Off, the character is only ever seen in pieces, which loses what the artist drew (a full-body pose across a page).

## 2. What (the user's idea)
- **A full character, once, then the panels as usual.** Pages to Panels makes the panels exactly as with "Show full characters" off. A character drawn across 2 or more panels also gets one extra image of her whole, shown once, just before the first panel she's in; then the normal panels follow, unchanged. A character inside one panel is already whole: nothing extra.
- **No repeated text in that image.** In the full-character image, every bubble that the panels after it show whole is painted over with the bubble's own color (usually white), so the reader sees her, not the lines again. The same for a bubble cut off at any panel's edge and shown whole in another panel.
- Never a line shown nowhere else: it stays (spec 49's rule). Magi already finds every text box and which panel each line is in (`magi.py`); the painting can reuse Translate's text erasing (`translate.py`).
- **On by default**, if the test below shows it isn't annoying.

## 3. To find out first
- **"Once" means once per page** (a character across 2+ panels on that page), not once per chapter: Magi's character boxes don't say who is who across pages. To confirm with the user from pictures.
- **How often, and how much repeats:** on the chapters spec 49 used (Shachou ch. 1, 3, 40, Kamisama ch. 2, Oshi no Ko ch. 3, Girls' Last Tour ch. 2, Holyland, a webtoon), count extra images per chapter and lines shown twice, today's setting vs this one. Spec 49's numbers (127 → 53 lines twice) are the baseline.
- Whether a text box's outline is tight enough to paint the letters without eating the art next to the bubble.
- Whether this replaces today's "Show full characters" (grow and trim) or is a choice next to it. Probably replaces it: one setting, simpler.
- Webtoons: their windows grow on their own today (spec 49); probably left as they are.

## 4. Steps
- [ ] 1. The counts and a few before | after pictures (3); the user decides the questions above.
- [ ] 2. The full character once (an extra image, panels unchanged), in `magi.py`; tests.
- [ ] 3. Paint over repeated text: in the full-character image, and cut-off bubbles at panel edges; tests.
- [ ] 4. The setting: on by default if step 1 says so; its help picture (spec 51) updated.
- [ ] 5. Before | after pictures (`benchmarks/images/full-characters-once/`), in this spec.
- [ ] 6. Review subagent, fix, tests.
