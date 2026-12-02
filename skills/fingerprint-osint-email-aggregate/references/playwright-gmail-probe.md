---
name: fingerprint-osint-email-aggregate
version: 1.0.0
---

# Playwright Gmail Probe (email_probes/gmail.py)

Real account-existence differential using Playwright headless Chromium against Google's `v3/signin/identifier` flow.

## Detection stages (line 58-106 of `email_probes/gmail.py`)

1. Navigate to `_IDENTIFIER_URL` (`accounts.google.com/v3/signin/identifier`).
2. Fill `input[name='identifier'], #identifierId` with the email.
3. Click `#identifierNext` (or Enter if click fails).
4. Poll page state (1.5s initial + 10x 1s loops):
   - `Passwd` / `input[name='Passwd'], input[type='password']` → registered (`_hit()`).
   - `"couldn't find your Google Account"` / `"find your account"` / `"enter a valid email"` / `"this account doesn't exist"` → missing (`_miss()`).
   - Anti-bot wall: URL contains `/signin/rejected` or body contains `"may not be secure"` / `"couldn't sign you in"` / `"try using a different browser"` → ambiguous (`_ambiguous()` with `exists=None`, `rate_limited=True`, error notes the botwall).
5. After poll loop, final read of body + URL; ambiguous state suppresses false positives (no hit, no miss — returns ambiguous with descriptive note).

Pitfall: Google serves anti-bot walls (`_WALL_HINTS`) to headless browsers. The probe must return ambiguous, not `True` or `False`, to avoid false positives/negatives. The aggregate checker (`email.py`) treats `exists=None` (ambiguous) as a miss (`bool(None) == False`) but preserves the error/note in `per_source`.
