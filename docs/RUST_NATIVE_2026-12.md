# NOMEN Native (Rust) — v0.1

Location: `Rust Rebuild/nomen-native`. Built by a subagent to `Rust Rebuild/BUILD_SPEC.md`, then
verified and corrected here.

## What it is

A native Rust binary with two modes: `--server` (headless JSON API + embedded dashboard) and
windowed (wry + WebView2). Lanes: username (25 platforms), IP (geo/ASN/PTR), domain
(DNS/HTTP/WHOIS). Email, phone, graph, watchlist and batch are explicitly not ported.

## What the agent got wrong (found by verifying, not reading its report)

1. **False positives.** Instagram, TikTok, Facebook, Pinterest, Telegram and Keybase answer 200
   for any handle, so the status heuristic claimed hits. A random handle returned 7 "hits".
   Added `DetectKind::Unreliable` (reported as undetermined with a profile link), body-marker
   detection for Steam's 200 "could not be found" page, GitLab `[]` and Hacker News `null`
   checks, and switched dev.to/Codewars to their JSON endpoints. Random handle now: 0 of 25.
2. **IP ASN/org always null.** ipwho.is nests them under `connection`; the parser read top level.
   Fixed, and PTR added through hickory (the dep was already there).
3. **UI rendered results in a 340px sidebar column** leaving the right half empty. Layout is now
   single-column with a responsive card grid (3 columns at 1400px).
4. **`Timezone: [object Object]`** and arrays printed as `[object Object]`/commas — renderer now
   formats objects and arrays explicitly.
5. **`--no-default-features` did not actually drop the GUI deps** (wry/tao were unconditional).
   Made them optional behind `dep:`; the headless build no longer compiles a webview.
6. **`cargo build` failed in git-bash** because `/usr/bin/link.exe` (coreutils) shadows the MSVC
   linker; documented the GNU-toolchain command in the README.

## Verified

- `cargo test`: 10 passed.
- `cargo build --release` (GNУ toolchain) and `--no-default-features`: both green.
- exe 14,087,680 bytes (~13.4 MiB).
- Random handle `/api/search`: 0 hits of 25. `octocat`: 9 hits.
- `/api/ip?ip=8.8.8.8`: ASN 15169, org Google LLC, PTR `dns.google`, tz `America/Los_Angeles`.
- `/api/domain?domain=example.com`: A/AAAA/MX/NS/TXT + HTTP 200 "Example Domain".
- Windowed mode: server listening + wry window opens.
- Browser pass on the embedded UI: three tabs functional, 25 cards, no console errors.

Note: the machine has no MSVC linker; builds use `stable-x86_64-pc-windows-gnu` with LLVM-MinGW.
