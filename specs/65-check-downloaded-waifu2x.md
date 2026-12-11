# 65 — Check the downloaded waifu2x program

Written 2026-12-11. Tiny. From the security check during spec 57.

## 1. Summary
Panelyze downloads waifu2x (the "Standard" upscaler) from its GitHub releases the first time it's needed, and then runs it. Nothing checks that the program files are the ones that were tested. Pin a fingerprint (SHA-256) of each program file, and refuse and delete a download that doesn't match. Nothing changes in the app unless a download was swapped or damaged.

## 2. Is it doable?
Yes, about 15 lines of code and 20 of tests. Panelyze always downloads one fixed version (`WAIFU2X_VERSION = "20250915"`), so the files never change.

## 3. What's already true (checked 2026-12-11)
| Claim | Status |
|---|---|
| waifu2x is downloaded from a fixed GitHub release (`get_waifu2x_zip_url`, `panelyze/waifu2x.py`), over HTTPS | ✅ |
| Only the files Panelyze uses are taken out of the zip, usually straight from GitHub without the whole zip (`download_missing_waifu2x` → `save_used_files`), so there's no single zip to fingerprint | ✅ |
| Files can't be written outside the folder (`is_inside_folder` in `save_used_files`) | ✅ |
| The program files: `waifu2x-ncnn-vulkan.exe` and `vcomp140.dll` on Windows; `waifu2x-ncnn-vulkan` on a Mac. The rest are model folders (data, not run) and text files | ✅ Windows folder checked; Mac: check in the Mac zip |
| Nothing checks them | ✅ |
| **Ollama is already checked:** `is_signed_by_ollama` (`panelyze/ollama_setup.py`) refuses an installer (Windows) or app (Mac) not signed by Ollama Inc., with tests in `tests/test_ollama_setup.py` | ✅ nothing to do (the Mac check hasn't been tried on a Mac yet: spec 55) |

The Windows files on this PC (`%LOCALAPPDATA%\Panelyze\waifu2x`, 2026-12-11) have these fingerprints. Check them against the files in the GitHub zip before pinning them:
- `waifu2x-ncnn-vulkan.exe`: `7ef2efc4c54e1a963046b3a9b0aee6bca5b1487a7c907373035a10f4187a733d`
- `vcomp140.dll`: `55aba23cdcd6484fbb06f4155b8ca75adfce7a881f10afd0c49457165e677164`

## 4. Recommended approach
- In `panelyze/waifu2x.py`: `WAIFU2X_FINGERPRINTS = {"windows": {...}, "macos": {...}}`, the SHA-256 of each program file, from the release zips.
- After the files are saved (in the `.tmp` folder, before it's renamed into place), check each program file's SHA-256. A mismatch: delete the `.tmp` folder and stop with a clear error ("The downloaded waifu2x isn't the one Panelyze was tested with, so it wasn't used. Try again later."). It's then downloaded again next time.
- Linux (only from source): no fingerprints; skipped, as now.
- Changing `WAIFU2X_VERSION` means new fingerprints: a test makes sure both systems have them.

## 5. Files to change
| File | Change |
|---|---|
| `panelyze/waifu2x.py` | The fingerprints, and the check after the download |
| `tests/test_waifu2x.py` (or where waifu2x's download is tested) | Right files accepted; a changed file refused and its folder deleted; every system has fingerprints |

## 6. Steps
- [ ] 1. Download both release zips once; take the program files' SHA-256 (the Windows ones should match §3).
- [ ] 2. The fingerprints and the check.
- [ ] 3. Tests.
- [ ] 4. Review subagent, fix, tests.

## 7. How to test
- Delete `%LOCALAPPDATA%\Panelyze\waifu2x` (Mac: `~/Library/Application Support/Panelyze/waifu2x`), upscale with Standard: waifu2x downloads and works.
- The fast tests cover a swapped file.

## 8. Size, risks, open questions
- **Size:** tiny.
- **Risk:** wrong fingerprints would block waifu2x for everyone. The download test (step 7) catches it on each system before release.

## 9. Sources
- `panelyze/waifu2x.py`, `panelyze/ollama_setup.py`
- [waifu2x-ncnn-vulkan releases](https://github.com/nihui/waifu2x-ncnn-vulkan/releases)
