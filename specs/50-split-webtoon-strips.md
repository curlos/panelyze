# Spec 50: Split upscaled webtoon strips into pieces

Written 2026-12-02 on the Windows PC, while building [spec 13](13-fit-small-panels-to-screen.md), from the user's question about Eleceed ch. 2. Planning only: no app code was changed for it.

## 1. Summary
Some webtoon chapters come as a few very long strips (Eleceed ch. 2 from Zero Scans: four strips of 690 × 16,000–22,400 px). Upscaled, one strip is a single huge image: at 4K about 2,160 × 70,000 px. That's taller than WebP allows (16,383 px), so the **whole folder is saved as PNG** (about 100 MB a strip), it takes a lot of memory, and at 8K a long strip can't even reach the full width (spec 13 caps it at 16,384 × 16,384 px worth of pixels).

**The idea:** after a strip is upscaled and resized, cut it into pieces of at most 16,000 px tall and save each as WebP 85, like every other image. About 10× smaller, every reader opens them, and no limit is ever reached.

**Simple cuts, no gap detection.** Webtoon readers show the pieces one under another with no space, so a cut through a face or a speech bubble can't be seen. That's how many chapters already come: the other Eleceed ch. 2 upload (OtakuBG) is 36 pieces of 690 × 2,000–2,200 px, cut anywhere.

## 2. Is it doable?
**Yes, small to medium (about an hour).** The cut itself is a few lines (`image.crop` in a loop). The rest is making everything around it expect several images where there was one.

## 3. What's already true (checked 2026-12-02)
| Claim | | Where |
|---|---|---|
| A strip is more than 3× taller than wide and already taller than the picked sharpness | ✅ | `is_strip` in `utils.py` |
| A strip is resized to the width for its sharpness (4K: 2,160 px) | ✅ | `get_sharpness_size` in `utils.py` (spec 13) |
| A folder with an image taller than 16,383 px is saved all as PNG | ✅ | `WEBP_MAX_SIDE` in `UpscaleImagesView.py` |
| Each image is resized and saved once, in one loop | ✅ | `save_upscaled_images` in `UpscaleImagesView.py` |
| MangaDex marks webtoons' reading direction as "webtoon" | ✅ | `reading-direction.txt` next to the download |

## 4. Recommended approach
1. In `save_upscaled_images`, after the resizes: if the image is taller than 16,000 px, save it as `<name>-01.webp`, `<name>-02.webp`, … (pieces of equal height, each at most 16,000 px), instead of one file.
2. Drop the "whole folder as PNG" rule for strips: with pieces, nothing is too tall for WebP any more. (Keep it only for an image too **wide** for WebP, which no real page is.)
3. The names sort right next to the other images (`3-01.webp` comes after `2.webp` and before `4.webp`; check names like `panel_10`).
4. The memory and disk checks stay as they are: the strip is still upscaled whole, then cut.

Not in this spec: cutting before upscaling (it would save memory, but the AI would see the seams), and cutting at blank gaps.

## 5. Files to change
| File | Change |
|---|---|
| `gui_classes/UpscaleImagesView.py` | `save_upscaled_images`: cut and save the pieces; the PNG fallback only for an image too wide; remove old pieces of a strip from an earlier run |
| `tests/test_upscale.py` | A strip is saved as WebP pieces in order; a normal folder is unchanged |
| Images to Video, the comic file maker | Check what they do with pieces (a slide per piece in a video? one long page in a comic file?) |

## 6. Steps
- [ ] 1. Cut and save the pieces, with tests.
- [ ] 2. Remove the PNG fallback for tall images; old pieces from an earlier run are removed.
- [ ] 3. Check Images to Video and the comic files with a split strip.
- [ ] 4. Real run: Eleceed ch. 2 (Zero Scans) at 4K, open it in a webtoon reader and check the seams can't be seen.

## 7. How to test
- Unit: a 100 × 40,000 px strip comes out as 3 WebP pieces whose heights add up to the full height, in order; a folder without strips is unchanged.
- By hand: Eleceed ch. 2 (Zero Scans, MangaDex) at 4K and 8K; compare the folder size with the PNG version (about 100 MB a strip).

## 8. Size, risks, open questions
| | |
|---|---|
| Size | Small–Medium |
| Value | Low–Medium: only for webtoons that come as long strips |
| Risks | Readers that show one image per page (not a scroll) would show a cut piece on its own page. A video would show each piece as its own slide |
| Questions | Piece height: as tall as WebP allows (16,000 px), or screen-sized pieces (e.g. 2,000 px) like many uploads? |

## 9. Sources
- WebP's size limit: 16,383 × 16,383 px ([libwebp](https://developers.google.com/speed/webp/faq#what_is_the_maximum_size_a_webp_image_can_be)).
- Spec 13's real run on Eleceed ch. 2 (2026-12-02): `benchmarks/test-chapters.md`.
