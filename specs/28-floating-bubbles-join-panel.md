# 28. Join floating speech bubbles to the panel of the character who says them

Related: [benchmarks/webtoons.md](../benchmarks/webtoons.md) · [benchmarks/panel-cropping.md](../benchmarks/panel-cropping.md) · [#02 untested checks](02-untested-checks.md) and [#19 release](19-github-release-app.md) (the bundled model file changes)

**Built together with [spec 49](49-every-panel-and-line-once.md) and spec 35 part C in the `49-28-35c-panels-and-bubbles/` worktree (2026-12-01):** one plan, one review, one merge. Order: 28's model step first (add the speaker parts, check panels are unchanged), then 49, then the rest of 28, then 35 part C. The merges are measured with 49's check script (lines in no panel or in 2+).

New item, not on the roadmap yet. This is a plan only: no app code was changed. Researched 2026-11-20.

## Before and after

**Eleceed ch. 2:** "MR. CAT!" was an image of its own, before the cat. Now it's in the cat's image.

![Eleceed, MR. CAT! joined to the cat](../benchmarks/images/webtoons/7-bubble-joins-its-speaker.webp)

**Eleceed ch. 2:** the white strip under panel 21 was one "panel" holding 3 bubbles. It's split between them: "Ah. Yessir…" joins its speaker's panel (whole, and no longer shown twice), and the other two stay together.

![Eleceed, a strip of bubbles split between two panels](../benchmarks/images/webtoons/8-bubble-split-between-panels.webp)

**Lookism ch. 553:** two floating bubbles and the man running were 3 images. Now they're one.

![Lookism, floating bubbles joined to the panel below](../benchmarks/images/webtoons/9-floating-bubbles-joined.webp)

## 1. Summary

Webtoons put speech bubbles in the white space **between** panels. Magi boxes each one as its own "panel", so the reader sees the line on one swipe and the character saying it on the next (Eleceed's "MR. CAT!", many in Lookism).

**The idea is the same for every format (the user's call, 2026-12-01):** a speech bubble is best shown together with the character saying it, as long as the image doesn't get too big. It's most common in webtoons, but it can happen in manga and comics too (rarer: a bubble sitting fully in the gap between panels). Spec 49's Log check (lines in no panel) shows whether the manga test chapters have it.

Plan:
- Split each bubble-only panel into **one piece per bubble**, never through text.
- Attach each piece to the panel of the character who says it, using **Magi's own speaker links**.
- Those links come from three tiny parts of Magi (about 1 MB in half precision, as the model file saves them) that run on what the fast panels model already computes, so there's no slow model and no extra time.

## 2. Is it doable?

Yes. The hard part (who says what) is already learned by Magi. The rest is geometry this project already does: splitting at quiet rows, growing panels within limits.

## 3. What's already true (checked 2026-11-20)

| Claim | Check | Status |
|---|---|---|
| Only the slow full model can link text to characters | **No.** The full model's weights, by part: `ocr_model` 1,542 MB (reads text), `crop_embedding_model` 343 MB (same character across pages), `detection_transformer` 174 MB (in the fast model), **`text_character_matching_head` 1.1 MB**, **`text_tail_matching_head` 0.8 MB**, **`is_this_text_a_dialogue` ~0 MB** | ⚠️ |
| The small heads need only what the fast pass computes | Yes. In `magi_model/modelling_magiv2.py`: `_get_text_character_affinity_matrices` uses the per-box `obj` tokens + the `t2c` token; `_get_text_tail_affinity_matrices` uses `obj` tokens; `_get_text_classification` uses `obj` tokens. All come from the detection transformer the fast model already runs. | ✅ |
| Every character gets its own box | Yes: label 0, one box per character (a group of 10 → 10 boxes) | ✅ |
| How a speaker is picked | For each text box, the most likely character, kept if the score is over 0.35 (`text_character_matching_threshold`). Learned from training data, not a hand-written "tail points at character" rule. | ✅ |
| The fast model leaves these parts out | `PANELS_MODEL_PARTS = ("detection_transformer.", "bbox_predictor.", "class_labels_classifier.")` in `magi.py`; `panels_fp16.safetensors` is 87 MB | ✅ |
| Speaker accuracy | Magi v2 paper, Table 3 (average precision on PopManga-X, seen / unseen series): speaker links **0.75 / 0.75** (Magi v1: 0.52 / 0.56), tail links 0.98 / 0.98, dialogue or not 0.99 / 0.99. Looked up 2026-12-01 (read through a summary of the HTML paper: check the PDF's Table 3 before quoting). So about 1 speaker link in 4 can be wrong, which is why a piece falls back to its tail's panel, then the panel below, and never moves past the size limits. | ✅ |

## 4. Recommended approach + rejected alternatives

**Main test case (from the user): Lookism ch. 553, panels 202–204,** originally in `~/Documents/Panelyze/Webtoon Test/…/Oemo Jisangjuui/Ch. 553 - DIVINE ORDER [02]/`. That folder is no longer kept (2026-11-21), so regenerate it; see §7.

| Panel | What's in it |
|---|---|
| 202 | Close-up of a smiling face, "WE GO WAY BACK", "?!", and at the bottom the top edge of the next bubble |
| 203 | **Bubble-only, with 3 separate texts**: "YOUR REACTION IS MAKING ME SAD..", the free text "THIS IS BAD" (no bubble: a thought or narration), "YOUR LITTLE BROTHER'S HERE" |
| 204 | The man in the green jacket, with the bottom of a bubble and its tail pointing at him, but **no words**: they're in 203 |

So a bubble-only panel can hold **several bubbles from different speakers**. Moving it whole into one neighbour would be wrong.

**Steps of the approach:**
1. **Add the 3 small heads to the fast model:** add `text_character_matching_head.`, `text_tail_matching_head.` and `is_this_text_a_dialogue.` to `PANELS_MODEL_PARTS`, and rebuild `panels_fp16.safetensors` with `build_panels_model_file`. In `find_panels`, also compute, from tokens it already has, for each text box: `is_essential_text` (whether it's dialogue; the same key the full model uses, so the left-to-right and 4-koma reordering keeps it lined up), `speakers` (the speaker's character box, or `None`) and `tails` (its tail box, or `None`), plus `characters`. Boxes, not indices, so `find_webtoon_panels` can shift them by each window's top; add `speakers` and `tails` to the key lists in `reorder_page_result_left_to_right` and `reorder_page_result_four_koma`.
   - **A stale model file (checked 2026-12-01):** `load_panels_magi_model` only builds the file when it's **missing**; a file without the heads raises "incomplete … Delete and try again". After the merge that's `main` and every worktree. So when running from source, a file missing parts is rebuilt once automatically; the packaged app still raises the error.
   - **In this worktree the file is a hard link** to main's copy (and other worktrees'). `build_panels_model_file` writes a `.tmp` and `os.replace`s it, which makes a new file, but remove the link first anyway and check main's file is unchanged (SHA-256) afterwards.
2. **Find bubble-only panels:** dialogue, no character inside, and at most 10% of the panel outside its bubbles isn't white (`BUBBLE_ONLY_MAX_ART`). Edge detail (`get_detail`) was tried first, but painterly art scores as low as bubbles (Lookism 204: 1.6%); "not white" separates them (bubble-only panels 0–5%, art with a bubble 30–90%, measured 2026-12-01).
3. **One piece per bubble:** cut the bubble-only panel at the quiet rows *between* its text boxes (reuse the cut search in `split_tall_panel`, which never cuts through text).
4. **Attach each piece**, in this order:
   1. To the panel containing its **speaker's** character box.
   2. Else to the panel its **tail** points into.
   3. Else (webtoons) to the next panel below.
   4. Free text with no speaker, like "THIS IS BAD", stays with the nearest piece or as its own image.
5. **Limits:** never cut text; the merged crop stays under 2 phone screens (`TALL_PANEL_SCREENS`, the same limit "Split very tall panels" uses, so a joined image is never split again), the piece is near the panel (at most half the strip's width away, `FLOATING_BUBBLE_MAX_GAP`: a chapter's title card isn't a floating bubble), and it takes no more than `PANEL_GROWTH_LIMIT` of any other panel or covers another piece that went elsewhere (speakers in crossing order). A piece whose speaker's panel doesn't fit tries its tail's panel, then the panel below. If none fits, it stays its own image. Nothing is ever lost.
6. **Webtoon mode first, then manga and comics if the test chapters show it.** Manga already keeps most bubbles with their panels through `get_grown_panels`; a bubble in no panel at all would still need this. **Manga and comics: skipped (the user's call, 2026-12-03).** On the 1,235 manga pages tested, one bubble ended up alone in an image away from its speaker (Komi-san doujinshi ch. 2 page 9), and it's already read right after her panel. A rectangle around her panel and that bubble would take in the small panel under it, so joining wouldn't help there. One Piece ch. 225 page 13 (Blackbeard's bubbles high above small characters) is already one image. So joining stays in webtoon mode only.

**Bonus, as a follow-up:** `is_this_text_a_dialogue` lets the speech-bubble rules in `get_grown_panels` skip sound effects and margin captions directly. That could replace some of today's geometry checks.

**Rejected:**

| Alternative | Why not |
|---|---|
| Load the full model for speakers | It's slow every time: the 1.5 GB text reader runs on every text box. And the speaker link doesn't need it. |
| Merge the whole bubble-only panel into the panel below | Wrong when it holds bubbles from different speakers (Lookism 203) |
| A hand-written "follow the tail" rule | Magi's learned link already uses the tail and more, for free |

## 5. Files to change + what's reused

| File | Change |
|---|---|
| `magi.py` | `PANELS_MODEL_PARTS` (+3 heads); `load_panels_magi_model` rebuilds a stale file from source; `find_panels` returns `speakers` / `tails` / `is_essential_text` per text box and the character boxes; new `join_floating_bubbles(panels, …)` called in `find_webtoon_panels` after `get_webtoon_safety_net` and before `remove_repeated_webtoon_panels` (webtoon text is listed twice from overlapping windows: drop the repeats first) |
| `magi_model/panels_fp16.safetensors` | Rebuilt (about 88 MB instead of 87: the heads are about 1 MB in half precision). It's bundled in the Mac app: `build_mac_app.sh` only built it when missing, so it calls `magi.load_panels_magi_model()` instead, which also rebuilds a stale file. The Windows app ([#32](32-windows-app.md)) and the one-program build ([#42](42-one-program-app-with-flet-build.md)) aren't built yet; their build scripts must make the model the same way. Also #02 / #19. |
| Reused | `split_tall_panel`'s quiet-row search, `get_detail`, `get_overlap_area`, `get_box_area`, `PANEL_GROWTH_LIMIT`, `PHONE_SCREEN_HEIGHT_RATIO` |
| Tests | `tests/test_webtoon.py`: a bubble-only panel with 2 bubbles and 2 speakers → each joins its speaker's panel; a bubble that doesn't fit stays alone; text never cut |

## 6. Steps

- [x] Look up the speaker-link accuracy in the Magi v2 paper.
- [x] Rebuild the panels model with the 3 heads; check that `load_panels_magi_model` loads it and that panel results are **identical** on Shachou ch. 3 (the heads don't change detection).
- [x] Expose speakers/tails/dialogue from `find_panels`. Draw them on Lookism page images (lines from each text to its speaker) and check by eye on 2–3 chapters.
- [x] Implement `join_floating_bubbles` with the limits above + tests.
- [x] Before/after of Lookism 202–204 first, then all merges on Eleceed ch. 2 and Lookism ch. 553.
- [x] Re-run the 10 webtoons; update `benchmarks/webtoons.md`.

## 7. How to test it

| Check | Pass |
|---|---|
| Lookism 202–204 | "YOUR LITTLE BROTHER'S HERE" is in the same image as the man in 204; no text cut; the leftover bubble edges at the bottom of 202 and the top of 204 are gone or whole |
| Eleceed "MR. CAT!" | Joined to the panel of whoever says it |
| Every merge (a before/after sheet, like `Everything left out.png`) | Checked by eye; no merged image over 2 phone screens tall |
| Panel detection unchanged | Same panels as before on Shachou ch. 3 with the rebuilt model file |
| Speed | Finding panels on Shachou ch. 3 no slower than before on the same computer (about 11 s was on the Mac) |
| Fast + e2e tests | All pass |

The old Lookism folders in `~/Documents/Panelyze/` are no longer kept (2026-11-21). Download Lookism ("Oemo Jisangjuui") ch. 553 from MangaDex into the spec's own folder (`~/Documents/Panelyze/<worktree-folder>/`), run Pages to Panels in Webtoon mode, and find panels 202–204 again (the numbers can shift a little).

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Medium (1–2 sessions) |
| Value | Medium–high: the user noticed it while reading; speaker + line on one screen reads naturally |
| Risk: wrong speaker links | A piece is only moved within the size limits; a wrong link can make an odd pairing but never loses text. Check accuracy by eye first. |
| Risk: model file change | The app bundles `panels_fp16.safetensors`; a stale file would be missing the heads. The existing check of required parts in `load_panels_magi_model` turns that into a clear error in the app; from source, a stale file is rebuilt automatically (added by this spec: before, only a missing file was). |
| Open question | Also use `is_this_text_a_dialogue` to simplify the bubble rules in `get_grown_panels`? |
| Decided (2026-12-01) | Same idea for manga and comics as for webtoons; built for webtoons first, and for manga too if spec 49's check finds bubbles in no panel there |
| Decided (2026-12-03) | Webtoons only: on manga it came up once in 1,235 pages, where it wouldn't help (see step 6) |

## 9. Sources

- Measured: full model weights by part (`~/.cache/huggingface/hub/models--ragavsachdeva--magiv2/snapshots/fbc890…/pytorch_model.bin`).
- Code: `magi_model/modelling_magiv2.py` (`predict_detections_and_associations`, `_get_text_character_affinity_matrices`, `_get_text_tail_affinity_matrices`, `_get_text_classification`), `magi.py` (`PANELS_MODEL_PARTS`, `build_panels_model_file`, `find_panels`, `split_tall_panel`).
- Magi v2 paper (speaker accuracy): "Tails Tell Tales: Chapter-Wide Manga Transcriptions with Character Names" (Sachdeva et al., 2024).
