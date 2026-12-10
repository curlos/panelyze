<p align="center">
  <img src="/assets/panelyze-icon.svg" alt="Panelyze logo" width="96" height="96">

  <h1 align="center">Panelyze</h1>
  <p align="center"><b>Turn any manga into phone-sized panels.</b><br>Pick a chapter, tick what you want and click once: Panelyze downloads it, translates it, splits it into panels and upscales them, ready to read on your phone. Free, for Mac and Windows.</p>

  <p align="center">
    <a href="https://github.com/curlos/panelyze/releases/latest"><b>⬇ Download for Mac (Apple Silicon)</b></a> ·
    <a href="https://github.com/curlos/panelyze/releases/latest"><b>⬇ Download for Windows</b></a>
  </p>
</p>

Manga is made for bigger formats, so reading a full page on a phone means a lot of zooming. Panelyze splits each page into one image per panel, in reading order, so you can read panel by panel instead.

<div>
  <img src="https://github.com/user-attachments/assets/03c2f979-4305-4050-8739-c6e14ab0f9c4" height="400" />
</div>

<div>
  <img src="https://github.com/user-attachments/assets/02b85b61-b373-4b4a-890f-e56d68ccca8e" height="300" />
  <img src="https://github.com/user-attachments/assets/72885e7d-bffe-496e-96eb-d3ed7fe0607c" height="300" />
  <img src="https://github.com/user-attachments/assets/76c9cda4-7c86-47b9-b617-84714c562526" height="300" />
  <img src="https://github.com/user-attachments/assets/e0bb6609-3353-4754-b93d-34741bd3717d" height="300" />
  <img src="https://github.com/user-attachments/assets/dc3a868c-1134-4e02-9c41-1f44e8fc0dd6" height="300" />
  <img src="https://github.com/user-attachments/assets/dd88d0b1-151c-44a3-9a8e-21fc25635081" height="300" />
</div>

## What it does

- **Split pages into panels:** an AI model finds every panel and saves each as its own image, in reading order (right to left for manga, left to right for comics, or strip by strip for 4-koma). With the Reading Direction on **Automatic**, chapters downloaded from MangaDex get the right order from the series' original language and format tags, and other chapters are checked for 4-koma and webtoon pages. Speech bubbles and characters drawn over a panel's border are kept whole. About 1–2 seconds per page. Webtoons (vertical scroll) work too: the chapter is joined into one strip and Magi looks at it one screen at a time.
  - <img src="https://github.com/user-attachments/assets/d0eb6fbd-c1d6-435a-b775-4bd488512d70" height="400" />
- **Download** (one box for any link): MangaDex or Comix chapters (pick the chapters; MangaDex also lets you pick a language and pages; no account needed), a public-domain comic from the Internet Archive, or the images on any web page (e.g. an official preview of a new comic), all of them or only the bigger ones. Comix needs Google Chrome or Microsoft Edge installed, and picks the official upload of each chapter when there is one. The reading direction is saved with each manga or webtoon chapter.
  - <img src="https://github.com/user-attachments/assets/9b5ab7fd-666e-4ad0-882c-e2fdf13cce81" height="400" />
- **Translate pages:** turn raw Japanese pages (or pages in English, Spanish, French, German and about 25 other languages written in Latin letters) into English, Spanish or any of those languages, lettered into the speech bubbles like a scanlation. Pick the translator: **Ollama** (free and private, runs on your computer; it's a free app from [ollama.com](https://ollama.com), and if it isn't installed, Panelyze offers to download and install it for you (one click, from ollama.com; if it's installed but closed, Panelyze starts it), the model is downloaded the first time you press Translate, or ahead of time under **Manage Ollama models** in the Translate settings, where models are grouped by RAM (8, 16 and 32 GB) and can be uninstalled again (they're also listed in **Settings → Storage**, with their sizes, Download and Uninstall); the default, **Automatic**, picks a model for each page by the page's language and your computer's memory, e.g. into English PLaMo 8B for Japanese pages and TranslateGemma 12B for the rest; **Automatic (fast)** uses smaller models, with a smaller download and a few more mistakes), or **Gemini**, **ChatGPT** or **Claude** with your own API key (paid per use; a chat subscription like Claude Pro doesn't include it; Gemini has a free tier; while it runs, the status line shows the tokens used so far and about what they cost, and the finished message the totals, an estimate: your account's usage page has the exact amount). You only pick the language to translate into: each page's own language is found when it's read, so a folder mixing languages works too. Most translators see the whole page, so they can tell who's speaking (PLaMo, the fastest for Japanese pages into English, translates line by line without the page). Each model offers only the languages it knows. Pages in languages other than Japanese and English are read less reliably, and models that see the page (with **Send the page image** on) fix most of the mistakes. Korean, Chinese, languages written in Cyrillic (like Russian) and right-to-left languages (like Arabic) aren't supported yet, as either the source or the result (such pages are still translated, but badly). Sound effects are left as they are. Six free fonts to pick from. The first time, about 800 MB of reading and erasing models are downloaded.
- **Import comic files:** `.cbz`, `.zip`, `.epub`, `.cbr` and `.pdf` (e.g. the DRM-free PDFs Image Comics sells). Each file becomes a chapter.
- **Upscale images** to a sharpness you pick (540p, 720p, 900p, 1080p, 1440p, 4K or 8K, like a video's quality): each image is upscaled as much as it needs, with waifu2x (fast), or with MangaJaNai for the best-looking manga (clean halftone dots), which uses IllustrationJaNai for color pages. Saved as small WebP files.
- **Make videos** from your panels, timed by reading speed or read aloud with text-to-speech (free voices, or Azure with your own key). Choose YouTube (16:9), TikTok / Shorts / Reels (9:16) or square (1:1).
- **Run it all at once:** tick the steps you want (download → translate → split → upscale → video) and run them in a row.
- **.cbz files for reader apps:** turn it on in Settings to also save each downloaded chapter, its translated pages, its panels or its upscaled images as a `.cbz` (Panels on iPhone and iPad, Mihon on Android, ...). On by default (most people read in an app). It about doubles the space used, unless you also tick **Keep only the .cbz files**: then each chapter's images are deleted once its `.cbz` is made (in the Pipeline, once the whole Pipeline has finished), which is what you want for reading a whole series.

Works on a whole folder, a few images, or comic files (anything from the Download tab too); the folder button next to it opens it in Finder or File Explorer. Nothing to set up: results are saved in **Documents → Panelyze** (a folder for each tool), and each step starts from the result of the one before it. You can change that folder in the Settings (gear icon), or pick a different output folder in any tab.

While a job runs, the bottom of the window shows how far it is, how long it has taken and how much it has saved, and **Stop** stops it (right away for downloads and waifu2x, after the current image or chapter otherwise; what's finished is kept, so it works as a pause: run it again later, even after closing Panelyze, and it carries on). One job runs at a time, so the other tabs wait until it's done. A link that's already downloaded isn't downloaded again, and a chapter that's already translated, split into panels, upscaled or made into a video with the same settings isn't done again, unless you tick "... again" in that tab (or change a setting that changes the result, e.g. Sharpness). The line at the end says how many chapters were already done. Their comic files are still made, so turning comic files on and running again adds them without redoing anything. So a long job that stopped (Stop, or the computer was turned off) carries on where it was when you run it again, also in the Pipeline. A chapter that fails is skipped and named at the end (running it again tries it again), so one bad chapter doesn't stop a whole series. The computer doesn't go to sleep while a job runs. A whole series (300–500 chapters) takes about 30–35 hours on the test PC (AMD GPU, Windows), almost all of it upscaling, and 35–45 GB of disk, or about 10 GB with **Keep only the .cbz files** (measured in [benchmarks/long-runs.md](benchmarks/long-runs.md)).

## Install

### Mac

1. Download `Panelyze-macOS-AppleSilicon.zip` from the [latest release](https://github.com/curlos/panelyze/releases/latest).
2. Double-click the zip to unzip it, then drag **Panelyze** into your **Applications** folder.
3. Double-click Panelyze. The first time, macOS says it can't check the app for malicious software (it isn't signed with a paid Apple Developer account). Click **Done**, then open **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to "Panelyze was blocked". You only do this once.

### Windows (10 or 11, 64-bit)

1. Download `Panelyze-Setup.exe` from the [latest release](https://github.com/curlos/panelyze/releases/latest).
2. Double-click it. Windows says "Windows protected your PC" (the app isn't signed with a paid certificate): click **More info**, then **Run anyway**. Then click **Next** until **Install** (no administrator password is needed), and **Finish**. Panelyze is then in the Start menu, and you uninstall it from **Settings → Apps** like any other app (it reminds you that your downloaded models stay unless you first use **Delete everything** in Settings → Storage; your saved files in Documents → Panelyze always stay).
3. Panelyze opens when you click Finish (later, from the Start menu). While it opens, a small Panelyze window says "Starting..." (the first time after a download or a restart of the PC it can take 15 seconds or so; later about 2).
4. On a PC with an AMD Radeon RX 5000–9000 or NVIDIA GeForce GTX 900 or newer card, Panelyze asks once whether to download the PyTorch for it (about 2.5–4 GB), the first time you start something that uses it (Split into Panels, Translate, a video that reads the text, or the "Best" upscale). It says how much faster that job would be on your PC (e.g. "about 10× faster" for "Best"), worked out from our measurements and your GPU and CPU; it doesn't ask where the GPU would hardly help. It downloads right where you are, with its progress and a Cancel in Status, and once it's downloaded Panelyze restarts by itself to use it. Its Delete (in Settings → Storage) works the same way: Windows can't delete it while Panelyze uses it, so Panelyze restarts by itself to delete it (a few seconds). If you pick "Use the CPU", it isn't asked again (tick **Before a job, ask...** under the GPU PyTorch in **Settings → Storage** to be asked again), and a yellow line in Status says how much faster the GPU would be, with a link to download it. You can also download it any time in **Settings → Storage**, or never: everything works on the CPU too, with the same results, only slower. On a Mac nothing is asked: its PyTorch already uses the Apple GPU.

Everything is built in, including the panel-finding AI model and the upscaler. A few AI models are downloaded automatically the first time they're needed (see "Downloads on first use" below).

## Tested on

| | Computers |
|---|---|
| **Tested and working** | MacBook Air M1 (16 GB), macOS (the downloadable app and from source) · Windows 11 PC with an AMD Radeon RX 6700 XT (the downloadable app and from source) |
| **Should work, not tested** | Other Apple Silicon Macs (M1 or newer) · Windows 10/11 PCs with other AMD Radeon RX 5000, 6000, 7000 or 9000 cards, or NVIDIA cards (the app offers their PyTorch; it's chosen from the card's name, and only the RX 6700 XT has been tried) · Any other Windows 10/11 PC, with Magi (panels, and reading the text for videos) and the "Best" upscaler on the CPU (about 12× slower) |
| **Not supported** | Windows on ARM, e.g. Snapdragon laptops: not checked since the move to PyTorch 2.14.1 (2.5.1 and tokenizers 0.14.1 had no ARM builds for Windows). Windows' x64 emulation might run it (slowly, on the CPU), but that's untested |
| **Won't work** | Intel Macs (PyTorch's last Intel Mac build is 2.2.2; Panelyze needs 2.14.1) · Windows 7 and 8 (Python 3.11 doesn't support them) |

## GPUs

The AI models (Magi, which finds the panels and reads the text, and the "Best" upscaler) are much faster on a GPU. Panelyze checks which GPUs work when it starts and uses the best one; if none does, it runs them on the CPU instead (they still work, about 12× slower). The results are the same either way: on the CPU you get the same panels and the same upscaled images, at the same quality, just more slowly ([GPU vs CPU pictures](benchmarks/upscaling.md#best-on-the-gpu-vs-the-cpu-in-the-windows-app-spec-32-windows-pc-2026-12-06)). **Settings → GPU** shows which one it uses.

- **Mac:** every Apple Silicon Mac (M1 or newer) uses its own chip. Nothing to install.
- **Windows:** the AI models run with PyTorch, and the PyTorch for a GPU is too big to come with the app. So the app comes with the one for the CPU, and asks whether to download the one for your card when you first start a job that uses it (also in **Settings → Storage**; Panelyze restarts by itself to use it): **AMD** Radeon RX 5000 to 9000 get AMD's own PyTorch for Windows ([its supported GPUs](https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md), about 3.9 GB; tested on a Radeon RX 6700 XT), **NVIDIA** GeForce GTX 900 and newer get PyTorch's CUDA build (about 2.5 GB; not tested). Intel graphics and other cards keep using the CPU. Run from source, it's the same question, the same folder and the same Download and Delete buttons; the venv keeps the CPU PyTorch ([DEVELOPING.md](DEVELOPING.md#on-a-windows-pc-with-an-amd-gpu)).
- **"Standard" upscaling** (waifu2x) doesn't need PyTorch: they use almost any GPU (Intel included), on both systems.

## Good to know

- **The Mac app is for Apple Silicon only** (M1 or newer). The Windows app runs on any 64-bit Windows 10 or 11 PC.
- **Windows and long folder names:** Windows' old limit is 260 letters for a file's whole path. Panelyze keeps the folder names it makes short, but a very deep output folder can still pass it. To lift the limit, run `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force` in PowerShell as administrator, then restart.
- **For personal, non-commercial use.** The Magi AI model that finds the panels is free only for personal, research and non-commercial use (see its [model page](https://huggingface.co/ragavsachdeva/magiv2)). The MangaJaNai and IllustrationJaNai upscale models are licensed [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) (non-commercial).
- Everything the app does is saved to `~/Library/Logs/Panelyze/panelyze.log` (on Windows `%LOCALAPPDATA%\Panelyze\Logs`; Settings → Open Current Log). It holds this run, and `panelyze.1.log` to `panelyze.9.log` the runs before (Settings → Open Logs Folder).
- **Downloads on first use:** the first "Best" upscale and the first video that reads the text download up to 2.32 GB more (the upscale models, 252 MB, and the Magi model, 2.07 GB). Azure's "Auto" voice style also downloads an emotion model (331 MB). **Download everything** gets them all at once instead (untick any you don't want), so you wait once, not at each tab (handy on a slow connection): it's a button in **Settings → Storage**. It also gets Translate's models (Hayai OCR, LaMa, and Ollama with the translators picked for your computer's memory: PLaMo 3 Translate 8B and TranslateGemma 12B with 16 GB, their smaller ones with 8 GB) and, on Windows with a supported card, the GPU PyTorch (then Panelyze restarts): about 17 GB on a 16 GB PC. **Delete everything**, next to it, deletes them all again, Ollama included (its own uninstaller opens). Ollama models you got elsewhere stay, and Ollama's models are deleted only while Ollama is running. **Settings → Storage** shows what Panelyze keeps on your computer and how big it is (saved files and downloaded models), and can open, delete or download each one ahead of time.

- **One window at a time:** opening Panelyze while it's already open brings the open window to the front, like Photoshop (two copies would save into the same folders and load the AI models twice).
- **Keyboard shortcuts:** Ctrl+1 to Ctrl+5 open the tabs in order (Download to Pipeline) and Ctrl+, opens Settings (⌘ instead of Ctrl on a Mac). While a tab is focused, the arrow keys move between the tabs.

## Something went wrong?

[Open an issue on GitHub](https://github.com/curlos/panelyze/issues/new/choose) (or Settings → Report a Problem). Say what you did, what happened, and your computer (Mac or Windows, and the GPU on Windows). Attach the log: `panelyze.log` if it happened this time, or `panelyze.1.log` if the app crashed or you've opened it again since.

Issues are public, so look through the log before attaching it. It has your folder paths (with your user name) and the links of the chapters you used. Remove anything you don't want others to see.

## License

The app includes [FFmpeg](https://ffmpeg.org) (from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)) to make the videos. FFmpeg is licensed under the GPL v2 or later, and its source is at [ffmpeg.org](https://ffmpeg.org/download.html).

## Acknowledgements

- [Magi](https://github.com/ragavsachdeva/magi) by Ragav Sachdeva (panel and text detection)
- Translate: [Hayai OCR](https://huggingface.co/JustANormalTinkerer/hayai-ocr-v2.7-supernova) (reads the Japanese, Apache-2.0), [LaMa](https://github.com/advimman/lama) tuned for manga by [dreMaz](https://huggingface.co/dreMaz/AnimeMangaInpainting) (erases text on artwork, MIT), and the fonts [Bubble Sans](https://github.com/abayemes/bubblesans), [Comic Neue](https://github.com/crozynski/comicneue), McLaren, Patrick Hand, DynaPuff and Bangers (all SIL Open Font License, see `assets/fonts/`)
- [MangaJaNai and IllustrationJaNai](https://github.com/the-database/MangaJaNai) by the-database (the "Best" upscale model), run with [spandrel](https://github.com/chaiNNer-org/spandrel) and [Core ML Tools](https://github.com/apple/coremltools)
- [comix-downloader](https://github.com/Yui007/comix-downloader) by Yui007 (the Comix downloader, copied into `comix_downloader/`) and [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (PDF pages)
- [MangaDex Downloader](https://github.com/mansuf/mangadex-downloader), [waifu2x-ncnn-vulkan](https://github.com/nihui/waifu2x-ncnn-vulkan), [Flet](https://flet.dev/), [MoviePy](https://github.com/Zulko/moviepy) and [edge-tts](https://github.com/rany2/edge-tts)
- Icons made by <a href="https://www.freepik.com" title="Freepik">Freepik</a> from <a href="https://www.flaticon.com/" title="Flaticon">www.flaticon.com</a>
