# Spec 42: One-program app with `flet build`

Related: [40 – Housekeeping and the first release](40-housekeeping-and-release.md) (today's `flet pack` build and its one-Dock-icon workaround), [32 – Downloadable Windows app](32-windows-app.md) (the Windows build, and installing a GPU PyTorch next to the app), [21 – New machine check](21-new-machine-check.md) (the clean-Mac workflow), [11 – Smaller ideas](11-smaller-ideas.md) (the dev launcher).

## 1. Summary
Build the Mac app with **`flet build macos`** instead of **`flet pack`** (PyInstaller), so Panelyze is **one real program** with Python inside, like any normal Mac app.

Today the packaged app is two programs: a hidden Python part and Flet's window app. Spec 40 made that look like one app:
- the window app is renamed "Panelyze", with the Panelyze icon;
- the Python part's Dock icon is hidden (`LSUIElement`);
- a small `start-window` script makes a pinned Dock icon open the whole app.

It works, but it's a workaround with moving parts. `flet build` makes a Flutter app that runs Python inside itself, so none of that is needed. It's also where Flet itself is heading, and the same tool builds Windows apps (spec 32).

**Not urgent:** spec 40's workaround already gives one Dock icon, a working pinned icon and a 1.7 s start. Do this when the packaging is being reworked anyway (Windows app, signing, or a Flet upgrade).

## 2. Is it doable?
**Probably.** The hardest part already worked in a test on GitHub (2026-11-27, see section 3): `flet build macos --arch arm64` installed **PyTorch 2.5.1, coremltools 8.1** and everything else in `requirements.txt` and made a 383 MB `Panelyze.app`. What's not known yet is whether the app then **runs** every tool (Magi, Core ML, ffmpeg, waifu2x, the downloaders), because the self-test couldn't be started in it.

## 3. What's already true (checked 2026-11-27)

**The experiment** (temporary branch `experiment-flet-build`, deleted from GitHub afterwards; the workflow is in section 10):

| Run | Result |
|---|---|
| [46035154219](https://github.com/curlos/panelyze/actions/runs/46035154219): `flet build macos` (Apple Silicon + Intel) | ❌ in 3.5 min: the Apple Silicon packages installed, then Intel failed: `No matching distribution found for torch==2.5.1` (PyTorch's last Intel Mac version is 2.2.2) |
| [46035819196](https://github.com/curlos/panelyze/actions/runs/46035819196): `flet build macos --arch arm64` | ✅ **Built** in 22 min: `build/macos/Panelyze.app`, 383 MB (the `flet pack` zip is 381 MB). torch 2.5.1, torchvision 0.20.1 and coremltools 8.1 wheels installed for arm64. |
| Its self-test (`Panelyze.app/Contents/MacOS/Panelyze --self-test`) | ❓ Didn't run. The app started Python (`runPython(appPath: ~/Library/Application Support/com.curlos.panelyze/flet/app/gui.pyc)`), but `--self-test` didn't reach `gui.py`, so it started the normal window instead (on a Mac with no screen). No `self-test.log`. |

**Setup used:** Flet 0.25.2 (`flet`, `flet-cli`, `flet-desktop`), Flutter 3.24.5 (`subosito/flutter-action`; Flet 0.25.2 needs ≥ 3.24.0, `MINIMAL_FLUTTER_VERSION` in `flet_cli/commands/build.py`), Xcode 16.4 and CocoaPods (already on GitHub's `macos-15`). This Mac has Flutter (Homebrew) but **not** Xcode (only the Command Line Tools) or CocoaPods, and 28 GB of free disk, so builds run on GitHub for now.

**What depends on PyInstaller today** (would change):

| Where | What |
|---|---|
| `utils.is_running_as_packaged_app` | `sys.frozen` (PyInstaller sets it; `flet build` doesn't, as far as known) |
| `utils.get_waifu2x_path`, `self_test.check_waifu2x` | The bundled waifu2x in `sys._MEIPASS` |
| `utils.get_mac_window_app_folder`, `self_test.check_mac_window_app`, `gui.py` (`FLET_VIEW_PATH`) | Spec 40's renamed window app (not needed with `flet build`) |
| `gui.py` (`MPLCONFIGDIR`) | Spec 40's fix for PyInstaller's matplotlib hook (probably not needed) |
| `download_from_mangadex.py`, `storage.py` | Running the app itself with `--run-mangadex` (a packaged app has no separate Python) |
| `build_mac_app.sh` | `flet pack` with ~25 PyInstaller options (`--add-data` for `magi_model` and waifu2x, `--collect-all` for 11 packages, the window rename, signing, self-test, zip) |
| `.github/workflows/clean-mac-check.yml` | Runs `build_mac_app.sh` |

11 lines in 4 files use `sys._MEIPASS`, `sys.frozen` or `is_running_as_packaged_app`.

## 4. Recommended approach
| Option | Verdict |
|---|---|
| **A. A second build script, `build_mac_app_flet.sh`, next to `build_mac_app.sh`. First make the self-test run in a `flet build` app, then fix what it finds. Switch over only when its self-test passes everything and the user has tried it.** | ✅ **Recommended.** The working build stays until the new one is proven |
| B. Replace `build_mac_app.sh` straight away | ❌ No way back if a tool turns out not to work (e.g. Core ML or nodriver) |
| C. Stay on `flet pack` | ⚠️ Fine for now (spec 40's workaround), but it's the older path, and it's two programs |

**The self-test first.** Two ways to try, in this order:
1. An environment variable instead of an argument: `PANELYZE_SELF_TEST=1` read at the top of `gui.py`, if `flet build` apps don't pass command-line arguments to Python.
2. If neither reaches Python, a hidden "Run self-test" action in the app, triggered by a file or an environment variable, that writes `self-test.log` and quits.

## 5. Files to change
| File | Change |
|---|---|
| `build_mac_app_flet.sh` (new) | `flet build macos --arch arm64 --module-name gui --product Panelyze --org com.curlos ...`, bundle waifu2x and the panels model, self-test the built app, zip. About 40 lines |
| `pyproject.toml` (new, maybe) | `flet build` reads the app's dependencies from it or from `requirements.txt`. Leave out test and dev-only packages (pytest, ruff, flet-web, fastapi) |
| `utils.py` | `is_running_as_packaged_app` and the bundled-file paths work for both builds |
| `gui.py` | The self-test trigger (section 4); keep the `flet pack` workarounds until the old build is removed |
| `.github/workflows/clean-mac-check.yml` | Run the new build too (or a second workflow) |
| `DEVELOPING.md` | How to build with `flet build` (needs Xcode, CocoaPods, Flutter 3.24+) |
| Later, after the switch | Remove `build_mac_app.sh`'s window rename, `start-window`, `LSUIElement`, `get_mac_window_app_folder`, `check_mac_window_app`, and probably the `MPLCONFIGDIR` fix |

## 6. Steps
- [ ] Make `--self-test` (or the environment variable) reach Python in a `flet build` app. Try it on GitHub with the experiment's workflow (section 10).
- [ ] Find where `flet build` puts bundled files (waifu2x, `magi_model`) and update the paths in `utils.py` and `self_test.py`.
- [ ] Get the self-test to pass all checks in the `flet build` app on GitHub.
- [ ] Write `build_mac_app_flet.sh`, with the self-test and zip like `build_mac_app.sh`.
- [ ] The user tries the app on the Mac: one Dock icon, pinned icon, Settings, every tab once, and the start time (today: 1.7 s).
- [ ] Decide with the user: switch over, or keep `flet pack`.
- [ ] If switching: point the clean-Mac workflow at the new build, remove spec 40's workarounds, update DEVELOPING.md and the README.
- [ ] *(Optional)* Try `flet build windows` for spec 32.

## 7. How to test
| What | Passes when |
|---|---|
| The self-test in the `flet build` app | Every check passes, the same as the `flet pack` app |
| Dock | One Panelyze icon; a pinned icon opens the app; the menu bar says Panelyze |
| Start time | About as fast as the `flet pack` app (1.7 s to the window) |
| Size | About the same as today (~381 MB zip) |
| Every tab once | Download (MangaDex and comix.to), Pages to Panels, Upscale (Fast and Best), a video, the Pipeline, Settings → Storage |
| Saved settings | Still there after switching (Flet's settings are kept by the app's bundle ID) |

## 8. Size, value, risks, open questions
| | |
|---|---|
| Size | **Medium**, mostly unknowns: the self-test, file paths, and any library that doesn't work inside `flet build`'s Python |
| Value | **Medium.** A real one-program app with fewer moving parts, the same tool as Windows, and the path Flet is going in. Users already see one icon thanks to spec 40. |
| Risks | Libraries that start subprocesses or load native files in their own way (nodriver starting Chrome, `mangadex-downloader` run as `--run-mangadex`, Core ML, the Azure speech library). Flet 0.25.2's `flet build` is older than Flet's current one; an upgrade (with API changes) may be needed. Builds need Xcode, so they run on GitHub until this Mac has room for it. Saved settings may move if the bundle ID changes. |

**Open questions for you:**
1. Do this before or after the Windows app (spec 32)? `flet build windows` could replace spec 32's PyInstaller script, but spec 32's GPU-PyTorch download was planned around PyInstaller.
2. Install Xcode on this Mac (needs ~30–40 GB free while installing), or keep building on GitHub?

## 9. Sources
- The two experiment runs above (GitHub Actions, 2026-11-27)
- `flet_cli/commands/pack.py` (Flet 0.25.2): the macOS rename looks for `flet-macos-amd64.tar.gz`, but `flet-desktop` 0.25.2 ships `flet-macos.tar.gz`, so `flet pack` never renames the window app (spec 40)
- `flet_cli/commands/build.py` (Flet 0.25.2): `MINIMAL_FLUTTER_VERSION = "3.24.0"`
- Flet docs: https://flet.dev/docs/publish (build) and https://flet.dev/docs/publish/using-pyinstaller (pack)

## 10. The experiment's workflow
Kept here so it can be run again (on a temporary branch, or with `workflow_dispatch` once it's on `main`):

```yaml
name: Experiment - flet build macos

on:
  push:
    branches: [experiment-flet-build]
  workflow_dispatch:

jobs:
  build:
    runs-on: macos-15
    timeout-minutes: 120
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      # Flet 0.25.2 needs Flutter 3.24 or newer; 3.24.5 was current when it came out.
      - uses: subosito/flutter-action@v2
        with:
          flutter-version: "3.24.5"
          channel: stable

      - name: Install Flet
        run: |
          python -m venv venv
          venv/bin/python -m pip install flet==0.25.2 flet-cli==0.25.2 flet-desktop==0.25.2

      - name: Build with flet build macos
        run: |
          source venv/bin/activate
          set -o pipefail
          flet build macos --arch arm64 --module-name gui --product Panelyze --org com.curlos --project panelyze --build-version 1.0.0 --exclude venv tests benchmarks specs -vv 2>&1 | tee build.log

      - name: What was built
        if: always()
        run: |
          ls -la build/macos || true
          du -sh build/macos/*.app || true
          ls build/macos/*.app/Contents/MacOS || true

      - name: Try the self-test in the built app
        if: always()
        run: |
          APP=$(ls -d build/macos/*.app | head -1)
          EXE="$APP/Contents/MacOS/$(ls "$APP/Contents/MacOS" | head -1)"
          perl -e 'alarm 900; exec @ARGV' "$EXE" --self-test 2>&1 | tail -80 || echo "self-test exit: $?"
          cat ~/Library/Logs/Panelyze/self-test.log || echo "no self-test.log"

      - name: Upload the logs
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: flet-build-logs
          path: |
            build.log
            ~/Library/Logs/Panelyze/
```
