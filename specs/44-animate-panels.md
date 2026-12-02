# 44. Animate the panels (experimental: "make our own anime")

Related: [#26 colorize](26-colorize-manga.md), [#35 closer shots](35-panels-without-repeats-and-closer-shots.md), [#37 better voices](37-better-voices.md), [#38 character sheets](38-character-sheets.md), [#1 translate](01-translate-japanese-pages.md) (erasing the text)

New item, not on the roadmap. **Very experimental draft from the user's idea (2026-11-24), not researched yet**: written from what's known today, to be checked and researched before building anything. Definitely not for now.

## 1. Summary

Pages to Panels turns a page into still panels, and Images to Video shows them one after another with a voice. Manga panels are like a storyboard for an anime, so the idea is to **bring each panel to life with an AI image-to-video model**: a few seconds of motion per panel (hair and clothes moving, a blink, a mouth talking, rain falling, a slow camera move), then put the clips together with the voice. In the end: an anime made from a manga chapter.

Not full animation (every movement between panels): each panel stays the same shot it is in the manga, it just moves a little. How long and how much it moves is one of the things to test.

## 2. Is it doable?

**Partly, and it's the most uncertain spec.** Image-to-video AI exists and works on single images, but:
- It's **slow and heavy**: minutes of GPU time per few seconds of video, and a chapter has 100–300 panels.
- It's trained mostly on **color video**: black-and-white manga panels may come out wrong (colors made up, lines smeared). Colorizing first (spec 26) may be needed.
- **Consistency**: each panel is animated on its own, so a character can look different from panel to panel. Character sheets (spec 38) might help.
- **Text in the panel**: speech bubbles and sound effects would wobble with the picture. They'd need to be erased first (the same erasing as Translate, spec 01) and the voice does the talking.
- **This PC's GPU (RX 6700 XT, 12 GB, AMD)**: most open video models are made for NVIDIA cards and need more memory. Whether any run well on it is the first thing to find out.

A cheap version with no video AI is possible right now and might already look good (option A below).

## 3. What's already true

| Claim | Status |
|---|---|
| Panels are saved one image each, in reading order | ✅ Pages to Panels |
| Images to Video makes a video from images with a voice, each image as long as its line | ✅ |
| Magi finds where the text and the characters are in each panel | ✅ (full model: text boxes, characters, who says what) |
| A depth model or image-to-video model in the app | ❌ none yet |
| The text can be erased from a panel | ❌ planned in spec 01 (Translate) |

## 4. Options (to research)

| Option | What | Notes |
|---|---|---|
| **A. "2.5D" motion, no video AI** | A slow zoom or pan across each panel ("Ken Burns"), or a parallax effect: a depth model (e.g. Depth Anything) splits the panel into near and far layers that move a little differently | Cheap, fast, works on any GPU, and the drawing stays exactly as drawn. A good first step and a fallback. Spec 35's "closer shots" camera moves fit here |
| **B. Open image-to-video models on this PC** | Models to compare (from what's known; check what's current): Wan (image-to-video), LTX-Video (fast, smaller), HunyuanVideo image-to-video / FramePack (made for less GPU memory), CogVideoX image-to-video, Stable Video Diffusion. Anime-specific: ToonCrafter (moves between two drawn frames), AnimateDiff-based setups | Free, private, no limits. Slow, and AMD support on Windows is the big question (PyTorch with ROCm works here for Magi; some of these need NVIDIA-only parts). Memory: 12 GB may only fit the small versions |
| **C. Online video AI (paid)** | Services like Kling, Runway, Luma, Google Veo, OpenAI Sora, MiniMax Hailuo, Pika (check which exist and what they cost) | Best quality and fast, but costs money per second of video (a chapter could be hundreds of clips), needs an account and internet, and has content rules. Uploading copyrighted manga pages to them is a question too |
| **D. A mix** | Option A for most panels, video AI only for the key ones (action, a dramatic face) | Keeps the time and cost down |

**Per panel, the AI also needs a direction** of what should move. That could be written automatically from what Magi and the text say ("the woman scolds the man, she points at him"), from a vision LLM looking at the panel, or picked by hand for key panels.

## 5. Files to change (later)

| File | Change |
|---|---|
| A new `animate_panels.py` | Option A (zoom/pan/parallax) and the chosen video model, panel in, short clip out |
| `VideoCreatorFromImages.py` | Use a panel's clip instead of its still image, timed to the voice (loop or slow it to fit) |
| `gui_classes/` (Images to Video settings) | "Animate panels: Off / Camera moves / AI" and how long each clip is |
| `requirements.txt` + lock | The depth model and/or video model (shared venv: install on purpose) |

## 6. Steps

- [ ] Option A first: zoom/pan and depth parallax on ~20 panels from 2–3 test chapters (black-and-white manga, a color comic); the user watches and decides if it's worth building.
- [ ] Find out which open image-to-video models run on this PC (RX 6700 XT, 12 GB, PyTorch ROCm on Windows) and how long 3 seconds of one panel takes.
- [ ] The same ~20 panels with 2–3 video models (open and, if the user wants, one paid service on a few panels): black-and-white as is, colorized (spec 26), and with the text erased.
- [ ] The user watches them side by side and picks: which option, how long a clip, how much motion.
- [ ] Only then: build it into Images to Video, on a short chapter first.

## 7. How to test

| Check | Pass |
|---|---|
| The user's viewing test | The animated panels look clearly better than still ones, and don't look broken (melting faces, made-up text) |
| Faithful to the manga | The drawing, the characters and the composition stay recognizable |
| Time | Known per panel and per chapter on this PC (and cost per chapter for a paid service) |
| Voice | Each clip lasts as long as its line, like the still images today |

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Large (option A alone: Small–Medium) |
| Value | Experimental. Possibly very high for videos people would watch; unknown until tried |
| Risk: time | Hours of GPU time per chapter with open models |
| Risk: cost | Paid services charge per second of video; a chapter could cost a lot |
| Risk: quality | Black-and-white input, consistency between panels, made-up details |
| Risk: copyright | An animated version of someone's manga is a derivative work: keep it for personal use; don't upload pages to services whose terms don't allow it |
| Open questions | How long should each clip be (match the voice line, or a fixed 2–4 s)? How much motion? Black-and-white or colorized? Open models only, or paid ones too? Every panel, or only key ones? |

## 9. Sources

- The user's idea, 2026-11-24 (Windows PC session, spec 10)
- What the app does today: `magi.py` (panels, text, characters), `VideoCreatorFromImages.py`
- Models and services named above are from what's known as of late 2026: check each one's current version, license, GPU needs and price before testing
