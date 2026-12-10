# 59 — When a download source is down, moved or gone

Written 2026-12-09, after comix.to went down that day. Updated 2026-12-10 after a review (what happened, what the code really has, the user's decisions). Small–medium.

## 1. Summary
Panelyze downloads from several sources: MangaDex, Comix (comix.to until 2026-12-09), the Internet Archive and any web page's images. Any of them can stop working: down for a while, changed pages, a new address, or gone for good.

What happened to Comix: around 2026-12-07 Webtoon filed a subpoena asking Cloudflare for the operators' details of 138 piracy sites, comix.to among them. On 2026-12-09 comix.to stopped serving chapters (about 430 outage reports in a day). Comix didn't shut down: it made comix.to a hub that lists its official domains (comix.li, comix.st, comix.ws, plus the hub site mycomix.info) and moved reading to them, a common way to stay ahead of takedowns. The same day, comix-downloader (which our `comix_downloader/` is copied from) fixed its code for the move (commit `23170f5`, closing its issue #35).

Three parts:
- **A. Every source fails clearly (all sources).** When a site doesn't answer or answers with something unexpected, the app retries briefly, then stops with a plain message saying it's the site, not the user. It never hangs or crashes, and finished chapters are kept (spec 03).
- **B. Comix works again (decided: keep it, take comix-downloader's fix).** Copy comix-downloader's domain change into our copy: one small module with the known domains, used everywhere the code used to write `comix.to`.
- **C. Comix is hidden in the app when it's down (decided).** A quick check in the background; if Comix doesn't answer, it isn't shown as a site you can paste from. No search for new addresses: when it moves again, the code's domain list is updated by hand, as in B.

## 2. Is it doable?
Yes. A is error handling and messages, plus tests that simulate a site being down. B is a copy of a small upstream change (about 20 lines in our copy, one new 36-line file). C is one background check and hiding one row and one word.

## 3. What's already true (checked 2026-12-10)
| Claim | Status |
|---|---|
| Comix links are recognized by their exact host: `hostname in ("comix.to", "www.comix.to")` (`panelyze/download_from_comix.py:49`) | ✅ so comix.li isn't recognized (it'd be downloaded as "any web page") |
| `comix.to` is written in 12 places in the copied code: `_WAF_CHALLENGE_URL` and 8 page URLs in `src/api/comix.py`, the cookie domain filter in `src/utils/comix_session.py`, the host check and `Referer` in `src/utils/session.py`, the `Web` link in `src/formats/cbz.py` | ✅ all changed by upstream `23170f5` |
| Upstream `23170f5` adds `src/utils/comix_domains.py`: `COMIX_DOMAINS = ("comix.to", "comix.li", "comix.st", "comix.ws")`, `COMIX_BASE_URL = "https://comix.li"`, `is_comix_host`, `is_comix_url`, `comix_referer`. It also changes `gui/` and `src/cli/app.py`, which we didn't copy | ✅ |
| Our copy has 11 Panelyze patches (`comix_downloader/README.md`), several in `src/api/comix.py`, so upstream's files can't just replace ours: the change is applied by hand | ✅ |
| `COMIX_SOURCE = "comix.to"` is the source label saved with each download (`download_info`) and compared to find chapters already in the library (`download_from_comix.py:286, 297`) | ✅ changing it would stop old downloads being recognized, so it stays |
| comix.to is mentioned in `default_settings.py`, `utils.py`, `run_mangadex.py`, `self_test.py`, the views `AppSettingsView`, `MangaDexDownloaderView`, `PipelineView`, `ProgressPanel`, `SettingHelp`, `SettingsMangaDexDownloader` (the `SOURCES` list with a link to https://comix.to, and `SOURCE_TITLES`), `README.md`, `benchmarks/scripts/durability_monitor.py`, `long_run.py`, and 7 test files | ✅ most are comments and help text that stay right ("comix.to" is still one of its domains) |
| Comix shows up as an option in two places: the row in `SOURCES` (shown before a link is pasted) and the link box's label "Enter a MangaDex, comix.to, Internet Archive or web page URL" (`MangaDexDownloaderView.py:307`, `PipelineView.py:401`) | ✅ these are what C hides |
| MangaDex's two API calls have a 10 s timeout (`download_from_mangadex.py:207, 215`). The chapter images are downloaded by the separate `mangadex_downloader` tool, run as its own program | ✅ A can wrap the API calls only; the tool's failure gets a clear message |
| The Internet Archive (`TIMEOUT_SECONDS = 60`) and web pages (`TIMEOUT_SECONDS = 30`) set timeouts | ✅ what the user sees when they hit them isn't checked yet |
| Stopped or failed series keep their finished chapters, and running again carries on (spec 03) | ✅ |
| The user keeps Comix out of interviews: an unlicensed site, a legal gray area | ✅ (`Panelyze interview prep` docs) |

## 4. Approach
**A. Clear failures, every source**
- One shared helper for "the site didn't answer" (timeout, connection refused, DNS failure, 5xx): retry 2–3 times with short waits, then raise a source-specific message, e.g. *"MangaDex isn't responding right now. It may be down; try again later."* Used by the Internet Archive and web pages. Not by MangaDex's two API calls: they only get the reading direction, and when they fail it's guessed from the images instead, so retrying would only add waits. While it retries, the Status panel says "<site> isn't answering, trying again...".
- MangaDex's images: when `mangadex_downloader` gets nothing, the message says the link may be wrong or MangaDex may be down (the tool's own errors are in the Log).
- Comix: the copied code already retries (`retry_count` 3); when it fails, the message says Comix isn't answering or has changed, with the details in the log.
- "The site answered, but not as expected": *"Couldn't read this Comix series page. Check the link; if it's right, the site may have changed (<the error>)."*
- Shown in the Status panel like other errors; the job stops cleanly, and Stop/resume works as today.

**B. Take comix-downloader's domain fix**
- Copy `src/utils/comix_domains.py` from upstream `23170f5` as is.
- Apply its changes to our `src/api/comix.py`, `src/formats/cbz.py`, `src/utils/comix_session.py`, `src/utils/session.py` by hand (each `https://comix.to` becomes `COMIX_BASE_URL`; the host checks use `is_comix_host`; the `Referer` uses `comix_referer`), keeping our patches. Not `gui/` or `src/cli/` (not copied).
- `panelyze/download_from_comix.py`: `is_comix_url` uses upstream's (every Comix domain is accepted, old comix.to links too); its messages say "Comix" and give a comix.li example.
- The name shown is "Comix": the `SOURCES` row (linking to `COMIX_BASE_URL`), the link box labels, the source `get_downloader` gives ("Downloading from Comix...", the sidebar title), messages and help text. `COMIX_SOURCE` stays `"comix.to"` (see section 3), and code comments are left alone.
- `comix_downloader/README.md`: note that upstream `23170f5`'s domain change was taken (in "Updating", or as patch 12).

**C. Hide Comix when it's down**
- One function, `check_comix()`: a single request (5 s timeout) to a title page on `COMIX_BASE_URL` (not the home page), following redirects. It returns one message for every problem, *"Comix isn't available right now, so it can't be downloaded from."*, or nothing when Comix is usable. Which problem it was is only written to the Log:
  - **Down:** no answer (DNS failure, refused, timeout) or a 5xx (Cloudflare's 521–523 and 530 mean the site behind it is down).
  - **Moved:** the page ends up on another site (on 2026-12-10, `comix.to/title/...` redirected to `comix.li/title/...`, and its home page to a "domain-move" page). The other site isn't named in the app or used: it may not be Comix's (the domain may have changed hands), and nobody may update Panelyze for it.
  - **Up:** anything else, including 403 and the bot-check page (Cloudflare's can be a 503 with `cf-mitigated: challenge`): that's Comix being alive and only refusing a plain request.
- Why not a plain "does it answer?" check: sites like this rarely go dark when they move, they redirect. On 2026-12-10 comix.to answered 200 while downloads from it failed.
- Run once in the background when the app starts. The answer is kept for the session.
- When there's a problem, the `SOURCES` row and "Comix" in the link box labels aren't shown. A Comix link that's pasted anyway is still recognized (never downloaded as "any web page") and stops at once with the message.
- Limits, said in the code: it can't tell a domain that shows someone else's page on its own address (seized or bought: it looks up; the download then stops with "Couldn't read this Comix series page", and nothing is saved), and it never looks for a new address. When Comix moves again, `COMIX_DOMAINS` and `COMIX_BASE_URL` are updated by hand (or from upstream again).

Out of scope: finding new addresses automatically (from the hub site or by trying domains). Also decided against (2026-12-10): falling back to comix.st or comix.ws when comix.li fails. A takedown usually hits every domain at once, it'd be one more patch to the copied code that can't be tested until it's needed, and a fallback domain could change hands too. If comix.li alone dies, `COMIX_BASE_URL` is a one-line change. Sites like this change domains to stay ahead of takedowns, and this spec won't build a way around that.

## 5. Files to change
| File | Change |
|---|---|
| `comix_downloader/src/utils/comix_domains.py` (new, from upstream) | The known domains and checks |
| `comix_downloader/src/api/comix.py`, `src/formats/cbz.py`, `src/utils/comix_session.py`, `src/utils/session.py` | Upstream's domain change |
| `comix_downloader/README.md` | Note the change taken from upstream |
| `panelyze/download_from_comix.py` | `is_comix_url` from upstream; "Comix" messages; `check_comix` (C) |
| `panelyze/gui_classes/SettingsMangaDexDownloader.py`, `MangaDexDownloaderView.py`, `PipelineView.py` | "Comix" row and labels; hidden when it's down |
| `panelyze/utils.py` (or a new small module) | A's shared retry and message |
| `panelyze/download_from_mangadex.py`, `download_from_internet_archive.py`, `download_pages_from_url.py` | Use it; source-specific messages |
| `panelyze/self_test.py` | Also checks that a comix.li link is recognized |
| `tests/test_download_from_comix.py` | comix.li/.st/.ws links recognized, others not; `check_comix` with fake answers (none, 530, a redirect to another site, 403, 200) |
| `tests/test_download_sources.py` (new) | Fake sites: no answer, timeouts, 500, an unexpected page; finished chapters kept |
| `README.md` | "comix.to" becomes "Comix" in the Download line and the credits |

## 6. Steps
- [x] 1. The user decides B: keep Comix and take comix-downloader's fix; plus C, hide it in the app when it's down (2026-12-10).
- [x] 2. B: copy upstream's domain change into `comix_downloader/`; `is_comix_url`, names and labels in Panelyze.
- [x] 3. C: `check_comix`, run at start, hide the row and label; a pasted Comix link while it's down stops with the message.
- [x] 4. A: the shared retry and messages; each source uses them.
- [x] 5. Tests with fake failing sites. Checked by hand on 2026-12-10: `check_comix` says up for comix.li, and not available for comix.to (redirected to comix.li) and for an address that doesn't exist; the copied code passes the bot check on comix.li and reads Slam Dunk's series page from an old comix.to link. The end-to-end test `test_a_comix_chapter` now downloads the same chapter from a comix.to and a comix.li link (`pytest -m e2e tests/test_e2e_links.py -k comix`), left for the user's test.
- [x] 6. Fast tests, review subagent.

## 7. How to test
- Unit: each source with a fake that times out, refuses, returns 500 or returns an unexpected page: the right message, no hang, finished chapters kept. Comix links on every domain recognized; `check_comix` for each fake answer.
- By hand: a comix.li series and chapter download (one short chapter). A comix.to link of the same series still works (same series code). With `COMIX_BASE_URL` pointed at an address that doesn't answer: the row and label are gone, and a pasted link gives the message.
- A MangaDex download with the network off part-way; then on again and run again: it carries on.

## 8. Size, risks, open questions
- **Size:** A small–medium; B small; C small.
- **Risk:** retrying too long feels like a hang; keep the total wait short (under ~30 s) and show "retrying…" in the Status panel. C's check runs in the background, so it never slows the app's start.
- **Risk:** Comix moves again. Then it's hidden (C) until the domain list is updated; that's accepted.
- **Risk (legal):** keeping Comix in a public repo is a DMCA target, more so now that Webtoon is going after the site. The user chose to keep it; spec 55 (the pre-0.1.0 checks) refers here for Comix.

## 9. Sources
- [Comix post: About "Webtoon targeting comix" (comix.li)](https://comix.li/community/post/12842)
- [Comix post: About .to, the new domains (comix.li)](https://comix.li/community/post/13382)
- [comix-downloader issue #35, "Comix changed domain"](https://github.com/Yui007/comix-downloader/issues/35) and [commit 23170f5](https://github.com/Yui007/comix-downloader/commit/23170f5d89ff347c9fa815c0beb1ead6033cae41)
- [User post on Webtoon's 138 sites (X)](https://x.com/saintlycrime/status/2129955096524116317)
- [Is Comix.to down? (Entireweb status)](https://www.entireweb.com/status/comix)
- [Comix.to status (isitdownorjustme)](https://isitdownorjustme.net/status/comix-to/)
- [User post: "Comix got taken down" (X)](https://x.com/Beawaryi/status/2130515851975811268)
- [User post on the new domain (X)](https://x.com/Thoratgoat/status/2130534461314093339)
- Spec 17 (more sources), spec 03 (resume), spec 55 (pre-0.1.0 checks).
