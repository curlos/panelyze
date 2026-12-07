# 14. Folder structure: move the Python files out of the repo root

Related: [#32 Windows app](32-windows-app.md) · [#15 format, lint and CI](15-format-lint-ci.md) · [#23 cleanup](23-cleanup.md)

**Rewritten 2026-12-07** (first written 2026-11-19, when the root had 14 Python files; it has 26 now). **Built right after spec 32** (merged to `main`, not marked done yet), in its own worktree (`14-folder-structure`), before spec 32's Mac test: both packaged apps (Mac and Windows) then only need testing once, for both specs. Spec 32 stays not done until then.

## 1. Summary
26 Python files sit loose in the repo root, next to the README, docs, scripts and data folders. Visitors to the repo see a long list of code files before the README. The plan: move the 25 modules into one `panelyze/` folder. `gui.py` stays in the root as the only entry point. It's one mechanical step: `git mv` the files, then update the import lines with a script. No code logic changes.

## 2. Is it doable?
Yes. It's large in lines (about 440 import lines) but small in thinking. Almost every break shows up right away as an `ImportError` in the fast tests (about 1,350), the e2e tests or the self-test. The risky part is the packaged apps, which run some files as separate programs and find files next to the code. That's why both packaged apps are built and tested afterwards (see section 7).

## 3. What's already true (checked 2026-12-07)
| Fact | Number / detail |
|---|---|
| Python files in the root | 26: `gui.py` plus 25 modules: `DrawBoxCoords`, `EmotionAnalyzer`, `SpeechTextParser`, `TextToSpeech`, `VideoCreatorFromImages`, `copy_panels_to_one_level_directory`, `default_settings`, `download_from_comix`, `download_from_internet_archive`, `download_from_mangadex`, `download_pages_from_url`, `gpu_detection`, `janai`, `keep_awake`, `magi`, `ollama_gpu`, `ollama_setup`, `run_mangadex`, `self_test`, `single_instance`, `source_splash`, `storage`, `translate`, `utils`, `waifu2x` |
| All of them in use? | Yes, each is imported by the app (`copy_panels_to_one_level_directory` by `magi.py`). Nothing to delete. |
| Import lines that name one of them | **439 lines in 90 files** (the modules, `gui_classes/`, `tests/`), plus 22 in `comix_downloader/` (patched: `from default_settings import APP_DATA_FOLDER`) and `benchmarks/scripts/` |
| String patch targets in tests | 15, like `"magi.get_magi"` and `"gui.show_all_output_in_app"` |
| Paths built from `__file__` (they move one folder down) | `default_settings.CODE_FOLDER` (the root: assets, help pictures), `magi.py` (`magi_model/`), `translate.py` (`assets/fonts`), `source_splash.py` (`assets/splash.png`), `download_from_comix.py` (`comix_downloader/`), `download_from_mangadex.py` (runs `run_mangadex.py` by path from source) |
| Files run as their own program | From source: `run_mangadex.py` (by path, from `download_from_mangadex.get_command`) and `source_splash.py` (by path, from `gui.py`). Packaged: the app runs itself with `--run-mangadex` / `--run-pip` instead (unchanged). |
| Build scripts | `build_mac_app.sh:64` and `build_windows_app.ps1:79` run `python -c "import magi; magi.load_panels_magi_model()"`; both pack `gui.py` (stays) |
| Folders that stay where they are | `gui_classes/` (30 files), `magi_model/` (its 87 MB weights are hard-linked into every worktree, see CLAUDE.md), `comix_downloader/`, `pyinstaller_hooks/`, `assets/`, `tests/` |
| Tests find the code with | `tests/conftest.py` puts the repo root on `sys.path`. That stays, so `import panelyze` works. |

## 4. Recommended approach
**One `panelyze/` folder with the 25 modules, file names unchanged, everything else where it is.**

```
gui.py              (stays: the entry point, so "flet run gui.py", "flet pack gui.py" and npm don't change)
panelyze/
  __init__.py       (empty)
  magi.py, utils.py, storage.py, translate.py, ... (the 25 modules)
gui_classes/        (stays)
magi_model/         (stays)
comix_downloader/, pyinstaller_hooks/, assets/, tests/, specs/, benchmarks/ ...
```

Imports become `from panelyze import magi` (for `import magi`) and `from panelyze.utils import time_it` (for `from utils import time_it`), so the code that uses them reads the same.

| Option | Verdict | Why |
|---|---|---|
| **One `panelyze/` folder for the 25 modules; folders stay** | ✅ Recommended | Clears the root in one mechanical step. Moving `magi_model/` would change every worktree's setup (its weights are linked in by path); moving `gui_classes/` doubles the import changes for little gain (it's already a folder). |
| `panelyze/` with `core/ tools/ gui/` subfolders, `gui_classes` moved in (the old plan) | ❌ Not now | About twice the changes, and the "which subfolder" choice for 25 files adds nothing a reader needs. |
| Also rename to snake_case (`video_creator.py`, ...) | ❌ Not now | Doubles the diff and the risk. A later step if wanted. |
| `src/` layout | ❌ | Needs an editable install; no benefit for an app that isn't on PyPI. |
| Move `gui.py` in too (`python -m panelyze`) | ❌ | Changes `flet run`, `flet pack`, package.json, the Dock launcher and the docs. |
| Leave it flat | 🟡 | Works; the root stays cluttered. |

## 5. Files to change
| What | Change |
|---|---|
| The 25 modules | `git mv` into `panelyze/`; their imports of each other rewritten |
| `panelyze/__init__.py` | New, empty |
| `gui.py`, `gui_classes/*.py`, `tests/*.py`, `comix_downloader/` (patched lines only), `benchmarks/scripts/*.py` | Import lines rewritten by a script with a module-name map; the 15 string patch targets in the tests (`"magi.get_magi"` → `"panelyze.magi.get_magi"`) |
| `default_settings.CODE_FOLDER`, `magi.py`, `translate.py`, `source_splash.py`, `download_from_comix.py` | Paths built from `__file__` go one folder up to reach `assets/`, `magi_model/` and `comix_downloader/` (best: all through `CODE_FOLDER`) |
| `gui.py` | The path to `panelyze/source_splash.py` |
| `download_from_mangadex.get_command` and `run_mangadex.py` | From source, run it as `python -m panelyze.run_mangadex` from the repo root (run by path, `panelyze.` imports wouldn't be found) |
| `build_mac_app.sh`, `build_windows_app.ps1` | `-c "from panelyze import magi; ..."` |
| `pyproject.toml` | The per-file ruff rule `"magi.py" = ["E402"]` → `"panelyze/magi.py"` |
| DEVELOPING.md, README.md, HANDOFF.md, `magi_model/README.md` | File paths in links and text. Old specs keep their old paths (history). |
| CLAUDE.md (on `main`, by the user or with their OK) | Its one mention of `default_settings.py` → `panelyze/default_settings.py` |

## 6. Steps
- [ ] In the `14-folder-structure` worktree (made from `main`, which has spec 32).
- [ ] `mkdir panelyze`, an empty `panelyze/__init__.py`, then `git mv` the 25 modules into it.
- [ ] Rewrite the import lines with one script (a module-name map: `import X` → `from panelyze import X`, `from X import` → `from panelyze.X import`, `"X.` patch targets → `"panelyze.X.`), then search for leftovers: `grep -rnE "^\s*(from|import) (utils|magi|storage|...)\b"`, including imports inside functions.
- [ ] Fix the paths built from `__file__` (section 5), and how `run_mangadex.py` and `source_splash.py` are started from source.
- [ ] Update both build scripts, `pyproject.toml` and the docs.
- [ ] Delete the stale `__pycache__/` folders, so old `.pyc` files can't hide a missed import.
- [ ] Fast tests, e2e tests, ruff, pyright, the self-test from source.
- [ ] Rebuild the Windows app (self-test in the build), and replace `Panelyze-Setup.exe` on the `v0.1.0` draft release.
- [ ] Reviewer subagent over the diff (CLAUDE.md rule 10), fixes, tests again.

## 7. How to test it
| Check | Expected |
|---|---|
| Fast tests | All pass, as before (about 1,350) |
| E2e tests | 14 pass, as before |
| Self-test from source (`gui.py --self-test`) | Passes (Magi from `magi_model/`, fonts, help pictures) |
| From source, Windows: open Panelyze, one job per tab, a MangaDex download | No `ImportError` in the Log; the splash shows; MangaDex downloads (checks `run_mangadex` from source) |
| Windows build | Builds, and the built app passes its self-test |
| `git log --follow panelyze/magi.py` | Shows the old history (`git mv` keeps it) |
| **The user's one packaged-app test, both systems** (covers spec 32 too) | Windows: install `Panelyze-Setup.exe`, one short job, a MangaDex download, Settings → Storage. Mac: `git pull`, `build_mac_app.sh` (its self-test), then the same in the built app |

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | About 460 one-line import changes (scripted), plus about 10 hand edits (paths, build scripts, docs). About 1–2 hours with the tests and the Windows build (the first build in a new worktree also makes its build venv, `venv-windows-build`). |
| Value | A clean repo root: `gui.py`, the docs and folders, instead of 26 code files before the README |
| Risk: imports inside functions | Only fail when that code runs. The grep step, the e2e tests and the self-test cover them. |
| Risk: the packaged apps | Data paths (`assets`, `magi_model`) and the files run as their own program. Covered by each build's self-test and the packaged-app test. |
| Risk: the Mac | Can't be built or tested here. `build_mac_app.sh` gets the same one-line change as the Windows script; its self-test runs on the user's Mac. |
| Note | `utils.py` imports `gui_classes.AppOutput`: a small tangle, left as is. |
| Open question | None left: one flat `panelyze/` folder; `gui_classes/` and `magi_model/` stay. |

## 9. Sources
- Python Packaging User Guide, "src layout vs flat layout": https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/
- PyInstaller `--add-data` / `--paths`: https://pyinstaller.org/en/stable/usage.html
- Repo checks (2026-12-07): `grep` of the import lines and `__file__` paths, `build_mac_app.sh`, `build_windows_app.ps1`, `download_from_mangadex.get_command`, `tests/conftest.py`
