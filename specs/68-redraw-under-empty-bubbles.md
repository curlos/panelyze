# Spec 68: Redraw the art under empty bubbles (experimental)

Written 2026-12-12 on the Windows PC (the user: "very experimental… to make this more like an anime"). Planning only: no app code was changed. Follows [spec 64](64-full-characters-once-and-no-repeated-text.md) ("Hide repeated text" leaves empty bubbles) and goes with [spec 67](67-show-only-this-panel.md) ("Show only this panel").

## Example

**Shachou to Sake to Hoshi Vol. 3 Ch. 17, page 14:** "When I stepped in as Fujiyama's first female president…" is read in image 1. Image 2 is the girl's close-up, and its copy of that bubble is empty (orange), covering part of her face. This spec would remove the empty bubble and draw her face where it was.

![Shachou Vol. 3 Ch. 17 page 14, the empty bubble over her face](../benchmarks/images/redraw-under-empty-bubbles/1-shachou-ch17-page14-empty-bubble-over-face.webp)

## Quick experiment (2026-12-12)

The same 4 empty bubbles, redrawn by LaMa and by an anime inpainting model (Stable Diffusion 1.5 inpainting, `Sanster/anything-4.0-inpainting`, 25 steps, on the CPU). The mask is the bubble's paper and outline, kept to the area near its text.

![Empty bubble, LaMa and the anime model on 4 pages](../benchmarks/images/redraw-under-empty-bubbles/2-experiment-lama-and-anime-model.webp)

| Page | LaMa | Anime model |
|---|---|---|
| Shachou Ch. 17 p. 14, the girl's face | Good: her eye and hair redrawn, a bit flat | Good, but it changed her (a hair clip that isn't in the manga) |
| Shachou Ch. 17 p. 21, her hair | OK, smudgy; the panel's border line is lost | Better: solid black hair that matches |
| One Piece Ch. 225 p. 8, over Luffy's arm | Bad: a beige smudge | Very bad: a coffee cup in the bubble's round shape |
| Shachou Ch. 19 p. 5, Ishizumi's panel | Good: a clean, natural background | Very bad: a strange round coin |
| Time per bubble (CPU) | under 1–2 s | 50–120 s |

- **The anime model invents things** (a round empty area becomes a round object), which changes the story's art: worse than an empty bubble.
- **LaMa only continues what's around**: best on backgrounds, good on a partly covered face, weak on strong color and hard edges (panel borders), and about 100 times faster.
- **So: LaMa first.** Leave a bubble empty where it covers strong color or a border line. The anime model only later, with the GPU, a tighter mask and a stricter prompt, if LaMa isn't good enough.

## 1. Why
"Hide repeated text" erases a repeated line's letters and leaves the bubble empty. It's right not to read the line twice, but an empty bubble still covers part of the picture, sometimes a face, and looks like something is missing. Without it, the image would look like a frame of an anime: just the character reacting.

## 2. What
- **A new checkbox, "Redraw under empty bubbles (experimental)"**, off by default.
- **Only bubbles that "Hide repeated text" emptied** are removed, never one whose line is read in that image, so no line is lost.
- The bubble, outline and tail included, is painted over with art made up to match what's around it.
- **When it isn't safe** (step 3: a face covered, or results that look wrong), the bubble stays empty, as today.

## 3. To find out first
The covered part was never drawn: any tool has to invent it, and faces are where an invented part looks wrong the fastest. The table is from the quick experiment above.

| Tool | Good at | Bad at | Cost |
|---|---|---|---|
| **LaMa**, already in the app (Translate uses it on text drawn on the art) | Backgrounds, hair, screentone, and a partly covered face (it copies the visible side) | Strong color, hard edges like panel borders, and probably a face covered whole | Already installed; under 1–2 s per bubble even on the CPU |
| **An anime inpainting model** (Stable Diffusion inpainting, trained on manga) | Can fill dark hair or a cheek in the same style | Invents objects (a cup, a coin) and changes characters (a hair clip) | A 2 GB model; 50–120 s per bubble on the CPU, less on the GPU |

- **How many** empty bubbles cover a character, and how many only cover background (spec 64's 123 test chapters).
- **Where the bubble is**: its outline and tail as one shape (Translate's `get_bubble` finds the paper inside the outline; the outline itself needs a few pixels more).
- **Whether a face is covered**: Magi's character boxes say a character is there, but not where the face is.

## 4. Steps
- [x] 1. Quick experiment: LaMa and an anime inpainting model on 4 bubbles (above). LaMa first.
- [ ] 2. LaMa on 20–30 empty bubbles from the test chapters (faces, hair or clothes, background, color), with a mask that follows bubbles across a panel border. Before | after pictures; the user judges.
- [ ] 3. Decide with the user: build it, only for bubbles that don't cover a face, or drop it.
- [ ] 4. If built: the checkbox and its help picture (this page 14); tests; a run on the test chapters with before | after pictures of a sample.
- [ ] 5. Tests, the review subagent, fixes.
