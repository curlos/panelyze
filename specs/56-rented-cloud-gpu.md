# 56 — Run the heavy steps on a rented cloud GPU (experimental)

Written 2026-12-09. Experimental, low priority: after real users (see the user's ordering in `qa-draft/`). Planning only.

## 1. Summary
An optional "Cloud GPU" for people whose computer is slow (no gaming GPU, an old laptop). It works like the cloud translators: **bring your own key**. The user makes an account with a GPU provider, pastes its API key in Settings, and pays the provider directly. Panelyze stays free, there's no Panelyze server, and the rented GPU is the user's own, so their pages go through their account, not ours.

Recommendation: **RunPod Serverless** first (cheapest per second, one API key, runs a container image we publish). "This computer" stays the default everywhere.

## 2. Is it doable?
Probably. The models already run on Linux with CUDA (Magi, MangaJaNai / IllustrationJaNai through spandrel), so a container is mostly packaging. The unknowns are speed in practice (upload and download, cold starts) and whether non-technical users will set up a RunPod account at all.

## 3. What's already true (checked 2026-12-09)
| Claim | Status |
|---|---|
| Cloud keys are already typed in Settings and saved in the settings file (`translate_api_keys` in `panelyze/default_settings.py`, UI in `panelyze/gui_classes/SettingsTranslate.py`) | ✅ Same pattern to reuse |
| The device is picked per run (`find_device_choice` in `panelyze/magi.py`: a tiny real calculation per GPU, the most compute units wins) | ✅ "Cloud GPU" would be one more choice next to it |
| Speed on the user's machines: RX 6700 XT is 1.7–5× the M1 (`benchmarks/README.md`); upscaling a chapter at 1440p takes about 4.5 min on the PC, Pages to Panels about 11 s a chapter (the 334-chapter run) | ✅ measured |
| Prices (per hour, billed per second): Modal T4 ~$0.59, L4 ~$0.80, A10G ~$1.10; RunPod L4 ~$0.48 | ⚠️ From comparison blogs (Jul–Nov 2026); check the providers' own pages first |
| Google Colab | ❌ Not a fit: a notebook with idle disconnects and time limits, needs a tunnel (the user tried Colab + Flask + ngrok in Dec 2024) |
| Paper speed (FP32 TFLOPS): M1 ~2.6, RX 6700 XT ~13, T4 ~8, L4 ~30, A10G ~31, RTX 4090 ~82. L4 and up also have tensor cores for FP16 | ⚠️ Published specs; real speed to be measured |

**Batched tiles (applies locally too):** `upscale_in_tiles` in `panelyze/janai.py` upscales one 512 px tile at a time (`PYTORCH_TILE = 512`). That keeps memory low on a 12 GB card, but leaves a big GPU mostly idle. Upscaling many tiles in one go (a batch) is the first code change, and it may make the user's own PC faster too.

**Estimated, under optimal conditions** (batched tiles, FP16 with a compiler such as TensorRT or `torch.compile`, one chapter per GPU, only the .cbz files sent back). Estimates from published GPU specs, not measured; Steel Ball Run, 95 chapters, 1440p:

| Setup | GPU work |
|---|---|
| The user's PC today (RX 6700 XT) | ~8 h (measured) |
| 1× RTX 4090, optimized | ~45–75 min |
| 1× H100, optimized | ~10–20 min (~5–10 s a chapter) |
| 95× H100 in parallel | ~1–2 min, mostly start-up (~30–60 s to start and load the models) |

Cost is about the same either way (paid per GPU-second): roughly 15 min of one H100 at ~$2–3/h, **under $1 a series**. Then the bottleneck is no longer the GPU: sending ~6 GB of .cbz files back takes ~8 min at 100 Mbit/s (~1 min at 1 Gbit/s).

**Estimated cost** (L4, at about the PC's speed; to be measured): one chapter ~5 min GPU ≈ $0.04–0.07; Steel Ball Run (95 ch.) ~8 h ≈ $4–6; Eyeshield 21 (334 ch.) ~32 h ≈ $15–26. Plus cold starts (loading models) and storage/transfer.

## 4. Recommended approach
**Step 0: batched tiles, locally.** Upscale several tiles per GPU call in `upscale_in_tiles` (keeping AMD's fixed 512 px tile size, and the memory within a 12 GB card); measure Shachou ch. 3 at 1440p on the RX 6700 XT and the M1 before and after. Worth doing even if the cloud part never happens.

**Step A: measure before building anything.** Run Pages to Panels and Upscale (Best, 1440p) on Shachou ch. 3 on a rented L4 (RunPod, by hand, a few dollars), and time it including upload and download. Compare with the M1 and the RX 6700 XT. If it isn't clearly faster than the PC after transfer, stop here and write down the numbers.

**Step B (only if A is worth it):**
- One container image (`panelyze-worker`): Magi panels, Best upscaler, waifu2x; takes a zip of pages and the settings, returns a zip of results.
- Settings → **Cloud GPU (optional)**: provider (RunPod), key, "Test" button. Same look as the cloud translator keys.
- Pages to Panels, Upscale and the Pipeline get **Run on: This computer / Cloud GPU** (default: this computer).
- Before a job: an estimate ("about 8 h GPU time, about $4"); during it: the cost so far.
- A failed key or empty credit stops the job cleanly; Stop and resume work as today (finished chapters are kept).

Not in scope: translation (cloud translators already exist), video (light enough locally), a Panelyze-run server or accounts.

## 5. Files to change (step B)
| File | Change |
|---|---|
| new `panelyze/cloud_gpu.py` | Send a chapter to the provider, wait, fetch the results; cost estimate |
| new `cloud_worker/` (Dockerfile + handler) | The container the provider runs |
| `panelyze/default_settings.py` | `cloud_gpu_provider`, `cloud_gpu_keys`, `run_on` |
| new `panelyze/gui_classes/SettingsCloudGpu.py` | The Settings section |
| `MagiPanelByPanelView.py`, `UpscaleImagesView.py`, `PipelineView.py` | The "Run on" choice |
| `tests/test_cloud_gpu.py` | Fake provider: success, bad key, out of credit, stopped half-way |

## 6. Steps
- [ ] 0. Batched tiles in `upscale_in_tiles`; before/after times on the PC and the M1 (step 0).
- [ ] 1. Check current prices on RunPod's and Modal's own pages.
- [ ] 2. Step A: time Shachou ch. 3 on a rented L4 (panels + Best 1440p), with upload and download; write it in `benchmarks/`.
- [ ] 3. Decide with the user: build step B, or stop with the numbers.
- [ ] 4. (B) Container image and handler; run it by hand on RunPod.
- [ ] 5. (B) `cloud_gpu.py`, the Settings section and "Run on"; cost estimate.
- [ ] 6. (B) Tests, review subagent, a real run on a few chapters.

## 7. How to test
- Step A: the same chapter on M1, RX 6700 XT and L4; same panels (byte for byte, as in the GPU vs CPU check), upscales within 1/255; time with and without transfer.
- Step B: a fake provider in tests; one real run of a few chapters with the user's own key; Stop half-way and resume.

## 8. Size, risks, open questions
- **Size:** step A small (a few hours, a few dollars); step B medium–large.
- **MangaDex:** the cloud should upscale pages the user already downloaded, not download them itself. Bulk downloads from cloud servers can hit MangaDex's rate limits or get blocked, and are a heavier use of their site than one reader at home.
- **Transfer can eat the gain:** a whole series is gigabytes (Steel Ball Run about 12 GB). On slow internet, the PC may be faster overall.
- **Who it's for:** people without a GPU, who are also the least likely to set up a RunPod account. A browser-only "panels" demo site may reach more people for less work.
- **Keys:** saved like the translator keys, in plain text in the settings file (not the Keychain). Same caveat applies.
- **Copyright:** the user's account processes the user's files; Panelyze runs no server. Keep it that way.
- Open: RunPod vs Replicate (Replicate is easier for the user, pricier, and would mean publishing Panelyze as a public model).

## 9. Sources
- [Modal: pay-per-second GPU platforms](https://modal.com/resources/best-pay-per-second-gpu-platforms)
- [Modal GPU pricing 2026 (Spheron)](https://www.spheron.network/blog/modal-gpu-pricing-2026-per-second-billing/)
- [Serverless GPU pricing (gpuperhour)](https://gpuperhour.com/blog/serverless-gpu-pricing)
- [RunPod pricing](https://www.runpod.io/pricing-page)
- [RunPod vs Modal](https://www.runpod.io/articles/comparison/runpod-vs-modal)
- [Colab terms](https://research.google.com/colaboratory/tos_v5.html)
