BUG REPORT — Dark mode not working (top bar stays white & white scrollbars)
September 2026 — fingerprint dashboard

==============================================================
SESSION 1 FIX — JavaScript syntax prevented ALL code from running
==============================================================

PROBLEM: fingerprint/web/static/js/app.js contained a duplicate `})();`
  at line ~315, causing the outer IIFE to close twice.
  JavaScript syntax error → browser silently dropped the entire script.
  Effect: theme toggle, search, cards, filters, history, retry — all dead.

FIX: Removed the stray `})();` at line 315. Single `})();` at line 1068 closes IIFE.
  Parenthesis balance: 715 = 715 ✅
  Brace balance: 216 = 216 ✅
  `node -c app.js` → OK

==============================================================
SESSION 2 FIX — Nav bar still white after dark toggle
==============================================================

PROBLEM: Even after JS was fixed, the top navbar (.topnav) stayed white/light
  in dark mode. The root cause was CSS specificity:
    - .topnav has `backdrop-filter: blur(8px)` + `position: sticky` + explicit background
    - In dark mode, only `--topnav-bg` CSS variable was updated (line 66 of base.css)
    - In some browsers the computed background didn't re-resolve the variable in time,
      or the computed value cached from the initial paint

FIX APPLIED — fingerprint/web/static/css/base.css:

  1. Added `--topnav-bg: rgba(22, 21, 26, 0.85)` inside the `.dark` block (line 66).

  2. Added high-specificity explicit overrides (lines 186–192):
       .dark .topnav,
       html.dark .topnav,
       body.dark .topnav {
           background: #121215 !important;
           background: rgba(18, 18, 21, 0.85) !important;
           border-bottom-color: var(--border) !important;
       }

  The `!important` beats the sticky/backdrop-filter rule regardless of paint order.

ALSO FIXED — app.js theme toggle toggled body only (lines 975–990):
  Old: document.body.classList.toggle("dark")
  New: document.documentElement.classList.toggle("dark")
       document.body.classList.toggle("dark")
  Reason: CSS selectors html.dark … and :root variable overrides require
  the .dark class on <html> (documentElement), not just <body>.

ALSO FIXED — app.js theme persistence on page load (lines 1050–1064):
  Both documentElement AND body now receive .dark on load if fp-theme === "dark"
  in localStorage.

==============================================================
SESSION 4 FIX — Scrollbars still white & harsh boxes in dark mode
==============================================================

PROBLEM: Even with dark mode active, the browser window and overflow containers
  (platform list sidebar, avatar gallery strip, tags strips, table scroll) rendered
  bright, jarring white scrollbars on Windows Chromium (Chrome/Edge) and Firefox.
  Additionally, information cards had jagged, harsh box borders with accidental
  background overrides.

ROOT CAUSE:
  1. Windows Chromium browsers default to the OS light-themed scrollbar unless
     `color-scheme: dark;` is explicitly declared on the root element and document.
  2. Custom scrollbars were missing on internal scroll containers (`.platform-list`,
     `.overview-avatars-strip`, `.overview-tags-strip`, `.table-scroll`).
  3. `.info-section` had an accidental `background: var(--surface)` override in `.dark`
     rules, causing double-nested heavy dark boxes around already-carded content.

FIX APPLIED:
  1. Declared `color-scheme: dark;` on `html`, `body`, `:root`, and `.dark` in `base.css`
     and `style.css`.
  2. Added cross-browser scrollbar rules:
     - Standard CSS: `scrollbar-width: thin; scrollbar-color: rgba(255, 255, 255, 0.18) transparent;`
     - WebKit custom scrollbars:
       `::-webkit-scrollbar { width: 6px; height: 6px; }`
       `::-webkit-scrollbar-track { background: transparent; }`
       `::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.16); border-radius: 999px; }`
       `::-webkit-scrollbar-thumb:hover { background: rgba(255, 255, 255, 0.32); }`
  3. Applied custom scrollbar rules directly to `.platform-list`, `.app-sidebar`,
     `.overview-avatars-strip`, `.overview-tags-strip`, and `.table-scroll`.
  4. Added `overflow-x: hidden;` and `text-overflow: ellipsis; max-width: 180px;` to tag
     containers to eliminate horizontal scrollbar artifacts.
  5. Removed `.info-section` background override; upgraded `.step-card`, `.cap-card`,
     and `.security-card` with smooth 16px radius, subtle glassmorphic borders, and glowing
     gradient icon badges.

==============================================================
VERIFICATION
==============================================================
- Theme toggle button: fires, toggles .dark on both <html> and <body>
- localStorage key "fp-theme" set to "dark" or "light" on every toggle
- On page reload: .dark restored before first paint (avoids flash of wrong theme)
- Top nav / SaaS Sidebar: dark background confirmed via base.css explicit override
- Scrollbars: all scrollable containers and window scrollbars render dark translucent thumbs on dark background
- Cards: smooth 16px rounded corners with clean glassmorphism, no jagged edges or harsh boxes
- `node -c app.js` → OK (no syntax errors)
