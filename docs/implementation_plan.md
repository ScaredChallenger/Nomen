# Transform Dashboard to Match Picture 2 (fingerprint.to Layout)

The user wants the Fingerprint web application redesigned to match the second reference image (`media_1789317894455` / `media_...`), which features a modern, functional SaaS dashboard design.

## Key Visual & Functional Elements in Picture 2

1. **App Shell & Left Navigation Sidebar**:
   - Full-height layout with a fixed left sidebar (`fingerprint.to`).
   - Navigation links with clean SVG icons:
     - **Social Search** (active, with subtle blue background accent)
     - **People Search**
     - **Data Search**
     - **History**
     - **Settings**
   - Bottom sidebar widgets:
     - Token meter: `TOKENS 25/100` progress bar with "Resets Oct 1" & "Unlock more".
     - User account footer: `probe@example.com`, `FREE plan`, and `Log out` action.
   - Collapse / mobile toggle support.

2. **Main Workspace & Search Header**:
   - Sleek dark theme (`#0c0d12` body, `#14151c` surfaces, `#1c1d26` inputs/cards).
   - Centered search controls:
     - Search type pill selector: `[ Username | Email | Phone ]` in a compact rounded switch bar.
     - Search bar: Dark rounded input with search icon, query text, keyboard shortcut badge (`Ctrl+K`), and a vibrant blue `Search ⏎` button.
     - Optional upgrade/pro tip banner (dismissible or locked extra fields notice).
     - Streaming stats bar:
       - Left: `X profiles found · Y.Zs` (and missed count).
       - Right: `First seen [Date] · Last seen [Date]` extracted from earliest/latest joined or active timestamps.

3. **Toolbar & Filter Bar**:
   - Filter input: `Filter results...` with instant search.
   - `Filters [X found]` toggle button.
   - View actions on the right:
     - Sort button (`↑↓ Sort`)
     - Layout switchers: `Cards` grid view, `Table` view
     - `Export ▾` dropdown (JSON, CSV)

4. **3-Column Overview Widgets & Results Layout**:
   - In Picture 2, the content is organized into 3 balanced columns:
     - **Column 1**:
       - `Profile pictures (count)` with `Expand ↗` (two rows of neat circular avatars with hover zoom).
       - `Emails (count)` widget showing discovered email address tags.
       - Result cards flow vertically.
     - **Column 2**:
       - `Banners (count)` with `Expand ↗` (clean thumbnail preview grid).
       - `Locations (count)` with `Expand ↗` (discovered location tags).
       - Result cards flow vertically.
     - **Column 3**:
       - `Usernames (count)` widget (detected handle tags).
       - `Names (count)` with `Expand ↗` (detected display name tags).
       - Result cards flow vertically.
   - Result cards in each column:
     - Platform header with favicon/logo, platform name, link icon, verified/public badge.
     - Avatar + Display Name + Handle (`@username`).
     - Followers / Following / Posts metrics.
     - Joined date, Last active date, and Location.
     - `+X more fields` expand/collapse drawer.

5. **Scrollbar Aesthetics**:
   - Completely dark, subtle scrollbars throughout the application (`scrollbar-color: rgba(255, 255, 255, 0.2) transparent`, `::-webkit-scrollbar` with dark thumb and transparent track).

---

## Proposed Changes

### 1. Structure & Templates (`fingerprint/web/templates/`)

#### [MODIFY] [base.html](file:///f:/Claude%20Projects/Fingerprints/fingerprint/web/templates/base.html)
- Change the app shell from top-nav to the left-sidebar layout seen in Picture 2:
  - Sidebar: Logo `fingerprint.to`, navigation items (`Social Search`, `People Search`, `Data Search`, `History`, `Settings`), token usage bar (`25/100`), and user profile footer.
  - Main wrapper: Full viewport height, scrollable content area.

#### [MODIFY] [dashboard.html](file:///f:/Claude%20Projects/Fingerprints/fingerprint/web/templates/dashboard.html)
- Redesign the search hero into the centered search bar with `Username | Email | Phone` pill switch.
- Add the `Emails` overview widget and adjust widget headers with `Expand ↗`.
- Restructure the overview widgets and results cards into the 3-column layout matching Picture 2.
- Retain table view toggle, export modal/dropdown, and history drawer.

---

### 2. Stylesheets (`fingerprint/web/static/css/`)

#### [MODIFY] [style.css](file:///f:/Claude%20Projects/Fingerprints/fingerprint/web/static/css/style.css) & [base.css](file:///f:/Claude%20Projects/Fingerprints/fingerprint/web/static/css/base.css)
- Implement sidebar layout (`.app-layout`, `.app-sidebar`, `.app-main`).
- Style the search bar, pills, pro banner, and stats row.
- Style the 3-column widgets grid (`.overview-column-grid`) and 3-column cards masonry.
- Add all dark scrollbar rules (`color-scheme: dark`, custom webkit & Firefox scrollbars) to eliminate all white scrollbars everywhere.
- Style the result cards with exact typography, badges, spacing, and micro-interactions from Picture 2.

---

### 3. JavaScript (`fingerprint/web/static/js/app.js`)

#### [MODIFY] [app.js](file:///f:/Claude%20Projects/Fingerprints/fingerprint/web/static/js/app.js)
- Update `updateOverviewWidgets()` to populate:
  - Profile pictures
  - Banners
  - Locations
  - Usernames
  - Names
  - Emails (new extraction from bio/raw data)
  - `First seen ... · Last seen ...` calculation from profile dates.
- Update card distribution to support the 3-column layout seamlessly with quick filtering and sorting.
- Ensure all click interactions (search, filter, sort, export, expand modal) work flawlessly.

---

## Verification Plan

### Automated / Browser Verification
1. Load `http://127.0.0.1:8123/` in browser subagent or curl to verify HTML/CSS/JS load with HTTP 200 without syntax errors.
2. Verify visual appearance matching Picture 2:
   - Sidebar on the left with navigation, tokens, user card.
   - Centered search input with pill tabs and blue search button.
   - Dark theme without any white scrollbars.
   - 3-column layout for overview widgets and cards.
3. Run a test search (e.g. `octocat`) to verify real-time streaming, widget updates, and card rendering.
