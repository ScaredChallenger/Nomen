# IP Search — geolocation and network ownership (2026-12)

New pane: sidebar → **IP Search**. Backend `type=ip`, checker
`fingerprint/checkers/ip.py`, platform id `ip_lookup`.

## What it accepts

- An IPv4 or IPv6 literal.
- A hostname — resolved first via `socket.getaddrinfo`, preferring A over AAAA. This is the
  origin-hunt shape: you have a name, you need the box behind it.
- A URL (`https://host/path?q` is reduced to its host).

Private, loopback, link-local and reserved addresses are refused with a plain explanation
rather than shown a fake location.

## What it returns

| field | source |
|---|---|
| country, region, city, postal, lat/lon, ASN, org, ISP, timezone, flag | ipwho.is (HTTPS, keyless) |
| reverse DNS, hosting / proxy / mobile classification | ip-api.com (HTTP free tier, 45 req/min) |
| PTR record | `socket.gethostbyaddr` |
| netblock name, CIDR range, registrant, RIR server | port-43 WHOIS, IANA → RIR referral (ARIN needs the `n +` prefix) |

The card plots the coordinates in an embedded OpenStreetMap frame plus an "Open in
OpenStreetMap" link. All four sources fan out concurrently, each capped (8s geo / 6s
enrichment / 4s PTR / 8s WHOIS) so one slow registry cannot hold the card open.

## Accuracy — stated on every card

IP geolocation resolves to the ISP's allocation point for that address: typically a city or
neighbourhood, sometimes a national hub. It is **not** a street address and must not be read
as a household. The card says this in a footnote instead of implying precision it does not
have. For the origin-hunt workflow the useful parts are the ASN/org, reverse DNS, the
hosting/proxy flag and the WHOIS netblock — the coordinates are corroboration, not the answer.

## Example

`8.8.8.8` → San Jose, California, 95025, US · AS15169 Google LLC · PTR `dns.google` ·
hosting/proxy · netblock via ARIN.

`example.com` → resolves to a Cloudflare edge address (AS13335), which is the correct answer
for "where does this name point right now", not where the origin server physically sits.

## Limits

- City-level at best; some addresses answer with only country/ASN (mobile carriers, privacy
  proxies).
- Two keyless geo APIs means two chances of being rate-limited; if both fail the card says so
  and claims nothing.
- No port scanning, no traceroute, no DNS zone walking. This pane is record lookup only.

## Wiring

`registry.py` (platform row), `checkers/__init__.py` (registration), `searcher.py`
(`ip`/`ip_lookup`/`ipaddress` → `ip_lookup`), `ALLOWED_QUERY_TYPES`, `KNOWN_QUERY_TYPES`
(history chip "IP"), `base.html` sidebar item, `dashboard.html` pane, `panes.js`
(`renderIpCard`, map embed, Enter-to-submit, history re-run), `panes.css` (`.nm-map`).

Verified: `8.8.8.8` and `1.1.1.1` → full card with map marker; `github.com` → resolved and
geolocated; `192.168.1.1` → refused as private; unresolvable host → clear error; light mode
sweep shows no dark leftovers; no console errors; `tests/test_core.py` covers the four
refusal paths.
