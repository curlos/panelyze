# How Panelyze works

The detailed reference for maintainers and AI assistants: every setup detail, and how each part of the code works, with its files and functions. To set it up, run it and test it, [CONTRIBUTING.md](../CONTRIBUTING.md) is the short version. If you just want to use the app, see the [README](../README.md).

Tested on macOS with Python 3.12, and from source on Windows 11 with an AMD GPU and Python 3.11.

**How this file is written:** a heading for each topic, then short bullets, one fact each. When you change a part, keep it that way.

**Where to find what:**
- [Shortcuts in VS Code](#shortcuts-in-vs-code), [Set up](#set-up-once), [Run](#run), [Tests](#tests)
- Windows from source: [AMD GPU](#on-a-windows-pc-with-an-amd-gpu) (the GPU PyTorch, built-in graphics, Ollama, waifu2x, warnings), [NVIDIA GPU](#on-a-windows-pc-with-an-nvidia-gpu)
- [Build the downloadable app](#build-the-downloadable-app): [Mac](#mac), [Windows](#windows), [the GPU PyTorch in the packaged app](#gpu-pytorch-in-the-packaged-app), [startup](#starting-the-windows-app), [one window at a time](#one-window-at-a-time), [Download everything](#download-everything-and-delete-everything), [the clean checks](#clean-checks-before-a-release)
- [How it works](#how-it-works): output folders, default output folders, later tabs filled in, opening the input, Settings → Storage, downloads, the Pipeline, the new version bar, Activity
- [Magi models](#magi-models), [Translate](#translate) (its 5 steps, languages, models, saved files), [Upscale models](#upscale-models), [Text-to-speech](#text-to-speech), [Video](#video)

## Shortcuts in VS Code

`package.json` is only a list of shortcuts (the app doesn't use Node).
- In VS Code, open the **NPM SCRIPTS** section in the Explorer sidebar, or hover a script in `package.json` and click **Run Script**.
- Or from a terminal: `npm run <name>`.

| Script | What it does |
|---|---|
| `run` | Start the app |
| `dev` | Start the app and restart it every time a file is saved |
| `test` | The fast tests (a few seconds) |
| `test:all` | The fast tests plus the end-to-end tests with the real tools |
| `self-test` | Check that Magi, waifu2x, video, MangaDex Downloader, text-to-speech, opening comic files (.pdf, .cbz), the comix.to downloader and the Best upscaler (spandrel, Core ML) work, without opening the window |
| `build-mac-app` | Build the downloadable `Panelyze.app` and its zip |

They use the project's `venv`, so set it up first (below).

## Set up (once)

```bash
git clone https://github.com/curlos/panelyze.git
cd panelyze
python3.12 -m venv venv        # or: uv venv --python 3.12 venv
source venv/bin/activate
pip install -r requirements.txt        # or, for the exact tested versions of everything: pip install --no-deps -r requirements-lock.txt
pip install --no-deps -r requirements-overrides.txt
```

- `requirements.txt` is the short list of what the app uses directly.
- `requirements-lock.txt` lists every package (including the ones pip installs automatically) at the exact version the app was tested with, on a Mac with Python 3.12 (on Windows, use `requirements.txt`).
- `requirements-overrides.txt` then replaces Pillow and requests with newer versions than mangadex-downloader and moviepy ask for, for their security fixes.
  - `pip check` lists those as conflicts; that's expected.
  - `tests/test_security_versions.py` fails on a venv that missed this step.

### What each tab needs

- **Pages to Panels:** the first time, the small panels-only Magi model is built from the full model (2.06 GB, downloaded from Hugging Face once). See `magi_model/README.md`.
- **Upscale Images:** waifu2x-ncnn-vulkan is downloaded the first time you upscale with "Standard", like the "Best" models.
  - "Best" only needs it for an image that's already as sharp as the "Sharpness" setting.
  - 54 MB on a Mac, 36 MB on Windows once unzipped, without the photo model it doesn't use.
  - It goes into `~/Library/Application Support/Panelyze/waifu2x`, from its [GitHub releases](https://github.com/nihui/waifu2x-ncnn-vulkan/releases).
  - A copy already installed on your computer (e.g. on your PATH) isn't used, so everyone runs the same version and Settings → Storage can manage it.
  - The downloadable app already includes it.
- **Translate:**
  - Install [Ollama](https://ollama.com) and download the default model (TranslateGemma 12B, 8.1 GB) under **Manage Ollama models** in the Translate settings, or with `ollama pull translategemma:12b`.
  - Or use Gemini, ChatGPT or Claude with an API key, typed in the Translate settings or saved in a `.env` file as `GEMINI_API_KEY`, `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`.
  - Hayai OCR and the manga LaMa (about 800 MB) download from Hugging Face the first time.

### On a Windows PC with an AMD GPU

Tested on Windows 11 with a Radeon RX 6700 XT (gfx1031), 2026-11-22. In PowerShell:

```powershell
winget install Python.Python.3.11   # 3.11: the version this was tested with
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip install --no-deps -r requirements-overrides.txt
```

#### The GPU PyTorch (the app's own download, from source too)

- **The venv has the CPU PyTorch** (`requirements.txt`), the same as the downloadable app.
- **Where to start it:** the question before a job that uses PyTorch, or Download in Settings → Storage.
  - The question is asked until "Use the CPU"; the "Before a job, ask..." box under Settings → Storage's GPU PyTorch asks again.
- **Which one:** `panelyze/gpu_detection.py` picks it for your card (the card's name from `Win32_VideoController`, then its chip).
- **Where it goes:** the venv's pip installs it with `--target` into `%LOCALAPPDATA%\Panelyze\gpu-pytorch`, the same folder the downloadable app uses.
  - So one download serves both on a PC, and Delete in either removes it for both.
  - That needs both on the same Python version, as now, since pip installs torch for one.
- **How it's used:** `use_gpu_pytorch_if_installed` loads it instead of the venv's torch, at the top of `gui.py` and of `panelyze/magi.py` (so scripts, the self-test and the tests use it too).
- **Delete** leaves the CPU PyTorch working, so nothing else in the venv, which every worktree shares, changes.
- **The question** (`GUI.ask_about_gpu_pytorch`, `panelyze/gui_classes/GpuPytorchQuestion.py`):
  - Asked once: "Use the CPU" is saved as `gpu_pytorch_use_cpu`; after it, Status shows a yellow line instead.
  - Only asked when the job would be at least 1.5× faster: `gpu_detection.estimate_speedup` scales what was measured on the test PC (`JOB_BENCHMARKS`, Shachou ch. 3) by this PC's GPU and CPU on paper (`GPU_TFLOPS`, and cores × GHz × 32).
- **The download** runs where it's started (the question, the yellow line's link, Storage, or "Download everything"), with Status's Cancel, and Panelyze then restarts by itself.
- **Delete** restarts it by itself too, which deletes it as it starts.
- **The restart** (`GUI.restart`, `get_restart_command`) waits for this process to end and starts it again the same way, `Panelyze.exe` or `python gui.py`.
  - `python gui.py` restarts as `pythonw`, without a console window, and without `flet run`'s settings, so a window opens.

#### TheRock: AMD's PyTorch builds

- **PyTorch comes from AMD's "TheRock" nightly builds**, not the pinned `torch==2.14.1` (on Windows that's the CPU-only build).
- By hand, for the RX 6700 XT (`gfx1031`): `pip install --index-url https://nightly.repo.amd.com/rocm/whl-next/ "torch[device-gfx1031]" "torchvision[device-gfx1031]"`.
- For another AMD card, its chip is in `AMD_CHIPS` (`panelyze/gpu_detection.py`) or [TheRock's list](https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md); RX 5000 to RX 9000 are all there.
- For NVIDIA, see [below](#on-a-windows-pc-with-an-nvidia-gpu) (not tested).
- With the wrong chip, nothing crashes, but Magi and "Best" quietly run on the CPU (about 12× slower).
- Tested with `torch 2.15.0+rocm10.3.0a20261122`, which the download pins (`AMD_TORCH_VERSION`); nightlies can break.
- Installing it into the venv by hand still works, but then the app can't tell it apart from the CPU one: it asks about the download anyway, and Delete can't remove it.

#### Built-in graphics (PyTorch)

- **A CPU with built-in graphics (most Ryzen 7000/9000) also shows up as a GPU**, often GPU 0.
- PyTorch installed for the graphics card's chip can't run on it ("invalid kernel file").
- The app skips it on its own: `get_device()` in `panelyze/magi.py` tries a tiny calculation on each GPU and uses the one with the most compute units of those that work.
- Check which one it picks in Settings → GPU, or with `.\venv\Scripts\python.exe -c "from panelyze import magi; magi.get_device()"`: it should print your card's name.
- "The AI models run on the CPU" means the installed PyTorch doesn't match your card.

#### Starting and installing Ollama

`panelyze/ollama_setup.py`.
- **When:** before a Translate job with Ollama, and from the Start/Install Ollama button in Settings → Storage and "Manage Ollama models".
- **Starting:** a closed Ollama is opened the way it starts at login (Windows: its tray app; Mac: `open -a Ollama --args hidden`).
- **Not installed** (neither its app nor an `ollama` command is found): Translate asks once (`panelyze/gui_classes/AskDialog.py`, a dialog a job can wait on), then does what Ollama's own `install.ps1`/`install.sh` do:
  1. Download the installer from ollama.com (with progress, Cancel and a free-space check).
  2. Check it's signed by Ollama Inc. (Windows: `Get-AuthenticodeSignature`, the organization exactly; Mac: `codesign`).
  3. Run it quietly (`/VERYSILENT /NORESTART /SUPPRESSMSGBOXES`, per user, no administrator; with Ollama's "upgraded" marker so its app starts hidden), or on a Mac move Ollama.app into Applications.
  4. Delete the download, and wait for Ollama to answer.
- The Mac path isn't tried on a Mac yet.
- **Not answering after being opened:** its tray app is closed with everything it started and opened again, once (`restart_ollama`).
- **Still not answering:** Translate offers to install it again over the broken one, keeping its models.
  - Why: on 2026-12-06, Ollama's own background update to 0.40.21 left an `ollama.exe` that crashed at once (`0xC0000005`); installing the same version again fixed it.
- Storage's Start Ollama button only installs a missing Ollama, never again over one.
- Tests never start, restart or install the real Ollama (`conftest.py`).

#### Ollama and built-in graphics

- **The problem:** Ollama (0.40, Vulkan) picks the graphics card when it starts, then has its model loader use "device 0", which in Windows' own order is the GPU the screen is plugged into.
  - With the screen on the motherboard, its models run on the built-in graphics, several times slower, and `ollama ps` still says "100% GPU".
  - Ollama's log says which one: `using device Vulkan0 (...)` in `%LOCALAPPDATA%\Ollama\server.log`.
- **The fix,** before Translate uses Ollama (`panelyze/ollama_gpu.py`):
  - It lists the GPUs through Windows' own `vulkan-1.dll` (the order the loader uses).
  - When Ollama's log shows it runs the card through Vulkan with another number, it closes Ollama's tray app (only its own processes) and starts it again with `GGML_VK_VISIBLE_DEVICES=<the card's number>` (Ollama's documented fix, [docs.ollama.com/windows](https://docs.ollama.com/windows)).
- **Nothing is saved:** the number changes when the screen is plugged in elsewhere, and other apps read the same setting; so it's at most one restart each time the PC starts.
- **Only:**
  - on a PC with both built-in graphics and a graphics card,
  - not for a card Ollama runs through CUDA or ROCm,
  - at most once per Panelyze session,
  - and only for the usual Windows tray app (another Ollama, e.g. `ollama serve` in a terminal, is never closed: it's said what to set).
- After a model loads, the Status view says if it still landed on the built-in graphics.
- Windows' own "High performance" setting for Ollama's programs doesn't change that order (tried).

#### waifu2x, files and running on Windows

- **waifu2x** is downloaded the first time you upscale from source, as on the Mac (the downloadable app comes with it).
  - It goes into `%LOCALAPPDATA%\Panelyze\waifu2x`; the "Best" models go in `%LOCALAPPDATA%\Panelyze\upscale-models`, the comix.to cookie file in `%LOCALAPPDATA%\Panelyze`.
  - Before the Windows app, they went in `~/Library/Application Support/Panelyze` on Windows too: delete that folder if it's there (Storage doesn't see it).
  - It uses Vulkan, so it works on any AMD, NVIDIA or Intel GPU.
- `.cbr` files are opened with Windows' own `tar.exe`.
- Logs go to `%LOCALAPPDATA%\Panelyze\Logs` (Settings → Open Logs Folder).
- Run with `.\venv\Scripts\python.exe gui.py`, and the tests the same way.
- The `npm` shortcuts have Windows versions ending in `:windows` (`npm run dev:windows`, `npm run test:windows`, ...); the plain ones use Mac paths.

#### Harmless warnings and PowerShell

- **Harmless warnings:**
  - MIOpen's "CK grouped conv library not found" and "File is unreadable ... .fdb.txt" on the first GPU run.
  - huggingface_hub's "symlinks aren't supported".
  - "Event loop is closed" tracebacks when the app closes after a comix.to download.
- **PowerShell 5.1's `>` writes UTF-16**, which git and Python don't read as text. Use `Out-File -Encoding utf8` (or Git Bash) for files the app, the tests or git read.

### On a Windows PC with an NVIDIA GPU

**Not tested** (no NVIDIA PC here).
- The same as for AMD (the app's download), with PyTorch's own CUDA build of the pinned `torch==2.14.1`.
  - Not older: transformers 4.57 needs torch 2.6 or newer to load Magi.
- Its pair is `torchvision==0.29.1` (the CUDA folders have no 0.29.2).
- CUDA 12.6 (`cu126`) for GTX 900 up to RTX 40, CUDA 13.0 (`cu130`) for RTX 50.
  - Checked on download.pytorch.org 2026-12-02; there's no `cu128` build of 2.14.1.

By hand:

```powershell
.\venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.14.1 torchvision==0.29.1
```

## Run

- `python gui.py` (with the venv activated).
- **On a Mac, `npm run run` and `npm run dev`** show the window as **Panelyze** in the Dock and menu bar (plain `python gui.py` shows Flet's name and icon).
  - `make_dev_window_app.sh` makes that renamed copy of Flet's window app once, in `~/Library/Application Support/Panelyze/dev-window`, and the scripts point Flet to it (`FLET_VIEW_PATH`).
  - Delete that folder to make it again (e.g. after the icon changes).
- **`flet run -r gui.py`** restarts the app every time a file in the repo is saved, which also stops a job that's running.
  - For a long job, use `python gui.py` (restart it to pick up code changes).
- **`flet run --web --port 8577 gui.py`** opens the app in your web browser instead of a window.
  - Handy for checking how it looks, including at phone sizes (make the browser window narrow).
  - Its settings are separate from the window's.
  - On Windows, start it with `PYTHONIOENCODING=utf-8` (`npm run web:windows`), above all when its output goes to a file (e.g. a Claude background task).
  - Otherwise the thread in `flet run` that passes on the app's output crashes on the first progress bar's `█`. With nothing reading that output any more, after about 4 KB more every `print` in the app waits forever (a job stops partway, Stop and Settings stop answering, settings reads time out).
- **`python gui.py --self-test`** checks that Magi, waifu2x, video, MangaDex Downloader, text-to-speech, opening comic files (.pdf, .cbz), the comix.to downloader, the Best upscaler (spandrel, Core ML) and Translate's fonts and libraries all work, without opening the window.

## Tests

```bash
python -m pytest          # fast tests (about 45 seconds), including GUI tests without a window
python -m pytest -m e2e   # end-to-end tests with the real tools (a few minutes, needs the internet and waifu2x)
```

- **Type check** (`tests/test_types.py`, part of the fast tests):
  - It runs [Pyright](https://github.com/microsoft/pyright) (`npx --yes pyright@1.1.414`, settings in `pyproject.toml`) and fails if it finds any type error, listing them.
  - It needs [Node.js](https://nodejs.org) for `npx`, and is skipped without it.
  - VS Code's Python extension (Pylance) shows the same errors in the Problems panel for the files you have open.
- **Lint check** (`tests/test_lint.py`, part of the fast tests):
  - [Ruff](https://docs.astral.sh/ruff/) (`ruff check .`, installed with requirements.txt, rules in `pyproject.toml`) looks for mistakes like unused imports and variables, undefined names or likely bugs.
  - `ruff check --fix .` fixes most of them.
  - The code is also formatted with `ruff format .` (the same style as Black, 88 characters a line, which VS Code's Black extension uses when saving a file), and the check fails if a file isn't.
- **On GitHub:**
  - The fast tests run on every push to `main` (`.github/workflows/tests.yml`, the Actions tab).
  - The slower "Clean Mac check" (`.github/workflows/clean-mac-check.yml`) installs everything on a fresh Mac and builds the app.
  - The "Clean Windows check" (`.github/workflows/clean-windows-check.yml`) does the same on a fresh Windows PC.
  - The two clean checks are started by hand before a release.
- **The Translate end-to-end test** downloads pages 2–4 of Dragon Tofu chapter 24 in Japanese, and is skipped unless Ollama is running with one of the suggested models downloaded.
- **The end-to-end tests that download from MangaDex** use Dragon Ball chapter 93 (`https://mangadex.org/chapter/ac33cc50-a1b2-49b0-a388-0d0ee4ebce18/14`).
  - They only fetch its first 3 pages (saved as `00.jpg` for the cover, `01.jpg` and `02.jpg`; the downloader numbers files from 00).
  - The first run saves them in `test-chapter-cache/` (git-ignored), and later runs reuse them.
  - Set `PANELYZE_TEST_MANGADEX_URL` to use a different chapter.

## Build the downloadable app

### Mac

```bash
./build_mac_app.sh
```

- It bundles everything (including waifu2x and the panels-only Magi model) into `dist/Panelyze.app`, runs the self-test on the built app, and zips it to `dist/Panelyze-macOS-AppleSilicon.zip`.
- Upload that zip to a [GitHub release](https://github.com/curlos/panelyze/releases) for users to download.
- The app only runs on Apple Silicon Macs (it's built on one).

### Windows

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows_app.ps1
```

On a Windows PC with Python 3.11. It:
1. Makes its own venv (`venv-windows-build`, from `requirements.txt`), so the app gets the CPU PyTorch that works on every PC, never the dev venv's GPU one.
2. Bundles waifu2x's Windows build, the panels-only Magi model, the fonts and pip.
3. Packages it with `flet pack` into `dist\Panelyze\Panelyze.exe`.
4. Runs the self-test on it. Its report is `%LOCALAPPDATA%\Panelyze\Logs\self-test.log`, since the app has no console.
5. Makes its installer, `dist\Panelyze-Setup.exe`, with [Inno Setup](https://jrsoftware.org/isinfo.php) from `windows_installer.iss` (install Inno Setup once with `winget install JRSoftware.InnoSetup`).
   - It's the one Windows download; no zip, so there's one choice.

**The installer:**
- Installs for the user, in `%LOCALAPPDATA%\Programs\Panelyze` (no administrator password), and adds a Start menu shortcut and an uninstaller.
- A new version installs over the old one (the same `AppId`; never change it).
- The app's data stays in `%LOCALAPPDATA%\Panelyze`, apart from where it's installed, so uninstalling keeps the downloaded models (Settings → Storage → Delete everything deletes them).
- The uninstaller says so first, in its own Yes or No box (`ConfirmUninstall` in `windows_installer.iss`), and never touches Ollama or the shared Hugging Face folder.

### GPU PyTorch in the packaged app

`panelyze/gpu_detection.py`, the same from source with the venv's pip.
- The app runs its own bundled pip (`Panelyze.exe --run-pip install --target ...`) into `%LOCALAPPDATA%\Panelyze\gpu-pytorch-downloading`, renamed to `gpu-pytorch` only once pip has finished.
- AMD's `rocm` package only comes as source, so pip builds it by running `python <script>.py`, and here "python" is the app itself (`run_python_script` in `gpu_detection.py`, called from the top of `gui.py`).
  - It adds `PYTHONPATH` to `sys.path` (PyInstaller ignores it), where pip puts a `sitecustomize` that adds the full setuptools it installed for the build.
  - It first forgets the setuptools the app loaded when it started (`BUILD_TOOL_PACKAGES`): it's bundled because `torch.utils.cpp_extension` imports it, PyInstaller's `pyi_rth_setuptools` hook imports it at startup, and that copy has no `setuptools.build_meta`. Without this, the download failed with "No module named 'setuptools.build_meta'" (spec 72).
  - The `packaging`, `jaraco` and `more_itertools` that the app's setuptools also loaded stay; the build works with them. If a future build fails inside those, that's why.
- At startup, before anything imports torch, `use_gpu_pytorch_if_installed()` puts a finder first in `sys.meta_path` that loads `torch`, `torchvision` and their GPU packages from that folder.
  - A folder on `sys.path` alone would lose to PyInstaller's own importer.
  - Everything else pip put there (numpy, ...) stays the app's own copy.
- Delete in Settings → Storage only leaves a marker file: Windows can't delete DLLs that are in use, so the folder goes the next time the app starts, before it's loaded.

### Starting the Windows app

- **The splash:** `build_windows_app.ps1` adds PyInstaller's `--splash` (`assets/splash.png`), shown the moment `Panelyze.exe` is clicked.
  - It shows the icon, PANELYZE in Anton, the tagline and a manga page drawn as faint panel borders (free art only, nothing from a published manga).
  - `gui.py` closes it (`close_splash`) once the window shows.
  - The copies of itself the app starts get `PYINSTALLER_SUPPRESS_SPLASH_SCREEN`, so they don't show it (a restart doesn't get it, so it does show it).
- **How long it takes:** the first start after a download or a restart of the PC takes about 15 s (Windows reads and scans the 1.1 GB folder); later ones about 1.5 s.
- **Keep heavy libraries out of what `gui.py` imports at start:** edge-tts and moviepy are imported where a video is made (they took about 0.6 s of the 1.65 s).
- `python -X importtime -c "import gui"` shows what's slow.

### One window at a time

`panelyze/single_instance.py`.
- The window process (`gui.py` with no arguments) first claims a local port (127.0.0.1).
  - From source, it's one port per repo folder, like the output folders, so the main repo and each worktree still run side by side.
  - For the packaged app, the port is per user, so two Windows users each have their own.
- If another Panelyze answers there, it's asked to come to the front (`GUI.bring_to_front`) and the new one closes, before anything else runs (deleting the GPU PyTorch, the window).
- A port some other program holds just means no check, as before.
- The new one calls `AllowSetForegroundWindow` first, or Windows would only flash the open one in the taskbar.
- Once the window closes, `release()` frees the port, even while a job started there still finishes. So the restart (`GUI.restart`) and `flet run`'s reload, which start the new one once the old window is gone, still work.

### Download everything and Delete everything

**Download everything** (`storage.get_everything_rows`, `StorageSection.ask_to_download_everything`):
- Every model the tabs need with their usual settings, as one job.
- Only from Settings → Storage's button, never asked when the app opens: a new user's first sight would be a ~15 GB download.
- **For Ollama** it installs or starts Ollama, then takes what Automatic would use on this PC's memory (`translate.get_models_used`: PLaMo 3 Translate 8B and TranslateGemma 12B with 16 GB, the 2B and 4B ones with 8 GB).
  - Whatever Translate is set to: it's everything Panelyze needs, not what the settings use now.
- The dialog lists them in Storage's order with what's there already shown as done (`get_everything_rows(..., with_downloaded=True)`, `is_to_download`).
- It downloads them in `get_download_order`: Ollama's after the rest, the GPU PyTorch last.

**Delete everything** (`StorageSection.confirm_delete_all_models`, `get_deletable_model_rows`):
- Deletes every model row that has a Delete, Ollama itself included (last, after its models: it opens Ollama's own uninstaller).
- Except Ollama models Panelyze doesn't suggest.
- With the GPU PyTorch ticked, Panelyze restarts by itself at the end to delete it (as Download everything does after downloading it).
- It also lists Download everything's models that aren't there, with a box that's off, so both dialogs show the whole set.

**Both dialogs** share `get_ticked_table`:
- Each row has a box, the name with what it's for under it (Delete: its Storage heading) and a size that never wraps, so they fit a narrow window.

### Clean checks before a release

- **Clean Mac check:** run it on GitHub before a release (`gh workflow run clean-mac-check.yml`, or Actions → Clean Mac check → Run workflow).
  - On a brand-new Mac it installs from `requirements.txt`, runs the fast tests and the self-test (downloading the Magi model for real), and builds and self-tests the app.
  - It takes a while, since the Mac has no GPU.
- **Clean Windows check** (`gh workflow run clean-windows-check.yml`): the same on a brand-new Windows PC with `build_windows_app.ps1`.
  - It keeps the built `Panelyze-Setup.exe` on the run's page to download and try.
  - It has no graphics card, so it can't check the GPU PyTorch download.

## How it works

### Output folders

- **They keep the same structure as the input folder.** For example, picking `One Piece` as the input gives `<output>/One Piece/<chapter>/panel_1.png, panel_2.png, ...` (`get_panels_folder` in `panelyze/utils.py`).
- **With "Group panels by page" checked,** it saves `<output>/One Piece (grouped by page)/<chapter>/page_1/panel_1.png, ...` instead, so the two never mix (the later tabs read `<output>/One Piece`).
- **A new run** deletes only the chapter's old panels, page folders and `panel-text.json` (`remove_old_panels`), never other files in that folder.

### Default output folders

- Every tool saves to its own folder in the Panelyze folder (`panelyze_folder` setting, `~/Documents/Panelyze` by default, changed in Settings), unless the user picks another one for that tool, which is remembered in the `output_directory_*` settings (empty means the default).
- `get_output_directory` in `panelyze/default_settings.py` works out the folder.
- **Run from source** (the repo has a `.git`), the Panelyze folder is `~/Documents/Panelyze/<repo folder>` instead (`get_dev_output_folder`).
  - E.g. `.../Panelyze/panelyze-main`, or `.../Panelyze/my-branch` for a git worktree.
  - So development never mixes with the packaged app's folders.
  - The `panelyze_folder` setting and folders picked for one tool are ignored there, and the buttons to pick output folders are hidden (`can_pick_output_folders`).
  - Why: picked folders are saved in settings that every run shares, so a pick made while developing would send other runs' files to the wrong place.
- When a job finishes, the later tabs' input folders are filled in with the result (next part).

### Later tabs are filled in

- When a tab finishes, every later tab that can work on its results gets them as its input folder (`next_view_names` in each `JobView`, `fill_in_tab_input` in `JobView.py`):
  - after Download (`LATER_TABS` in `MangaDexDownloaderView.py`): Translate, Pages to Panels, Upscale Images and Images to Video;
  - after Translate: the three after it;
  - after Pages to Panels: Upscale Images and Images to Video;
  - after Upscale Images: Images to Video.
- Earlier tabs never are.
- A folder the user picked in a tab themselves is never replaced.

### Open the input

- The folder button next to a tab's input (Translate, Pages to Panels, Upscale Images, Images to Video) opens it in Finder or File Explorer (`handle_open_input_directory` in `PickInputAndOutputDirectories.py`).
- For picked images or comic files, it opens the folder they're in.
- A folder moved or deleted since is said in the Status.

### Settings → Storage

`panelyze/storage.py`, `panelyze/gui_classes/StorageSection.py`.
- **It lists every folder the app uses, from its own constants only:**
  - each tool's saved files (from source, only this repo's or worktree's own folder);
  - waifu2x;
  - the "Best" models (with their Core ML copies);
  - in the Hugging Face cache only: Magi's 2 folders (Magi and TrOCR), Translate's Hayai OCR and LaMa (`READING_MODELS` in `panelyze/translate.py`), and the emotion model's (never the rest of the cache).
- **Hayai and LaMa** download the first time a Translate job needs them, shown as a step with its progress like Magi's (`download_reading_model`), after checking there's room on the Hugging Face cache's disk.
- **Sizes:**
  - Its first line says how much is free on each disk.
  - Sizes are the space taken once downloaded (unzipped).
  - Sizes are added up in the background each time Settings opens.
- **Delete** asks first, is off while a job runs, and never deletes a folder picked in a tab.
- **Download** runs like a job.
- **Translate's Ollama models are rows too** (`get_ollama_model_rows`): every suggested one and any other downloaded one.
  - With Ollama's own size (`StorageRow.size`).
  - An Uninstall that goes through Ollama (`StorageRow.delete`, never deleting files).
  - A Download with Cancel (`StorageRow.cancel`). The download is `download_ollama_model_with_progress`, which Translate's "Manage Ollama models" uses too, so both places do the same thing.

### Downloads

- They go to `<output>/<manga title>/Vol. 1 Ch. 3 - <chapter title>/`.
- The downloader is given its own placeholders for this (`panelyze/download_from_mangadex.py`), because:
  - passing it a plain folder drops the manga folder;
  - and its "use chapter title" option doesn't change these folder names for the raw format.
- A chapter without a title keeps the downloader's folder name, `Vol. 1 Ch. 3 - ` (the downloader finds its pages by it); only the result line drops the dash.
- Pages keep the downloader's names, from `00.jpg`.

### Pipeline

- Each step saves to its own numbered folder (`1-downloads`, `2-translated`, `3-panels`, ...) inside the output folder.
- The pipeline stops if a step fails or saves no images.
- **Every step's folder is kept between runs, so a run that stopped carries on:**
  - each step skips the chapters it already did with the same pages and settings (its info file, e.g. `upscale-info.json`);
  - the downloaders skip what's already downloaded;
  - the steps after Download only do the chapters the link asked for (`get_downloaded_input`).

### New version bar

`panelyze/update_check.py`, `panelyze/gui_classes/NewVersionBar.py`.
- When the packaged app opens, a background thread asks GitHub for the newest published release (`releases/latest`, which leaves out drafts and pre-releases; no account, 60 requests an hour per IP).
- If its tag (`v0.1.1`) is newer than `APP_VERSION`, compared with `packaging.version` (0.10.0 is newer than 0.9.0), a bar shows above the tab's content (`GUI.new_version_slot`, kept when switching tabs).
  - It has a button to the release page and **Later** (hidden until the next launch).
- Offline, slow (5 s timeout) or any error: nothing shows, only a log line.
- From source it doesn't check (every worktree would show it), unless `PANELYZE_PRETEND_VERSION` is set (e.g. `0.0.9`) to see the bar.
- Tests never ask GitHub (`make_gui` turns the check off).

### Activity

The panel at the bottom, `TerminalOutput.py`.
- **Status** view: what the job is doing, its steps and progress.
- **Log:** everything the app prints (progress, errors, tool output).
  - Select across lines, or copy every line shown with the copy button.
  - The app keeps the last 2,000; the log file has all.
- **The log file:** `~/Library/Logs/Panelyze/panelyze.log`, or `%LOCALAPPDATA%\Panelyze\Logs` on Windows.
  - It has this run only; the 9 runs before it are `panelyze.1.log` to `panelyze.9.log`.

## Magi models

- **Pages to Panels uses only the part of Magi that finds panels** (88 MB instead of 2 GB, about 18x faster than running the full model, same panels).
- **Images to Video reads text with the full Magi v2 model.**
  - It's downloaded the first time it's needed.
  - Only the dialogue is read (sound effects are skipped), one image at a time and 8 lines at a time, which measured fastest.
- **Both Magi models run on the GPU when there is one** (the Mac GPU, or an NVIDIA or AMD GPU), and on the CPU otherwise.
- **When the Pipeline also makes a video, Pages to Panels reads the text on the whole pages** (much faster than reading every panel) and saves it as `panel-text.json` next to the panels.
  - Upscale carries it along, and Images to Video uses it instead of running Magi again.
  - Not when highlighting text boxes, which needs the boxes on each panel.
- **Other versions:** Magi v1 and v3 were also measured. v1 found slightly different panels, and v3 was much slower (about 15–38 seconds per page) and marks every text as dialogue.
- Magi was trained on manga, so panels on western comics may be found a little less reliably.
- **License:** the Magi AI Model is free for personal, research, non-commercial and not-for-profit use only (see its [model page](https://huggingface.co/ragavsachdeva/magiv2)).

## Translate

`panelyze/translate.py` (spec 01) works on whole pages, before Pages to Panels, in 5 steps.

### 1. Finding the text (Magi)

- **Magi finds the text boxes** (`Magi.find_text_boxes`):
  - for Japanese at 0.1, well below Magi's own 0.3, so fewer bubbles and captions are missed;
  - for every other language at 0.3, since its English reader makes up whole sentences for extra boxes with no text.
- **There's no From language:**
  - Every page is looked at with 0.1, and Hayai reads its 5 biggest boxes.
  - The page is Japanese when at least 20% of the letters read are kana or kanji (`find_japanese_pages`; on 200 test pages, Japanese ones had 27% or more, the others 14% or less).
  - The other pages are looked at again with 0.3.
  - So a folder mixing languages works page by page.
  - Chinese (not supported) counts as Japanese, since kanji are Chinese characters, and Korean as a Latin-script page; both come out badly.
  - The translators aren't told the page's language either: in a test it made no difference, and a wrong one made things worse (benchmarks/translate.md, "Does the translator need the From language?").
- Magi's "is this dialogue" flag is ignored: on Japanese pages it marks most dialogue as not dialogue.
- Boxes found twice become one, and boxes right next to each other in one speech bubble become one line.

### 2. Reading the text

- **Japanese:** with [Hayai OCR v2.7](https://huggingface.co/JustANormalTinkerer/hayai-ocr-v2.7-supernova).
  - Pinned revision; it runs its own model code.
  - Its tokenizer is built from `tokenizer.json` because its config is in the transformers 5 format.
  - It read better than manga-ocr and was 3x faster on the test chapter.
- **Every other language** (all written in Latin letters: English, Spanish, French, German and the rest of `LANGUAGES`): with Magi's own reader, which was trained on English and reads accented letters less well (spec 36).

### 3. Translating

**What each request has** (one request per page):
- the page image, each box outlined and numbered in red;
- the numbered lines;
- the previous page's lines;
- for each line, about how many letters fit;
- for Gemini, ChatGPT and Claude, the series glossary (`translation-glossary.json` next to the chapters).
  - Ollama models get none: in the tests they mostly filled it with wrong names, and it didn't make them better, only slower.

**The answer and the services:**
- The answer is JSON with every line number required, so none can be skipped.
- Ollama goes through its own HTTP API (with thinking off).
- Gemini and ChatGPT go through the `openai` library (Gemini with `reasoning_effort: "low"`).
- Claude goes through `anthropic` (with server-side fallback if it declines a page).
- The translator returns `""` for sound effects and signs, which are left as they are.

**Keys and errors:**
- Before any page is read, `check_cloud_key` lists the key's models (free), so a wrong key, a model the key can't use or no connection stops at once.
- Mid-job, `get_plain_error` turns those errors into plain messages and stops the job (Google answers a wrong key with "400 … valid API key", the others with 401).

**Cost:**
- Each answer's token counts are added up for the job (`count_tokens`; the answer's count includes thinking).
- They're shown after every page and at the end with an estimated cost from `CLOUD_PRICES` (`get_usage_text`).
- Update the prices there when the services change them, e.g. Gemini 3.8 Flash doubles on Jan 1, 2027 (already in `get_price`).

**Line by line** (`translate_line_by_line`):
- PLaMo 3 Translate and TranslateGemma 4B are pure translators that can't follow rules or write JSON.
- So each line is sent alone in the model's own prompt format, without the page image:
  - PLaMo's PFML3, with up to 10 lines before it as context;
  - TranslateGemma's documented prompt.
- Lines with no letters aren't sent.
- PLaMo knows 21 of the languages here (`languages` in `OLLAMA_MODELS`, checked by `is_pair_supported`), but Automatic only picks it for Japanese pages into English (`default_for`).

### 4. Erasing the original text

**Finding the text area:**
- A speech bubble is found as the light area around the box.
- The text in it is the letter-sized dark shapes chained to Magi's box.
  - So furigana and text Magi's box cut off are included.
  - But a drawing on a plain white panel (one big shape) isn't.
- On pages not in Japanese, the text stays in Magi's box (`stay_in_box`): its boxes fit Latin text well, and in a burst bubble with no outline the chaining took the speed lines for letters.
- The same text area is what's read in step 2.
- Two touching bubbles share one light area, so each line gets the part closest to its own box.
- A bubble at least half inside a box on the art (a sound effect drawn around it) stays its own line.
- A big white background the text is written on isn't a bubble.

**Left alone** (all in `is_left_alone`):
- Big text on the art (letters over 4% of the page's height): a sound effect or logo.
- Text on the art with fewer than 2 letters (ド, "…"): Magi and the OCR find these on a drawn TV screen too.
- A "bubble" line with letters over 8%: a sound effect on a white wall or sky, which counts as a light area; erasing it would wipe the drawings in it.
- The same on flat color: a title logo on a cover's white margin, whose box can reach over the art.

**Repeats and unchanged text:**
- The same text found twice (in its bubble and on the art) is lettered once (`remove_repeated_lines`).
- A translation still in Japanese counts as empty.
- A translation that says what the page already says (an English sign on a Japanese page, a name, "!?") keeps the page's own lettering, nothing erased (`is_unchanged`, an idea from Koharu).

**Erasing:**
- In a bubble, the text is filled with the bubble's color, and the outline is kept.
- Text not in a bubble is filled if the color around it is flat (letters just past Magi's box along the text, like a caption's last "…", go too).
- Otherwise it's painted over by the manga LaMa (with spandrel).
- Text on the art is lettered first, kept in its panel, and any bubble inside its box is put back.

### 5. Lettering

- In capitals, word-wrapped (long words split at syllables with `pyphen`), with some padding.
- Shrunk until it fits: it never runs past its area (down to 6 px, where a word may be split anywhere as a last resort).
- On the art, the white outline counts toward the width.
- In a bubble, rectangles of six shapes (tall to wide) are tried around the point deepest inside it, and the text goes in the one it fits biggest in.
- Text on flat color outside a bubble gets an area grown only over that color, so it stops at a caption's border.
- On artwork it's black with a white outline.

### Languages

- `LANGUAGES` in `panelyze/translate.py` lists Japanese and 30 Latin-script languages (the scripts Bubble Sans draws, and Magi's reader reads).
- Japanese is only read, never a target, since no font draws it.
- **Each suggested model has the languages its model card lists** (`languages`):
  - PLaMo 3 Translate knows 53, of which 21 are offered;
  - Ministral 3 names 11, 8 of them here;
  - TranslateGemma and Qwen3-VL know them all.
- `is_pair_supported` greys out the ones that can't write the target language.
- Automatic only picks PLaMo for Japanese pages into English (`default_for`), the one pair it was tested on.
- Long words are split at syllables where pyphen has the language's dictionary.
- A line the picked font can't draw (Comic Neue, McLaren and DynaPuff lack some Romanian, Latvian, Lithuanian or Turkish letters) is drawn in Bubble Sans (`get_font_for_text`).

### Automatic: which Ollama model translates each page

- Until one is picked, Ollama's model is **Automatic** (`AUTOMATIC`, from `get_default_model`).
- Each page gets `get_page_model`, which for Automatic is `get_automatic_model`: the best suggested model for the page's language and the target that can run here.
  - "Can run here": it fits the computer's memory (`get_ram_gb`, also on Windows) and is downloaded or has room to be.
- **What it picks:**
  - into English: PLaMo 8B for Japanese pages and TranslateGemma 12B for the rest;
  - into other languages: TranslateGemma 12B for every page;
  - or their 8 GB picks, PLaMo 2B and Qwen3-VL 4B;
  - Ministral is never picked;
  - with nothing that can run, the smallest is.
- Before the job, both of Automatic's models are downloaded if needed and checked (`get_models_used`), since a page's language is only known once it's read.
- **Where it's shown:** the Log says which model translates which pages, the Status view shows the model's name whenever it changes, and `translation.json` saves each page's model.
- A model picked by hand translates every page.
- **Automatic (fast)** (`AUTOMATIC_FASTER`) does the same with only the 8 GB picks (PLaMo 2B, Qwen3-VL 4B), for a computer that could run the bigger ones.
  - Faster, and a 5.1 GB download instead of 13.4 GB, with a few more mistakes (PLaMo 2B made 25 against 8B's 21 on Shachou, tied on Dragon Tofu).
  - The Model list only offers it where it picks other models than the default (not on an 8 GB computer).

### The Model dropdown

**For Ollama, it lists, in order:**
1. **Automatic,** named "Automatic (best quality, 16 GB RAM)" and "Automatic (fast, 8 GB RAM)".
   - The brackets are in grey like a model's RAM; the RAM is that of the bigger model it picks here.
   - Elsewhere it's "Automatic (best quality)" (`get_model_name`).
   - The models it picks are in the grey line under it ("PLaMo 3 Translate 8B for Japanese pages, TranslateGemma 12B for the rest", `get_automatic_models_text`); the Pipeline review says them too.
2. **The suggested models in `OLLAMA_MODELS`,** in two groups:
   - **Recommended for translating into <the target>:** Automatic, then the models it picks from: the best for Japanese pages and for the rest, for a 16 GB and for an 8 GB computer (from `get_best_models`).
   - **Other models,** best first by the tests (`MODEL_ORDER_JAPANESE_TO_ENGLISH` or `MODEL_ORDER_OTHER_PAIRS` in `panelyze/translate.py`; within the noise of one run the faster one first).
   - Each is named with the RAM it's made for ("PLaMo 3 Translate 8B (16 GB RAM)").
   - The ones too big for this computer or not for these languages go to the bottom of their section, greyed out with the reason.
3. **Then any others installed** (`list_installed_ollama_models`).
   - A model the user downloaded with Ollama themselves can be picked, and gets the page request.
   - The line under the list says it hasn't been tested in Panelyze.

**For the other translators:** the models the API key can use (`list_models`). Tests stub both out in `conftest.py`.

**How it looks and behaves:**
- What's in brackets after a name (the RAM, Automatic's "best quality") is grey; the picked model looks like the others, as in every list in the app.
- Changing To switches a model picked by hand back to Automatic (`use_recommended_model_for_new_languages`); either Automatic stays.
- The line under the list says what the picked model is good and bad at (for Automatic, that it picks per page).
- When the picked model isn't a recommended one, that line also says Automatic is usually better first (Flet shows a choice's whole look in the closed box too, so a note can't stay in the open list only).
- The Model list's notes never give seconds (they depend on the computer), only comparisons between models.

### Downloading and removing Ollama models

- **Manage Ollama models** (folded under the Model list):
  - Downloads models (`download_ollama_model`, through Ollama's `/api/pull`, progress in the Status view, Cancel at the top of the list).
  - Uninstalls them (`delete_ollama_model`, `/api/delete`, after a confirmation dialog that says how much space it frees).
- Pressing Translate with a model that isn't downloaded downloads it first, as part of the job (`TranslateView.download_model_if_needed`; Stop ends it at once).
- A download needs its size plus 2 GB free (`get_room_for_model_error`): Ollama writes straight into `~/.ollama/models` with no unpacking or second copy.
- Sizes are in GB of 1,000,000,000 bytes, like ollama.com.

### Saved files and running a chapter

- **`translation.json`:** each chapter gets one (every box, its text and its translation), saved after every page so a cancelled run keeps what's done.
  - Translating the chapter again into the same language with the same model (and, with Automatic, the same model for that page) reuses it without asking the translator, so a line fixed by hand there is kept.
- `reading-direction.txt` is copied along.
- **The glossary** (cloud translators only) is kept in the series folder, or next to the chapter when only one chapter was picked.
  - The Pipeline keeps its `2-translated` folder between runs, so the glossary lasts there too.

### Ollama's memory and the graphics card

- The Ollama model list greys out models that clearly won't fit in the computer's memory (`is_too_big`).
- After each model's first page, the status line warns if Ollama could put less than 90% of the model on the graphics card (`get_ollama_gpu_share`), since the rest runs several times slower on the processor.
- **With Ollama, Magi and Hayai are unloaded before translating** (they hold about 3 GB), so they load again for each chapter (a few seconds).
  - Magi is moved to the processor first: after a page is run, something inside PyTorch keeps the model alive, so dropping it alone left 1.9 GB on the card.
  - PyTorch's cache is emptied on the Mac and on AMD/NVIDIA cards alike.
- Hayai OCR, like Magi, moves to the processor if it fails on the graphics card.
- **Ollama is called at `127.0.0.1`, not `localhost`:** on Windows `localhost` tries IPv6 first, which Ollama doesn't listen on, and every request waited 2 seconds.

### Retries and finishing touches

- A "too many requests" answer is waited out (20, 40, 60 s) before the job stops at the daily limit.
- A bubble line left empty is asked for once more.
- Dialogue ending in a letter gets a period.
- A model Ollama stops for repeating itself ("token repeat limit reached", Ministral 3 8B on a ピロン♪) is asked once more with `repeat_penalty: 1.1`.
- A page that still can't be translated is kept as it was and the chapter goes on (`translate_chapter` returns those pages, and the finished line lists them).
- The job only stops when the translator itself is gone (`is_translator_gone`: the daily limit, no connection, a wrong key or model) or 3 pages in a row failed.

## Upscale models

The "Upscale Model" setting picks one of two. The old "Better" (waifu2x `cunet`) was removed on 2026-12-02; it's still used for images that are only cleaned up.

- **Standard** (saved as `fast`): waifu2x `upconv_7_anime_style_art_rgb`.
- **Best** (default): [MangaJaNai](https://github.com/the-database/MangaJaNai) for black and white images, IllustrationJaNai for color ones (`panelyze/janai.py`).
  - By far the best on manga: it restores clean halftone dots.
  - MangaJaNai turns color into black and white dots, so color images are detected and sent to IllustrationJaNai.
  - MangaJaNai has a model for each common page height (1200p to 2048p), and the closest one restores the dots at the right size. Pages to Panels saves each panel's page height in its PNG file for this.
  - On Apple Silicon Macs they run with Core ML: MangaJaNai on the Neural Engine (about 0.44 s a panel, 3.6x faster than the GPU with PyTorch) and IllustrationJaNai on the GPU (Apple's Neural Engine compiler gets stuck on it).
  - Each model is converted to Core ML the first time it's used. Elsewhere they run with PyTorch.
  - The models are downloaded the first time to `~/Library/Application Support/Panelyze/upscale-models`: only their 2x models, 252 MB once unzipped, taken straight out of the zips on GitHub (the whole zips are 592 MB).
  - **License:** CC BY-NC 4.0 (non-commercial).
- waifu2x upscales a whole folder in one run (about 2x faster than one run per image).
- Real-CUGAN was also tried: it smears black and white screentone into a gray texture.

## Text-to-speech

- **edge-tts** is the default. It's free (no API key) but unofficial and needs an internet connection.
- **Azure Speech** is also available: pick "Azure" as the engine in the Text-to-Speech settings and enter your key and region.
  - The Azure end-to-end test reads them from the `AZURE_SUBSCRIPTION_KEY` and `AZURE_REGION` environment variables and skips without them.
- **Speaking styles:** Azure voices can read in a speaking style (cheerful, sad, angry, ...): pick a fixed one, or **Auto**, which reads each line in the style that fits its emotion.
  - Auto downloads a small emotion model (331 MB) the first time it's used, and only then.
  - Only some Azure voices have styles; the others just speak normally.

## Video

- Shapes are 16:9, 9:16 or 1:1.
- The resolution setting is the shorter side (1080 gives 1920x1080, 1080x1920 or 1080x1080).
- Panels are scaled to fit and centered on a black background.
- mp4 and mov are supported.
