# 57 — API keys in the system's password store, and signed apps

Written 2026-12-09. Small (part A) and small-but-paid (part B). From the security review in `qa-draft/Panelyze_QA_full.md` (2.5).

## 1. Summary
The two security gaps found on 2026-12-09:
- **A. API keys** (Gemini, OpenAI, Anthropic, Azure) are saved in plain text in the app's settings file. Move them to the system's password store: the **Mac Keychain** and **Windows Credential Manager**, through the `keyring` package. The settings file keeps no key.
- **B. The apps are unsigned** (Mac: ad hoc, no Team ID; Windows: none), so macOS and Windows warn users and there's no way to tell the download is really Panelyze. Sign and notarize the Mac app, sign the Windows installer.

## 2. Is it doable?
- **A: yes.** `keyring` is one small package that uses each system's own store. About a day with tests.
- **B: yes, but it costs money and needs accounts:** Apple Developer Program $99/year (notarization is free); Windows through Microsoft's Artifact Signing (formerly Trusted Signing), Basic $9.99/month, if it accepts individuals (reports conflict; check). Per the user's memory notes, the release isn't soon, so B waits until a real release.

## 3. What's already true (checked 2026-12-09)
| Claim | Status |
|---|---|
| Keys are saved in `translate_api_keys` in the settings file (`panelyze/default_settings.py`), typed in `panelyze/gui_classes/SettingsTranslate.py`; `get_api_key` in `panelyze/translate.py` reads the saved key or an environment variable | ✅ |
| The Mac app is signed ad hoc (`codesign --force --deep --sign -` in `build_mac_app.sh`) | ✅ (spec 19: "ad hoc, no Team ID") |
| The Windows installer isn't signed (`build_windows_app.ps1`, Inno Setup) | ✅ |
| `keyring` isn't in `requirements.txt` | ✅ new package (the shared venv: install on purpose, add to both requirement files) |
| Apple: $99/year; Windows Artifact Signing Basic $9.99/month | ⚠️ From the providers' pages via search; recheck before paying |

## 4. Recommended approach
**A (do now):**
- Save and read keys with `keyring` (service name `Panelyze`, one entry per provider). `get_api_key` reads the store first, then the environment variable.
- **Move old keys once:** at startup, any key still in the settings file is written to the store and removed from the file.
- If the store can't be used (rare: a locked keychain), say so in Settings and keep the key in memory for this run only, never in the file.
- Make sure no log line prints a key (search the code; add a test).

**B timing (decided 2026-12-09): not for 0.1.0; sign at the public launch.** Apple's $99 year starts on payment, so pay when strangers start downloading and updates are most likely. Testers get unsigned builds with the two "Open Anyway" / "Run anyway" steps. Launch order:
1. Spec 55 (rebuild and hand-test the Mac app).
2. A few testers on unsigned builds; fix what they find.
3. LICENSE (spec 45 A), README and demo video (spec 54), landing page (spec 58 A).
4. Then: Apple membership, Windows signing for the release month, sign and notarize, publish.

Signed and notarized (timestamped) apps keep working after the memberships end; only new versions need an active one. Windows signing is month-to-month (about $10 a release); Apple is a full year ($99), so batch Mac updates within it.

**B (with the real release):** Developer ID signing + `notarytool` + `stapler` in `build_mac_app.sh`; sign `Panelyze-Setup.exe` with Artifact Signing in `build_windows_app.ps1`. Update the README's "Open Anyway" / SmartScreen steps.

## 5. Files to change
| File | Change |
|---|---|
| `panelyze/translate.py` | `get_api_key` reads the store; new `save_api_key` / `delete_api_key` |
| `panelyze/gui_classes/SettingsTranslate.py` | Save through `save_api_key`; the field shows the key is saved, not the key |
| `panelyze/default_settings.py` | Move old keys out of the file once |
| `requirements.txt`, `requirements-lock.txt` | `keyring` |
| `build_mac_app.sh` (PyInstaller) | `keyring`'s macOS backend collected; self-test check that it loads |
| `tests/test_api_keys.py` (new) | Fake store: save, read, delete, move from the file, never logged |
| B: `build_mac_app.sh`, `build_windows_app.ps1`, `README.md` | Signing and notarization |

## 6. Steps
- [ ] 1. Add `keyring` (on purpose, to the shared venv and both requirement files).
- [ ] 2. Save, read and delete keys through the store; move old keys out of the settings file.
- [ ] 3. Check no log prints a key.
- [ ] 4. Tests; self-test check in the packaged app; try it in the built Mac app and on the Windows PC.
- [ ] 5. Review subagent, fix, tests.
- [ ] 6. (B, later, with the release) Apple Developer account, signing and notarization; Windows signing; README.

## 7. How to test
- Type a key, restart: it still works, and `grep` finds no key in the settings file. Keychain Access (Mac) / Credential Manager (Windows) shows a "Panelyze" entry.
- An old settings file with a key: after the first start, the key is in the store and gone from the file.
- B: a downloaded, signed app opens with no "unidentified developer" warning (`spctl -a -vv`), and the installer shows a publisher in SmartScreen.

## 8. Size, risks, open questions
- **A:** small. Risk: `keyring` in the packaged app needs its backend bundled (the self-test catches it).
- **B:** costs $99/year plus about $10/month; Windows individual eligibility unclear; new Apple accounts sometimes wait days.
- Open: should Azure's text-to-speech key move too? (Yes, same store, same code.)

## 9. Sources
- [keyring (PyPI)](https://pypi.org/project/keyring/)
- [Artifact Signing pricing (Microsoft)](https://azure.microsoft.com/en-us/pricing/details/artifact-signing/)
- [Trusted Signing open to individual developers (Microsoft, 2024)](https://techcommunity.microsoft.com/blog/microsoftsecurityandcompliance/-/4273554)
- Spec 19 (Apple fee and notarization, with its sources)
