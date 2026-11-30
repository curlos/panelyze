# 47. Koharu's text detector, and erasing only the letters

Related: [#1 translate Japanese pages](01-translate-japanese-pages.md), [#46 better translators](46-better-translators.md), [#36 better text reading](36-better-text-reading.md)

New item, not on the roadmap yet. **Started from spec 1's benchmarks (2026-11-27)**: the detector was run on 33 pages; not built into the app.

## 1. Summary

Translate finds the text with Magi. Magi's text boxes have junk on the art (emblems, logos, birds) and cut vertical columns into pieces, and sound effects are only guessed by size. [Koharu](https://github.com/koharu-rs/koharu)'s detector, RF-DETR Seg trained on Manga109 ([mayocream/koharu-layout-highres](https://huggingface.co/mayocream/koharu-layout-highres), Apache-2.0, 186 MB), gives one clean box per block, tags sound effects as their own class, finds bubbles with their outline, and gives a mask over each word's letters.

Use it for Translate's text boxes, and keep Magi for panels. The masks also allow erasing only the letters, the way Koharu does, instead of the whole box.

## 2. Is it doable?

Probably. It runs on the RX 6700 XT at 1440 px. The hard part is packaging: the `rfdetr` package needs transformers 5 and a newer huggingface-hub, which break Magi and Hayai. It has to be kept apart from them, either by exporting the model to ONNX (no `rfdetr` at run time) or by loading it without the package.

## 3. What's already true

| Claim | Status |
|---|---|
| Panels | ✅ Same as Magi's (130 of 131): no reason to switch for panels |
| Text boxes | ✅ 322 against Magi's 413: no junk, one box per block, 61 sound effects as their own class. Its mistakes: two neighbouring Polish bubbles merged; a background "THERE…" called a sound effect |
| Speed | ✅ 1.4 s a page at 1440 px (0.5 s at 1200 px), against Magi's 0.2 s |
| Full size | ⚠️ 1920 px (its training size) needs 14.65 GB for attention: doesn't fit on a 12 GB AMD card. 1440 px keeps 96% of the 1920 px text boxes. Mac (M1) not measured |
| Package clash | ✅ Run in a separate venv on top of the app's PyTorch for the benchmark |
| Erasing today | ✅ The whole box: flat bubbles filled, LaMa on art at 512 px. Koharu fills plain paper with one colour, uses OpenCV's Telea for gradients, and LaMa at the page's own size (up to about a megapixel) for the rest, only under the letters |

Details and pictures: `benchmarks/translate.md`, "Koharu's detector against Magi".

## 4. Recommended approach + alternatives

1. **Get it running without `rfdetr`:** export to ONNX once (in a throwaway venv) and run it with ONNX Runtime, or load the weights with plain PyTorch. Check it gives the same boxes as the benchmark.
2. **Also try** the two other free text detectors on the same 33 pages: [comic-text-and-bubble-detector](https://huggingface.co/ogkalu/comic-text-and-bubble-detector) (RT-DETR-v2, Comic Translate) and [yolo11-manga-seg](https://huggingface.co/chiqui7/yolo11-manga-seg) (MIT). Pick the best for quality, speed and licence.
3. **Use it in Translate** for the text boxes and sound effects (replacing `is_left_alone`'s size guess); Magi keeps panels and stays the fallback.
4. **Erase only the letters** with the masks, and run LaMa at the page's own size (up to about a megapixel) instead of 512 px. Compare by eye on the test chapters.
5. Downloaded like Hayai and LaMa (Settings → Storage, the "one time only" download step).

| Alternative | Why not |
|---|---|
| Install `rfdetr` in the app's venv | Breaks Magi and Hayai (transformers 5) |
| Magiv3 | 10× slower than Magi v2 and no better for text boxes (benchmarks) |
| Replace Magi for panels too | Same panels; Magi also gives who says what |

## 5. Files to change

| File | Change |
|---|---|
| `translate.py` | The detector, its download, and using its boxes and masks; LaMa at page size |
| `storage.py` | Its row in the Translate group |
| `requirements.txt` + lock | `onnxruntime` if the ONNX route is chosen (shared venv: install on purpose) |
| `README.md`, `DEVELOPING.md`, `benchmarks/translate.md` | What finds the text now; the comparison |
| Tests | Boxes, sound effects, masks, the fallback to Magi |

## 6. Steps

- [ ] Run it without `rfdetr` (ONNX or plain PyTorch); same boxes as the benchmark; Windows and the Mac.
- [ ] Compare the two other detectors on the 33 pages.
- [ ] Use the best for Translate's text boxes and sound effects, Magi as fallback.
- [ ] Erase only the letters; LaMa at page size; compare by eye.
- [ ] Storage row and download step; tests; docs.

## 7. How to test

| Check | Pass |
|---|---|
| The 33 benchmark pages | No junk boxes on the art; sound effects tagged |
| Whole test chapters | Lettering at least as good as with Magi's boxes, checked by eye |
| Speed | Under about 2 s a page on the RX 6700 XT; Mac measured |
| No new detector downloaded | Translate works as today (Magi) |

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Medium–Large |
| Value | Medium–High: cleaner boxes, sound effects found, less of the art erased |
| Risk | The ONNX export may not work; slower per page; 12 GB cards can't run it at full size |
| Open questions | Which detector wins? Is 1440 px good enough on the Mac too? |

## 9. Sources

- Spec 1 session, 2026-11-27: `benchmarks/translate.md`; [Koharu](https://github.com/koharu-rs/koharu); [RF-DETR](https://github.com/roboflow/rf-detr)
