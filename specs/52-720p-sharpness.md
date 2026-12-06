# Spec 52: 540p, 720p and 900p Sharpness

Written 2026-12-05, built with spec 41 (in the `41-durability-test` worktree). Follows [spec 13](13-fit-small-panels-to-screen.md), which made "Sharpness" (1080p / 1440p / 4K / 8K).

![The same eye at each sharpness, 540p to 8K](../assets/help/sharpness.webp)
*Shachou ch. 3, page 13, upscaled by the app (Best) at each sharpness, the same eye zoomed to the same size, first as downloaded: 540p is the softest, 8K the sharpest.*

## 1. Why
Upscaling is most of a whole series' time: Eyeshield 21 at 1440p is about 25 h of upscaling ([benchmarks/long-runs.md](../benchmarks/long-runs.md)). Most panels are small (Eyeshield 21: the middle one is 458 px on its longest side), so each sharpness step up adds a slow AI pass to many of them. Many people read on a phone, where a lower sharpness looks the same.

## 2. What
Three faster choices in Sharpness: **540p** (960 px), **720p** (1,280 px) and **900p** (1,600 px), each upscaled image's longest side (`SHARPNESS_LEVELS` in `utils.py`, like the others: 1080p is 1,920, 1440p 2,560). The default stays 1440p.

## 3. How much faster (measured on real panels)
Worked out for all 31,401 Eyeshield 21 panels (the whole series, middle panel 458 px on its longest side), each with the app's own ratio logic (`get_upscale_ratio`), with Best. On this PC the AI works in 512 px tiles, so a pass costs about its tiles. The time per tile (0.30 s, plus 0.15 s a panel) is fitted on the real 1440p night (ch. 1–111: 11,098 panels in 8 h 50 min, [benchmarks/long-runs.md](../benchmarks/long-runs.md)); a panel already that sharp is only cleaned up, by waifu2x (~2.1 s, plus 0.8 s a chapter). It matches the single-panel timings (§5c). Only 1440p was run for real.

| Sharpness | Longest side | Panels per AI pass (already that sharp: only cleaned up by waifu2x / 2× / 4× / 8× / 16×+) | 512 px tiles | Eyeshield 21's whole upscale (334 ch.) |
|---|---|---|---|---|
| 360p (not added) | 640 px | 9,738 / 21,022 / 636 / 5 / 0 | 26,000 | ~9 h (slower: 9,738 clean-ups) |
| 480p (not added) | 854 px | 2,274 / 24,625 / 4,464 / 38 / 0 | 51,000 | ~7 h |
| **540p** | **960 px** | **1,762 / 22,567 / 7,021 / 50 / 1** | **59,000** | **~7 h** |
| **720p** | **1,280 px** | **426 / 15,935 / 14,418 / 619 / 3** | **91,000** | **~9 h** |
| **900p** | **1,600 px** | **89 / 12,342 / 15,694 / 3,258 / 18** | **121,000** | **~11.5 h** |
| 1080p | 1,920 px | 10 / 10,387 / 13,955 / 7,007 / 42 | 158,000 | ~14.5 h |
| 1440p (default) | 2,560 px | 5 / 2,802 / 13,557 / 14,416 / 621 | 283,000 | ~25 h (~1 day), measured |
| 4K | 3,840 px | 1 / 460 / 9,936 / 13,955 / 7,049 | 519,000 | ~44 h (~2 days) |
| 8K | 7,680 px | 0 / 5 / 456 / 9,936 / 21,004 | 1,789,000 | ~150 h (~6 days) |

**Measured on a whole chapter** (Shachou ch. 3, 97 panels, Best, 2026-12-05; details in [benchmarks/upscaling.md](../benchmarks/upscaling.md)): 540p 2 min 8 s, 720p 2 min 22 s, 900p 2 min 39 s, 1080p 3 min 4 s, 1440p 4 min 28 s, 4K 8 min 2 s, 8K 32 min. The tile math predicted each within about 30 s up to 4K (model loading and saving aren't in it), and 8K 25% short. Shachou's panels are bigger than Eyeshield 21's, so its low levels are closer together.

## 4. How it looks
- **Phones:** a phone screen is about 1,080 px wide, so a wide panel at 1,280 px still has more pixels than the screen. A tall panel shown full-screen is stretched about 2×: a little soft, far sharper than the download (a 458 px panel would be stretched about 5×).
- **Handhelds:** the screens people already play games on are this size or close (below). 720p's 1,280 px is the Steam Deck's and Switch's width.
- **Tablets and monitors:** soft. That's what 1080p and up are for.
- **Webtoons:** a strip is sharpened by its width, which at 720p is 720 px (the short side of a 720p screen). Most webtoons are already 690–1,000 px wide, so 720p does almost nothing for them: pick 1080p or more.

| Handheld (checked online, 2026-12-05) | Screen |
|---|---|
| Nintendo Switch (and Switch OLED) | 1280 × 720, 6.2" (OLED model: 7") |
| Steam Deck OLED | 1280 × 800, 7.4" |
| Nintendo Switch 2 | 1920 × 1080, 7.9" |
| ROG Ally X | 1920 × 1080, 7" |
| AYN Odin 2 | 1920 × 1080, 6" |

## 5. Decisions
- **540p, 720p and 900p** (decided with the user, 2026-12-05). Over a whole series of small panels the hours add up: Eyeshield 21 is ~7 h at 540p, ~9 h at 720p and ~11.5 h at 900p, against ~14.5 h at 1080p and ~25 h at 1440p. On series with bigger panels (Shachou) they save little, because a panel gets one 2× pass at most of these levels (§5b).
- **Not 480p or 360p:** smaller than a phone's screen and no faster: 480p is about 540p's time, and 360p is slower (~9 h), because a third of Eyeshield 21's panels would go to waifu2x's clean-up, which is slower than one 2× pass.
- The default stays **1440p**.

## 5b. 540p and 900p tried (2026-12-05)
![The boss's eyes from a 300 × 407 px panel on a phone, not upscaled and at 540p to 1440p](../benchmarks/images/sharpness/1-phone-small-face.webp)
*A small panel as a phone shows it: not upscaled it's blurry; 540p is a little soft; from 720p on they look the same on a phone.*

![Small lettering on a phone, not upscaled and at 540p to 1440p](../benchmarks/images/sharpness/2-phone-small-lettering.webp)
*Lettering is clean from 540p on.*

- **540p isn't faster than 720p on most panels:** both give a typical panel one 2× pass (the time goes into the passes, which work on the panel's own size). On Shachou ch. 3's panels 1–10: 540p 23.5 / 23.2 s, 720p 21.9 / 22.2 s. It only saves time on very small panels (Eyeshield 21: ~7 h vs ~9 h for the series).
- **900p** saves only on panels of about 640–800 px (one pass instead of two): ~11.5 h vs ~14.5 h for Eyeshield 21.

## 5c. Zoomed in, 540p to 8K (2026-12-05)
Two small panels upscaled with Best at each level, the same part zoomed in to the same size (like a tablet, or pinching on a phone). The time is a panel's own, with the model loaded (the middle of 3 runs).

![Sena's face from a 415 × 371 px Eyeshield 21 panel, 540p to 4K](../benchmarks/images/sharpness/3-zoom-eyeshield-face.webp)
*Eyeshield 21 ch. 1: the download (first) is blurry and grainy; 540p (one 2× pass, 0.7 s) is soft; 720p, 900p and 1080p (one 4× pass, ~3 s) are clean and look alike; 1440p and 4K (8×, ~10 s) are a touch crisper; 8K (16×, 20–45 s) looks like 4K at this zoom.*

![The boss's eye from a 300 × 407 px Shachou panel, 540p to 4K](../benchmarks/images/sharpness/4-zoom-shachou-eye.webp)
*Shachou ch. 3: the same steps: 540p soft, 720p to 1080p alike, 1440p and 4K the finest lines.*

The time per panel follows the AI passes, not the level's name: 2× 0.7 s, 4× ~3 s, 8× ~10 s, 16× 20–45 s. So the levels that give a panel the same pass take the same time (here 720p, 900p and 1080p).

## 5d. Tried and undone: one Best pass instead of waifu2x's clean-up (2026-12-05)
A panel already as big as the Sharpness (e.g. a 1,000 px panel at 540p) isn't made bigger, only cleaned up. Best's models only do 2×, so it goes to waifu2x (cunet). We tried giving it one Best 2× pass instead and shrinking it back to its own size, and undid it.

![Two Eyeshield 21 ch. 82 panels already 540p-sharp, zoomed in 4×: downloaded, waifu2x's clean-up, Best's 2× pass shrunk back](../benchmarks/images/sharpness/5-cleanup-waifu2x-vs-best.webp)
*Zoomed in 4× (Eyeshield 21 ch. 82): waifu2x's clean-up keeps the download's crisp screentone dots and strong lines. Best's pass, shrunk back, smooths the lines but turns the dots into a soft grey and fades thin hatching.*

- **A little faster:** 3 such panels took 4.8 s with Best and 6.8 s with waifu2x. For Eyeshield 21 that's at most about 25 min less at 540p, under 10 min at 720p, and nothing at 1080p or 1440p (almost no panel is already that big).
- **But softer:** shrinking the 2× result back blends the screentone dots into grey, so the panel looks washed out, and unlike the chapter's other Best panels (made bigger, their dots stay crisp).
- **Decided with the user (2026-12-05):** keep waifu2x's clean-up: it looks more like the print, and the time saved is small.
- **Later the same day ([spec 53](53-no-cleanup-for-sharp-panels.md)):** Best keeps these panels as they are, with no clean-up at all: it looked the same as waifu2x's, and on Shachou ch. 3–4 at 540p the clean-up was most of the time (6 min 20 s before, 1 min 51 s after).

## 6. Steps
- [x] 1. `SHARPNESS_LEVELS`: add `960: "540p"`, `1280: "720p"` and `1600: "900p"` (the dropdown, the log and the Pipeline's review line all read it).
- [x] 2. The dropdown's hints (`SHARPNESS_DESCRIPTIONS`), the "?" help (`SettingHelp.py`) and the README list the new levels.
- [x] 3. The help picture (`assets/help/sharpness.webp`): the same eye as downloaded, then at all seven levels (two rows of four), upscaled for real (Best). Approved by the user, 2026-12-05; the "Not upscaled" card added at their request.
- [x] 4. Tests: 540p, 720p and 900p ratios in `test_upscale_ratio_for_a_sharpness`, and every level has a hint.
- [x] 5. `benchmarks/upscaling.md`: the table and the picture.
- [x] 6. Tried giving a panel already that sharp one Best 2× pass, shrunk back, instead of waifu2x's clean-up; undone (§5d).

## 7. Sources
- Handheld screens: [TechRadar, Switch OLED vs Switch](https://www.techradar.com/news/nintendo-switch-oled-vs-nintendo-switch), [iMore, Switch OLED vs Switch](https://www.imore.com/nintendo-switch-oled-model-vs-nintendo-switch-side-side-comparison), [Nintendo Life, Switch 2 screen](https://www.nintendolife.com/guides/nintendo-switch-2-screen-size-resolution-refresh-rate), [GamesRadar, AYN Odin 2 review](https://gamesradar.com/ayn-odin-2-review), [Notebookcheck, AYN Odin 2 specs](https://www.notebookcheck.net/AYN-Odin2-Release-date-full-pricing-and-specifications-for-US-299-gaming-handheld.742202.0.html), [NoobFeed, ROG Ally X vs Steam Deck OLED](https://www.noobfeed.com/hardware/asus-rog-ally-x-vs-steam-deck-oled), [Tom's Guide, Switch 2 vs Steam Deck and other handhelds](https://www.tomsguide.com/gaming/switch-2-vs-steam-deck-and-other-gaming-handhelds-can-nintendo-hang), [PhoneArena, Switch 2 vs Steam Deck OLED](https://www.phonearena.com/reviews/nintendo-switch-2-vs-steam-deck-oled_id7193), [Windows Central, Switch 2 vs ROG Ally](https://www.windowscentral.com/gaming/nintendo-switch-2-vs-asus-rog-ally), [Pocket Tactics, best handhelds](https://www.pockettactics.com/best-portable-gaming-consoles).
