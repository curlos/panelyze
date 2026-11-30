# Spec 43: Rename "Panel-By-Panel" to "Pages to Panels"

Written 2026-11-24 on the Windows PC, from the spec 10 session (the user's idea while testing). Planning only: no app code was changed. Build it after spec 10 and spec 40 are merged: both change many of the same files (spec 10 `PipelineView.py`; spec 40 type fixes and a code review across the app). Best done before the first public release (spec 40's last part, 19), so no user ever sees the old name or has an old `Panel-By-Panel` folder.

## 1. Summary
"Panel-By-Panel" says how the result is read, not what the tab does. The other tabs name their job ("Download", "Upscale Images", "Images To Video"). Rename the tab to **"Pages to Panels"**: what goes in and what comes out, like "Images to Video". The Pipeline then reads "Download → Pages to Panels → Upscale Images → Images to Video".

At the same time, use **lowercase "to"** in the names, as common title case does (Chicago, AP, Apple: short words like "to", "and", "of" stay lowercase in the middle of a title):

| Now | New |
|---|---|
| Panel-By-Panel | **Pages to Panels** |
| Images To Video | **Images to Video** |
| Text-To-Speech | **Text-to-Speech** |

## 2. Is it doable?
**Yes, small.** It's almost only text. The two things that need care are names that are *saved* (the start tab setting, the output folders) so nobody's settings or files get lost.

## 3. What's already true (checked 2026-11-24 on `main`, `e321a17`)

| What | Where | Note |
|---|---|---|
| How often the names appear | "Panel-By-Panel": 218 times in 63 files; "Images To Video": 97 in 37; "Text-To-Speech": 18 in 9 | About half in tests and docs |
| The tab list and icons | `TAB_NAMES` and the icons in `gui_classes/AppBar.py:42-53` | The visible names |
| The views by tab name | `gui.py:296-298`, `gui_classes/PipelineView.py:782-784` | Dictionaries keyed by the name |
| Pipeline steps | `PIPELINE_STEPS`, step folders `"2-panel-by-panel"`, `"4-images-to-video"`, final-result texts (`PipelineView.py:31-50`), and many `step == "Panel-By-Panel"` checks | The step folders are inside each Pipeline run's output folder |
| **Saved: the start tab** | `"start_tab": "Panel-By-Panel"` (`default_settings.py:74`), picked in Settings (`AppSettingsView.py:69`) and saved by name | `get_start_tab` (`gui.py:105-111`) already maps an old name: "MangaDex Downloader" → "Download". An unknown name falls back to "Panel-By-Panel" |
| **Saved: the output folders** | `OUTPUT_SUBFOLDERS` (`default_settings.py:29-35`): `"Panel-By-Panel"`, `"Upscaled Images"`, `"Videos"`, `"Downloads"`, `"Pipeline"` | The other folders are named after what's **in** them, not after the tab |
| Setting keys and code names | `output_directory_panel_by_panel`, `MagiPanelByPanelView`, `magi.py` stage names | Internal; never shown |
| Text-To-Speech labels | `gui_classes/TextToSpeechAzure.py:43,122`, `PipelineView.py:177`, messages in `TextToSpeech.py` | `tests/test_gui.py:109` finds a control by its label |
| Docs | `README.md`, `DEVELOPING.md`, `ROADMAP.md`, `HANDOFF.md`, `tests/manual-test-links.md`, `benchmarks/`, and the specs | Finished specs and dated benchmark notes are history |

## 4. Recommended approach + rejected alternatives

| Option | Verdict | Why |
|---|---|---|
| **Rename what's shown: the tab, Pipeline steps, the Status view, Settings texts, messages, docs** | ✅ **Recommended** | That's what the user sees |
| **Start tab: map the old saved names to the new ones** in `get_start_tab`, like "MangaDex Downloader" | ✅ | Without it, someone who picked "Images To Video" would land on the default tab |
| **Output folder: `Panels` for new output** (`OUTPUT_SUBFOLDERS`), like "Upscaled Images" and "Videos" | ✅ **Chosen by the user (2026-11-24)** | Named after what's in it, like the others. The old `Panel-By-Panel` folder is left where it is, not moved: the app never reads old output by itself (the user picks the input folder) |
| Output folder: `Pages to Panels` | ❌ | Matches the tab, but not the other folders |
| Output folder: keep `Panel-By-Panel` | ❌ | Nothing changes on disk, but the old name stays visible in Explorer/Finder |
| **Pipeline step folders named after what's in them, like the output folders: `1-downloads`, `2-panels`, `3-upscaled-images`, `4-videos`** (now `1-download`, `2-panel-by-panel`, `3-upscale-images`, `4-images-to-video`, in `PIPELINE_STEP_FOLDER_NAMES`) | ✅ **Chosen by the user (2026-11-24)** | Matches `Downloads`, `Panels`, `Upscaled Images`, `Videos`. Old Pipeline runs keep their folders |
| Keep the setting keys and code names (`output_directory_panel_by_panel`, `MagiPanelByPanelView`, file names) | ✅ | Renaming a setting key would lose a folder the user picked in the packaged app; renaming files is churn for no visible gain |
| Save a Pipeline's output into the normal folders (`Downloads`, `Panels`, ...) instead of its own run folder | ❌ (asked by the user, 2026-11-24) | Each step works on the whole folder the step before saved to: in the shared `Downloads` folder that's every series ever downloaded. One run's files together are also easy to find and delete, and old files can't mix in. The Pipeline's Download step already copies a chapter that's in `Downloads` instead of downloading it again (`get_library_directory`, `utils.py`) |
| Later, its own spec: the Pipeline's Download step also puts what it downloads into `Downloads`, as a hard link (no extra disk space), so the Download tab and later Pipelines find it | Later | Today the copy only goes one way (`Downloads` → Pipeline). The user would have one place to look for downloads. Needs care where hard links don't work (another drive: copy instead, like `link_or_copy_file` in `gui_classes/UpscaleImagesView.py`) |
| Rename finished specs and dated benchmark notes | ❌ | They record what was true then. Living docs and specs not built yet are updated |
| "Split Into Panels", "Cut Out Panels", "Extract Panels", "Find Panels" | ❌ | The user picked "Pages to Panels". "Find Panels" undersells it (it also saves each panel) |

## 5. Files to change + existing functions to reuse

| File | Change | Size |
|---|---|---|
| `gui_classes/AppBar.py` | Tab names and icon keys | ~4 lines |
| `gui.py` | View dictionary; `get_start_tab` maps "Panel-By-Panel" → "Pages to Panels" and "Images To Video" → "Images to Video"; the fallback becomes "Pages to Panels" | ~6 lines |
| `default_settings.py` | `"start_tab": "Pages to Panels"`; `OUTPUT_SUBFOLDERS["output_directory_panel_by_panel"] = "Panels"`; comments | ~5 lines |
| `gui_classes/PipelineView.py` | Steps, step folders, final-result texts, step checks, "Text-to-Speech" | ~20 lines |
| `gui_classes/MagiPanelByPanelView.py`, `ImagesToVideoView.py`, `JobView.py`, `AppSettingsView.py`, `UpscaleImagesView.py`, `MangaDexDownloaderView.py`, `ReadingDirectionSetting.py`, `TextToSpeechAzure.py`, `TextToSpeech.py`, `magi.py`, `utils.py`, `janai.py`, `VideoCreatorFromImages.py` | Shown texts, messages and comments | ~40 lines |
| `tests/` | The names in tests (`test_pipeline.py` has 32); a test for the old start tab names | ~60 lines |
| `README.md`, `DEVELOPING.md`, `ROADMAP.md`, `HANDOFF.md`, `tests/manual-test-links.md`, open specs | The new names | ~40 lines |

Reuse: the "MangaDex Downloader" → "Download" mapping in `get_start_tab` (`gui.py:108-110`).

## 6. Steps (todo)
- [ ] Merge specs 10 and 40 into `main` first, then `git merge main` here
- [ ] Rename in the app code (section 5), keeping setting keys and code names
- [ ] `get_start_tab`: map the old names; test it
- [ ] Output folder `Panels` and Pipeline step folders `1-downloads`, `2-panels`, `3-upscaled-images`, `4-videos`; check that nothing reads `Panel-By-Panel` as a folder name any more (`git grep`)
- [ ] Tests: update the names; fast tests pass
- [ ] Docs: living docs and open specs; leave finished specs and dated benchmark notes
- [ ] By hand on the Mac and the Windows PC: every tab's name, the Pipeline review and steps, the Status view, Settings → start tab (with "Panel-By-Panel" saved from before), where the panels are saved

## 7. How to test it
- Fast tests (`python -m pytest`).
- `git grep -n "Panel-By-Panel\|Images To Video\|Text-To-Speech"` afterwards: only history (finished specs, benchmark notes) and the old-name mapping should be left.
- By hand: start the app with `start_tab` saved as "Panel-By-Panel", then as "Images To Video": it opens on the renamed tab.

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Small (~170 lines, nearly all text) |
| Value | Low–Medium: clearer for new users; the Pipeline reads as a sentence |
| Risk: saved names | The start tab is mapped; setting keys are kept; the old output folder is left alone |
| Risk: merge conflicts | It touches many files that other worktrees change too (specs 10, 32, 40). Build it after 10 and 40 are merged, when few worktrees are open, and merge it soon after |
| Decided | Output folder: `Panels`; Pipeline step folders: `1-downloads`, `2-panels`, `3-upscaled-images`, `4-videos` (the user, 2026-11-24) |
| Open | The class and file names (`MagiPanelByPanelView.py`) keep the old name. Fine, or rename them too? |

## 9. Sources
- Code on `main` (`e321a17`): `gui.py`, `default_settings.py`, `gui_classes/AppBar.py`, `gui_classes/PipelineView.py`, `gui_classes/AppSettingsView.py`, `gui_classes/TextToSpeechAzure.py`, `TextToSpeech.py`
- Counts with `git grep -o -F`, 2026-11-24
- Title case: the Chicago Manual of Style and AP style lowercase short prepositions such as "to"; Apple's Human Interface Guidelines' title-style capitalization does the same
