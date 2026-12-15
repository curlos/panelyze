# Contributing to Panelyze

How to run Panelyze from source, test it and build it. To just use the app, download it from the [README](README.md). Every detail, and how each part of the code works, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Set up (once)

**Mac** (Apple Silicon, Python 3.12):

```bash
git clone https://github.com/curlos/panelyze.git
cd panelyze
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install --no-deps -r requirements-overrides.txt
```

**Windows** (10 or 11, Python 3.11), in PowerShell:

```powershell
git clone https://github.com/curlos/panelyze.git
cd panelyze
winget install Python.Python.3.11
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip install --no-deps -r requirements-overrides.txt
```

- The second install line puts in newer Pillow and requests than two libraries ask for, for their security fixes (see `requirements-overrides.txt`; `pip check` lists them as conflicts, which is expected).
- The AI models download the first time a tab needs them.
- On Windows the venv gets the CPU PyTorch; with an AMD or NVIDIA card, the app offers to download the GPU one, from source too ([details](docs/ARCHITECTURE.md#on-a-windows-pc-with-an-amd-gpu)).
- Translate needs [Ollama](https://ollama.com), or a Gemini, ChatGPT or Claude API key (typed in the app, or in a `.env` file as `GEMINI_API_KEY`, `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`).

## Run

- `python gui.py` (Windows: `.\venv\Scripts\python.exe gui.py`).
- `flet run -r gui.py` restarts the app every time a file is saved.
- `flet run --web --port 8577 gui.py` opens it in a web browser instead (on Windows: `npm run web:windows`).
- `python gui.py --self-test` checks every tool works, without opening the window.

From source, everything is saved in `~/Documents/Panelyze/<repo folder>`, apart from the installed app's folders.

`package.json` lists these as shortcuts for VS Code's NPM Scripts panel (the ones ending in `:windows` are for Windows). The app doesn't use Node.

## Test

```bash
python -m pytest          # the fast tests, a few minutes (includes the lint and type checks)
python -m pytest -m e2e   # end-to-end tests with the real tools (needs the internet)
```

- The type check needs [Node.js](https://nodejs.org) (for Pyright), and is skipped without it.
- Format with `ruff format .`; `ruff check --fix .` fixes most lint problems.
- GitHub runs the fast tests on every push to `main`.

## Build the app

- **Mac:** `./build_mac_app.sh` → `dist/Panelyze-macOS-AppleSilicon.zip`
- **Windows:** `powershell -ExecutionPolicy Bypass -File .\build_windows_app.ps1` → `dist\Panelyze-Setup.exe` (needs Python 3.11 and [Inno Setup](https://jrsoftware.org/isinfo.php))

Each build runs the self-test on the built app. Upload the result to a [GitHub release](https://github.com/curlos/panelyze/releases).

## Something to fix or add?

[Open an issue](https://github.com/curlos/panelyze/issues/new/choose) first for anything big, so we can agree on it. Pull requests are welcome; keep them small, with tests, and run the fast tests before sending one.
