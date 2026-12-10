# 37. Better, more expressive voices

Related: [#38 character sheets](38-character-sheets.md), [#36 better text reading](36-better-text-reading.md)

New item, not on the roadmap yet. **Draft from the user's ideas (2026-11-22), not researched yet**: written from what's already known, to be checked and researched before building.

## 1. Summary

The voice-over is basic: one voice reads every line in the same tone. For videos people would watch (e.g. a chapter read out loud on YouTube), it should sound more like a performance: emotions, shouting and whispering, a narrator for captions, and different voices for different characters.

## 2. Is it doable?

Yes, in steps. Some of it works with today's engines; the bigger jumps need a newer voice engine. Reading emotion from the character's face is the most uncertain part and needs a test first.

## 3. What's already true

| Claim | Status |
|---|---|
| Engines | ✅ Edge (free, no key, plain voice only) and Azure (needs a key) |
| Emotions | ✅ Azure only: "Speaking style" → "Auto (emotion of each line)" uses an emotion model (`EmotionAnalyzer.py`, distilroberta, about 330 MB) to pick e.g. cheerful or sad for each line |
| Edge emotions | ❌ Edge voices can't change style. Changing only speed and pitch per emotion was offered in spec 17 and turned down for now. |
| Who says each line | ✅ Magi v2 (full model) links each bubble to a character, and groups the same character across a chapter (without names) |

## 4. Ideas + options (to research)

| Idea | How |
|---|---|
| A different voice per character | Magi's character groups give a consistent voice per character in a chapter, even without names. With spec 38, the same voice across chapters. |
| Narrator voice for captions | Captions (boxes, not bubbles) read by a narrator voice |
| Shouting and whispering | From the text (ALL CAPS, "!!!", "...") and, later, the bubble's shape or font size |
| Emotion from the text | Today's emotion model for every engine that supports styles; or engines that take a direction like "say it angrily" |
| **Emotion from the character's face** | Manga shows emotion in the drawing: an angry face, sweat drops, shaking lines, a big open mouth. Magi finds the speaker's box (full model), so the face can be cropped and given to an image emotion model, or to a vision LLM ("is this character angry, scared, happy?"). Then combine it with the text's emotion: an angry face with "I'm fine." should sound angry, not calm. Needs a test on manga faces: models trained on photos may not read drawn faces well. |
| Sound effects | Skip them (today they're mostly skipped, since only dialogue is read), or play real sound effects |
| More natural timing | Short pauses between speakers; a little longer between panels |

### Azure settings that are hard to get right (the user, 2026-11-24)

| Idea | What's true today | How (to check) |
|---|---|---|
| **Region as a dropdown** | A free text field, "Azure Region (e.g. eastus)". A wrong one gives Azure's "Authentication error (401)" only when a video is made (the user hit it on the Windows PC) | Azure has no list of Speech regions that works without logging in to Azure, so: a fixed list from Microsoft's "Speech service regions" page (about 30, shown by name, e.g. "East US (eastus)"), with "Other..." for a new one. Update it now and then |
| **Check the key and region in Settings** | Nothing checks them until a video is made | A "Check" button (or a check when either changes): ask Azure for its voice list with them (what `get_azure_voice_styles` already does) and say "Works" or what's wrong ("The key or the region is wrong") |
| **Azure's own voice list** | Both engines' voice dropdowns are filled from Edge's voice list (`edge_tts.list_voices`, about 300 voices). Azure has more (e.g. its newer HD and multilingual voices) that can't be picked today | With Azure picked and a working key and region, fill the voice dropdowns from Azure's voice list instead (the same call as the style list below); Edge keeps its own list |
| **Only the styles the chosen voice has** | The "Voice Style" dropdown lists every style. A style the voice doesn't have is quietly dropped (normal voice): `get_azure_voice_style` | Once the key and region work, get the chosen voice's styles from Azure (its voice list has `style_list` for each voice, e.g. en-GB-SoniaNeural) and list only those, plus "None" and "Auto". When the voice changes and the saved style isn't one of its styles, pick "None". A voice with no styles: say so, and hide "Auto" and the strength slider |

### Found by the user while testing (2026-11-24, Windows PC, Shachou ch. 3, Azure)

| Problem | What's true today | Idea |
|---|---|---|
| **No pause between two separate speech bubbles of the same character.** "Then how about greetings?" and "Let's aim to change basic social greetings, everyone." are two bubbles, but they're read as one fast sentence | One panel's lines are joined with a space into one piece of text (`TextToSpeech.generate_audio`), so there's no gap. The only pause setting, "azure_break_time_between_text" (Azure only, 0 by default), puts the same pause between every line | A short pause (about 0.3–0.5 s) between separate bubbles by default, for Edge too (silence between the pieces, as `generate_audio_with_breaks` already does), and a little longer between speakers and panels (the row above) |
| **"Auto" emotion picks the wrong emotion, or none.** "Your report is late!" and "Don't give me that 'it's early morning' nonsense!" are a scolding, but were read in the normal voice | The emotion model's picks (checked 2026-11-24): "Your report is late!" → **sadness, 31% sure**; the scolding → **anger, 43%**. Both are under `MIN_EMOTION_CONFIDENCE` (50%), so both get the normal voice. It reads each line alone, without the line before it or the picture | Measure first: a test set of ~50 lines with the right emotion written by hand (these two included). Then try: reading the bubble's lines together (context), a lower confidence bar, a bigger or better text emotion model, a vision LLM given the panel, and the face idea above. Keep what's right clearly more often. Also log the style each line got, so wrong picks are easy to spot |

**Voice engines to compare** (from what's known):

| Engine | Notes |
|---|---|
| Azure (today) | Many styles, needs a key |
| OpenAI TTS (e.g. gpt-4o-mini-tts) | Takes directions ("whisper, scared"), paid |
| ElevenLabs | Very expressive, paid |
| Google Gemini TTS | Takes style directions, paid or free tier |
| Kokoro | Free, local, small and fast, good quality, little emotion control |
| XTTS-v2 / F5-TTS / StyleTTS2 | Free, local, can copy a voice from a short sample (so each character can have its own voice); slower |
| Bark | Free, local, can laugh or sigh; slow and less reliable |
| Piper | Free, local, very fast, plain |

**Found online in spec 1 (2026-11-27, not run yet):**
- **Chatterbox** (MIT, 23 languages, emotion control): the clearest free, local fit.
- **IndexTTS-2.5**: stronger in Japanese and Spanish, with emotion, but its licence limits commercial use (Panelyze is free, so check it).
- **Emotion of a line in other languages:** [multilingual-emotions-small](https://huggingface.co/Horizon-Labs/multilingual-emotions-small) (Apache-2.0, 141M, 36 languages including Japanese and Spanish, 28 emotions). Today's model (`EmotionAnalyzer.py`) is English-only and states no licence. This one matters once videos are made from translated pages (spec 1).
- **Magiv3** (Magi's authors, 2025) groups characters and links speech-bubble tails better than Magi v2, for a voice per character, but it's about 10 times slower (2 s a page on the RX 6700 XT) and needs its own transformers version. Test its quality first.

## 5. Files to change

| File | Change |
|---|---|
| `TextToSpeech.py` | A new engine; voice per character; narrator voice; emotion/style per line |
| `VideoCreatorFromImages.py` | Pass who says each line (from Magi) to the voice |
| `gui_classes/TextToSpeechAzure.py` (Images to Video settings) | Engine, voices per character, narrator; region dropdown, key/region check, the voice's own styles |
| `requirements.txt` + lock | The chosen engine (shared venv: install on purpose) |

## 6. Steps

- [ ] Pick 2–3 engines and make the same 30 seconds of a chapter with each; the user listens and picks.
- [ ] A voice per character (Magi's groups) with the picked engine.
- [ ] Narrator for captions; shouting and whispering.
- [ ] Emotion from the face: on ~50 lines with an obvious emotion, compare the text's emotion, the face's emotion and both together; keep it only if it's right clearly more often.
- [ ] Azure settings: region dropdown, a "Check" for the key and region, Azure's own voice list, and only the chosen voice's styles in "Voice Style" (with a valid default when the voice changes).
- [ ] A short pause between separate bubbles (Edge and Azure), longer between speakers and panels; check on Shachou ch. 3's "Then how about greetings?" panel.
- [ ] "Auto" emotion: the ~50-line test set (with "Your report is late!" and the scolding after it); compare the current model, context (the bubble's lines together), a lower bar, other models; log each line's style.

## 7. How to test

| Check | Pass |
|---|---|
| The user's listening test | The picked engine sounds clearly better than Edge |
| Characters | The same character keeps the same voice through a chapter |
| Cost | Known per chapter for paid engines |

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | Medium–Large |
| Value | High for videos people would watch |
| Risk | Paid engines cost money per chapter; local ones can be slow and large |
| Open questions | Free and local only, or paid options too? How much emotion is too much? Can a model read emotion from drawn faces well enough? |

## 8b. The user's thoughts (2026-12-09)

From interview prep, in the user's words, not researched yet:
- **Why:** the long-term goal is close to making an anime from a manga, one to one (see spec 44), and an anime has voices.
- **Needs spec 38 first:** a consistent voice per character needs knowing who speaks, on every page.
- **A profile per character, not just a name:** age, gender and personality decide the voice (an older woman shouldn't get a child's voice); the profile could also guide how each line is read (Luffy: loud, reckless, a typical shonen hero).
- **Only key characters get their own voice:** main, side and supporting characters. Unnamed background characters use a default voice.
- **A pool of about 20–30 voices is enough:** sharing is normal even in anime dubs (in Dragon Ball Z's English dub, one actor voices both Piccolo and Vegeta). Different delivery matters more than a unique voice.
- **Engines:** ElevenLabs looks most capable for character voices (to research, with its cost).
- **Size guess:** 25–60 hours of experiments. Experimental, results will vary.

## 9. Sources

- The user's ideas, 2026-11-22; what the app does today (`TextToSpeech.py`, `EmotionAnalyzer.py`)
