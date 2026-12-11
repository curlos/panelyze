# 62 — Signed apps (Mac and Windows)

Written 2026-12-10, split out of spec 57. For the public launch, not for 0.1.0. From the 2026-12-09 security review (2.5).

## 1. Summary
The apps are unsigned (Mac: ad hoc, no Team ID; Windows: none), so macOS and Windows warn users, and there's no way to tell the download is really Panelyze. Sign and notarize the Mac app, and sign the Windows installer. On the Mac this also ends the Keychain "Allow" pop-ups from spec 57.

## 2. Is it doable?
Yes, but it costs money and needs accounts:
- **Mac:** Apple Developer Program, $99 a year (notarization is free). New accounts sometimes wait days.
- **Windows, two options:**
  - **SignPath Foundation: free** for open-source projects. Needs an OSI license (spec 45 A), a public repo, and the Windows build made on a CI server (e.g. GitHub Actions) that SignPath signs from. The certificate is SignPath Foundation's, so Windows shows it as the publisher. Panelyze's Windows build is big (PyTorch), so check it fits on a CI runner. Check the current rules on their site first.
  - **Microsoft Artifact Signing** (formerly Trusted Signing): Basic $9.99 a month, month to month. Individuals only in the **US or Canada**, with a paid Azure subscription and an ID check (Microsoft's quickstart, checked 2026-12-10).
- Either way, a newly signed Windows app can still show "Windows protected your PC" for a while: SmartScreen builds trust as people download it.

## 3. What's already true (checked 2026-12-10)
| Claim | Status |
|---|---|
| The Mac app is signed ad hoc: `codesign --force --deep --sign -` (`build_mac_app.sh:139, 145`), after `plutil` edits to `Info.plist` | ✅ |
| The Windows installer is made with Inno Setup (`build_windows_app.ps1`) and not signed | ✅ |
| Prices: Apple $99/year; Artifact Signing Basic $9.99/month | ⚠️ recheck before paying |

## 4. Recommended approach
**Timing (decided 2026-12-09):** sign at the public launch. Apple's $99 year starts on payment, so pay when strangers start downloading. Launch order:
1. Spec 55 (rebuild and hand-test the Mac app).
2. A few testers on unsigned builds; fix what they find.
3. LICENSE (spec 45 A), README and demo video (spec 54), landing page (spec 58 A).
4. Then: Apple membership, Windows signing, sign and notarize, publish.

Signed and notarized (timestamped) apps keep working after the memberships end; only new versions need an active one.

**Mac, in `build_mac_app.sh` (instead of the ad hoc `codesign`):**
1. Sign every piece inside the app (each `.so`, `.dylib` and helper program, PyTorch's included), inside out, with the Developer ID. Not with `--deep`, which Apple discourages for signing.
2. Turn on the hardened runtime (`--options runtime`), which notarization requires.
3. Entitlements that Python and PyTorch need under the hardened runtime (likely `com.apple.security.cs.allow-unsigned-executable-memory` and `com.apple.security.cs.disable-library-validation`; find the smallest set that passes). Re-run `--self-test` on the signed app, since this is where things break.
4. A secure timestamp (`--timestamp`).
5. Notarize: zip and send with `xcrun notarytool submit --wait` (a multi-GB upload; minutes to hours).
6. Staple the ticket: `xcrun stapler staple`, so it opens without a warning even offline.

**Windows, in `build_windows_app.ps1`:** sign `Panelyze-Setup.exe` (and the app's `.exe`) with the chosen service, timestamped.

**README:** update the "Open Anyway" / SmartScreen steps.

## 5. Files to change
| File | Change |
|---|---|
| `build_mac_app.sh` | Developer ID signing, hardened runtime, entitlements, notarize, staple |
| `entitlements.plist` (new) | The entitlements |
| `build_windows_app.ps1` (or a CI workflow, for SignPath) | Sign the app and the installer |
| `README.md` | Install steps without the warnings |

## 6. Steps
- [ ] 1. Decide Windows: SignPath (free, needs a license and a CI build) or Artifact Signing.
- [ ] 2. Apple Developer account; Developer ID certificate.
- [ ] 3. Mac signing and notarization in the build script; self-test on the signed app.
- [ ] 4. Windows signing.
- [ ] 5. README.
- [ ] 6. Review subagent, fix, tests.

## 7. How to test
- A downloaded, signed Mac app opens with no "unidentified developer" warning: `spctl -a -vv` says "Notarized Developer ID".
- The Windows installer shows a publisher in its UAC prompt and file properties.
- A key saved with the signed app: no Keychain pop-up after an update.

## 8. Size, risks, open questions
- Costs: $99 a year (Mac), plus $0 (SignPath) or about $10 a release month (Artifact Signing).
- Risk: the hardened runtime breaking PyTorch or another library (the self-test catches it).
- Open: does Panelyze's Windows build fit SignPath's CI requirement?

## 9. Sources
- [Apple: Notarizing macOS software before distribution](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)
- [Artifact Signing quickstart (Microsoft)](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart)
- [Artifact Signing pricing (Microsoft)](https://azure.microsoft.com/en-us/pricing/details/artifact-signing/)
- [SignPath Foundation (free signing for open source)](https://signpath.org/)
- Spec 19 (Apple fee and notarization, with its sources)
