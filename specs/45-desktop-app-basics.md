# Spec 45: Desktop app basics

Written 2026-11-24 on the Windows PC, from the spec 10 session. Planning only: no app code was changed. It came from the user asking what most desktop apps have that Panelyze doesn't (it's the user's first desktop app; they mostly build websites). The user said it's too much to build and test now, so it's one spec for later. Part A is best done with or right after the first release (spec 40); part B can wait.

## 1. Summary
Spec 10 added the first basics: a log of each run with Settings → Open Current Log / Open Logs Folder, Report a Problem (GitHub issues), and an About section with "Panelyze 1.0.0" and View on GitHub. This spec adds the rest of what people expect from a desktop app:

| Part | What | Why |
|---|---|---|
| A1 | **A `LICENSE` file (MIT)** | The README says MIT and About says "open source", but there's no license file, so legally the code is "all rights reserved" and GitHub shows "No license" |
| A2 | **"A new version is available"** | A website updates itself; a desktop app doesn't. Without this, people stay on 1.0.0 forever and never get fixes |
| A3 | **Ask before closing while a job runs** | Closing the window in the middle of a download, upscale or video loses the work with no warning |
| A4 | **Remember the window's size and place** | It always opens at the default size; most apps reopen where they were |
| B1 | **A notification when a long job finishes** | Upscales and videos take minutes, and people switch to another app meanwhile |
| B2 | **Drag and drop** files or folders onto a tab | The usual way to give a desktop app files |

Already planned elsewhere (not repeated here): code signing (paid, "later" in specs 19 and 32), the app's folders and their sizes, with uninstall steps (spec 33), the Windows installer/zip (spec 32).

## 2. Is it doable?
**A: yes, small.** **B: probably, needs research first**: Flet (the app's GUI library) has no notifications and, as far as known, no dropping of files from Explorer/Finder in the pinned version.

## 3. What's already true (checked 2026-11-24 in the spec 10 worktree)

| What | Where | Note |
|---|---|---|
| Version | `APP_VERSION = "1.0.0"` in `default_settings.py` (spec 10) | Shown in Settings → About |
| Repo links | `REPO_URL`, `ISSUES_URL` in `gui_classes/AppSettingsView.py` (spec 10) | Buttons with `url=` open the browser |
| License | README "Distributed under the MIT License"; no `LICENSE` file at the top of the repo (only `comix_downloader/LICENSE`) | |
| Window size | `DEFAULT_WINDOW_WIDTH/HEIGHT`, `MIN_WINDOW_WIDTH/HEIGHT` set in `gui.py` on start | Nothing saved on close |
| Closing | No `prevent_close` or close handler anywhere | A running job just stops |
| A running job | `gui.is_job_running`, `running_job_name`, Cancel in each tab | The close warning can use these |
| Saved settings | `page.client_storage` (`DEFAULT_SETTINGS` in `default_settings.py`) | Window size can be saved the same way (not reset by Reset All Settings) |
| Notifications, drag and drop | None (`git grep` for `notification`, `on_drop`, `DragTarget`: nothing) | |

## 4. Recommended approach + rejected alternatives

| Option | Verdict | Why |
|---|---|---|
| A1: standard MIT text, "Copyright (c) 2026" and the user's name | ✅ | Matches the README; the AI models keep their own non-commercial licenses (already said in the README) |
| A2: on start, in the background, ask GitHub for the latest release (`https://api.github.com/repos/curlos/panelyze/releases/latest`, short timeout); if its tag is newer than `APP_VERSION`, show a small line with a "Download" button that opens the release page | ✅ | No account or key needed; any failure (offline, rate limit) is silent. Never blocks starting |
| A2: download and install the update by itself | ❌ | Much bigger (replacing a running app, unsigned apps, two systems). Opening the release page is enough |
| A2: a setting to turn the check off | ✅ | Some people don't want an app talking to the internet on start |
| A3: `page.window.prevent_close = True`; on the close event, close right away when nothing runs, otherwise ask "A job is running (…). Quit anyway? What's finished is kept." | ✅ | Uses `is_job_running` / `running_job_name` |
| A4: save width, height, left, top on close (and on resize/move, throttled); on start use them only if they still fit on a screen | ✅ | Must not open off-screen after a monitor is unplugged; fall back to the default size |
| B1: research: a small package (e.g. `plyer`, `desktop-notifier`) vs. each system's own tool (Mac `osascript`, Windows toast via PowerShell), plus the taskbar/Dock badge | Research | Only when the window isn't in front, and only for jobs that took more than about a minute |
| B2: research what Flet 0.25 (and newer) can do with files dropped from Explorer/Finder | Research | If Flet can't, it may wait for a Flet upgrade (spec 15) |
| Auto-start, tray icon, system menus | ❌ | Not needed for an app you open to do one job |

## 5. Files to change + existing functions to reuse

| File | Change | Size |
|---|---|---|
| `LICENSE` | New, MIT text | ~20 lines |
| `utils.py` or a new `updates.py` | `get_newer_version()`: the GitHub request, tag compare | ~30 lines |
| `gui.py` | Start the update check; close handler; save/restore the window | ~50 lines |
| `gui_classes/AppSettingsView.py` | About: "A new version is available" line; the update-check setting | ~20 lines |
| `default_settings.py` | `"check_for_updates": True` | ~1 line |
| `tests/` | Update check (fake responses: newer, same, offline), close with and without a job, window restore incl. off-screen | ~100 lines |
| `README.md` | License, updates, the close warning | ~5 lines |

Reuse: `APP_VERSION`, `REPO_URL`, `is_job_running`, `running_job_name`, `page.client_storage`, `requests` (already used for downloads), `Nord.button_style`.

## 6. Steps (todo)
- [ ] A1: add `LICENSE` (ask the user for the exact name)
- [ ] A2: update check + About line + setting; tests
- [ ] A3: close warning; tests
- [ ] A4: remember the window; tests
- [ ] By hand on the Mac and the Windows PC: an older `APP_VERSION` shows the notice; offline shows nothing; close during a job asks; reopen keeps the size and place; unplugging a monitor doesn't open it off-screen
- [ ] B1, B2: research first, then decide (they may become their own specs)

## 7. How to test it
- Fast tests (`python -m pytest`), with GitHub's answer faked.
- By hand: set `APP_VERSION` to `0.9.0` and start; turn off the network and start; start a long upscale and close the window (Cancel keeps it open, Quit closes); move and resize the window, close, reopen.

## 8. Size, value, risks, open questions

| | |
|---|---|
| Size | A: Small (~230 lines with tests). B: unknown until researched |
| Value | High for A2 (people get fixes) and A3 (no lost work); Medium for A4, B1, B2; A1 makes "open source" true |
| Risk: update check | Must never slow or break starting: background thread, short timeout, errors ignored |
| Risk: closing | A close handler that fails could make the window impossible to close: keep it minimal and tested |
| Open | Add the `LICENSE` now in spec 40 instead (it's 1 file)? Should the update check also say what's new (the release notes)? |

## 9. Sources
- Code in the spec 10 worktree, 2026-11-24: `gui.py`, `default_settings.py`, `gui_classes/AppSettingsView.py`, `README.md`
- Specs 15 (Flet upgrade), 19 and 32 (signing), 33 (app folders), 40 (first release)
- GitHub REST API: "Get the latest release" (`GET /repos/{owner}/{repo}/releases/latest`)
