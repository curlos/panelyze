# 58 — A Panelyze website: a landing page, then try it in the browser (future)

Written 2026-12-09. Future work, planning only. Part A is small; parts B–D are experiments.

## 1. Summary
A download is a big barrier: a link people can click gets many times more tries than a 480 MB app. So a small website:
- **A. Landing page (do first):** what Panelyze does, before/after pictures, the demo video (spec 54), the features, download links for Mac and Windows, a short FAQ. A static site on GitHub Pages: free, no server.
- **B. Try "Pages to Panels" in the browser (experiment):** drop in a page or a few, get the panels, download them. Magi's panels model (88 MB) runs on the visitor's own GPU through **WebGPU** (the browser feature that lets a web page use the graphics card), converted to ONNX.
- **C. Upscale one page (experiment):** MangaJaNai or IllustrationJaNai in the browser, as a preview of what the app does on a whole series.
- **D. Translate one page (maybe):** only with the visitor's own cloud key (Gemini, Claude, GPT); local translation models are too big for a website.

Everything runs on the visitor's computer, so there's **no cost per user**, even at tens of thousands of visitors, and their files never reach us. Whole series, local translation and video stay in the app: the site ends with "want whole series, sharper and translated? Download the app".

## 2. Is it doable?
- **A: yes**, a few hours to a day.
- **B: probably.** Unknown: whether Magi's panels model converts cleanly to ONNX and runs fast enough in a browser. Step 1 tests that before anything else.
- **C: probably, for a page or two.** ESRGAN-type upscalers have run in browsers before; a whole chapter at 1440p would be slow and hit browser memory limits.
- **D: yes technically** (a page calling the cloud API with the visitor's key); low value, since most visitors won't have a key.

## 3. What's already true (checked 2026-12-09)
| Claim | Status |
|---|---|
| The panels-only Magi model is 88 MB (`magi_model/panels_fp16.safetensors`, built by `panelyze/magi.py`) | ✅ |
| The panel logic after Magi (growing panels, bringing back lost ones, reading order) is Python in `panelyze/magi.py` (~2,660 lines) | ✅ B must either port the needed parts to JavaScript or run them in the browser with Pyodide; decide in step 1 |
| Before/after pictures exist in `benchmarks/images/` | ✅ but many are from licensed manga: the public site should use public-domain or official free-preview pages (same rule as spec 54) |
| Spec 54 plans a demo video and moves the long README to `docs/GUIDE.md` | ✅ so the site goes in its own folder (`site/`), not `docs/` |
| GitHub Pages: free for public repos, soft limit about 100 GB of transfer a month | ⚠️ from memory; check GitHub's current limits. Above it, serve the model file from Hugging Face or Cloudflare (free) |
| The Mac app zip is 480 MB; the Windows installer about 377 MB | ✅ (2026-12-09 build; spec 32) |

## 4. Recommended approach
1. **A first:** one page, mobile-friendly (most visitors come from a phone). Hero: a manga page turning into panels (GIF or the spec 54 clip). Then 4–6 features with one before/after each, download buttons (GitHub release links), system needs (Mac Apple Silicon; Windows, GPU optional), FAQ (why unsigned, where files go, what's free), a short disclaimer (not affiliated with MangaDex; use files you own). Plain HTML and CSS, no framework.
2. **B as an experiment:** convert Magi's panel detector to ONNX; run it with ONNX Runtime Web (WebGPU, falling back to plain CPU in the browser); port only the core panel logic (bring back lost panels, grow for text, reading order) or run it with Pyodide. Compare the panels with the app's on Shachou ch. 3 and Dragon Ball ch. 93.
3. **C and D only if B works well.**

## 5. Files to change
| File | Change |
|---|---|
| new `site/index.html`, `site/style.css`, `site/images/` | The landing page (A) |
| new `.github/workflows/pages.yml` | Publish `site/` to GitHub Pages |
| new `site/try/` (B, C, D) | The in-browser demos, the ONNX model (or a link to it on Hugging Face) |
| new `scripts/export_magi_onnx.py` (B) | Convert the panels model |
| `README.md` | A link to the site |

## 6. Steps
- [ ] 1. Test: convert Magi's panels model to ONNX and run it in Chrome with WebGPU on one page; time it on the M1 and the Windows PC; check the boxes match the app's.
- [ ] 2. A: the landing page with copyright-safe pictures and the spec 54 video; publish on GitHub Pages.
- [ ] 3. (B) "Try it": drop pages in, get panels, download a zip.
- [ ] 4. (C) Upscale one page, if step 1's speed allows.
- [ ] 5. (D) Translate one page with the visitor's own key, if wanted.
- [ ] 6. Review subagent; check on a phone, Chrome, Safari and Firefox.

## 7. How to test
- A: the page on a phone and a desktop; every link and download works; Lighthouse score.
- B: the same pages in the app and the site give the same panels (or the differences are listed and understood); works with WebGPU and without it (slower).
- Nothing uploaded anywhere: the browser's network tab shows only the page and the model file.

## 8. Size, risks, open questions
- **Size:** A small; B medium (the panel logic is the big part); C and D small once B works.
- **Model conversion may fail** or run too slowly in a browser: then the site stays a landing page.
- **Two copies of the panel logic** (Python in the app, JavaScript on the site) can drift apart; Pyodide avoids that but is a large download.
- **Copyright:** the site never hosts manga; demo pages are public domain or official free previews.
- **Release timing:** the landing page links to a release, so it waits for one (the user's notes say the release isn't soon).
- Open: a custom domain (about $10–15 a year) or `curlos.github.io/panelyze`?

## 9. Sources
- WebGPU: supported in current Chrome, Edge, Safari and Firefox (check current support tables before building).
- ONNX Runtime Web (runs ONNX models in the browser, with a WebGPU backend); transformers.js; WebLLM (LLMs in the browser).
- GitHub Pages limits: GitHub's documentation (check before relying on the ~100 GB figure).
- Specs 54 (README and demo video), 56 (rented cloud GPU), 32 (Windows app).
