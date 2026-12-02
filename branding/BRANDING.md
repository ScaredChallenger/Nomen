# NOMEN — Brand

**Name:** NOMEN (*nomen*, Latin: "name")
**Descriptor:** Identity Intelligence
**Tagline:** Every alias. One query.
**Positioning:** A quiet, fast, self-hosted identity resolver. Not a people-search data broker.
**License posture:** Open source (MIT). No paid plan, no token meter, no account limits.

The old name "Fingerprint" (and fingerprint.to) was retired — name conflict with an existing
commercial product. Nothing in the code depends on the string; the Python package stays
`fingerprint` for import stability, everything user-facing is Nomen.

---

## Mark

An identity ripple: one solid core (the subject) read by two facing arcs (the sources).

- Single path set, single color, no gradients required for small sizes.
- Legible from 16px (favicon) to 512px.
- Primary = gradient tile (violet → cyan), reverse = white on dark, flat = solid violet.

Files:

- `fingerprint/web/static/favicon.svg` — app icon
- `brand-sheet.html` — source for `nomen-brand-sheet.png`
- `nomen-brand-sheet.png` — brand sheet render

Mark core markup:

```html
<svg viewBox="0 0 24 24" fill="none">
  <circle cx="12" cy="12" r="3.1" fill="currentColor"/>
  <path d="M6.4 17.6a8 8 0 0 1 0-11.2" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>
  <path d="M17.6 6.4a8 8 0 0 1 0 11.2" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>
</svg>
```

Wordmark: uppercase, `letter-spacing: .16em`, weight 640, optional mono sublabel
`IDENTITY INTELLIGENCE` at `.32em` in cyan.

---

## Palette

| Token | Hex | Use |
|---|---|---|
| Obsidian | `#06070A` | page background |
| Surface | `#0E1118` | panels, inputs |
| Violet | `#7C5CFF` | primary action, active state |
| Cyan | `#2DE2E6` | identifiers, secondary accent |
| Mint | `#3DE0A0` | found / success |
| Signal | `#FF5FA2` | ambient accent only |
| Text | `#EEF1F7` | primary text |
| Muted | `#A4ABBE` | secondary text |
| Hairline | `rgba(255,255,255,.07)` | borders |

Ambient: two/three soft radial glows (violet top-left, cyan top-right, pink bottom) behind a
56px grid masked to the top of the viewport. Never more than 12% opacity per glow.

---

## Type

- Display / headings: Inter, "Segoe UI Variable", system-ui. Negative tracking on large sizes.
- Body: same family, 13–14.5px, 1.6 line height.
- Identifiers, counts, latency, hex, log lines: JetBrains Mono / Cascadia / ui-monospace.

Rule: anything a machine produced (handles, hex, timings, platform ids) is mono.
Anything a human reads as prose is sans.

---

## Surfaces & motion

- Radius: 8 (chip) / 12 (control) / 16 (card) / 22 (panel).
- Borders are 1px hairlines, never heavy strokes.
- Cards lift 2–3px on hover, border shifts to violet at 30–35%, and a cursor-tracking
  radial highlight (`.results-card::before`, driven by `--mx/--my` in `brand.js`).
- Active nav gets a 2px gradient bar, not a filled block.
- Transitions 160–240ms, ease-out. No bounce, no parallax.

---

## Voice

Short, factual, second person. State the capability and the number.
`43 platforms · 9s median · unlimited searches · MIT`.
No "unlock", no "pro", no "credits", no countdowns. The product is free and says so once.

---

## Files

- `fingerprint/web/static/css/brand.css` — brand layer (loaded after `style.css`)
- `fingerprint/web/static/js/brand.js` — pointer spotlight, `⌘K` focus
- `fingerprint/web/templates/base.html` — shell, mark, wordmark, footer
- `fingerprint/web/templates/dashboard.html` — hero, search, results
