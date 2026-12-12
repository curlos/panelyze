# Spec 67: Show only this panel

Written 2026-12-12 on the Windows PC (the user, after trying [spec 64](64-full-characters-once-and-no-repeated-text.md)'s "Hide repeated text"). Planning only: no app code was changed.

## Examples

**Shachou to Sake to Hoshi Vol. 3 Ch. 17, page 4 (image 17):** Ishizumi's bubble crosses into the next panel, so his image also shows a strip of that panel's art (red). The art would be painted over and his bubble kept.

![Shachou Vol. 3 Ch. 17 page 4, Ishizumi's image](../benchmarks/images/show-only-this-panel/1-shachou-ch17-page4-strip-of-next-panel.webp)

**Page 12 (image 49):** "To me, he was a mentor." shows the boss's hair and pearls in its corner (red), and she gets her own image right after. They would be painted over and the bubble kept.

![Shachou Vol. 3 Ch. 17 page 12, "To me, he was a mentor."](../benchmarks/images/show-only-this-panel/2-shachou-ch17-page12-corner-of-next-panel.webp)

**Page 12 (image 48):** "What was my father to you?" touches no other panel, so it stays as it is.

![Shachou Vol. 3 Ch. 17 page 12, "What was my father to you?"](../benchmarks/images/show-only-this-panel/3-shachou-ch17-page12-no-overlap.webp)

## Quick experiment (2026-12-12)

Following the drawn borders instead of Magi's rectangles, on the two examples above. Left: today. Right: everything outside the panel's own border painted white, its bubble kept.

![The two examples, today and with only the panel kept](../benchmarks/images/show-only-this-panel/4-experiment-follow-the-gutters.webp)

How it worked (a scratch script, not app code):
1. **The gutter:** light pixels joined to the page's outer margin, through gaps at least about 8 pixels wide (thin light lines in the art, like gaps between strands of hair, aren't gutter).
2. **Bubbles count as gutter** while finding the panels, or a bubble crossing the gap joins two panels into one.
3. **This panel:** the area enclosed by borders that holds the middle of Magi's box, smoothed, with its own border line kept whole.
4. **Its bubbles** (those whose text is mostly in the image) are kept: the paper, the letters, and the outline as one ring, not the other panel's lines touching it.
5. Everything else is painted white, then small dark leftovers outside the panel and its bubbles are removed.

Result: the next panel's strip and the boss's hair and pearls are gone, and the bubbles are whole. Still to refine (the user: "needs some further refinement, but for now it's ok"): the cut along a slanted border is a bit uneven, and a few tiny marks stay next to a bubble. Drawing a new border line along the cut was tried and dropped: it doubled the real borders.

## 1. Why
A panel image is cut from the page as a rectangle. When a panel's border is slanted, or a bubble crosses into the next panel, the image also shows a piece of the panel next to it: its art, and sometimes a face. Spec 64 erases the text from those pieces, but the art stays, and the reader's eye goes to it.

The user's examples are above (Shachou to Sake to Hoshi Vol. 3 Ch. 17, images 17, 49 and 48). The red areas there are Magi's rectangles: the real border is often slanted, so finding where a panel ends is the first thing to work out (section 3).

The idea, the same as for text: each panel image shows only its own panel. Where another panel shows through, it's painted over with the gutter's color (usually white), as if the image were cut along the panel's own border.

## 2. What
- **A new checkbox, "Show only this panel"**, next to "Hide repeated text". It starts off by default; the default is decided from the pictures in step 5.
- In each panel image, **the parts that belong to another panel** are painted with the page's gutter color, usually white.
- **Never painted:**
  - A speech bubble whose line is read in this image, even where it crosses the border (spec 64's `get_text_home`).
  - A character this image grew to show whole ("Show full characters"), and a character's own image.
  - A line kept here by the speaker setting or by `kept_lines`.
- **An image that touches no other panel** stays as it is (image 48).
- Webtoons are left as they are, as in spec 64.

## Later idea: let the speaker's panel grow after all
Spec 64's "Keep speech bubbles with their speaker" leaves a line where it is when the speaker's panel can't grow, because growing would take too much of the next panel (Shachou Vol. 3 Ch. 17 p. 16: "She's here to discuss printing!" stays out of the woman's panel). With this spec, the part of the next panel that comes along could be painted white, so the panel could grow to hold the line next to the one who says it after all (the user, 2026-12-12).

- Only with "Show only this panel" on: without it, the grown panel would show the next panel's art again.
- Maybe as its own checkbox, since keeping the line where it is today may still read better.
- To decide from pictures once "Show only this panel" works.

![Shachou Vol. 3 Ch. 17 p. 16: the speaker's panel can't grow today](../benchmarks/images/hidden-text/13-speaker-case3-cant-grow.webp)

## 3. To find out first
- **Where a panel ends.** Magi gives each panel as a rectangle, but drawn borders are often slanted (Ishizumi's panel). Painting over the other panel's rectangle alone would leave a wedge or cut into this one. Options:
  - **The drawn border line:** find the dark border lines in the image, then the area enclosed by them that holds the panel's center.
  - **The gutter:** the white gaps between panels, flood-filled from the image's edge.
  - **Magi's rectangles only,** for a first version, and only where the borders are straight.
- **Panels without borders**, and art that breaks out of its panel on purpose. The safe choice is to leave those images as they are. How do we detect them?
- **How common it is.** Before building, count on spec 64's 123 test chapters how many images show another panel and how much of it. Spec 64's `benchmarks/scripts/panels_check.py settings` already runs them all in about 20 minutes.
- **Panels grown for "Show full characters" or the speaker setting** overlap other panels the most. Painting around the character or bubble could look odd, so they need pictures before deciding.

## 4. Steps
- [ ] 1. Count the overlaps on the 123 chapters (step 3), and show the user a few typical pages.
- [ ] 2. Find where a panel ends: start from the quick experiment (following the gutters), smooth the cut along slanted borders, and compare with Magi's rectangles on Shachou Ch. 17 and a few other series, with before | after pictures; the user picks.
- [ ] 3. Paint over the other panels' parts, with the exceptions in section 2; the checkbox and its help (picture: Ishizumi's image 17); tests.
- [ ] 4. Run every chapter: 0 lines lost or erased, and every character still whole; pictures of a sample, plus every page where a lot is painted.
- [ ] 5. Pictures for the spec and `benchmarks/panel-cropping.md`; decide the default with the user.
- [ ] 6. Tests, the review subagent, fixes.
