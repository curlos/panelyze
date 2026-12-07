# Spec 32: A downloadable Windows app

Researched 2026-11-22 on the user's Windows 11 PC (Ryzen 5 7600, Radeon RX 6700 XT). Planning only: no app code was changed. Builds on spec 10 (running from source on Windows), merged 2026-11-24.

**Reviewed 2026-12-02** against the code after specs 10, 13, 33, 40, 43, 48 and Translate. Changes: torch is now pinned at 2.14.1 (not 2.5.1); logs and the matplotlib cache already use `%LOCALAPPDATA%` on Windows; waifu2x is also downloaded on first use (`DOWNLOADED_WAIFU2X_FOLDER`, still a Mac-style folder); the build bundles fonts and more packages; added the **title bar** and the **Panelyze window icon** on Windows. Decided with the user: build **Part A and Part B**; Part C only if B fails; keep `~\Documents\Panelyze` (not OneDrive); tabs in the title bar on Windows from source too; "Use my GPU" is offered automatically (one click, never a silent multi-GB download) and is also in Settings. Changed 2026-12-06: asked before the first job that uses it, not at first launch (see Part B).

## 1. Summary
Make a `Panelyze-Windows.zip` that anyone can download from GitHub, unzip and double-click, like the Mac app. Done in three parts:

- **Part A: ship PyTorch for the CPU.** One zip that works on every Windows 10/11 PC. Magi and the "Best" upscaler run on the CPU; "Fast" and "Better" (waifu2x) still use any GPU through Vulkan. A new `build_windows_app.ps1` does what `build_mac_app.sh` does.
- **Part B: find the user's GPU and install the right PyTorch for it.** The app checks which GPU the PC has (AMD or NVIDIA) and offers to download the matching GPU PyTorch (TheRock for AMD, with the right chip; CUDA for NVIDIA). Running from source, it's the same download, into the same separate folder (the venv keeps the CPU PyTorch), so nobody has to look up their chip by hand any more (spec 10 made people edit `gfx1031` themselves). No GPU found, an old or unsupported one, or the download fails: the app keeps using the CPU, as in Part A.
- **Part C: ONNX Runtime + DirectML (only if Part B turns out too fragile or too big).** Convert Magi and the "Best" models to ONNX, so they run on any GPU from a small download. Only if the converted models give the same results.

**Tested hardware (disclaimer):** Panelyze has only been tested on an **M1 MacBook Air (16 GB)** and an **AMD Radeon RX 6700 XT** (Windows 11). Other AMD and NVIDIA GPUs are supported in code and covered by tests with fake GPU names, but never run on a real card. The README and DEVELOPING.md say so.

## 2. Is it doable?
**Part A: yes.** Spec 10 showed every tab works on Windows from source, and `flet pack` (PyInstaller) builds Windows apps (it has to run on Windows; it can't build one from the Mac).

**Part B: yes for the detection, probably for the install.** Windows lists the GPUs with their name and PCI vendor ID (`Get-CimInstance Win32_VideoController`: `PNPDeviceID` starts `PCI\VEN_1002` for AMD, `PCI\VEN_10DE` for NVIDIA), and spec 10 showed TheRock's install works on gfx1031. The hard part is installing a different PyTorch next to a packaged (PyInstaller) app, which has no `pip` of its own; see section 4.

**Part C: probably, for the panels; unknown for the text reading.** Magi's panel finder is a standard detection model, which usually converts to ONNX. The text reader generates text word by word, which is harder to convert. Nothing here has been tried yet.

## 3. What's already true (checked)

| Claim | Status | What's true |
|---|---|---|
| A Windows build can't bundle GPU PyTorch for everyone | ✅ measured | NVIDIA (CUDA 12.4) PyTorch for Windows is a **2,394 MB** download, over GitHub's 2 GiB limit per file. AMD's (TheRock) is one package per chip family (~30 of them: `rocm-sdk-device-gfx1031`, `-gfx1100`, ...) and took **3.8 GB** installed for one chip |
| CPU PyTorch is small | ✅ | PyPI's Windows torch wheels are the CPU build (2.5.1 was **194 MB**; the pin is now **2.14.1**, size measured in the build). So on Windows, plain `pip install -r requirements.txt` with Python 3.11 already installs it; no special line needed |
| Python 3.11, not 3.12 | ✅ (spec 10) | `tokenizers==0.14.1` has no Windows build for 3.12 |
| CPU is much slower for Magi | ✅ measured | Panel-By-Panel on Shachou ch. 3 (27 pages): **76–80 s** on the Ryzen 5 7600, vs **6.6 s** on the RX 6700 XT and 11.3 s on the M1's GPU. "Best" upscale at 1440p on the CPU: 25–40 min a chapter, about 10× the GPU (Shachou ch. 1–3, see Part B) |
| waifu2x uses the GPU without PyTorch | ✅ | waifu2x-ncnn-vulkan uses Vulkan. `waifu2x-ncnn-vulkan-20250915-windows.zip` is 34 MB (same version the Mac build uses) |
| The packaged app finds the bundled waifu2x | ❌ | `get_waifu2x_path()` (utils.py) looks for `waifu2x/waifu2x-ncnn-vulkan` inside the app, without `.exe`, so it isn't found on Windows (the downloaded copy already uses `.exe`) |
| Mac-style folders | ⚠️ | Logs and the matplotlib cache: ✅ already `%LOCALAPPDATA%\Panelyze` on Windows (`LOG_FOLDER` in `default_settings.py`). Still Mac-style: the downloaded waifu2x (`DOWNLOADED_WAIFU2X_FOLDER`, utils.py), "Best" models to `~/Library/Application Support/Panelyze/upscale-models` (`janai.py`). They work on Windows (`C:\Users\<you>\Library\...`) but aren't where Windows apps keep things. Use `%LOCALAPPDATA%\Panelyze\...` on Windows. Also the comix.to cookie file: `~/Library/Application Support/Panelyze/cf_cookies.dat` (`comix_downloader/src/api/comix.py:26`) |
| "Documents" is where Explorer shows it | ✅ decided 2026-12-02: keep `~\Documents\Panelyze` | `default_settings.py:7` uses `~\Documents\Panelyze`. Most Windows 11 PCs signed in with a Microsoft account move Documents into OneDrive (this PC: `C:\Users\Curlo\OneDrive\Documents`), so the app's folder isn't in the Documents folder Explorer shows. Windows can say where Documents really is (`SHGetKnownFolderPath(FOLDERID_Documents)` through `ctypes`). But inside OneDrive, gigabytes of panels and videos would sync to the cloud, and files can be locked while they sync. **Decide with the user** before changing it |
| Paths under 260 letters | ⚠️ (spec 10's review) | Windows' old path limit is 260 letters, and long paths are off by default (this PC has them on). Output paths can pass it: the output folder (~60–80) + a comix.to title (up to 100, `comix_downloader/src/core/models.py:88`) + a chapter folder (up to ~110) + `images-with-highlighted-text-boxes\panel_12-3.png` (49) ≈ 340. MangaDex folder names can be 255 letters each. Python then gives `FileNotFoundError`. Cap title and chapter folder names at about 60–80 letters, and say in the docs how to turn long paths on |
| No console windows | ❌ (spec 10's review) | A packaged (windowed) app flashes a black console window every time it starts `waifu2x-ncnn-vulkan.exe`, `tar.exe` or the MangaDex downloader (`utils.py`: `ProcessManager`'s `Popen`, `save_rar_pages`). Pass `creationflags=subprocess.CREATE_NO_WINDOW` on Windows, as `ollama_gpu.py`/`ollama_setup.py` already do. MoviePy's ffmpeg already does |
| Packaged app can start its own subprocesses | ✅ | `gui.py` calls `multiprocessing.freeze_support()`, and `is_running_as_packaged_app()` already handles `sys.frozen` |
| Build script is Mac-only | ✅ | `build_mac_app.sh` uses bash, `sips`, `iconutil`, `ditto`, `perl`. A Windows one is needed (PowerShell); `.ico` icons can be made with Pillow (already installed) |
| comix.to downloader finds a browser | ✅ (spec 10) | Edge's Windows path was added; Edge comes with Windows |
| Unsigned apps on Windows | ⚠️ | SmartScreen shows "Windows protected your PC" for unsigned downloads: **More info → Run anyway**. Code signing is paid; optional later |
| Which PyTorch build each GPU needs | ✅ checked 2026-11-22 (except card names) | See "GPU → PyTorch table" below. TheRock's SUPPORTED_GPUS.md marks every chip in it Build ✅ / Sanity tested ✅ / Release ready ✅ on **Windows**, including RX 5000 (gfx1010–1012). Its package index has `rocm-sdk-device-gfx…` for each. It doesn't name the cards, so the card → chip matches are the commonly used ones, unchecked. NVIDIA: `torch-2.5.1+cu124` and `torchvision-0.20.1+cu124` exist for cp311 win_amd64 (same version as the pin). RTX 50 needs cu128 (newest there: torch 2.11, torchvision 0.26) |
| Built-in graphics shows up too | ✅ (spec 10) | The Ryzen's built-in "AMD Radeon(TM) Graphics" is listed next to the RX 6700 XT. The detection has to prefer the graphics card and ignore built-in graphics when choosing what to install (`get_device()` already skips it at run time) |
| Window title bar and icon | ❌ | `gui.py` keeps Windows' own title bar (hiding it also hides minimize/maximize/close), so the tabs sit under a separate bar, unlike the Mac. The window and taskbar show Flet's icon (a fish), not Panelyze's |
| DirectML is the way to use any GPU from ONNX Runtime | ⚠️ to check | `onnxruntime-directml` runs on any DirectX 12 GPU. Microsoft's newer "Windows ML" may replace it; check which is maintained before Part B |

**GPU → PyTorch table** (for `gpu_detection.py`; only the RX 6700 XT tested)

| Card (name from `Win32_VideoController`) | Install |
|---|---|
| RX 9070, 9070 XT | AMD `gfx1201` |
| RX 9060 XT | AMD `gfx1200` |
| RX 7900 XTX, 7900 XT, 7900 GRE | AMD `gfx1100` |
| RX 7800 XT, 7700 XT | AMD `gfx1101` |
| RX 7600, 7600 XT | AMD `gfx1102` |
| RX 6800, 6800 XT, 6900 XT, 6950 XT | AMD `gfx1030` |
| RX 6700, **6700 XT** (tested), 6750 XT | AMD `gfx1031` |
| RX 6600, 6600 XT, 6650 XT | AMD `gfx1032` |
| RX 6500 XT, 6400 | AMD `gfx1034` |
| RX 5700, 5700 XT, 5600 XT | AMD `gfx1010` |
| RX 5500, 5500 XT | AMD `gfx1012` |
| NVIDIA | CUDA build of the pinned `torch==2.14.1 torchvision==0.29.1` (index re-checked in Part B; was cu124/cu128 for 2.5.1) |
| Older AMD (RX 500, Vega), Intel, built-in graphics only, unknown | CPU (the normal `requirements.txt`) |

Install lines (from source; the app does the same with its bundled `pip`):
- AMD: `pip install --index-url https://nightly.repo.amd.com/rocm/whl-next/ "torch[device-<chip>]" "torchvision[device-<chip>]"`
- NVIDIA: `pip install --index-url https://download.pytorch.org/whl/<cuda> torch==2.14.1 torchvision==0.29.1`
- Then `requirements.txt` without its `torch`/`torchvision` lines.
- Check: `magi.get_device()` gives `cuda:N`, and `torch.cuda.get_device_name(N)` is the card.

## 4. Recommended approach + rejected alternatives

| Option | Verdict | Why |
|---|---|---|
| **A. One Windows zip with CPU PyTorch** | ✅ **First** | Works on every PC, one download, simplest. waifu2x keeps the GPU for Fast/Better |
| **B. Detect the GPU, then download its PyTorch** | ✅ **Second** | The user's choice: full speed on any supported AMD or NVIDIA card, and the GitHub zip stays small (PyTorch comes from AMD's and PyTorch's own servers). How: bundle `pip` in the app and run it in-process with `--target %LOCALAPPDATA%\Panelyze\gpu-pytorch`; at startup, before anything imports `torch`, load `torch` from that folder if it's there (as built: a finder first in `sys.meta_path`, since a folder on `sys.path` loses to PyInstaller's importer; from source too). Bundled CPU PyTorch stays as the fallback. Risky part: PyInstaller apps and a second PyTorch; try it early in Part B and fall back to Part C if it can't be made reliable |
| C. ONNX Runtime + DirectML for Magi and "Best" | Fallback | Only if B can't be made reliable. Any GPU (also Intel and Qualcomm), small download. Needs the models converted and checked |
| Separate NVIDIA and AMD zips with GPU PyTorch | ❌ | NVIDIA's is over GitHub's 2 GiB limit; AMD's needs a zip per chip family |
| An installer (.msi / Inno Setup) | ✅ Done (Inno Setup, 2026-12-07) | The one download (the zip was dropped, 2026-12-07) |
| WSL2 / Docker | ❌ | Not for normal users |

## 5. Files to change + existing functions to reuse

**Part A**

| File | Change | Size |
|---|---|---|
| `build_windows_app.ps1` (new) | Same steps as `build_mac_app.sh` (today's list: fonts, anthropic, openai, edge_tts, spandrel..., without the Mac-only coremltools): its own build venv (`venv-windows-build`, Python 3.11, CPU torch from `requirements.txt`, so the dev venv's AMD PyTorch never goes in the app), PyInstaller, waifu2x 20250915 Windows, panels model, fonts, `.ico` icon, `flet pack --onedir`, self-test on the built `Panelyze.exe` (10-minute limit), zip to `dist/Panelyze-Windows.zip` | ~100 lines |
| `gui.py`, `gui_classes/AppBar.py` | Windows: hide Windows' title bar, tabs at the top with Panelyze's own minimize / maximize / close on the right; `page.window.icon` = `assets/panelyze-icon.ico` | ~30 lines |
| `utils.py` | `get_waifu2x_path()`: add `.exe` to the bundled name on Windows | 1–2 lines |
| `janai.py`, `utils.py`, `comix_downloader/src/api/comix.py` | On Windows, "Best" models, the downloaded waifu2x and the comix.to cookie file in `%LOCALAPPDATA%\Panelyze\...` (one small shared helper, e.g. in `default_settings.py`) | ~10 lines |
| `default_settings.py` | Only if the user agrees: the real Documents folder on Windows (it may be in OneDrive) | ~10 lines |
| `utils.py` | `creationflags=subprocess.CREATE_NO_WINDOW` on Windows for the `Popen` and `tar.exe` calls | ~4 lines |
| `comix_downloader/src/core/models.py`, `download_pages_from_url.py` | Shorter title and chapter folder names (60 and 40 letters), so paths stay under 260. (As built: MangaDex's are cut to 60 letters too, see below; on the Mac as well, so a series with a longer title goes into a new folder there too.) The README says how to turn long paths on | ~5 lines |
| `self_test.py` | Write the report with `encoding="utf-8"` (a path with letters Windows' old encoding can't store would fail) | 1 line |
| `package.json` | `build-windows-app` shortcut | 1 line |
| `README.md` | "Download for Windows" + SmartScreen steps; what runs on the CPU | ~10 lines |
| `DEVELOPING.md` | How to build the Windows app | ~10 lines |

**Part B**

| File | Change | Size |
|---|---|---|
| `gpu_detection.py` (new) | `list_gpus()`: name + vendor of each GPU (Windows: `Win32_VideoController` through PowerShell; other systems: empty list). `choose_pytorch_build(gpus)`: a pure function that turns that list into what to install: `{"kind": "amd", "chip": "gfx1031", ...}`, `{"kind": "nvidia", "cuda": "cu126"}` (`cu130` for RTX 50; 2.14.1 has no cu128 build) or `None` (CPU). Prefers a graphics card over built-in graphics, ignores Intel and unknown cards. One small table of AMD names → chip | ~60 lines |
| `gui_classes/` (Settings) | (As built: the GPU PyTorch row in Settings → Storage, from source too, and the question before a job.) "Use my GPU" button in the packaged Windows app: shows the GPU found, the download size, downloads with progress, asks to restart. Hidden on the Mac and when no supported GPU is found | ~40 lines |
| `gui.py` | Before anything imports `torch`: load `torch` from `%LOCALAPPDATA%\Panelyze\gpu-pytorch` when it exists (as built: `use_gpu_pytorch_if_installed`, a finder in `sys.meta_path`, packaged and from source) | ~5 lines |
| `tests/test_gpu_detection.py` (new) | Fake GPU lists: RX 6700 XT + Ryzen built-in → gfx1031; RX 7900 XTX → gfx1100; RX 9070 XT → gfx1201; RTX 4070 → CUDA; RTX 5080 → CUDA 13.0 (`cu130`); GTX 1060 → CUDA (or CPU, whatever the table says); RX 580 → CPU; Intel only → CPU; no GPU → CPU; NVIDIA + AMD built-in → NVIDIA; the PowerShell output parsed correctly; PowerShell missing or failing → empty list | ~80 lines |
| `README.md`, `DEVELOPING.md` | The tested-hardware disclaimer (spec 10 added a "Tested on" table to the README; update it); in DEVELOPING.md, the app's own download replaces the hand-edited chip and NVIDIA lines | ~10 lines |

**Part C**

| File | Change |
|---|---|
| `experiments/onnx/` (new) | Export scripts: Magi panels → ONNX, MangaJaNai/IllustrationJaNai → ONNX (or download their ONNX releases if they exist), compare results with PyTorch |
| `magi.py`, `janai.py` | If the results match: use ONNX Runtime when it's available (Windows app), PyTorch otherwise (Mac, source). Keep `run_with_cpu_fallback()` |
| `requirements.txt` | `onnxruntime-directml` (Windows only, `sys_platform == "win32"`) |
| `build_windows_app.ps1` | Bundle the `.onnx` files; drop PyTorch only if every PyTorch part was converted |

Reuse: `run_self_test()` (`self_test.py`), `is_running_as_packaged_app()` and `get_waifu2x_path()` (`utils.py`), `magi.build_panels_model_file()`, `get_device()` (picks the best GPU, spec 10), `can_use_coreml()` in `janai.py` (the same "use the fast path if it's there" pattern for ONNX).

## 6. Steps (todo)

**Part A**
- [x] Merge spec 10 into `main` first, then `git merge main` here
- [x] Title bar: tabs at the top with Panelyze's own minimize / maximize / close (Windows, also from source); Panelyze icon instead of Flet's
- [x] `utils.py`: bundled waifu2x name with `.exe` on Windows; test
- [x] Windows folders for "Best" models, the downloaded waifu2x and the comix.to cookie file (`%LOCALAPPDATA%\Panelyze`); tests
- [x] Ask the user: keep `~\Documents\Panelyze` (decided 2026-12-02)
- [x] No console windows: `CREATE_NO_WINDOW` for waifu2x, `tar.exe` and the MangaDex downloader
- [x] Paths under 260 letters: shorter title and chapter folder names; test with a very long title. DEVELOPING.md/README: how to turn long paths on
- [x] `self_test.py` report in UTF-8
- [x] `build_windows_app.ps1`: build venv, waifu2x, panels model, icon, `flet pack`, self-test, zip
- [x] Build it; record the app and zip sizes (2026-12-02: app 1,140–1,143 MB, zip 495–497 MB. PyInstaller missed torchvision 0.29's `_C_stable.pyd`, so it's collected whole; transformers 4.57 and pip need plain `.py` files, see `pyinstaller_hooks/`)
- [ ] Test the built app on this PC: Download (Dragon Ball ch. 93, pages 1–3) → Panel-By-Panel → Upscale Fast and Best → Video; time Shachou ch. 3 on the CPU build vs the source run
- [ ] Test on a Windows account that has never had Python (new local user, like spec 21), downloading `Panelyze-Setup.exe` through a browser so SmartScreen shows up
- [x] README (download + SmartScreen steps), DEVELOPING.md, `package.json`
- [x] `.github/workflows/clean-windows-check.yml`: the Clean Mac check's steps on GitHub's fresh `windows-2025` runner (install, fast tests, self-test from source, `build_windows_app.ps1`), keeping the zip on the run's page. Can only be started once it's on `main`; not run yet. waifu2x needs Vulkan, which the runner may not have
- [ ] Upload: only when the user says so (same as spec 19)

**Part B**
- [x] Re-check the "GPU → PyTorch table" (section 3) against TheRock's SUPPORTED_GPUS.md and pytorch.org (it may have changed), and check the card → chip names; write it in `gpu_detection.py`
- [x] `gpu_detection.py` (`list_gpus`, `choose_pytorch_build`) + `tests/test_gpu_detection.py` with the fake GPU lists above
- [x] Check `list_gpus()` on this PC finds the RX 6700 XT and the built-in graphics, and chooses gfx1031
- [x] ~~`install_pytorch.py` for running from source~~ Dropped (decided with the user, 2026-12-06): from source, the GPU PyTorch is the app's own download into the same separate folder, next to the venv's CPU PyTorch, so it can be deleted there too, as in the packaged app. Before, it replaced the venv's torch, which every worktree shares, and couldn't be removed without leaving none. This PC's venv goes back to the CPU PyTorch after the merge
- [x] Early check: in the built app, bundled `pip` installs TheRock PyTorch into `%LOCALAPPDATA%\Panelyze\gpu-pytorch` and the app uses it after a restart (`get_device()` says `cuda:1`). If this can't be made reliable, stop Part B and go to Part C. Works (2026-12-03): the built app's pip installed `torch 2.15.0+rocm10.3.0a20261122` for gfx1031 (4.0 GB on disk), and its self-test then ran Magi on the RX 6700 XT. What it took: pip runs the app as "python" to build AMD's `rocm` package (only a source download), so the app runs `.py` scripts itself (`run_python_script`), pip is bundled as plain files, and the app's folder goes back on `sys.path` after pip's build `sitecustomize` (on Windows it takes `sys.prefix` off, which is where PyInstaller loads every module from). The whole standard library is bundled too, for build scripts.
- [x] "Use my GPU": asked before a job that uses PyTorch (Split into Panels, Translate, Create Video, "Best" upscale, or a Pipeline with one of them), not when the app opens (2026-12-06: the startup dialog came first thing for every new user, and was lost when the window's setup ran twice). Asked until it's answered with "Use the CPU" (saved; a cancelled or failed Download asks again next time; after it, a yellow line in Status says how much faster the GPU would be, with a "Download the GPU PyTorch" link once the job is done). The dialog says how much faster that job would be on this PC ("about 10× faster" in green, then "(our estimate)" in grey, so the measured table below is clearly the real numbers), then "It also speeds up the other AI steps: …" (the jobs it doesn't already list: the GPU PyTorch speeds up the whole app, which is what sells the download; decided with the user, 2026-12-07), with a table of the times measured below on Shachou ch. 3, called "one of our test chapters" there (GPU, CPU, how many times faster), an X to close it without choosing (the job doesn't start; asked again next time), and "How we worked this out" (this PC's GPU and CPU on paper, and why a GPU is faster). A Pipeline lists each of its steps, and Download as "the same". No pictures and no "with the same results" in the app (decided with the user, 2026-12-06): people expect the same settings to give the same result on any hardware, like a game; saying so only raises the question. The benchmark files keep the pictures that check it. Not asked where it would be under 1.5× faster (a strong CPU with a weak GPU), nor on a Mac (its PyTorch already uses the Apple GPU), nor for a video that doesn't read the text. Also in Settings → Storage, from source too (into the same separate folder, with Delete). After the download, Panelyze restarts by itself the same way (packaged or from source); Delete asks only "Delete and restart" (Panelyze restarts by itself to delete it; see the second round below); a failed or cancelled download leaves the CPU build working
- [x] Found while testing the built app (2026-12-06): the AMD size is what it takes installed (4.2 × 10⁹ bytes, 3.9 GB as Storage counts it; it said 3.53 GB); after Delete the row says "Deleted the next time Panelyze starts" (it said the panels model's "Made from the full Magi model…"); on the CPU with a supported card, Settings → GPU and the log say to download "GPU PyTorch" (not "there's no GPU they can run on"); the window buttons show the focus border with the Tab key. NVIDIA's size (2.5) isn't measured
- [x] Time Shachou ch. 3 in the built app before and after "Use my GPU". Pages to Panels (Magi, 27 pages → 97 panels; first run / second run, in the same run of the app): CPU 31.1 s / 27.1 s, GPU 11.8 s / 6.3 s (from source: 6.5 s), so about 4× faster. "Best" 2x upscale on the GPU in the built app: 0.3–2.2 s a panel (2026-12-03)
  - Shachou ch. 1–3 (73 pages → 241 panels, 240 upscaled), Pages to Panels then "Best" at 1440p, in the built app, the same input for both: GPU (RX 6700 XT) **9.8 min** (panels 37 s, Best 9.2 min), CPU (Ryzen 5 7600) **90.6 min** (panels 74 s, Best 89.4 min). About 2× faster for Pages to Panels and 10× for "Best", 9× in all (2026-12-06). **The results are the same on both: the CPU gives the same panels and upscaled images at the same quality, just slower.** The panels are the same byte for byte; "Best" differs only in tiny details nobody could tell apart (see [benchmarks/upscaling.md](../benchmarks/upscaling.md)):

    ![Two typical panels at full size: GPU, CPU and the difference, almost white](../benchmarks/images/gpu-vs-cpu/1-gpu-vs-cpu-typical.webp)
    Two typical panels at full size: the difference column is almost white, so the CPU gives the same result as the GPU.

    ![The most different panel, zoomed 2× and at reading size: only the grainy screentone's dots moved](../benchmarks/images/gpu-vs-cpu/2-gpu-vs-cpu-most-different.webp)
    The most different panel: only the grainy screentone's dots moved, the left jacket and every line are the same. Still the same quality, and the same at reading size.
  - What the question shows, all on Shachou ch. 3 (2026-12-06; `gpu_detection.JOB_BENCHMARKS`): Pages to Panels (27 pages) GPU 9.3 s, CPU 26.0 s (2.8×); "Best" GPU 4.1 min, CPU 40.3 min (9.9×); Translate (the Japanese raw, 22 pages, with a stand-in for the translator, so only Magi, Hayai, LaMa and the lettering; both runs warm) GPU 64.1 s, CPU 136.7 s (2.1×); a video that reads the text (97 panels, reading speed) GPU 111.4 s, CPU 560.4 s (5.0×). Translate gains least: the lettering and the erasing don't use the GPU much. See [benchmarks/translate.md](../benchmarks/translate.md) and [benchmarks/video.md](../benchmarks/video.md)
- [x] Tested-hardware disclaimer in README.md and DEVELOPING.md

**Found while testing the built app, second round** (2026-12-06, decided with the user; built in this spec's worktree, not a spec of its own)
- [x] **Help pictures:** the Windows build left `assets/help` out, so the "?" dialogs (reading direction, ...) had no picture. Added to `build_windows_app.ps1` (the Mac build had it), and the self-test checks every help picture is in the app (`check_help_pictures`). The fonts, the icon, Magi and waifu2x were there
- [x] **Starting up:** a warm start shows the window in about 1.5 s, but the first one after a download or a restart of the PC took 16 s (Windows reads and scans the 1.1 GB app folder), with nothing on screen, so the user clicked it again (that was the "setup ran twice" in the log). Now:
  - a splash (`assets/splash.png`, below) shows the moment it's clicked (PyInstaller's `--splash`), until the window shows; the copies of itself the app starts (pip, the MangaDex downloader) don't show it;
  - the voice and video libraries (edge-tts, moviepy) are imported only when a video is made: Python's imports at start went from 1.65 s to 1.0 s (from source, warm)
- [x] **GPU and CPU names:** "Ran on the GPU (AMD Radeon RX 6700 XT)" or "Ran on the CPU (AMD Ryzen 5 7600 6-Core Processor)" (it said only "the CPU"), with "GPU (...)" or "CPU (...)" in purple, in Status, Settings, the log, the yellow line, the question, Storage's GPU PyTorch row and Ollama's messages. On a Mac: "GPU (Apple M1)"; just "CPU" when the computer doesn't say
- [x] **Deleting the GPU PyTorch:** one dialog says Windows can't delete it while Panelyze uses it (jobs keep running on the GPU until then): Cancel or "Delete and restart", which restarts Panelyze by itself to delete it (it was Delete, then a second "Restart Panelyze?" dialog; then also "Delete next time", dropped after testing on 2026-12-07)
- [x] **Downloading the GPU PyTorch:** the question's Download and the yellow line's link start it where you are (they opened Settings → Storage, where its row is hard to find); Status shows its progress with a Cancel (so does every download that can be stopped half-way, and Download everything). Once it's downloaded, Panelyze restarts by itself: downloading it was the choice to use it
- [x] **Download everything:** a button at the top of Settings → Storage's models, (it was also asked once when the app opened with nothing downloaded; dropped 2026-12-07, the user's call: a new user's first sight would be a big download, like the GPU question that moved to before a job), so nobody waits for a download at each tab (on a slow connection that's a long wait every time). It lists what it gets, what each is for and the total, then downloads them one after the other as one job, with Cancel in Status; what's downloaded is kept. "Not now" isn't asked again. What it gets (`storage.get_everything_rows`):
  - Magi (full model), Hayai OCR and LaMa;
  - the "Best" upscale models, the emotion model of the videos' voice;
  - when Translate uses Ollama: Ollama (installed or started) and the models Translate would use (Automatic's picks for this PC's memory and the target language: PLaMo 3 Translate 8B and TranslateGemma 12B with 16 GB, PLaMo 3 Translate 2B and Qwen3-VL 4B with 8 GB). After the others, since it's the likeliest to fail (its installer, the disk filling up), and a failure stops the rest;
  - last, the GPU PyTorch on a PC with a supported card, then Panelyze restarts.

  About 17 GB on a 16 GB PC with Ollama, 3.5 GB without it
- [x] **Download everything's list has a box per row**, all ticked at first: unticking one leaves it out, and the total and the button ("Download 7 of 9 (…)") follow; the header's box ticks all or none (none: the button is off, "Nothing ticked"). Ollama's models download through Ollama, so unticking Ollama (to install or start) unticks them, and ticking one ticks Ollama again.
- [x] **Delete everything** (asked for by the user, 2026-12-07): a red button next to Download everything deletes every model Panelyze downloaded, the GPU PyTorch included, after a dialog with each one's size and the total. Ollama models downloaded outside Panelyze stay; the built-in panels model can't be deleted. With the GPU PyTorch ticked, Panelyze restarts by itself at the end to delete it, as Download everything does after downloading it (changed from "Delete, restart later" / "Delete and restart" after testing, 2026-12-07). Off during a job and when there's nothing to delete.
- [x] **One window at a time:** opening Panelyze again opened a second copy, which saves into the same folders and settings, loads the AI models twice and could download or delete the GPU PyTorch while the first one uses it. Now it brings the open window to the front and closes, like Photoshop (`single_instance.py`: a local port per repo folder, so worktrees still run side by side; the Mac app already did this). Before anything else runs, so a second copy never deletes the GPU PyTorch.
- [x] **Found while testing the built app, third round** (2026-12-07): "Delete and restart" and the GPU PyTorch's download sometimes said "Restarting" but didn't: Flet sometimes fails to redraw Translate's Ollama model list just before (an AssertionError, in the log), which skipped the restart; that redraw's error is now only logged. Starting Ollama on Windows opened its chat window too: Panelyze now starts it with its own "hidden" switch (as on the Mac), so only its tray icon shows. Opening Panelyze while it's open still shows the splash for a moment: PyInstaller shows it before Python starts, and the check that closes it takes 0.02 s once Python runs, so it can't be skipped.
- [x] **Delete everything's list has a box per row** too, all ticked at first, like Download everything's (the same table, `get_ticked_table`): "Delete 2 of 3 (…)", the header's box ticks all or none (none: "Nothing ticked"), and the restart only while the GPU PyTorch is ticked (2026-12-07).
- [x] **Both lists fit any window** (from testing, 2026-12-07): instead of a table, each row is a box, the name (not bold) with what it's for under it (Delete: its Storage heading), and the size on the right, never wrapped; long names wrap in a narrow window. **Delete everything includes Ollama itself**, last, after its models (they're uninstalled through it): its own uninstaller opens.
- [x] **Escape closes every dialog** (2026-12-07): Flet already closes the non-modal ones; for a modal one, `GUI.close_dialog_on_escape` presses its X (the GPU question: decide later) or its first button (Cancel, Not now). **The splash from source too** (on Windows and the Mac): `source_splash.py` shows `assets/splash.png` with tkinter until the window shows (`close_splash` stops it), and is gone after a minute at the latest.
- [x] **The first release is 0.1.0, not 1.0.0** (the user's pick, 2026-12-07): `APP_VERSION` in `default_settings.py` (Settings → About), `build_windows_app.ps1` (and the installer), `build_mac_app.sh`. 0.x says "early": the app hasn't been used on other PCs yet; 1.0.0 once it has. The `v1.0.0` draft release from spec 40 should be renamed `v0.1.0` (the user's call, on GitHub).
- [x] **Download everything always gets Automatic's translators** for this PC's memory (16 GB: PLaMo 3 Translate 8B and TranslateGemma 12B; 8 GB: the 2B and Qwen3-VL 4B), whatever Translate is set to: it's everything Panelyze needs, not what the settings use now (2026-12-07). Both dialogs' scrollbars always show, so the last rows (Ollama, the GPU PyTorch) aren't missed.
- [x] **Download everything lists everything, in Settings → Storage's order** (2026-12-07): the GPU PyTorch first, Ollama and its translators after Translate's reading models. What's there already shows with a ticked box that's off and "Downloaded" (Ollama: "Installed"), and isn't counted; with everything there, the button says "Everything is downloaded" (instead of a dialog of its own). They still download in the safe order (`storage.get_download_order`): Ollama's after the rest, the GPU PyTorch last.
- [x] **Delete everything shows the whole set too** (2026-12-07): Download everything's models that aren't there are listed with a box that's off and "Not downloaded" (Ollama: "Not installed") under the name, and a dash for the size; they're never counted or deleted (`get_ticked_table`'s `get_locked`). With the GPU PyTorch ticked, Panelyze restarts by itself at the end, and the GPU PyTorch's own Delete has only "Delete and restart".
- [x] **The venv is back to the CPU PyTorch** (found while testing, 2026-12-07): this PC's shared venv still had AMD's GPU PyTorch, installed by hand before Panelyze could download one. From source, the AI models then ran on the GPU whatever Panelyze's own GPU PyTorch did, so deleting it changed nothing, yet Storage offered it again and jobs asked "Use your GPU?". The venv has `requirements.txt`'s CPU PyTorch again (and the ROCm packages were removed), so running from source works like the app: only the GPU PyTorch Panelyze downloads runs on the GPU.
- [x] **An installer** (decided with the user, 2026-12-07): `dist\Panelyze-Setup.exe`, made by `build_windows_app.ps1` with Inno Setup (`windows_installer.iss`), is the main download: double-click, Install, done, with a Start menu shortcut and an uninstaller in Settings → Apps, per user in `%LOCALAPPDATA%\Programs\Panelyze` (no administrator password), and a new version installs over the old one. The zip was then dropped (the user's call, 2026-12-07): one download is simpler, the installer needs no administrator password anyway, and it's smaller (377 MB, the zip 499 MB). The uninstaller first says the downloaded models and saved files are kept, and how to delete the models (Delete everything), with Yes or No; it never touches Ollama or the shared Hugging Face folder. SmartScreen still shows for both: only a paid code-signing certificate removes it.
- [x] **Asking about the GPU PyTorch again** (asked for by the user, 2026-12-07): Settings → Storage's GPU PyTorch row has "Before a job, ask whether to download it" under its description, shown only while it isn't downloaded; "Use the CPU" unticks it, and ticking it asks again before the next job (it was only resettable by editing the saved settings file).
- [x] **MangaDex folder names** are cut to 60 letters too, with "…" (series and chapter titles; comix.to's and web pages' already were), so a panel's path stays under 260 letters on a PC without long paths. A series downloaded before with a longer title goes into a new, shorter folder (its chapters are downloaded again there; the old folder stays). Two series whose titles share their first 59 letters (e.g. a "(Colored)" edition) would share a folder, as with comix.to: rare, so left as is. (This PC has long paths on, so a long title can't fail here either way.)
- [x] **The splash's design** (decided with the user): free art only, nothing from a published manga, since a splash works as branding and a publisher could object to their art used that way (the help pictures, which show what a setting does, are a different case). Tried real pages (Shuho Sato's *Give My Regards to Black Jack*, free since 2012; David Revoy's *Pepper&Carrot*, CC BY 4.0) and drawn layouts; picked a manga page drawn only as faint panel borders (drawn 4× larger and scaled down, so the lines are smooth). The name in Anton (SIL Open Font License; part of the picture, so nothing to ship or load), a red underline like the icon's panel, and the tagline **"Turn any manga into phone-sized panels."**: what Panelyze does (changes the manga, not just downloads it) and why (reading on a phone). No progress bar: the picture can't move, so a bar would look stuck. Also the README's first line.

  ![The Windows app's splash](../benchmarks/images/splash/1-windows-splash.webp)

  *The splash shown the moment Panelyze.exe is clicked (before, nothing showed until the window did).*

**Part C** (only if Part B is dropped)
- [ ] Check whether DirectML or Windows ML is the maintained way to run ONNX on any GPU
- [ ] Export Magi's panel finder to ONNX; compare panels with PyTorch on Shachou ch. 3 and Dragon Ball ch. 93 (same panels, corners within 1 px); time it on the RX 6700 XT (DirectML) and the CPU
- [ ] The same for MangaJaNai and IllustrationJaNai ("Best"): same pixels within a small difference; time it
- [ ] Try the full Magi (text reading). If it doesn't convert, keep it on CPU PyTorch
- [ ] Use ONNX in the app where it matched; rebuild; compare size and speed with Part A
- [ ] Update README, DEVELOPING.md, benchmarks

## 7. How to test it
- Fast tests on Windows and the Mac (`python -m pytest`): the waifu2x path and folder changes must not change the Mac.
- `Panelyze.exe --self-test` on the built app (the build script does this).
- A real run in the built app on this PC, and on a fresh Windows user account.
- Part B: `tests/test_gpu_detection.py` covers AMD, NVIDIA and no-GPU cases with fake GPU lists, since only the RX 6700 XT can be tried for real. On this PC: "Use my GPU" in the built app, then Panel-By-Panel runs on `cuda:1`. Turning off the network mid-download leaves the app working on the CPU.
- Part C: panels and upscaled images compared with PyTorch's, on the same chapters; times in `benchmarks/README.md`.

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Part A: Medium (build script + a few small fixes + testing). Part B: Medium (detection and tests are small; the in-app install is the work). Part C: Medium–Large, mostly checking that results match |
| Value | High: anyone on Windows can use Panelyze without Python. Part B makes it fast on supported AMD and NVIDIA cards |
| Risk: CPU speed | Magi is ~11× slower on the CPU (78 s vs 6.6 s a chapter here), and "Best" much more. Fine to start; Part B fixes it |
| Risk: untested GPUs | Only the M1 and the RX 6700 XT have been tried. A wrong row in the chip table means the CPU (slow, but it works: `get_device()` checks each GPU). The disclaimer says so; fix rows when users report them |
| Risk: download size | TheRock was 3.8 GB installed for one chip, NVIDIA's CUDA PyTorch ~2.4 GB. Show the size before downloading |
| Risk: nightly builds | TheRock is a nightly channel; pin the exact version that worked here |
| Risk: zip size | Estimate ~1 GB app, ~400–500 MB zip (CPU torch, transformers, scipy, flet). Measure |
| Risk: more Windows quirks | Spec 10's review found and fixed 5 Windows bugs (locked audio files, encodings, folder names ending in a space, `.cbr` with Japanese names). Others may show up on other PCs: Windows 10's older `tar.exe` may not open every RAR file, and a RAR whose inner folders have Japanese names loses its pages (Windows' `tar.exe` can't read those names; 7-Zip could) |
| Risk: first Windows build | PyInstaller may miss files on Windows that it found on the Mac (DLLs for pypdfium2, azure speech, nodriver). The self-test catches most |
| Risk: SmartScreen | Unsigned downloads look scary. Clear README steps; signing later if needed |
| Risk: Part B results | ONNX Runtime can give slightly different numbers; panels have to match closely or it isn't used |
| Open | Upload Part A as a separate release, or together with the Mac app (spec 19)? |
| Open | Is signing worth paying for later? |
| Answered (2026-12-02), changed 2026-12-06 | "Use my GPU" is asked about when a job that uses PyTorch starts (one click), and is in Settings → Storage, from source too |
| Answered (2026-11-26) | Intel GPUs (built-in graphics and Arc) and Qualcomm Adreno (Snapdragon "Copilot+" ARM laptops): **no Intel (XPU) PyTorch build**. It's a separate install per brand that can't be tested here (no Intel or Qualcomm PC), and Qualcomm has no PyTorch GPU support at all. Until Part C, they run Magi and "Best" on the CPU, which already works and says so in Settings → GPU; "Fast" and "Better" (waifu2x) already use any GPU through Vulkan. **Part C (ONNX Runtime + DirectML, or Windows ML) is the way to cover them**: one small download for every DirectX 12 GPU (NVIDIA, AMD, Intel and Qualcomm). |

## 9. Sources
- Local measurements on this PC (2026-11-22): installed package sizes in the dev venv (`_rocm_sdk_core` 2,389 MB, `_rocm_sdk_libraries` 834 MB, `torch` 583 MB); Panel-By-Panel on the CPU (`HIP_VISIBLE_DEVICES=-1`) vs the GPU
- PyPI torch 2.5.1 files (Windows wheel = CPU, 194 MB): https://pypi.org/project/torch/2.5.1/#files
- PyTorch CUDA 12.4 Windows wheel (2,394 MB): https://download.pytorch.org/whl/cu124/torch/
- AMD TheRock package index (per-chip device packages): https://nightly.repo.amd.com/rocm/whl-next/
- waifu2x-ncnn-vulkan releases (20250915 Windows zip, 34 MB): https://github.com/nihui/waifu2x-ncnn-vulkan/releases
- GitHub release limit (2 GiB per file): https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases
- Flet packaging with PyInstaller: https://flet.dev/docs/publish/using-pyinstaller
- TheRock supported GPUs (chip per card family): https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md
- PyTorch install matrix (CUDA versions): https://pytorch.org/get-started/locally/
- ONNX Runtime DirectML: https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html
- Spec 10 (`specs/10-amd-gaming-pc.md`) and spec 19 (`specs/19-github-release-app.md`)
