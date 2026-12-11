# 57 — API keys in the system's password store

Written 2026-12-09, reviewed and rewritten 2026-12-10. Small. From the 2026-12-09 security review (2.5). Signing the apps, the second half of that review item, is now its own spec, **62 (signed apps)**, for the public launch.

## 1. Summary
The API keys (Gemini, OpenAI, Anthropic for translating, and Azure for the voice) are saved in plain text in the app's settings file, and a failed Gemini request writes the Gemini key into the log file. Move the keys to the system's password store, the **Mac Keychain** and **Windows Credential Manager**, through the `keyring` package, and stop the log leak. The settings file and the log keep no key. Nothing looks different in the app: the key fields stay as they are.

Why: a key works like a card number for a paid service. A plain file is read by anything that looks for it (information-stealing malware searches for these files), it's copied into backups and synced folders, and a log file with a key in it gets sent along with bug reports.

## 2. Is it doable?
Yes. `keyring` is one small package that uses each system's own store. About half a day with tests, plus a build and a quick hand test on each system.

## 3. What's already true (checked 2026-12-10)
| Claim | Status |
|---|---|
| Translation keys are saved in `translate_api_keys` (`panelyze/default_settings.py:164`), typed in `panelyze/gui_classes/SettingsTranslate.py` (field at 65-77, `save_api_key` at 405, re-read at 342 and 426) | ✅ |
| `get_api_key(engine, saved_key)` (`panelyze/translate.py:1237`) returns the saved key, else the `.env` variable named in `API_KEY_NAMES` (`translate.py:276`). Also called by `TranslateView.get_translate_settings` (`TranslateView.py:66`), benchmark scripts (`run_translate.py`, `run_cloud.py` with `""`) and tests | ✅ |
| The Azure voice key is saved as `azure_subscription_key` (typed in `TextToSpeechAzure.py:86`, read in `TextToSpeech.generate_azure_audio_for_text`, `TextToSpeech.py:272`). It isn't in `DEFAULT_SETTINGS`, so "Reset All Settings" keeps it | ✅ |
| "Reset All Settings" (`gui.py:623`) keeps `translate_api_keys` through `SETTINGS_KEPT_ON_RESET` (`default_settings.py:230`); tested by `tests/test_gui.py::test_reset_keeps_every_api_key` | ✅ |
| **Gemini key leak:** `fetch_models` sends the key in the URL (`params={"key": ...}`, `translate.py:1265-1270`). When it fails, `requests`' error says "... for url: ...?key=AIza...". `check_cloud_key` raises `TranslatorUnavailable(...) from error`, and `JobView` writes `traceback.format_exc()` to the log file (`JobView.py:369, 386`), key included | ✅ found 2026-12-10 |
| The key field saves on every keystroke (`on_change`, `SettingsTranslate.py:74`) | ✅ |
| Both builds use PyInstaller through `flet build` (`build_mac_app.sh`, `build_windows_app.ps1`) and run `--self-test` (`panelyze/self_test.py`, `CHECKS` at 313) | ✅ |
| `keyring` isn't in `requirements.txt` or the venv | ✅ new package (shared venv: install on purpose, add to both requirement files) |

## 4. Recommended approach
- **One store entry per key**, service `Panelyze.<name>` (`Panelyze.Gemini`, `Panelyze.ChatGPT`, `Panelyze.Claude`, `Panelyze.Azure`), username `api_key`. Not one `Panelyze` service with several usernames: keyring's Windows backend fakes that by renaming entries to `user@service`, with known lookup bugs (keyring #664).
- **Pick the backend in code** (`keyring.backends.macOS.Keyring()` on a Mac, `keyring.backends.Windows.WinVaultKeyring()` on Windows, used directly by `api_keys.get_store`) instead of keyring's search through package entry points, which often finds nothing in a PyInstaller app (`NoKeyringError`, keyring #591).
- **A new `panelyze/api_keys.py`** (used by Translate, the voice settings and `gui.py`): `save_api_key(name, key)` (an empty key deletes the entry, and "not there" is fine), `read_saved_api_key(name)`, `remember_api_key(name, key)` and `save_typed_api_keys()`. In `translate.py`, `get_api_key(engine, given_key="")` keeps working for the benchmark scripts: the given key, else the store, else the `.env` variable. Azure reads `read_saved_api_key("azure")` directly (no `.env` variable, as before).
- **Read the store only when needed, once per run:** when a cloud translator or Azure is picked, or a job starts. Keep the result in memory. Ollama and Edge users (the defaults) never touch the store. This keeps Mac "Allow" pop-ups (see §8) rare.
- **Save when the field is left** (`on_blur`, plus `on_submit`), or when any job starts (`gui.try_to_start_job`, for a key whose field was never left), not on every keystroke: while typing, the key is only kept in memory (`remember_api_key`), so it's used at once. A key that didn't change isn't saved again. The field stays a masked password field, filled from the store.
- **Old keys are deleted, not moved** (decided 2026-12-10: the app isn't launched, so only the developer and maybe a tester have saved keys). At startup (`gui.py`, before `set_client_storage_default_values`), `translate_api_keys` and `azure_subscription_key` are removed from the settings file, so no plain-text copy stays behind. Keys are typed again once.
- **Remove `translate_api_keys` from `DEFAULT_SETTINGS`**, and remove `SETTINGS_KEPT_ON_RESET`: the keys aren't settings any more, so a reset can't touch them.
- **If the store can't be used** (rare: a locked keychain), a failed save says so under the key's field, and the key is used from memory for this run only, never written to the file. A failed read (e.g. "Deny" on a Mac) isn't kept, so it's asked again the next time the key is needed.
- **Fix the Gemini leak:** send the key as the `x-goog-api-key` header instead of `?key=`. Search for other places a key could be printed (`print`, error texts, `translate-info.json`, which already leaves it out).
- **Packaged apps:** `--collect-all=keyring` in both build scripts (plus `--collect-all=win32ctypes` on Windows). A new self-test check saves, reads and deletes a test entry (`Panelyze.SelfTest`).

## 5. Files to change
| File | Change |
|---|---|
| `panelyze/api_keys.py` (new) | Save, read and remember the keys |
| `panelyze/translate.py` | `get_api_key` reads the store; Gemini key in a header |
| `panelyze/gui_classes/SettingsTranslate.py` | Fill from the store, save on blur/submit |
| `panelyze/gui_classes/TextToSpeechAzure.py`, `panelyze/TextToSpeech.py` | The Azure key from the store, same way |
| `panelyze/gui_classes/TranslateView.py` | `get_api_key` without the settings file's keys |
| `gui.py` | Delete old keys from the settings file at startup; save typed keys when a job starts |
| `panelyze/default_settings.py` | No `translate_api_keys`; no `SETTINGS_KEPT_ON_RESET` |
| `panelyze/self_test.py` | Store check |
| `build_mac_app.sh`, `build_windows_app.ps1` | Collect `keyring` (and `win32ctypes` on Windows) |
| `requirements.txt`, `requirements-lock.txt` | `keyring` |
| `tests/test_api_keys.py` (new), `tests/conftest.py` (a fake store for every test), `tests/test_gui.py`, `tests/test_translate.py` | Fake store: save, read, delete, old keys deleted at startup, a failed save never reaches the settings, the key fields, reset keeps keys, a failed Gemini call logs no key |

## 6. Steps
- [x] 1. Add `keyring` (on purpose, to the shared venv and both requirement files).
- [x] 2. Save, read and delete keys through the store (translation and Azure); save on leaving the field.
- [x] 3. Delete old keys from the settings file at startup.
- [x] 4. Gemini key in a header; check no log or error prints a key.
- [x] 5. Tests; self-test check; build scripts.
- [ ] 6. Try it from source on Windows (the user). The built apps, the Mac above all, are tried in [spec 55](55-mac-app-check.md) §7.
- [x] 7. Review subagent, fix, tests.

## 7. How to test
- Type a Gemini key, close and reopen the app, and translate a page: it still works. The settings file no longer contains the key. Credential Manager (Windows) or Keychain Access (Mac) shows a "Panelyze.Gemini" entry. The same for the Azure voice key.
- An old settings file with keys: after the first start, they're gone from the file (typed again, they go to the store).
- A wrong Gemini key: the log file (Settings → full log) doesn't contain it.
- The built apps pass `--self-test`.

## 8. Size, risks, open questions
- **Size:** small. About 6 files plus a new test file, roughly 100-150 lines of code plus tests. Nothing visual, so no before/after pictures.
- **Mac "Allow" pop-ups (decided 2026-12-10: acceptable until launch).** The Keychain hands a key only to the app that saved it, recognized by its code signature. The unsigned (ad hoc) Mac app gets a new signature with every build, so after each new test build macOS asks "Panelyze wants to use your confidential information stored in your keychain", and "Always Allow" may not be offered. From source, macOS sees the venv's `python`: it asks once ("Always Allow" works), and again after a Python update. Windows never asks. Signing with a Developer ID (spec 62) ends the pop-ups for good; users of an old unsigned build see one last one.
- **The store in the packaged app:** a missing backend fails the self-test, so it's caught before release.
- **Old copies:** backups made before this version (e.g. Time Machine) still hold the old settings file with the key. Anyone worried should make a new key on the service's site.
- **Shared between worktrees:** like the settings, the store is shared by every worktree, `main` and the packaged app. Same as today.
- **Spec 56 (rented cloud GPU)** should save its keys the same way, with `save_api_key`.

## 8b. Also fixed here: yellow highlighted pages (2026-12-11)
Not about keys, but tiny, so fixed in this worktree at the user's request. With "Highlight Text Boxes" on, Images to Video redraws each page with matplotlib (`panelyze/DrawBoxCoords.py`), which draws a one-channel (black-and-white) image in its own colors, yellow for white and dark purple for black. Many manga scans are saved black and white, so only some videos came out yellow. The page is now drawn as a color image (`convert("RGB")`); test: `test_a_black_and_white_page_stays_black_and_white`.

![Highlighted text boxes on a black-and-white page (Dragon Ball ch. 93 p. 2 is in color: turned black and white here to test, like most manga scans): before, matplotlib drew it yellow and purple; after, it stays black and white. Color pages were never affected and stay in color.](../benchmarks/images/highlight-text-boxes/1-black-and-white-pages.webp)
*Highlighted text boxes on a black-and-white page (Dragon Ball ch. 93 p. 2 is in color: turned black and white here to test, like most manga scans): before, matplotlib drew it yellow and purple; after, it stays black and white. Color pages were never affected and stay in color.*

## 9. Sources
- [keyring (PyPI)](https://pypi.org/project/keyring/)
- [keyring #591: NoKeyringError in a PyInstaller app](https://github.com/jaraco/keyring/issues/591)
- [keyring #664: several usernames under one service on Windows](https://github.com/jaraco/keyring/issues/664); [keyring's Windows backend (`user@service` names)](https://sources.debian.org/src/python-keyring/25.7.0-1/keyring/backends/Windows.py)
- [PyInstaller's keyring hook](https://sources.debian.org/src/pyinstaller/6.18.0%2Bds-1/PyInstaller/hooks/hook-keyring.py)
- [Apple forums: keychain password asked again after each code update](https://developer.apple.com/forums/thread/734689)
- [Gemini API keys (the `x-goog-api-key` header)](https://ai.google.dev/gemini-api/docs/api-key)
