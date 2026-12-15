# Video benchmarks

Making a voiced video with Images To Video, and the whole Pipeline.

See [the overview](README.md) for the machine, the test chapters, and what "panels" and "pages" mean.

## 5 panels (Shachou panels 14–18), old code vs new

| Step | Before | After |
|---|---|---|
| Reading the text (Magi) | 36.1 s | 19.4 s |
| Voice-over | 1.8 s | 1.3 s |
| Writing the video | 5.6 s | 1.6 s |
| **Total** | **43.9 s** | **22.7 s** |

Panel 16 has only "...!", which used to crash the voice-over. It's now skipped and shown for 1 second.

## Pipeline: 2 pages → 14 panels → video, old code vs new

| Step | Before | After |
|---|---|---|
| Panel-By-Panel | 4.6 s | 30.2 s (now also reads the text on the 2 pages) |
| Video: reading the text | 86.2 s (reads the 14 panels) | 0 s (uses what Panel-By-Panel read) |
| Video: voice-over | 14.7 s | 4.8 s |
| Video: writing | 21.3 s | 5.1 s |
| **Total** | **128.9 s** | **42.3 s** |

## Smaller video speedups

| What | Ran on | Before | After |
|---|---|---|---|
| Joining clips (`compose` → `chain`; every clip is already the full frame size) | 97 panels | 45.2 s | 18.3 s |
| Voice-over (4 lines at a time) | 6 lines | about 4 s (0.67 s each) | 1.0 s |
| Making the same video again (saved Magi results) | 5 panels | 39 s | 8 s |

| Not changed | Ran on | medium (default) | veryfast | ultrafast |
|---|---|---|---|---|
| Video encoder preset | 20 panels | 3.5 s, 5.8 MB | 3.1 s, 5.4 MB | 3.0 s, 16.4 MB |

## The whole Pipeline (Shachou ch. 3: 27 pages → 97 panels, 1080p voiced video)

| Step | Time |
|---|---|
| MangaDex download (27 pages) | 5 s |
| Panel-By-Panel (97 panels + reading the text on the 27 pages) | 4 min 5 s |
| Upscale (97 panels; before the upscale speedups) | 2 min 0 s |
| Images To Video | 1 min 40 s |
| **Total** | **7 min 49 s** |

After this run, Panel-By-Panel got faster (8 lines at a time), and Upscale got about 4× faster (31 s). The download isn't worth speeding up.

## GPU vs CPU in the Windows app (spec 32, Windows PC, 2026-12-06)

Shachou ch. 3's 97 panels into a video with "reading speed" on (Magi reads the text in every panel to time it), the same code on the GPU (RX 6700 XT, the GPU PyTorch) and the CPU (Ryzen 5 7600): **111.4 s on the GPU, 560.4 s on the CPU, about 5× faster.** The same video either way. A video without reading speed, a voice-over or highlighted text boxes doesn't use PyTorch, so it takes the same time on both (and the app doesn't ask about the GPU PyTorch for it).

## Text order inside a panel (spec 35 C)

The lines in a panel are now read row by row: a bubble comes before what's right below it, and a name caption is read last. This is the order Images to Video highlights and voices them in (and the Pipeline's text). See [spec 35](../specs/35-panels-without-repeats-and-closer-shots.md).

Shachou ch. 3 page 1: the name caption was read 6th, before the line right above it. Now it's read last.

![Shachou ch. 3 page 1, the text order before and after](images/text-order/1-shachou-ch3-caption-read-last.webp)

One Piece ch. 567 page 11: the bubble is now read before the sound effect drawn below it.

![One Piece ch. 567 page 11, the bubble read before the sound effect below it](images/text-order/2-one-piece-567-bubble-before-sound.webp)

Shachou ch. 2 page 11: "HAAH?!" is now read before the sound effect at the bottom of the panel.

![Shachou ch. 2 page 11, the bubble read before the sound effect below it](images/text-order/3-shachou-ch2-bubble-before-sound.webp)

Shachou ch. 3 page 6: the small "4th" title is now read before the long caption below it.

![Shachou ch. 3 page 6, the title read before the caption below it](images/text-order/4-shachou-ch3-title-before-caption.webp)

## Highlighted text boxes on black-and-white pages (spec 57, 2026-12-11)

With "Highlight Text Boxes" on, black-and-white pages came out yellow and dark purple: matplotlib draws a one-channel image in its own colors. Fixed by drawing the page as a color image (see [spec 57](../specs/57-keys-in-password-store.md) §8b).

![Highlighted text boxes on a black-and-white page (Dragon Ball ch. 93 p. 2 is in color: turned black and white here to test, like most manga scans): before, matplotlib drew it yellow and purple; after, it stays black and white. Color pages were never affected and stay in color.](images/highlight-text-boxes/1-black-and-white-pages.webp)
*Highlighted text boxes on a black-and-white page (Dragon Ball ch. 93 p. 2 is in color: turned black and white here to test, like most manga scans): before, matplotlib drew it yellow and purple; after, it stays black and white. Color pages were never affected and stay in color.*

## A highlight that follows the voice (spec 69, planned, 2026-12-13)

A marker sweeping across a bubble's rows as they're read needs more frames than today's 5 a second. Writing 10 s of 1080p video of one Spy x Family panel (MoviePy, libx264, Windows PC):

| | Time |
|---|---|
| Today: a still image, 5 fps | 0.58 s |
| A still image, 24 fps | 2.06 s |
| The sweep, 15 fps | 1.22 s (2.1×) |
| The sweep, 24 fps | 1.72 s (3.0×) |

Drawing the marker is cheap (a multiply on a few rectangles); the extra frames are the cost. Details in [spec 69](../specs/69-read-along-highlight.md).

![Spy x Family ch. 1 p. 27 (image 109): today's box on the line being read, and the marker following the voice (two lines read, the third half way)](images/read-along-highlight/2-today-vs-sweep.webp)
*Spy x Family ch. 1 p. 27 (image 109): today's box on the line being read, and the marker following the voice (two lines read, the third half way).*
