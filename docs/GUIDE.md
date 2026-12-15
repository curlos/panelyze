# Panelyze Guide

Everything the [README](../README.md) leaves out: what each tab can do in detail, how long jobs work, GPUs, what's downloaded, and where things are saved.

<sub>Manga in the pictures © their authors and publishers (Spy x Family © Tatsuya Endo / Shueisha, Dragon Ball © Akira Toriyama / Shueisha, and the others named in the captions), shown only to demonstrate the tool.</sub>

- [The tabs in detail](#the-tabs-in-detail)
- [Where things are saved](#where-things-are-saved)
- [Long jobs: Stop, resume and skipping what's done](#long-jobs-stop-resume-and-skipping-whats-done)
- [GPUs](#gpus)
- [Tested on](#tested-on)
- [Downloads on first use](#downloads-on-first-use)
- [Good to know](#good-to-know)

## The tabs in detail

### Download
**Do this:** paste a link, pick the chapters and press **Download**.

<img src="../assets/readme/download-app.webp" width="700" alt="The Download tab after a run: a Comix link, only chapter 1 picked, and the Activity panel saying its 71 pages were downloaded">

**You get:** the pages, in a folder for each chapter.

<img src="../assets/readme/download.webp" width="700" alt="The 71 downloaded pages of Spy x Family chapter 1 in their folder">

It works with:
- **MangaDex** or **Comix** chapters: pick the chapters; MangaDex also lets you pick a language and pages. No account needed.
- A public-domain comic from the **Internet Archive**.
- The images on **any web page** (e.g. an official preview of a new comic), all of them or only the bigger ones.

Comix needs Google Chrome or Microsoft Edge installed, and picks the official upload of each chapter when there is one. The reading direction is saved with each manga or webtoon chapter.

### Translate
Turns raw Japanese pages (or pages in English, Spanish, French, German and 26 other languages written in Latin letters) into English, Spanish or any of those languages, lettered into the speech bubbles like a printed translation.

**Do this:** add a folder of pages, pick the language and a translator (Ollama is free and needs no key; this run used Gemini), and press **Translate**.

<img src="../assets/readme/translate-app.webp" width="700" alt="The Translate tab after a run: 3 Japanese pages, into English, and the Activity panel saying the translation is finished">

**You get:** the same pages, in your language.

<img src="../assets/readme/translate.webp" width="700" alt="Page 24 of Spy x Family in Japanese, next to the same page translated into English by Panelyze">

- **You only pick the language to translate into.** Each page's own language is found when it's read, so a folder mixing languages works too.
- **Pick the translator:**
  - **Ollama**: free and private, runs on your computer. It's a free app from [ollama.com](https://ollama.com). If it isn't installed, Panelyze offers to download and install it for you (one click); if it's installed but closed, Panelyze starts it.
    - The model is downloaded the first time you press Translate, or ahead of time under **Manage Ollama models** in the Translate settings, where models are grouped by RAM (8, 16 and 32 GB) and can be uninstalled again. They're also listed in **Settings → Storage**, with their sizes.
    - The default, **Automatic (best quality)**, picks a model for each page by the page's language and your computer's memory, e.g. for English, PLaMo 8B on Japanese pages and TranslateGemma 12B on the rest. **Automatic (fast)** uses smaller models, with a smaller download and a few more mistakes.
  - **Gemini**, **ChatGPT** or **Claude** with your own API key. Paid per use (a chat subscription like Claude Pro doesn't include it; Gemini has a free tier). While it runs, the status line shows the tokens used so far and about what they cost, and the finished message the totals (an estimate: your account's usage page has the exact amount). Where to get a key:
    - **Gemini:** from Google, in [Google AI Studio](https://aistudio.google.com/apikey)
    - **ChatGPT:** from OpenAI, on [platform.openai.com](https://platform.openai.com/api-keys)
    - **Claude:** from Anthropic, in the [Claude Console](https://console.anthropic.com/settings/keys)
- **Free or paid?** In our [tests](../benchmarks/translate.md#gemini-chatgpt-and-claude-with-real-api-keys-2026-11-30), Gemini, ChatGPT and Claude translated better than every Ollama model Panelyze offers. From Japanese into English, they made 0–1 mistakes on each set of 3–5 test pages, against 2–4 for PLaMo 8B, the default.
  - **Speed:** they're also faster than most Ollama models, especially on a slower computer, since the translating is done online. The exception is PLaMo, which is about as fast on a good graphics card.
  - **Cost:** from a few cents to about $0.40 for a 20-page chapter. Ollama is always free, and your pages never leave your computer.
- **Most translators see the whole page**, so they can tell who's speaking. PLaMo, the fastest for Japanese pages into English, translates line by line without the page. Each model offers only the languages it knows.
- **Pages in languages other than Japanese and English** are read less reliably, and models that see the page (with **Send the page image** on) fix most of the mistakes.
- **Not supported yet**, as either the source or the result: Korean, Chinese, languages written in Cyrillic (like Russian) and right-to-left languages (like Arabic). Such pages are still translated, but badly.
- Sound effects are left as they are. Six free fonts to pick from.
- The first time, it downloads the AI models it needs, about 3 GB plus the Ollama translator if you use one ([what and how big](#downloads-on-first-use)).

### Pages to Panels
An AI model (Magi) finds every panel and saves each as its own image, in reading order: right to left for manga, left to right for comics, or strip by strip for 4-koma. About a second per page or less.

**Do this:** add a folder of pages and press **Split into Panels**.

<img src="../assets/readme/pages-to-panels-app.webp" width="700" alt="The Pages to Panels tab after a run: the 71 pages of chapter 1, and the Activity panel saying the splitting is finished">

**You get:** every panel as its own image.

<img src="../assets/readme/pages-to-panels.webp" width="700" alt="Page 27 of Spy x Family with its 7 panels outlined and numbered in reading order, next to the 7 panel images">

- **Reading Direction on Automatic:** chapters downloaded from MangaDex get the right order from the series' original language and format tags, and other chapters are checked for 4-koma and webtoon pages.

  <img src="../assets/help/reading-direction.webp" width="600" alt="The same page read right to left (manga) and left to right (comics)">

- Speech bubbles and characters drawn over a panel's border are kept whole.
- **Webtoons** (vertical scroll) work too: the chapter is joined into one strip and Magi looks at it one screen at a time.

### Upscale Images
Upscales each image to a sharpness you pick (540p, 720p, 900p, 1080p, 1440p, 4K or 8K, like a video's quality), as much as it needs. Saved as small WebP files.

**Do this:** add a folder of panels (or pages), pick a model and a sharpness, and press **Upscale**.

<img src="../assets/readme/upscale-app.webp" width="700" alt="The Upscale Images tab after a run: 325 panels, Best at 1440p, and the Activity panel saying the upscaling is finished">

**You get:** the same images, sharp.

<img src="../assets/readme/upscale.webp" width="700" alt="Anya's eyes up close, split down the middle of her face: the left eye as downloaded (soft and blurry) and the right eye upscaled (sharp)">

- **Standard** uses waifu2x (fast).
- **Best** uses MangaJaNai for the best-looking manga (clean halftone dots), and IllustrationJaNai for color pages.

<img src="../assets/help/upscale-model.webp" width="700" alt="Not upscaled, Standard and Best, side by side">

### Images to Video
Makes a video from your panels.

**Do this:** add a folder of panels, pick how long each panel stays on screen (below), and press **Create Video**.

<img src="../assets/readme/images-to-video-app.webp" width="700" alt="The Images to Video tab after a run: 325 panels, read aloud with a free voice, and the Activity panel saying the video has been created">

**You get:** a video of the chapter.

<img src="../assets/readme/images-to-video.webp" width="700" alt="The made video playing a panel of page 27, with Anya's bubble highlighted and a speaker icon next to it as the voice reads it, and the page's panels in a strip below">

How long each panel stays on screen:
- **Text-to-speech** (the default): as long as a voice takes to read it aloud, with free voices or Azure with your own key.
- **Reading speed:** long enough to read its text yourself, at the words per minute you pick. No voice.
- **Image displayed duration:** the same number of seconds for every panel. No voice.

By default, every panel stays at least 3 seconds, so you can look at the ones without text. You can change that or turn it off.

Choose YouTube (16:9), TikTok / Shorts / Reels (9:16) or square (1:1).

<img src="../assets/help/video-shape.webp" width="500" alt="The same panels in a 16:9, 9:16 and 1:1 video">

### Pipeline
Runs the tabs above as one job, for one chapter or a whole series, so you can start it and walk away. Each step starts when the one before it is done, and uses the settings from its own tab.

**Do this:** paste a link, tick the steps you want and press **Run Pipeline**.

<img src="../assets/readme/pipeline-app.webp" width="700" alt="The Pipeline tab after a run: Download, Pages to Panels, Upscale Images and Images to Video each ticked with its time, and the Activity panel saying the video has been created">

**You get:** the result of every step, from one click.

<img src="../assets/readme/pipeline.webp" width="700" alt="The Pipeline's four results from one click: the 71 downloaded pages, page 27 cut into 7 panels, a panel before and after upscaling, and the 33-minute video playing">

### Comic files: import and reader apps
- **Import:** `.cbz`, `.zip`, `.epub`, `.cbr` and `.pdf` (e.g. the DRM-free PDFs Image Comics sells). Each file becomes a chapter.
- **.cbz files for reader apps** (Panels on iPhone and iPad, Mihon on Android, ...): turn it on in Settings to also save each downloaded chapter, its translated pages, its panels or its upscaled images as a `.cbz`. On by default (most people read in an app).
- It about doubles the space used, unless you also tick **Keep only the .cbz files**: then each chapter's images are deleted once its `.cbz` is made (in the Pipeline, once the whole Pipeline has finished). That's what you want for reading a whole series.

<img src="../assets/help/save-as-cbz.webp" width="500" alt="A chapter's pages saved as one .cbz file, read on a phone">

## Where things are saved
Every tab takes a folder, a few images or comic files, including anything you downloaded. The folder icon on each one opens it in Finder or File Explorer.

Results are saved in **Documents → Panelyze** (a folder for each tool), and each tab starts with the previous tab's results as its input, so you can go Download → Pages to Panels → Upscale without picking folders. You can change that folder in the Settings (gear icon), or pick a different output folder in any tab.

## Long jobs: Stop, resume and skipping what's done
- **While a job runs,** the bottom of the window shows how far it is, how long it has taken and how much it has saved. One job runs at a time, so the other tabs wait until it's done. The computer doesn't go to sleep while a job runs.
- **Stop** stops it: right away for downloads and **Standard** upscaling, after the current image or chapter otherwise. What's finished is kept, so it works as a pause: run it again later, even after closing Panelyze, and it carries on (also in the Pipeline).
- **What's done isn't done again:** a link that's already downloaded isn't downloaded again, and a chapter that's already translated, split into panels, upscaled or made into a video with the same settings is skipped, unless you tick "... again" in that tab (or change a setting that changes the result, e.g. Sharpness). The line at the end says how many chapters were already done. Their comic files are still made, so turning comic files on and running again adds them without redoing anything.
- **A chapter that fails** is skipped and named at the end (running it again tries it again), so one bad chapter doesn't stop a whole series.

### How long it takes
Real Pipeline runs on the test PC (AMD Radeon RX 6700 XT, Windows): Download, Pages to Panels, then Upscale Images on Best at 1440p.

| Series | Chapters | Pages → panels | Download | Pages to Panels | Upscale Images | Total |
|---|---|---|---|---|---|---|
| Spy x Family | 12 | 404 → 1,875 | 2 min | 3 min | 1 h 20 min | **1 h 24 min** |
| Shachou to Sake to Hoshi | 69 | 1,408 → 4,654 | 6 min | 6 min | 2 h 32 min | **2 h 44 min** |
| JoJo Part 3 (color) | 45 | 825 → 3,851 | 7 min | 5 min | 3 h 5 min | **3 h 16 min** |
| JoJo Part 7 (color, the whole series) | 98 | 3,808 → 15,489 | 7 min | 17 min | 12 h 2 min | **12 h 27 min** |

- **Your times will be different.** These are for this one PC. A newer, faster graphics card should take less time and an older one more, but we haven't timed others. Without a graphics card (on the CPU), "Best" upscaling took about 10 times longer on the same PC. To know for yours, run one chapter and multiply.
- **Upscaling takes almost all the time:** 2–3 seconds a panel on this PC. A lower Sharpness is faster: 1080p takes a bit over half as long as 1440p.
- **The longest series we've tried is Eyeshield 21** (334 chapters). In one 11-hour night, this PC downloaded all of it (6,712 pages), split it into 31,402 panels and upscaled the first 112 chapters, using about 16 GB of disk. We stopped it there. For a series that long, you can press Stop in the morning and run it again in the evening: it carries on where it left off. **Keep only the .cbz files** saves a lot of disk space.

Every run is in [benchmarks/long-runs.md](../benchmarks/long-runs.md).

## GPUs
The AI models (Magi, which finds the panels and reads the text, and the "Best" upscaler) are much faster on a GPU. Panelyze checks which GPUs work when it starts and uses the best one; if none does, it runs them on the CPU instead ("Best" upscaling about 10× slower, finding panels about 2×). The results are the same either way: the same panels and the same upscaled images, at the same quality, just more slowly ([GPU vs CPU pictures](../benchmarks/upscaling.md#best-on-the-gpu-vs-the-cpu-in-the-windows-app-spec-32-windows-pc-2026-12-06)). **Settings → GPU** shows which one it uses.

- **Mac:** every Apple Silicon Mac (M1 or newer) uses its own chip. Nothing to install or to answer.
- **Windows:** the AI models run with PyTorch, and the PyTorch for a GPU is too big to come with the app. So the app comes with the one for the CPU:
  - **AMD** Radeon RX 5000 to 9000 get AMD's own PyTorch for Windows ([its supported GPUs](https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md), about 3.9 GB; tested on a Radeon RX 6700 XT).
  - **NVIDIA** GeForce GTX 900 and newer get PyTorch's CUDA build (about 2.5 GB; not tested).
  - Intel graphics and other cards keep using the CPU.
- **"Standard" upscaling** (waifu2x) doesn't need PyTorch: it uses almost any GPU (Intel included), on both systems.

### The GPU question on Windows
On a PC with one of those AMD or NVIDIA cards, Panelyze asks once whether to download the PyTorch for it, the first time you start something that uses it (Pages to Panels, Translate, a video that reads the text, or the "Best" upscale).

- It says how much faster that job would be on your PC (e.g. "about 10× faster" for "Best"), worked out from our measurements and your GPU and CPU. It doesn't ask when the GPU would barely help.
- It downloads right where you are, with its progress and a Cancel in Status, and once it's downloaded Panelyze restarts by itself to use it.
- Its Delete (in **Settings → Storage**) works the same way: Windows can't delete it while Panelyze uses it, so Panelyze restarts by itself to delete it (a few seconds).
- If you pick "Use the CPU", it isn't asked again (tick **Before a job, ask...** under the GPU PyTorch in **Settings → Storage** to be asked again), and a yellow line in Status says how much faster the GPU would be, with a link to download it.
- You can also download it any time in **Settings → Storage**, or never: everything works on the CPU too, with the same results, only slower.
- Run from source, it's the same question, the same folder and the same Download and Delete buttons; the venv keeps the CPU PyTorch ([ARCHITECTURE.md](ARCHITECTURE.md#on-a-windows-pc-with-an-amd-gpu)).

## Tested on
We've only tried the two computers in the first row. The rest is what we expect, from what the app's parts support.

| | Computers |
|---|---|
| **Tested and working** | MacBook Air M1 (16 GB), macOS (the downloadable app and from source) · Windows 11 PC with an AMD Radeon RX 6700 XT (the downloadable app and from source) |
| **Should work, not tested** | Other Apple Silicon Macs (M1 or newer) · Windows 10/11 PCs with other AMD Radeon RX 5000, 6000, 7000 or 9000 cards, or NVIDIA cards (the app offers their PyTorch; it's chosen from the card's name, and only the RX 6700 XT has been tried) · Any other Windows 10/11 PC, with Magi (panels, and reading the text for videos) and the "Best" upscaler on the CPU (about 10× slower) |
| **Might work, not tested** | Windows on ARM, e.g. Snapdragon laptops. Windows' x64 emulation might run it (slowly, on the CPU), but nobody has tried |
| **Shouldn't work, not tested** | Intel Macs (PyTorch's last Intel Mac build is 2.2.2; Panelyze needs 2.14.1) · Windows 7 and 8 (Python 3.11 doesn't support them) |

## Downloads on first use
**The basics work right after installing:** Download, Pages to Panels, Upscale Images on **Standard**, and videos that show every panel for the same number of seconds.

The rest needs AI models that are too big to come with the app. They're downloaded by themselves, once, the first time you need them:

- **Upscale Images on "Best"** (the default): 252 MB.
- **Images to Video with Text-to-speech** (the default) **or Reading speed:** the full Magi model, 2.07 GB, which reads the text. Azure's "Auto" voice style also downloads an emotion model (331 MB).
- **Translate:** the same full Magi model, 2.07 GB (only downloaded once for both tabs), its own reading and erasing models (about 840 MB), and with Ollama, the translator it uses (about 2–8 GB).

You can also get them ahead of time:

- **Download everything**, a button in **Settings → Storage**, gets them all at once instead (untick any you don't want), so you wait once, not at each tab (handy on a slow connection). It also gets Translate's models (Hayai OCR, LaMa, and Ollama with the translators picked for your computer's memory: PLaMo 3 Translate 8B and TranslateGemma 12B with 16 GB, their smaller ones with 8 GB) and, on Windows with a supported card, the GPU PyTorch (then Panelyze restarts): about 17 GB on a 16 GB PC.
- **Delete everything**, next to it, deletes them all again, Ollama included (its own uninstaller opens). Ollama models you got elsewhere stay, and Ollama's models are deleted only while Ollama is running.
- **Settings → Storage** shows what Panelyze keeps on your computer and how big it is (saved files and downloaded models), and can open, delete or download each one ahead of time.

## Good to know
- **Installing on Windows:** after **Install**, click **Finish** and Panelyze opens (later, from the Start menu). While it opens, a small Panelyze window says "Starting..." (the first time after a download or a restart of the PC it can take 15 seconds or so; later about 2).
- **Uninstalling on Windows** (Settings → Apps, like any other app) keeps your downloaded models unless you first use **Delete everything** in Settings → Storage. Your saved files in Documents → Panelyze always stay.
- **Windows and long folder names:** Windows' old limit is 260 letters for a file's whole path. Panelyze keeps the folder names it makes short, but a very deep output folder can still pass it. To lift the limit, run `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force` in PowerShell as administrator, then restart.
- **The log:** everything the app does is saved to `~/Library/Logs/Panelyze/panelyze.log` (on Windows `%LOCALAPPDATA%\Panelyze\Logs`; Settings → Open Current Log). It holds this run, and `panelyze.1.log` to `panelyze.9.log` the runs before (Settings → Open Logs Folder).
- **New versions:** when it opens, Panelyze asks GitHub for its newest version and, if there's a newer one, says so in a bar under the tabs, with a link to download it. Nothing else is sent (GitHub sees the request, like a visit to a website), and offline it simply shows nothing.
- **One window at a time:** opening Panelyze while it's already open brings the open window to the front (two copies would save into the same folders and load the AI models twice).
- **Keyboard shortcuts:** Ctrl+1 to Ctrl+6 open the tabs in order (Download to Pipeline) and Ctrl+, opens Settings (⌘ instead of Ctrl on a Mac). While a tab is focused, the arrow keys move between the tabs.
- **Model licenses:** the Magi AI model that finds the panels is free only for personal, research and non-commercial use (see its [model page](https://huggingface.co/ragavsachdeva/magiv2)). The MangaJaNai and IllustrationJaNai upscale models are licensed [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) (non-commercial).
