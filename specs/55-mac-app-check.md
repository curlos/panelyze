# 55 — Check both apps before 0.1.0

Written 2026-12-09, widened the same day from "Rebuild the Mac app and test it by hand". Small parts, all done right before the public 0.1.0. Follows [spec 32](32-windows-app.md) (the Windows app), whose packaging fixes never reached the Mac build.

Not in this spec (they have their own): the README and disclaimer ([54](54-simpler-readme-and-demo-video.md)), a LICENSE ([45](45-desktop-app-basics.md) part A), signing ([62](62-signed-apps.md)), a landing page ([58](58-website.md) part A).

## 1. Summary
Five small checks, so a stranger's first download works:
1. **Fix the Mac build.** `./build_mac_app.sh` on `main` builds an app that **fails its own self-test** (2 of 15 checks: Magi's panels and the Best upscaler): two packaging problems spec 32 fixed in `build_windows_app.ps1` but not in the Mac script. With the same two lines added, the app built and passed (2026-12-09).
2. **Hand-test the Mac app**, tab by tab, the way a user would (the self-test only checks that libraries load).
3. **Hand-test the Windows installer** the same way, on the PC.
4. **Make `main`'s fast tests pass:** 5 fail on the Mac today.
5. **Review the defaults** during the hand test. (comix.to, down since 2026-12-09, has its own spec: [59](59-download-source-down.md).)

## 2. Is it doable?
Yes. The build fix is two lines, already tried. The hand tests need no code. The failing tests are small. Bugs the hand tests find are fixed here if small, or written into their own spec.

## 3. What's already true (checked 2026-12-09)
**Mac build**
- ✅ `build_mac_app.sh` doesn't have `--collect-all=torchvision` or `--additional-hooks-dir=.../pyinstaller_hooks`; `build_windows_app.ps1` has both (its comment above the `flet pack` call explains them).
- ✅ **torchvision 0.29.2** names its compiled parts `_C_stable.so` and `image_stable.so`. PyInstaller's own torchvision hook only looks for `torchvision._C` and `torchvision.image` ("Hidden import not found" in the build log), so they're left out and the app fails with `operator torchvision::nms does not exist`. `--collect-binaries=torchvision` alone doesn't collect them; `--hidden-import` of both names does; `--collect-all=torchvision` (what Windows uses) does too.
- ✅ **transformers** lists the folder of `transformers/models/__init__.py` to find its models, which fails when its code is in PyInstaller's archive (`No such file or directory: .../transformers/models/__init__.pyc`). `pyinstaller_hooks/hook-transformers.py` collects it as plain `.py` files; its docstring says "Used by build_windows_app.ps1".
- ✅ PyInstaller wasn't in the shared venv; the build script installed `pyinstaller==6.11.1` on its own (build-only, not in `requirements.txt`).
- ✅ A working app was built from a temporary copy of the script with the two lines: `dist/Panelyze.app` (1.1 GB), `dist/Panelyze-macOS-AppleSilicon.zip` (480 MB), self-test passed.

**Fast tests on `main` (Mac, 2026-12-09): 5 failed, 1,353 passed, 3 skipped, in 3 min 22 s**
| Test | Cause seen |
|---|---|
| `test_gpu_detection.py::test_the_downloaded_torch_is_imported_and_the_apps_own_other_packages_kept` | Windows-only import (`msvcrt`) reached on the Mac |
| `test_gpu_detection.py::test_restart_starts_panelyze_again_the_same_way` | same family |
| `test_layout.py::test_on_windows_the_tabs_go_in_the_title_bar_with_panelyzes_own_window_buttons` | `AttributeError` while faking Windows |
| `test_ollama_setup.py::test_storages_button_starts_or_installs_and_can_be_cancelled` | `assert [] == ['gpu', 'gpu']` |
| `test_types.py::test_pyright_finds_no_type_errors` | pyright finds a type error |

Most look like tests that fake Windows on a Mac, and broke with spec 14's move into `panelyze/` (2026-12-08) or spec 32. To check on the PC too.

**Other**
- ⚠️ comix.to: the user's to-do list says its domain changed ("refactor comix.to to work with the new site domain"). Not checked here. It's an unlicensed site the user keeps out of interviews.
- ✅ Defaults live in `panelyze/default_settings.py` (e.g. `"sharpness": 2560`, which is 1440p; `"translate_engine": "ollama"`, the free local translator).

## 4. Recommended approach
1. Add the two lines to `build_mac_app.sh`, next to the other `--collect-all` lines, with a short comment pointing to the Windows script's explanation; update `hook-transformers.py`'s docstring to say both scripts use it.
2. Rebuild with the real script; the self-test must pass.
3. Fix the 5 failing tests (the tests, unless they show a real bug in the app). Run the fast tests on the Mac and on the PC.
4. comix.to: see [spec 59](59-download-source-down.md). It went down on 2026-12-09 (a domain change); what it is in the release is decided there.
5. The user's hand test on the Mac app, then on the Windows installer (section 7), reviewing the defaults on the way.

## 5. Files to change
| File | Change |
|---|---|
| `build_mac_app.sh` | `--collect-all=torchvision` and `"--pyinstaller-build-args=--additional-hooks-dir=$REPO_DIR/pyinstaller_hooks"` in the `flet pack` call |
| `pyinstaller_hooks/hook-transformers.py` | Docstring: used by both build scripts |
| `tests/test_gpu_detection.py`, `tests/test_layout.py`, `tests/test_ollama_setup.py`, and the type error pyright reports | Make them pass on both systems |
| `panelyze/download_from_comix.py` or the download view | Only if comix.to is broken: hide it for now |
| `panelyze/default_settings.py` | Only if the defaults review changes one |
| `DEVELOPING.md` | The fast tests' time: "about 45 seconds" is now about 3.5 minutes |

## 6. Steps
- [ ] 1. The two build lines and the hook's docstring.
- [ ] 2. Rebuild with `./build_mac_app.sh`; the self-test passes.
- [ ] 3. Fix the 5 failing fast tests; green on the Mac and the PC.
- [ ] 4. comix.to: done in [spec 59](59-download-source-down.md) (sources that are down or moved); the user decides there.
- [ ] 5. The user tests the Mac app by hand (section 7), reviewing the defaults.
- [ ] 6. Build the Windows installer on the PC (`build_windows_app.ps1`); the user tests it by hand the same way.
- [ ] 7. Each bug found: fixed here with a test, or its own spec if it's big.
- [ ] 8. Fast tests, review subagent.

## 7. How to test (by hand, in the built apps)
On the Mac open `dist/Panelyze.app`; on Windows install `dist\Panelyze-Setup.exe` (not from source). Go through each tab once with a short chapter (Dragon Ball ch. 93 from MangaDex, the default test chapter):
- **Starting:** one Panelyze icon (Dock or taskbar), the window opens, the version shows 0.1.0 (Finder's "Get Info", or the installer).
- **Download:** a MangaDex link, a few chapters; a comic file import; comix.to as decided in step 4.
- **Pages to Panels:** panels look right, nothing cut off; a "?" help dialog opens with its picture.
- **Translate:** a few Japanese pages with the local model (Ollama), and with a cloud key if there's one.
- **API keys in the password store ([spec 57](57-keys-in-password-store.md)):** the self-test's `check_api_key_store` passes. Type a Gemini key (and the Azure voice key), click away, quit and reopen: the keys are still there and work. They show as "Panelyze.Gemini" / "Panelyze.Azure" in Keychain Access (Mac) or Credential Manager → Windows Credentials, and the settings file has no key. On the Mac, an "Allow Panelyze to use your confidential information" pop-up is expected (unsigned build, see spec 57 §8): click Allow and note how often it asks. Windows is first tried from source in spec 57; the Mac is only tried here.
- **Upscale:** Standard and Best, at 1440p; Stop half-way, run again, and finished panels are skipped.
- **Images to Video:** a short video with a voice.
- **Pipeline:** one chapter end to end.
- **Settings → Storage:** folders and model sizes show; nothing is deleted by mistake. On Windows, the GPU PyTorch question appears (or not) as expected.
- **Defaults:** for each tab, would a new user be happy with what it does untouched? Note any to change.
- Output goes to `~/Documents/Panelyze` (Documents\Panelyze on Windows), and no Finder or Explorer windows open by themselves.

## 8. Size, risks, open questions
- **Size:** small parts; the hand tests take the most time (two machines).
- **Risk:** the two build scripts drift apart again. A comment in each, pointing to the other, is the simple guard. Running the Mac build in CI (spec 21) would catch it automatically; not part of this spec.
- **comix.to:** hiding it changes what the app offers; say so in the release notes if it's hidden.
- `specs/PROGRESS.md` is out of date (01, 14, 32, 49 and others are merged but not ticked); worth fixing separately.

## 9. Sources
- Build logs from 2026-12-09 (4 builds: the script as it is, `--collect-binaries=torchvision`, hidden imports, then the Windows lines).
- Fast test run on `main`, 2026-12-09 (Mac, `python -m pytest`).
- `build_windows_app.ps1` (spec 32), `pyinstaller_hooks/hook-transformers.py`, `panelyze/self_test.py`; the user's to-do list (comix.to, defaults, Mac and Windows tests).
