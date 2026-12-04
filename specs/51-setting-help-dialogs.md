# Spec 51: A "?" with a picture for every hard setting

Written 2026-12-04 on the Windows PC, **after the work was done** (a retroactive spec). It was built in the `49-28-35c-panels-and-bubbles/` worktree alongside specs 49, 28 and 35 part C, from 2026-12-03 to 2026-12-04, and is merged with them. It started as one row in [spec 49](49-every-panel-and-line-once.md)'s file table ("a '?' after the harder settings") and grew into its own piece of work, so it's written up here.

## Before and after

**"Show full characters"** (Pages to Panels): the same page with the setting off and on.

![Show full characters, off and on](../assets/help/show-full-characters.webp)

**"Smoothing"** (Upscale Images): the same part of a small JPG download at each choice.

![Smoothing at each choice](../assets/help/smoothing.webp)

**"Send the page image"** (Translate): the same Japanese bubble translated without and with the page.

![Send the page image, off and on](../assets/help/send-page-image.webp)

## 1. Summary
Many settings were hard to understand from their label alone ("Show full characters", "Smoothing", "Sharpness", "Send the page image", …). The user had to try them to see what they do.

Now a small **"?"** after each hard setting opens a help dialog. It shows a **picture of a real page with the setting off and on** (or with each choice), then a few plain lines on what each choice does.

## 2. What was built

### Where the "?" is (16 settings, 15 pictures)
| Tab | Settings with a "?" |
|---|---|
| Download (MangaDex / web page settings) | Only keep bigger images (web page min size) |
| Translate | Send the page image, Keep Japanese honorifics |
| Pages to Panels | Reading direction, Group panels by page, Show full characters, Skip text outside panels, Split very tall panels, Split into panels again (no picture) |
| Upscale Images | Upscale model, Sharpness, Smoothing |
| Images to Video | Reading direction (the same shared setting), Highlight text boxes, The box's look, Video shape |
| Settings (gear) | Also save each chapter as a .cbz file |

The pictures are in `assets/help/` (about 2 MB in all, 70–300 KB each) and are bundled in the Mac app (`build_mac_app.sh`).

### How the dialog looks (the user's calls, 2026-12-04)
From top to bottom:
1. **The title**, semi-bold, with an **X** at its right that closes the help (no Close button at the bottom).
2. **The picture.** Clicking it shows it alone at full size, where scrolling or pinching zooms it.
3. **"In the picture: …"**: one small grey line on what the picture shows.
4. **"From *series, chapter, page*."**: where the picture's pages come from, so they can be tried in the app. It sits right under the caption, as one block.
5. **What the setting does**: one or two plain lines, the first one brighter.
6. A thin line.
7. **The choices**, under a small "Options" header, each with its name as a **pill**, like the ones in the pictures: **Off** (and **No**) always first, as it's on the left in the picture, and, for the settings that are checkboxes, **OFF** red and **ON** green in capitals, each after a checkbox (empty, or ticked and blue) like in the pictures (with no "On", like the .cbz help's No / Full quality / Small, it looks like the other choices); any other choice (Light, 1440p, Full quality, …) outlined in blue. The pills hold the bare name only. The text never says which choice is the default (the user's call, 2026-12-04: it only matters on the first run); advice like "best for most series" starts the text after the pill.
8. Another thin line, then **notes and tips** with a purple pill, so they don't look like one more choice.

The dialog's scroll bar is always shown: the picture fills the first screen, so without it the text below could go unnoticed.

**Escape** on the full-size picture closes only the picture and goes back to the help. A second Escape closes the help. "Back" and a click outside the picture also go back.

### How the help text is written
Each help is a list of lines in `SETTING_HELP` (`gui_classes/SettingHelp.py`). A line that starts with a short label before ": " (at most 45 characters, with no ".") becomes a pill. The line that starts with "In the picture: " goes under the picture. Every other line is part of "what the setting does". So adding a help means writing lines, not layout code.

### The pictures (all real pages)
| Setting | Pages |
|---|---|
| Show full characters | Kamisama Hajimemashita ch. 2, page 19 |
| Skip text outside panels | Tonikaku Kawaii ch. 2, page 2 |
| Split very tall panels | SSS-Class Revival Hunter ch. 153 |
| Highlight text boxes, The box's look | Eleceed ch. 2, page 1 |
| Reading direction | Shachou to Sake to Hoshi ch. 4, page 11 |
| Upscale model, Sharpness | Shachou ch. 3, page 13 (the president's eye, upscaled for real) |
| Smoothing | Yotsuba to! ch. 2, page 7 (upscaled for real at each level) |
| Video shape | Dragon Ball (Official Colored) ch. 93 page 3 and ch. 4 page 11 |
| Group panels by page | Shachou ch. 2, pages 1 to 4 (the real folders Pages to Panels made) |
| .cbz | Shachou ch. 3 (real .cbz files) |
| Only keep bigger images | Yotsuba to! ch. 2, pages 4 to 6 (the logo, profile picture and ad are made up) |
| Send the page image | Shachou ch. 3 in Japanese, page 6, translated by TranslateGemma 12B for real, without and with the page |
| Keep Japanese honorifics | Fruits Basket ch. 2, page 3 (the English release kept the honorifics; the Off side is the same bubbles lettered again) |

Every picture was picked by the user from candidates shown first (the user's rule, 2026-12-04: no picture goes into `assets/help/` before they approve the pages). Fan-service pages were avoided.

### Changes made along the way
- **.cbz "Small" is never bigger.** Writing the help showed Small could make a chapter bigger: Yotsuba's small JPG pages went from 3.3 to 4.1 MB as WebP. Now a page whose WebP would be bigger is kept as it is (`save_folder_as_cbz` in `utils.py`), so Yotsuba's chapter goes from 3.3 to 3.2 MB. Full quality stays, for upscaled chapters you want to zoom into (4K, 8K), since Small shrinks them to a tablet's screen. Its description says so (`AppSettingsView.py`).
- **Send the page image** was measured: TranslateGemma 12B took about 35 seconds a page instead of 10 on Shachou ch. 3, and without the page it called the president "he" in 5 lines instead of 1. The help says both.
- **Split very tall panels** says it rarely changes anything outside webtoons.
- **Split into panels again** keeps its tip (turn it on after updating Panelyze): Pages to Panels is the only tab that skips chapters already done, and it checks the pages and the settings but not the app's version.

## 3. Files changed
| File | Change |
|---|---|
| `gui_classes/SettingHelp.py` (new) | `SETTING_HELP` (the text, picture and source of each help), the dialog, the full-size view and the "?" button (`get_help_button`) |
| `gui_classes/WrappingCheckbox.py`, `gui_classes/DropdownTextOptions.py` | A `help_key` argument that adds the "?" after a checkbox's label or next to a dropdown |
| `gui_classes/MagiPanelByPanelView.py`, `SettingsUpscaleImages.py`, `SettingsTranslate.py`, `SettingsImagesToVideo.py`, `HighlightTextBoxesInImages.py`, `SettingsMangaDexDownloader.py`, `ReadingDirectionSetting.py`, `AppSettingsView.py` | `help_key=` on each setting with a "?" |
| `assets/help/*.webp` (15 new) | The pictures |
| `gui_classes/Nord.py` | A lighter grey for secondary text (`TEXT_MUTED`, `#b8bec8`), so it passes WCAG AA (4.5:1) in the dialogs too |
| `gui_classes/MagiPanelByPanelView.py` | Also a spacer at the top of the settings, inside the scrolling column, so Reading direction's label isn't cut off |
| `build_mac_app.sh` | Bundles `assets/help/` |
| `utils.py` | .cbz Small keeps a page as it is when its WebP would be bigger |
| `tests/test_setting_help.py` (new), `tests/test_utils.py`, `tests/test_upscale.py`, `tests/test_panel_output.py` | Every "?" has a help and every help a "?"; every picture exists and has a caption and a source; the dialog's order (picture, caption, intro, choices with Off first, notes); the pills; the full-size view and Escape; .cbz Small never bigger |
| `benchmarks/test-chapters.md` | The chapters downloaded for the pictures |

## 4. Steps
- [x] 1. The "?" button and dialog, with a picture and plain lines, on the Pages to Panels settings first (2026-12-03).
- [x] 2. A "?" on every other hard setting, in every tab and the gear's Settings.
- [x] 3. Real pictures for every help, each picked by the user from candidates.
- [x] 4. The source line under each picture.
- [x] 5. The layout: pills, caption under the picture, intro, choices with Off first, notes apart; plain pills; semi-bold title; scroll bar always shown.
- [x] 6. Escape on the full-size picture goes back to the help.
- [x] 7. .cbz Small never bigger; the Full quality description.
- [x] 8. Tests (`python -m pytest`), and two review subagents (findings fixed or explained in the chat).
- [x] 9. Show full characters' picture: the labels "her head" and "the rest of her" instead of "only her top" and "her legs" (approved 2026-12-04).
- [ ] 10. The user's review of the rest of the dialogs in the app.

## 5. Open questions
- **Reading direction's label cut off** in Pages to Panels (the user's report, 2026-12-04): it showed whole in the browser preview, so a screenshot of where it happens is needed.
- **Keep Japanese honorifics**: a picture from a real translation, with the setting on and off, instead of the re-lettered bubbles? (Offered, not decided.)
- **The scripts that drew the pictures** are outside the repo for now. They could go in `benchmarks/scripts/` so the pictures can be made again (offered, not decided).
