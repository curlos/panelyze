# 46. Better translators: Index-Translate 9B and a manga 2B

Related: [#1 translate Japanese pages](01-translate-japanese-pages.md), [#47 Koharu's text detector](47-koharu-text-detector.md)

New item, not on the roadmap yet. **Started from spec 1's benchmarks (2026-11-27)**: the models below were measured on 3–4 pages per chapter; whole chapters still to run.

## 1. Summary

Two Ollama models found while comparing Panelyze with [Koharu](https://github.com/koharu-rs/koharu) look better than today's picks for Japanese → English:

- **Index-Translate 9B** (Koharu's default) made the fewest mistakes of any local model on Japanese → English, but it's 5–10 times slower than PLaMo 8B on busy pages.
- **Index-Translate 2B, manga fine-tune** is about as good as PLaMo 2B (today's 8 GB pick) and much faster.

Check them on whole chapters, then add them to the model list. Whether they also become defaults depends on what the whole chapters show.

## 2. Is it doable?

Yes. Both run in Ollama, and Index-Translate 9B already answers the app's page request (JSON) with no code change. The manga 2B translates line by line in its own prompt, like PLaMo, so it needs a small prompt of its own.

## 3. What's already true

| Claim | Status |
|---|---|
| Mistakes against the official English | ✅ `benchmarks/translate.md`, "Koharu, and new models": Index-Translate 9B ~2–3 / ~0–1 / ~2–3 (Shachou / Dragon Tofu / Soul Anomaly), PLaMo 8B 4 / 2 / 2, TranslateGemma 12B 4 / 3 / 3; manga 2B ~5–6 / ~2–3 / ~5 |
| Speed, RX 6700 XT | ✅ Index-Translate 9B 10–44 s a page, PLaMo 8B 3–8 s, manga 2B 0.4–4 s |
| Size | ✅ 6.4 GB and 1.3 GB on disk |
| Licences | ⚠️ Both are listed as Apache-2.0 on their pages; read the actual licence files (and the base model's) before adding them, since Panelyze is released free on GitHub |
| Both still in this PC's Ollama | ✅ Kept after spec 1's clean-up, for this spec |
| Gemma 4 E2B | ❌ Measured too: the most mistakes of all; not worth adding |

## 4. Recommended approach + alternatives

1. **Whole chapters:** translate the three Japanese test chapters (Shachou ch. 3, Dragon Tofu, Soul Anomaly ch. 1) in full with each model, plus PLaMo 8B and PLaMo 2B as the baseline, and count the mistakes the same way.
2. **If Index-Translate 9B still wins clearly:** add it to `OLLAMA_MODELS` as the Japanese → English pick of a new **Automatic (best quality)**, for 16 GB and more. Plain **Automatic** keeps PLaMo 8B, because it's much faster.
3. **If the manga 2B is as good as PLaMo 2B:** it replaces PLaMo 2B as the 8 GB and **Automatic (fast)** pick for Japanese → English.
4. Index-Translate 9B also does other pairs (Spanish → English ~1–2 mistakes): check whether it should be offered for them too.

| Alternative | Why not |
|---|---|
| Make Index-Translate 9B the plain Automatic | Busy pages take 33–44 s; most people notice speed first |
| Translate a whole chapter as one conversation, like Koharu | A bigger change to how Translate works; maybe later |

## 5. Files to change

| File | Change |
|---|---|
| `translate.py` | The two models in `OLLAMA_MODELS` (size, RAM group, pairs, `default_for`); the manga 2B's line-by-line prompt |
| `gui_classes/SettingsTranslate.py` | "Automatic (best quality)" in the model dropdown, if added |
| `default_settings.py` | Only if a new Automatic choice is saved |
| `README.md`, `DEVELOPING.md` | The model list and what Automatic picks |
| `benchmarks/translate.md` | The whole-chapter results |
| Tests | The new choices and picks |

## 6. Steps

- [ ] Read both models' licence files (and their base models').
- [ ] Whole-chapter runs on the three test chapters, one Ollama model at a time; count mistakes; write them up.
- [ ] Decide with the user: which models, and which Automatic picks them.
- [ ] Add them to the model list and the picks; tests; docs.

## 7. How to test

| Check | Pass |
|---|---|
| Whole chapters | The new pick makes clearly fewer mistakes (9B) or no more (2B) than the model it replaces |
| Speed | Known per page and per chapter, written in the benchmarks |
| App | Picking each model translates a chapter; the RAM groups and downloads show them right |

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Small (code), Medium (the chapter runs) |
| Value | Medium–High: fewer mistakes for the main use (Japanese → English) |
| Risk | A model that wins on 3–4 pages may not on a whole chapter; the 9B's speed |
| Open questions | A third Automatic choice, or only an option in the list? |

## 9. Sources

- Spec 1 session, 2026-11-27: `benchmarks/translate.md` ("Koharu, and new models"), runs in `~/Documents/Panelyze/01-translate-japanese-pages/benchmarks/new-translators/`
- [Koharu](https://github.com/koharu-rs/koharu); [the manga 2B](https://huggingface.co/fumetodev/Index-Translate-2B-JP-Manga-Finetune-v1-GGUF)
