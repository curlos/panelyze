<p align="center">
  <img src="assets/panelyze-icon.svg" alt="Panelyze logo" width="96" height="96">

  <h1 align="center">Panelyze</h1>
  <p align="center"><b>Turn any manga into phone-sized panels.</b><br>Download a chapter, translate it, split it into panels, make them sharp and turn them into a video, all in one click. Free and open source, runs on your computer, for Windows and Mac.</p>

  <p align="center">
    <a href="https://github.com/curlos/panelyze/releases/latest/download/Panelyze-Setup.exe"><img src="assets/readme/download-windows.png" alt="Download for Windows" width="276" height="48"></a>&nbsp;
    <a href="https://github.com/curlos/panelyze/releases/latest/download/Panelyze-macOS-AppleSilicon.zip"><img src="assets/readme/download-mac.png" alt="Download for Mac" width="232" height="48"></a>
    <br><sub>Mac with Apple Silicon (M1 or newer) · <a href="https://github.com/curlos/panelyze/releases/latest">All downloads and release notes</a></sub>
  </p>

  <p align="center">
    <a href="https://github.com/curlos/panelyze/releases/latest"><img src="https://img.shields.io/github/v/release/curlos/panelyze" alt="Latest release"></a>
    <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS-blue" alt="Windows | macOS">
    <a href="LICENSE"><img src="https://img.shields.io/github/license/curlos/panelyze" alt="License"></a>
  </p>
</p>

<p align="center">
  <img src="assets/readme/full-page-vs-panels.webp" alt="A full manga page on a phone, too small to read, next to the same page panel by panel, big and readable">
  <br><sub>Spy x Family © Tatsuya Endo / Shueisha. Shown to demonstrate the tool. Read it officially on Shonen Jump+, MANGA Plus or VIZ.</sub>
</p>

Manga pages are made for print: magazines like Shonen Jump, and volumes. On a phone, a whole page shows at about half the size of a volume and a third of the size of a magazine page, so the text is tiny and you end up zooming. Panelyze splits each page into its panels, in reading order, so you read them one at a time instead. Works with comics, 4-koma and webtoons too.

## What it does

### Download
**Paste a link, get the pages.** MangaDex (pick the chapters, no account needed), the Internet Archive, or the images on any web page.

![The 71 downloaded pages of Spy x Family chapter 1 in their folder](assets/readme/download.webp)

### Pages to Panels
**Every page, cut into its panels.** An AI model saves each panel as its own image, in reading order, with nothing cut off: speech bubbles, text and characters stay whole.

![Page 27 of Spy x Family with its 7 panels outlined and numbered in reading order, next to the 7 panel images](assets/readme/pages-to-panels.webp)

### Upscale Images
**Every panel, sharp.** Makes small, blurry panels sharp on a big screen, at 1080p, 1440p, 4K and more.

![Anya's eyes up close, split down the middle of her face: the left eye as downloaded (soft and blurry) and the right eye upscaled (sharp)](assets/readme/upscale.webp)

### Images to Video
**Every panel, read aloud in a video.** A free online voice reads the panels, so you can sit back and watch a chapter instead of reading it.

![The made video playing a panel of page 27, with Anya's bubble highlighted and a speaker icon next to it as the voice reads it, and the page's panels in a strip below](assets/readme/images-to-video.webp)

### Translate
**Every page, in your language.** Translates Japanese and 30 other languages into English, Spanish, Portuguese, French, Indonesian and more, all automatically: it erases the original text and fits the translation into each bubble. Free with Ollama on your computer, or with your own Gemini, ChatGPT or Claude API key.

![Page 24 of Spy x Family in Japanese, next to the same page translated into English by Panelyze](assets/readme/translate.webp)

### Pipeline
**All of it, in one click.** Pick one chapter or a whole series, tick the steps you want and go to bed: it all runs as one job, and can be ready by morning.

![The Pipeline tab after a run: Download, Pages to Panels, Upscale Images and Images to Video each ticked with its time, and the Activity panel saying the video has been created](assets/readme/pipeline-app.webp)

![The Pipeline's four results from one click: the 71 downloaded pages, page 27 cut into 7 panels, a panel before and after upscaling, and the 33-minute video playing](assets/readme/pipeline.webp)

### Comic files
**Read them in any comic app.** Import `.cbz`, `.zip`, `.epub`, `.cbr` and `.pdf`, and save every result as a `.cbz` for apps like Panels (iPhone, iPad) or Mihon (Android).

### Demo video
https://github.com/user-attachments/assets/4594404e-bb68-4b60-b6ff-000c6f5c53bd

## Install

### Windows (10 or 11, 64-bit)
1. Download [Panelyze-Setup.exe](https://github.com/curlos/panelyze/releases/latest/download/Panelyze-Setup.exe). The app isn't signed with a paid certificate, so Windows may warn you once:
   - **Edge** says it "isn't commonly downloaded": in Downloads, click **⋯ → Keep**, then **Delete ▾ → Keep anyway**.
   - **When you open it**, if Windows says "Windows protected your PC": click **More info → Run anyway**.
2. Open it and click **Next** until **Install**.
3. With an AMD or NVIDIA graphics card, Panelyze offers once, at your first job, to download a GPU add-on that makes it faster ([details](docs/GUIDE.md#the-gpu-question-on-windows)).

### Mac (Apple Silicon)
1. Download [Panelyze-macOS-AppleSilicon.zip](https://github.com/curlos/panelyze/releases/latest/download/Panelyze-macOS-AppleSilicon.zip), unzip it and drag **Panelyze** into **Applications**.
2. Open it. The first time, macOS says it can't check it (the app isn't signed with a paid Apple account): click **Done**, then **System Settings → Privacy & Security → Open Anyway**.

To run it from source instead, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Good to know
- **Everything is saved in Documents → Panelyze.** The [guide](docs/GUIDE.md) has the details of every tab.
- **Faster with a GPU:** Apple Silicon, AMD Radeon RX 5000–9000 or NVIDIA GTX 900 and newer. Same results on the CPU, only slower ([GPUs](docs/GUIDE.md#gpus)). For example, a 69-chapter series was downloaded, split into panels and upscaled in 2 h 44 min on a Radeon RX 6700 XT.
- **Some AI models download the first time they're needed**, or all at once from **Settings → Storage** ([what and how big](docs/GUIDE.md#downloads-on-first-use)).
- **Translate doesn't support Korean, Chinese, Russian or Arabic yet** ([all the details](docs/GUIDE.md#translate)).
- **Panelyze isn't affiliated with MangaDex or any site it downloads from.** Download only what you're allowed to.

## Something went wrong?
[Open an issue](https://github.com/curlos/panelyze/issues/new/choose), or use **Settings → Report a Problem**. The form says what to include. Issues are public, so check the log (**Settings → Open Current Log**) for anything private before you attach it.

## License
Panelyze is free and open source under the [GNU General Public License v3.0](LICENSE). Some of its AI models are for non-commercial use only: the ones that find the panels and do the "Best" upscale.

<details>
<summary><b>Acknowledgements and licenses</b></summary>

Copyright (C) 2026 Carlos Martinez. You can use, change and share Panelyze's code, but a changed version you share must keep this notice and be open source under the same license. The AI models keep their own licenses: [Magi](https://huggingface.co/ragavsachdeva/magiv2) is for personal, research and non-commercial use, and MangaJaNai and IllustrationJaNai are [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). The app includes [FFmpeg](https://ffmpeg.org) (from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)) to make the videos, under the GPL v2 or later; its source is at [ffmpeg.org](https://ffmpeg.org/download.html).

- [Magi](https://github.com/ragavsachdeva/magi) by Ragav Sachdeva (panel and text detection)
- Translate: [Hayai OCR](https://huggingface.co/JustANormalTinkerer/hayai-ocr-v2.7-supernova) (reads the Japanese, Apache-2.0), [LaMa](https://github.com/advimman/lama) tuned for manga by [dreMaz](https://huggingface.co/dreMaz/AnimeMangaInpainting) (erases text on artwork, MIT), and the fonts [Bubble Sans](https://github.com/abayemes/bubblesans), [Comic Neue](https://github.com/crozynski/comicneue), McLaren, Patrick Hand, DynaPuff and Bangers (all SIL Open Font License, see `assets/fonts/`)
- [MangaJaNai and IllustrationJaNai](https://github.com/the-database/MangaJaNai) by the-database (the "Best" upscale model), run with [spandrel](https://github.com/chaiNNer-org/spandrel) and [Core ML Tools](https://github.com/apple/coremltools)
- [comix-downloader](https://github.com/Yui007/comix-downloader) by Yui007 (the Comix downloader, copied into `comix_downloader/`) and [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (PDF pages)
- [MangaDex Downloader](https://github.com/mansuf/mangadex-downloader), [waifu2x-ncnn-vulkan](https://github.com/nihui/waifu2x-ncnn-vulkan), [Flet](https://flet.dev/), [MoviePy](https://github.com/Zulko/moviepy) and [edge-tts](https://github.com/rany2/edge-tts)
- [Inter](https://github.com/rsms/inter) by Rasmus Andersson (the app's font, SIL Open Font License)
- [Nord](https://github.com/nordtheme/nord) by Sven Greb (the app's colors, MIT)
- Icons made by <a href="https://www.freepik.com" title="Freepik">Freepik</a> from <a href="https://www.flaticon.com/" title="Flaticon">www.flaticon.com</a>

</details>
