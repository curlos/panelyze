# 14. Folder structure: move the Python files out of the repo root

Related: [#32 Windows app](32-windows-app.md) · [#15 format, lint and CI](15-format-lint-ci.md) · [#23 cleanup](23-cleanup.md)

**Rewritten 2026-12-07** (first written 2026-11-19, when the root had 14 Python files; it has 26 now), and **reviewed the same day** against the code, with a trial run of the move on a throwaway copy (section 3b). **Built right after spec 32** (merged to `main`, not marked done yet), in its own worktree (`14-folder-structure`), before spec 32's Mac test: both packaged apps (Mac and Windows) then only need testing once, for both specs. Spec 32 stays not done until then.

## 1. Summary
26 Python files sit loose in the repo root, next to the README, docs, scripts and data folders. Visitors to the repo see a long list of code files before the README. The plan: move the 25 modules and `gui_classes/` into one `panelyze/` folder: all the code we wrote that the app runs. `gui.py` stays in the root as the only entry point. It's one mechanical step: `git mv` the files, then update the import lines with a script. No code logic changes.

**Changed while building (the user's call, 2026-12-07):** `gui_classes/` moves too (`panelyze/gui_classes/`), first planned as a later step. It's the app's own code like the modules, and moving it now means one round of import changes and tests instead of two.

## 2. Is it doable?
Yes. It's large in lines (about 440 import lines) but small in thinking. The trial run (section 3b) showed the fast tests (1,352) catch almost every break right away. The few they don't catch get one small new test (`tests/test_imports.py`). The risky part is the packaged apps, which find files next to the code. That's why both packaged apps are built and tested afterwards (see section 7).

## 3. What's already true (checked 2026-12-07)
| Fact | Number / detail |
|---|---|
| Python files in the root | 26: `gui.py` plus 25 modules: `DrawBoxCoords`, `EmotionAnalyzer`, `SpeechTextParser`, `TextToSpeech`, `VideoCreatorFromImages`, `copy_panels_to_one_level_directory`, `default_settings`, `download_from_comix`, `download_from_internet_archive`, `download_from_mangadex`, `download_pages_from_url`, `gpu_detection`, `janai`, `keep_awake`, `magi`, `ollama_gpu`, `ollama_setup`, `run_mangadex`, `self_test`, `single_instance`, `source_splash`, `storage`, `translate`, `utils`, `waifu2x` |
| All of them in use? | Yes, each is imported by the app (`copy_panels_to_one_level_directory` by `magi.py`). Nothing to delete. |
| Import lines that name one of them | **About 440 lines in 92 files**: 417 in 79 files (`gui.py`, the modules, `gui_classes/`, `tests/`), 1 in `comix_downloader/` (patched: `from default_settings import APP_DATA_FOLDER`), 21 in 10 `benchmarks/scripts/` files, 3 in 2 `experiments/` files. 259 of them are indented (inside functions or `try`). Forms: `import X`, `from X import ...`, `import X as Y` (15, in tests) and `import X, Y` (2, in `experiments/`). |
| String patch targets in tests | **11**: 6 × `"magi.get_magi"` (test_panel_output.py), 5 × `"default_settings.get_output_directory"` (test_download_from_comix.py, test_every_input.py). `"gui.show_all_output_in_app"` (fake_gui.py) **stays**: `gui.py` doesn't move. About 10 comments say `see "magi.get_device"` and the like; they stay too. |
| Module names inside code strings | `tests/test_gpu_detection.py:319` runs `python -S -c "...; import gpu_detection; ..."` in a subprocess. No import-line script finds it. |
| Paths built from `__file__` (they move one folder down) | `default_settings.CODE_FOLDER` (the root: assets, help pictures, and **the per-worktree output folder**: `get_dev_output_folder` looks for `.git` in it; left in `panelyze/` it finds none, so runs from source would save to the normal `~/Documents/Panelyze` and let folders be picked), `magi.MAGI_MODEL_DIRECTORY` (`magi_model/`), `translate.FONTS_FOLDER` (`assets/fonts`), `source_splash.py` (`assets/splash.png`), `download_from_comix.COMIX_DOWNLOADER_FOLDER` (`comix_downloader/`). `download_from_mangadex.get_command` builds `run_mangadex.py`'s path from `__file__` too, but that file moves with it. |
| Files run as their own program | From source: `run_mangadex.py` (by path, from `download_from_mangadex.get_command`) and `source_splash.py` (by path, from `gui.py`). Neither imports any of our modules (only `sys`, `pathvalidate`, `mangadex_downloader`; `os`, `sys`, `tkinter`), so both still run by path from `panelyze/`. Packaged: the app runs itself with `--run-mangadex` / `--run-pip` instead (unchanged). |
| Build scripts | `build_mac_app.sh:64` and `build_windows_app.ps1:79` run `python -c "import magi; magi.load_panels_magi_model()"`; both pack `gui.py` (stays). Their `--add-data` paths, `--paths=<repo>` and `--hidden-import=magi_model...` stay: PyInstaller finds `panelyze` through `--paths` and follows imports inside functions too. In the packaged app a module's `__file__` is `<app>/panelyze/x`, so one folder up is still where `assets/` and `magi_model/` are put. |
| `gui_classes/` | 30 files, no `__init__.py` (a namespace package: it works the same inside `panelyze/`). **276 import lines in 72 files** (`from gui_classes import X`, `from gui_classes.X import Y`, `import gui_classes.X as Y`), 1 patch target (`"gui_classes.ProgressPanel.current_progress_panel"`, test_progress.py), no paths built from `__file__` (its pictures and fonts come through Flet's `assets_dir`, set in `gui.py`), not named in the build scripts, `pyproject.toml` or `package.json`; 5 mentions in DEVELOPING.md and HANDOFF.md |
| Unchanged | The 3 GitHub workflows (they run `pytest` and `gui.py --self-test`), `package.json`, `make_dev_window_app.sh`, `windows_installer.iss`, `pyinstaller_hooks/`, `.vscode/`, `tests/conftest.py` |
| Folders that stay where they are | `magi_model/` (copied Hugging Face code; its 88 MB weights are hard-linked into every worktree, see CLAUDE.md), `comix_downloader/` (copied code, with its own `src` package on the import path), `pyinstaller_hooks/` (build tooling), `assets/` (data, used by the build scripts and Flet), `tests/`, and the docs folders (`benchmarks/`, `specs/`, `experiments/`) |
| Tests find the code with | `tests/conftest.py` puts the repo root on `sys.path`. That stays, so `import panelyze` works. The benchmark scripts put the repo root on `sys.path` too. |

## 3b. Trial run on a throwaway copy (2026-12-07)
Done on a copy in a temporary folder, to see which breaks the tests catch by themselves.

| Step | Fast tests |
|---|---|
| Before the move | 1,352 passed, 7 skipped |
| `git mv` only | Nothing runs: 36 test files can't be loaded |
| + the import script | 49 failed, 1 file not loaded. Every one was a known item: the 11 patch targets, the fonts and `comix_downloader/` paths, `CODE_FOLDER` (help pictures), the `-c` string, and `ruff format` (28 files: lines that got longer) |
| **Not caught by any fast test** | The `magi_model/` path (only the self-test and e2e tests load Magi), the splash path, and `CODE_FOLDER` as the per-worktree output folder |
| **Not caught by Pyright** | An old `from default_settings import ...` left inside a function in `panelyze/`: Pyright also looks next to the importing file, finds `panelyze/default_settings.py` and is happy, but Python wouldn't find it, so it would only fail when that line runs |

So `tests/test_imports.py` (new, about 1 second) reads every `.py` file and fails on any import of a moved module without `panelyze.` (it caught the planted one), and checks that `CODE_FOLDER` is the repo root and that `magi_model/` is found. It also catches code written the old way in other worktrees when they merge `main`.

## 4. Recommended approach
**One `panelyze/` folder with the 25 modules and `gui_classes/`, file names unchanged, everything else where it is.** The rule: `panelyze/` is the code we wrote that the app runs.

```
gui.py              (stays: the entry point, so "flet run gui.py", "flet pack gui.py" and npm don't change)
panelyze/
  __init__.py       (empty)
  magi.py, utils.py, storage.py, translate.py, ... (the 25 modules)
  gui_classes/      (the app's screens)
magi_model/         (stays: copied code and weights)
comix_downloader/   (stays: copied code)
pyinstaller_hooks/, assets/, tests/, specs/, benchmarks/ ...
```

Imports become `from panelyze import magi` (for `import magi`), `from panelyze.utils import time_it` (for `from utils import time_it`) and `from panelyze.gui_classes.Nord import Nord`, so the code that uses them reads the same. Naming the code folder after the project is the usual Python layout (`requests/`, `django/`, `black/`).

| Option | Verdict | Why |
|---|---|---|
| **One `panelyze/` folder for the 25 modules and `gui_classes/`; the other folders stay** | ✅ Recommended | Clears the root in one mechanical step, and all the app's own code is in one place. Moving `magi_model/` would change every worktree's setup (its weights are linked in by path); `comix_downloader/` and `magi_model/` are copied code, kept apart from ours. |
| `panelyze/` with `core/ tools/ gui/` subfolders, `gui_classes` moved in (the old plan) | ❌ Not now | About twice the changes, and the "which subfolder" choice for 25 files adds nothing a reader needs. |
| Also rename to snake_case (`video_creator.py`, ...) | ❌ Not now | Doubles the diff and the risk. A later step if wanted. |
| `src/` layout | ❌ | Needs an editable install; no benefit for an app that isn't on PyPI. |
| Move `gui.py` in too (`python -m panelyze`) | ❌ | Changes `flet run`, `flet pack`, package.json, the Dock launcher and the docs. |
| Run `run_mangadex` as `python -m panelyze.run_mangadex` | ❌ | Not needed (it imports none of our modules, and its path follows the file), and `-m` only works when the app was started from the repo root. |
| Leave it flat | 🟡 | Works; the root stays cluttered. |

## 5. Files to change
| What | Change |
|---|---|
| The 25 modules | `git mv` into `panelyze/`; their imports of each other rewritten |
| `panelyze/__init__.py` | New, empty |
| `gui_classes/` | `git mv` to `panelyze/gui_classes/`; its 276 import lines and 1 patch target rewritten the same way (`from gui_classes` → `from panelyze.gui_classes`, `import gui_classes.X` → `import panelyze.gui_classes.X`) |
| `gui.py`, `gui_classes/*.py`, `tests/*.py`, `comix_downloader/src/api/comix.py` (the patched line), `benchmarks/scripts/**/*.py`, `experiments/**/*.py` | Import lines rewritten by a script with a module-name map, then `ruff format` |
| The 11 string patch targets | `"magi.get_magi"` → `"panelyze.magi.get_magi"`, `"default_settings.get_output_directory"` → `"panelyze.default_settings..."` (not `"gui.…"`, not comments) |
| `tests/test_gpu_detection.py:319` | `import gpu_detection` in the `-c` string → `from panelyze import gpu_detection` |
| `default_settings.CODE_FOLDER`, `magi.MAGI_MODEL_DIRECTORY`, `translate.FONTS_FOLDER`, `download_from_comix.COMIX_DOWNLOADER_FOLDER`, `source_splash.py` | One more `os.path.dirname(...)`, to reach the repo root (no new imports; `source_splash.py` must stay free of our modules, it runs on its own) |
| `gui.py` | The path to `panelyze/source_splash.py` |
| `tests/test_imports.py` | New (section 3b); its list of moved names is every module and folder in `panelyze/`, so `gui_classes` is in it too |
| `build_mac_app.sh`, `build_windows_app.ps1` | `-c "from panelyze import magi; ..."` |
| `pyproject.toml` | The per-file ruff rule `"magi.py" = ["E402"]` → `"panelyze/magi.py"` |
| DEVELOPING.md (file names, and its `python -c "import magi; ..."`), HANDOFF.md (5 links), `magi_model/README.md`, `comix_downloader/README.md` (the patch), `benchmarks/panel-cropping.md` and `benchmarks/translate.md` (3 links to `../magi.py`, `../translate.py`), `benchmarks/README.md`, `benchmarks/long-runs.md` | File paths in links and text. README.md names none of the moved files. Old specs keep their old paths (history). |
| CLAUDE.md (on `main`, by the user or with their OK) | Its one mention of `default_settings.py` → `panelyze/default_settings.py` |

## 6. Steps
- [x] In the `14-folder-structure` worktree (made from `main`, which has spec 32).
- [x] Fast tests before the move: 1,352 passed, 7 skipped (section 3b).
- [x] `mkdir panelyze`, an empty `panelyze/__init__.py`, then `git mv` the 25 modules into it.
- [x] Rewrite the import lines with one script (all four forms, keeping the indentation and line endings: 442 lines), then `ruff format`. Then the 11 patch targets and the `-c` string by hand.
- [x] Fix the paths built from `__file__` and the splash path in `gui.py` (section 5).
- [x] Add `tests/test_imports.py`.
- [x] Update both build scripts, `pyproject.toml` and the docs.
- [x] Delete the stale `__pycache__/` folders, so old `.pyc` files can't hide a missed import.
- [x] Fast tests (they include ruff and Pyright): 1,354 passed (1,352 + the 2 new), 7 skipped. E2e tests: 14 passed, 7 skipped (the 2 comix.to tests timed out on the site's pages the first time and passed on a rerun). The self-test from source passes; the splash starts from another folder; `DEV_OUTPUT_FOLDER` is `~/Documents/Panelyze/14-folder-structure`.
- [x] `git mv gui_classes panelyze/gui_classes`, its 277 lines rewritten (imports and the patch target), the docs. Fast tests: 1,354 passed, 7 skipped; `test_imports.py` caught a planted `from gui_classes.SettingHelp import ...`.
- [x] E2e tests and the self-test again, on the final layout: 17 passed, 3 skipped (waifu2x was downloaded by then, so its tests ran); `test_a_comix_to_chapter` timed out on comix.to's pages once more (with the Windows build running at the same time) and passed on its own rerun. Self-test from source: passed.
- [x] Rebuild the Windows app: built, and its self-test passed in the packaged app; `dist/Panelyze/` has no `panelyze` folder (the code is in PyInstaller's archive), so no clash with `Panelyze.exe`. After the merge to `main`, `Panelyze-Setup.exe` on the `v0.1.0` draft release was replaced with this build (2026-12-08). The Mac zip there (2026-11-27) is replaced after the Mac test.
- [x] Reviewer subagent over the diff and the whole repo (CLAUDE.md rule 10): nothing serious. It checked the Windows build's archive (all 24 imported modules and the 30 `gui_classes` ones are in it). Fixed: `test_imports.py` skips the ignored output folders and also checks the MangaDex downloader's and the splash's files; this spec notes the leftover `gui_classes/__pycache__` after merging and new files in other worktrees. Tests again.

## 7. How to test it
| Check | Expected |
|---|---|
| Fast tests | 1,352 passed + the new `test_imports.py`, 7 skipped, as before |
| E2e tests | As many pass as before the move |
| `tests/test_imports.py` | Passes; fails when one old import is put back (checked on the trial copy) |
| Self-test from source (`gui.py --self-test`) | Passes (Magi from `magi_model/`, fonts, help pictures) |
| From source, Windows: open Panelyze, one job per tab, a MangaDex download | No `ImportError` in the Log; the splash shows; MangaDex downloads (checks `run_mangadex` from source); everything saves in `~/Documents/Panelyze/14-folder-structure/` |
| Windows build | Builds, and the built app passes its self-test |
| `git log --follow panelyze/magi.py` | Shows the old history (`git mv` keeps it) |
| **The user's one packaged-app test, both systems** (covers spec 32 too) | Windows: install `Panelyze-Setup.exe`, one short job, a MangaDex download, Settings → Storage. Mac: `git pull`, `build_mac_app.sh` (its self-test), then the same in the built app |

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | About 730 one-line changes (scripted: about 440 imports of the modules, 276 of `gui_classes`, 12 patch targets, 1 string), `ruff format` on about 40 files, about 12 hand edits (paths, build scripts, docs) and one small test. About 1–2 hours with the tests and the Windows build (the first build in a new worktree also makes its build venv, `venv-windows-build`). |
| Value | A clean repo root: `gui.py`, the docs and folders, instead of 26 code files before the README; all the app's own code in one folder |
| Risk: imports inside functions | Only fail when that code runs, and Pyright doesn't catch them (section 3b). `tests/test_imports.py` catches every one. |
| Risk: module names in strings | Patch targets fail their test when wrong; the one `-c` string fails its test. |
| Risk: the packaged apps | Data paths (`assets`, `magi_model`) and the files run as their own program. Covered by `test_imports.py`, each build's self-test and the packaged-app test. A `panelyze/` folder next to the `Panelyze` program could clash on Mac and Windows (names ignore case), but PyInstaller packs `.py` files into one archive, so no such folder is made; the builds confirm it. |
| Risk: the Mac | Can't be built or tested here. `build_mac_app.sh` gets the same one-line change as the Windows script; its self-test runs on the user's Mac. |
| Risk: other worktrees | Their code still says `import magi` or `from gui_classes ...`. `git merge main` follows the renamed files (each is 89% or more the same); new old-style imports are caught by `test_imports.py`. A **new file** a worktree added in `gui_classes/` gives a "CONFLICT (file location)": move it to `panelyze/gui_classes/` as git suggests. A new module a worktree added in the root stays there, and `test_imports.py` doesn't flag it (it isn't in `panelyze/`): move it in by hand. |
| After merging | `git merge main` (in `panelyze-main` and each worktree) removes the tracked files of `gui_classes/` but leaves its ignored `__pycache__/`, so an empty-looking `gui_classes/` stays in the root. Delete it (`rm -r gui_classes`, once `ls gui_classes` shows only `__pycache__`). Harmless otherwise: Python never imports a `.pyc` without its `.py`. |
| Note | `utils.py` imports `gui_classes.AppOutput`: a small tangle, left as is. |
| Open question | None left: one `panelyze/` folder with the modules and `gui_classes/`; `magi_model/` and `comix_downloader/` stay. |

## 9. Sources
- Python Packaging User Guide, "src layout vs flat layout": https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/
- PyInstaller `--add-data` / `--paths`: https://pyinstaller.org/en/stable/usage.html
- Repo checks (2026-12-07): `grep` of the import lines, patch targets and `__file__` paths, `build_mac_app.sh`, `build_windows_app.ps1`, `download_from_mangadex.get_command`, `run_mangadex.py`, `source_splash.py`, `tests/conftest.py`, the workflows; and the trial run (section 3b)
