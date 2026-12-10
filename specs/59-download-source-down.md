# 59 — When a download source is down, moved or gone

Written 2026-12-09, after comix.to went down that day. Small–medium. Planning only.

## 1. Summary
Panelyze downloads from several sources: MangaDex, comix.to, the Internet Archive and any web page's images. Any of them can stop working: down for a while, changed pages, a new address, or gone for good. On 2026-12-09 comix.to went down from about 04:00 UTC (about 430 outage reports in a day on one status tracker); users said it was moving to a new domain (comix.li). No legal takedown was confirmed.

Two parts:
- **A. Every source fails clearly (all sources).** When a site doesn't answer or answers with something unexpected, the app retries briefly, then stops with a plain message saying it's the site, not the user. It never hangs or crashes, and finished chapters are kept (spec 03).
- **B. Decide what comix.to is in the public release.** Its address is fixed in the code (`COMIX_SOURCE = "comix.to"`, `panelyze/download_from_comix.py`), so a domain change breaks it.

## 2. Is it doable?
Yes. A is mostly error handling and messages, plus tests that simulate a site being down. B is a decision, then either a removal or a small change.

## 3. What's already true (checked 2026-12-09)
| Claim | Status |
|---|---|
| comix.to is recognized by its exact host: `hostname in ("comix.to", "www.comix.to")` (`download_from_comix.py:49`) | ✅ so comix.li isn't recognized |
| comix.to's code is a copy of comix-downloader (`comix_downloader/`, its own LICENSE), and it drives a hidden browser to pass the site's bot check | ✅ |
| comix.to appears in `default_settings.py`, `utils.py`, `run_mangadex.py`, `self_test.py`, and the views `AppSettingsView`, `MangaDexDownloaderView`, `PipelineView`, `ProgressPanel`, `SettingHelp` | ✅ (to touch if it's removed or hidden) |
| MangaDex, the Internet Archive and web page downloads set timeouts (10 s for MangaDex's API; `TIMEOUT_SECONDS` elsewhere) | ✅ what the user sees when they hit them isn't checked yet |
| Stopped or failed series keep their finished chapters, and running again carries on (spec 03) | ✅ |
| The user keeps comix.to out of interviews: an unlicensed site, a legal gray area | ✅ (`Panelyze interview prep` docs) |

## 4. Recommended approach
**A. Clear failures, every source**
- One shared helper for "the site didn't answer" (timeout, connection refused, DNS failure, 5xx): retry 2–3 times with short waits, then raise a source-specific message, e.g. *"MangaDex isn't responding right now. It may be down; try again later."*
- "The site answered, but not as expected" (missing fields, a changed page, an error page): *"Couldn't read this comix.to page; the site may have changed."*, with the details in the log for a bug report.
- A link whose site isn't supported keeps its own message (check it exists and is clear).
- Shown in the Status panel like other errors; the job stops cleanly, and Stop/resume works as today.

**B. comix.to in the public release: the user decides**
1. **Remove it** (recommended in chat): the code, the setting, `comix_downloader/`, the README mention. Reasons: a public repo that downloads from unlicensed sites is a common DMCA target (a notice can take the whole repo down); it contradicts "I don't promote these sites"; and it breaks whenever the site moves.
2. **Hide it** for the release (the code stays, unreachable), with a note in spec 17 that it's out of date.
3. **Keep it as is**, accepting that it fails (with A's clear message) whenever the site moves.

Out of scope: automatically following a site to new addresses, or a setting for swapping its domain. Sites like this change domains to stay ahead of takedowns, and this spec won't build a way around that.

## 5. Files to change
| File | Change |
|---|---|
| `panelyze/utils.py` (or a new small module) | The shared "site didn't answer" retry and message |
| `panelyze/download_from_mangadex.py`, `download_from_internet_archive.py`, `download_pages_from_url.py`, `download_from_comix.py` | Use it; source-specific messages |
| B, if removed or hidden: the files in section 3 | Remove or hide comix.to |
| `tests/test_download_sources.py` (new) | Fake sites: no answer, timeouts, 500, an unexpected page; finished chapters kept |
| `README.md` | Only if comix.to is removed or hidden |

## 6. Steps
- [ ] 1. The user decides B (remove, hide or keep).
- [ ] 2. A: the shared retry and messages; each source uses them.
- [ ] 3. Tests with fake failing sites; check by hand by pointing a download at an address that doesn't answer.
- [ ] 4. B as decided.
- [ ] 5. Fast tests, review subagent.

## 7. How to test
- Unit: each source with a fake that times out, refuses, returns 500 or returns an unexpected page: the right message, no hang, finished chapters kept.
- By hand: a MangaDex download with the network off part-way; then on again and run again: it carries on.
- If comix.to stays: a comix.to link while the site is down shows the clear message.

## 8. Size, risks, open questions
- **Size:** A small–medium; B small once decided.
- **Risk:** retrying too long feels like a hang; keep the total wait short (under ~30 s) and show "retrying…" in the Status panel.
- **Open:** B's decision. Spec 55 (the pre-0.1.0 checks) refers here for comix.to.

## 9. Sources
- [Is Comix.to down? (Entireweb status)](https://www.entireweb.com/status/comix)
- [Comix.to status (isitdownorjustme)](https://isitdownorjustme.net/status/comix-to/)
- [User post: "Comix got taken down" (X)](https://x.com/Beawaryi/status/2130515851975811268)
- [User post on the new domain (X)](https://x.com/Thoratgoat/status/2130534461314093339)
- Spec 17 (more sources), spec 03 (resume).
