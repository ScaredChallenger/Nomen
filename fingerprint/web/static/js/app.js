/* ============================================================
   Nomen Dashboard — client-side logic
   SSE streaming, card/table rendering, filters, history.
   ============================================================ */

(function () {
    "use strict";

    /* ---------- DOM refs ---------- */
    var searchInput = document.getElementById("search-input");
    var searchBtn = document.getElementById("search-btn");
    var resultsSummary = document.getElementById("results-summary");
    var resultsStatsBar = document.getElementById("results-stats-bar");
    var resultsToolbar = document.getElementById("results-toolbar");
    var resultsTimeline = document.getElementById("results-timeline");
    var quickFilterInput = document.getElementById("quick-filter-input");
    var quickFilterClear = document.getElementById("quick-filter-clear");
    var filterToggleBtn = document.getElementById("filter-toggle-btn");
    var filterBadge = document.getElementById("filter-badge");
    var sortBtn = document.getElementById("sort-btn");
    var sortMenu = document.getElementById("sort-menu");
    var sortLabel = document.getElementById("sort-label");
    var exportBtn = document.getElementById("export-btn");
    var exportMenu = document.getElementById("export-menu");
    var exportJsonBtn = document.getElementById("export-json-btn");
    var exportCsvBtn = document.getElementById("export-csv-btn");
    var overviewWidgets = document.getElementById("overview-widgets");
    var viewControls = document.getElementById("view-controls");
    var viewCards = document.getElementById("view-cards");
    var viewTable = document.getElementById("view-table");
    var platformSidebar = document.getElementById("platform-sidebar");
    var platformList = document.getElementById("platform-list");
    var clearFiltersBtn = document.getElementById("clear-filters");
    var streamPanel = document.getElementById("stream-panel");
    var streamList = document.getElementById("stream-list");
    var streamCount = document.getElementById("stream-count");
    var emptyState = document.getElementById("empty-state");
    var loadingState = document.getElementById("loading-state");
    var errorState = document.getElementById("error-state");
    var errorMsg = document.getElementById("error-msg");
    var retryBtn = document.getElementById("retry-btn");
    var resultsCards = document.getElementById("results-cards");
    var resultsTableWrap = document.getElementById("results-table-wrap");
    var resultsTable = document.getElementById("results-table");
    var resultsTbody = document.getElementById("results-tbody");

    var currentView = "cards";
    var currentQuery = null;
    var currentSource = null;
    var searchInProgress = false;
    var resultsMap = {}; // platform_id -> result object
    var platformHits = {}; // platform_id -> count
    var resultsOrder = []; // platform_id in arrival order
    var originalResultsOrder = [];
    var allPlatformIds = []; // every platform that was checked (for filter sidebar)
    var currentFilter = null;
    var currentSort = "default";

    /* ---------- State helpers ---------- */
    function showView(viewId) {
        emptyState.style.display = "none";
        loadingState.style.display = "none";
        errorState.style.display = "none";
        streamPanel.style.display = "none";
        resultsCards.style.display = "none";
        resultsTableWrap.style.display = "none";

        if (viewId === "cards" && resultsOrder.length > 0) {
            resultsCards.style.display = "";
            renderCards();
        } else if (viewId === "table" && resultsOrder.length > 0) {
            resultsTableWrap.style.display = "";
            renderTable();
        }
    }

    function showLoading() {
        emptyState.style.display = "none";
        errorState.style.display = "none";
        resultsCards.style.display = "none";
        resultsTableWrap.style.display = "none";
        if (resultsStatsBar) resultsStatsBar.style.display = "none";
        if (resultsToolbar) resultsToolbar.style.display = "none";
        if (overviewWidgets) overviewWidgets.style.display = "none";
        streamPanel.style.display = "";
        resultsSummary.innerHTML = '<span class="summary-placeholder">Searching…</span>';
        streamList.innerHTML = "";
        streamCount.textContent = "0 found";
        resultsMap = {};
        platformHits = {};
        resultsOrder = [];
        allPlatformIds = [];
        platformList.innerHTML = '<li class="platform-empty">Checking platforms…</li>';
        renderStreamItem({ platform_id: "…", platform_name: "Connecting", exists: null });
    }

    function showEmpty() {
        emptyState.style.display = "";
        loadingState.style.display = "none";
        errorState.style.display = "none";
        streamPanel.style.display = "none";
        resultsCards.style.display = "none";
        resultsTableWrap.style.display = "none";
        if (resultsStatsBar) resultsStatsBar.style.display = "none";
        if (resultsToolbar) resultsToolbar.style.display = "none";
        if (overviewWidgets) overviewWidgets.style.display = "none";
        if (viewControls) viewControls.style.display = "none";
        resultsSummary.innerHTML = '<span class="summary-placeholder">Enter a username and hit Search to begin</span>';
        streamList.innerHTML = "";
        resultsMap = {};
        platformHits = {};
        resultsOrder = [];
        allPlatformIds = [];
        platformList.innerHTML = '<li class="platform-empty">No platforms checked yet.</li>';
    }

    function showError(msg) {
        emptyState.style.display = "none";
        loadingState.style.display = "none";
        resultsCards.style.display = "none";
        resultsTableWrap.style.display = "none";
        streamPanel.style.display = "none";
        if (resultsStatsBar) resultsStatsBar.style.display = "none";
        if (resultsToolbar) resultsToolbar.style.display = "none";
        if (overviewWidgets) overviewWidgets.style.display = "none";
        errorState.style.display = "";
        errorMsg.textContent = msg || "Something went wrong while searching.";
        resultsSummary.innerHTML = '<span style="color:var(--error)">Search failed</span>';
        if (viewControls) viewControls.style.display = "none";
    }

    function showResults(summary) {
        streamPanel.style.display = "none";
        if (viewControls) viewControls.style.display = "";
        if (resultsStatsBar) resultsStatsBar.style.display = "flex";
        if (resultsToolbar) resultsToolbar.style.display = "flex";

        var hits = summary && summary.hits !== undefined ? summary.hits : resultsOrder.filter(function (id) {
            return resultsMap[id] && resultsMap[id].exists;
        }).length;
        var total = resultsOrder.length;
        var duration = summary && summary.duration_ms !== undefined ? summary.duration_ms : 0;
        var durationText = formatDuration(duration);

        resultsSummary.innerHTML =
            '<strong>' + hits + '</strong> ' + plural("profile", hits) +
            ' found <span style="color:var(--text-muted);margin:0 6px">·</span> ' +
            '<span style="color:var(--text-muted)">' + durationText + '</span>' +
            (total > hits ? ' <span style="color:var(--text-faint);margin:0 4px">·</span> <span style="color:var(--text-faint)">' + (total - hits) + ' missed</span>' : '');

        if (filterBadge) {
            filterBadge.textContent = hits + " found";
        }

        // Calculate discovery timeline from results
        if (resultsTimeline) {
            var earliest = null;
            var latest = null;
            resultsOrder.forEach(function (id) {
                var r = resultsMap[id];
                if (r && r.exists && r.profile) {
                    var dateStr = r.profile.created_at || r.profile.joined_date;
                    if (dateStr) {
                        var d = new Date(dateStr);
                        if (!isNaN(d.getTime())) {
                            if (!earliest || d < earliest) earliest = d;
                            if (!latest || d > latest) latest = d;
                        }
                    }
                }
            });
            if (earliest && latest) {
                resultsTimeline.textContent = "First seen " + formatJoinedDate(earliest.toISOString()) + " · Last seen " + formatJoinedDate(latest.toISOString());
                resultsTimeline.style.display = "block";
            } else {
                resultsTimeline.textContent = "Checked across " + total + " sources";
                resultsTimeline.style.display = "block";
            }
        }

        // Preserve arrival order for filter reset (table view relies on it)
        originalResultsOrder = resultsOrder.slice();

        // populate filter sidebar
        allPlatformIds = resultsOrder.slice();
        buildPlatformList();

        // Render Overview Widgets (Picture 3)
        renderOverviewWidgets();

        // show in current view
        showView(currentView);
    }

    /* ---------- Formatting ---------- */
    function plural(word, n) {
        return n === 1 ? word : word + "s";
    }

    function formatDuration(ms) {
        if (ms == null || isNaN(ms)) return "—";
        if (ms < 1000) return Math.round(ms) + "ms";
        return (ms / 1000).toFixed(1) + "s";
    }

    function fmtCount(n) {
        if (n == null) return "—";
        n = Number(n);
        if (isNaN(n)) return "—";
        if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
        if (n >= 1000) return (n / 1000).toFixed(1) + "K";
        return n.toLocaleString();
    }

    function formatJoinedDate(str) {
        if (!str) return "";
        // Accept ISO-ish dates: 2017-06-20 or 2017-06-20T...
        var m = str.match(/^(\d{4})-(\d{2})-(\d{2})/);
        if (m) {
            var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
            return months[parseInt(m[2], 10) - 1] + " " + m[3] + ", " + m[1];
        }
        return str.slice(0, 10);
    }

    function timeAgo(str) {
        if (!str) return "";
        var d = new Date(str);
        if (isNaN(d.getTime())) return str.slice(0, 16).replace("T", " ");
        var diff = Date.now() - d.getTime();
        var sec = Math.floor(diff / 1000);
        if (sec < 60) return sec + "s ago";
        var min = Math.floor(sec / 60);
        if (min < 60) return min + "m ago";
        var hr = Math.floor(min / 60);
        if (hr < 24) return hr + "h ago";
        var day = Math.floor(hr / 24);
        if (day < 30) return day + "d ago";
        return d.toLocaleDateString();
    }

    /* ---------- Favicon ---------- */
    // Hosts where Google s2's own gstatic fallback 404s; route them to DDG which
    // does resolve them, so the console never logs a dead favicon request.
    var S2_MISSES = { "flipboard.com": true };

    function faviconUrl(platformId, platformUrl) {
        // Google s2 returns a real icon or a default for nearly every domain
        // (the redirect target is followed by the browser), so it avoids the
        // DuckDuckGo ip3 404s on behance, substack and instagram.
        var host = platformUrl || guessPlatformHost(platformId);
        if (!host) return "";
        if (S2_MISSES[host]) {
            return "https://icons.duckduckgo.com/ip3/" + encodeURIComponent(host) + ".ico";
        }
        return "https://www.google.com/s2/favicons?domain=" + encodeURIComponent(host) + "&sz=64";
    }

    function googleFaviconUrl(platformId) {
        // fallback for a host s2 cannot serve: DDG, which has the opposite gaps
        var host = guessPlatformHost(platformId);
        if (!host) return "";
        return "https://icons.duckduckgo.com/ip3/" + encodeURIComponent(host) + ".ico";
    }

    function bindFavicon(img, platformId, onFail) {
        // DuckDuckGo ip3 misses a few hosts; fall back to Google s2 once before
        // giving up so the console stays clean and icons stay populated.
        var src = faviconUrl(platformId);
        if (!src) { if (onFail) onFail(); return; }
        var tried = false;
        img.src = src;
        img.onerror = function () {
            if (!tried) {
                tried = true;
                var g = googleFaviconUrl(platformId);
                if (g) { img.src = g; }
                else if (onFail) { onFail(); }
            } else if (onFail) { onFail(); }
        };
    }

    function prettyError(err) {
        // Map raw checker/transport errors to short operator-readable labels.
        var e = (err || "").toString().toLowerCase();
        if (e.indexOf("cloudflare") !== -1 || e.indexOf("challenge") !== -1) return "rate limited";
        if (e.indexOf("429") !== -1) return "rate limited (429)";
        if (e.indexOf("403") !== -1 || e.indexOf("forbidden") !== -1) return "blocked (403)";
        if (e.indexOf("404") !== -1 || e.indexOf("not found") !== -1) return "endpoint gone";
        if (e.indexOf("timeout") !== -1 || e.indexOf("timed out") !== -1) return "timeout";
        if (e.indexOf("egress burned") !== -1) return "egress burned — skipped";
        if (e.indexOf("checker error") !== -1) return "source error";
        return (err || "error").slice(0, 40);
    }

    function guessPlatformHost(platformId) {
        var map = {
            "github": "github.com",
            "bluesky": "bsky.app",
            "reddit": "reddit.com",
            "medium": "medium.com",
            "devto": "dev.to",
            "linktree": "linktr.ee",
            "flipboard": "flipboard.com",
            "carrd": "carrd.co",
            "tumblr": "tumblr.com",
            "patreon": "patreon.com",
            "twitch": "twitch.tv",
            "youtube": "youtube.com",
            "vimeo": "vimeo.com",
            "soundcloud": "soundcloud.com",
            "lastfm": "last.fm",
            "behance": "behance.net",
            "dribbble": "dribbble.com",
            "artstation": "artstation.com",
            "deviantart": "deviantart.com",
            "substack": "substack.com",
            "hashnode": "hashnode.com",
            "goodreads": "goodreads.com",
            "steam": "steamcommunity.com",
            "gitlab": "gitlab.com",
            "tripadvisor": "tripadvisor.com",
            "twitter": "x.com",
            "instagram": "instagram.com",
            "tiktok": "tiktok.com",
            "linkedin": "linkedin.com",
            "facebook": "facebook.com",
            "itchio": "itch.io",
            "domain": "",
            "email": "",
            "people": "",
            "phone": "",
            "address": "",
            "ip_lookup": "",
            "\u2026": "",
        };
        return map[platformId] !== undefined ? map[platformId] : (platformId + ".com");
    }

    /* ---------- Stream item rendering ---------- */
    function renderStreamItem(result) {
        var li = document.createElement("li");
        li.className = "stream-item " + (
            result.exists === true ? "stream-item-hit" :
            result.exists === false ? "stream-item-miss" : "stream-item-fail"
        );
        var icon = document.createElement("span");
        icon.className = "stream-item-favicon";
        if (result.platform_id && !result.error && guessPlatformHost(result.platform_id)) {
            var img = document.createElement("img");
            img.alt = result.platform_name || result.platform_id;
            bindFavicon(img, result.platform_id, function () { icon.style.background = "var(--border)"; });
            icon.appendChild(img);
        } else {
            icon.style.background = "var(--border)";
        }
        li.appendChild(icon);

        var name = document.createElement("span");
        name.className = "stream-item-name";
        name.textContent = result.platform_name || result.platform_id;
        li.appendChild(name);

        // provenance receipt: confidence of the fields on this card, and on hover
        // the source plus fetch time for each stamped field
        var prov = result._provenance;
        if (prov && Object.keys(prov).length) {
            var first = prov[Object.keys(prov)[0]] || {};
            var badge = document.createElement("span");
            badge.className = "nm-badge stream-prov" + (first.confidence === "low" ? " nm-badge-warn" : "");
            badge.textContent = first.confidence || "src";
            badge.title = Object.keys(prov).slice(0, 12).map(function (k) {
                var v = prov[k] || {};
                return k + ": " + (v.source || "?") + " @ " + (v.fetched_at || "?");
            }).join("\n");
            li.appendChild(badge);
        }

        var status = document.createElement("span");
        if (result.exists === true) {
            status.textContent = "FOUND";
            status.style.fontWeight = "600";
        } else if (result.exists === false) {
            status.textContent = "—";
            status.style.color = "var(--text-faint)";
        } else {
            status.textContent = prettyError(result.error || "error");
            status.style.color = "var(--error)";
            status.title = result.error || "";
        }
        li.appendChild(status);
        streamList.appendChild(li);
        streamList.scrollTop = streamList.scrollHeight;

        if (result.exists === true) {
            streamCount.textContent = Object.keys(platformHits).length + " found";
        }
    }

    /* ---------- Render cards ---------- */
    function renderCards() {
        resultsCards.innerHTML = "";
        resultsOrder.forEach(function (platformId) {
            var r = resultsMap[platformId];
            if (!r) return;
            if (!r.exists) return; // cards only show hits
            resultsCards.appendChild(buildCard(r));
        });
    }

    function buildCard(r) {
        var card = document.createElement("div");
        card.className = "results-card res-card-saas";
        if (r.platform_id) {
            card.setAttribute("data-platform", r.platform_id);
        }

        // 3-column layout when aggregate email results are shown
        var isAggregateEmail = r.profile && r.profile.extra && r.profile.extra.per_source;
        if (isAggregateEmail) {
            card.style.display = "flex";
            card.style.flexDirection = "column";
            card.style.gap = "var(--space-3)";
        }

        // Banner — ONLY render if actual banner_url exists (NEVER use avatar_url as banner!)
        if (r.profile && r.profile.banner_url && r.profile.banner_url.indexOf("http") === 0) {
            var banner = document.createElement("div");
            banner.className = "card-banner";
            banner.style.backgroundImage = "url(" + escapeUrl(r.profile.banner_url) + ")";
            card.appendChild(banner);
        }

        // Body
        var body = document.createElement("div");
        body.className = "card-body";

        // Platform row header
        var platformRow = document.createElement("div");
        platformRow.className = "card-platform-row card-top-row";

        var pLeft = document.createElement("div");
        pLeft.className = "card-platform-left";

        var pIcon = document.createElement("span");
        pIcon.className = "card-platform-icon card-platform-ico";
        if (r.platform_id) {
            var piImg = document.createElement("img");
            piImg.alt = r.platform_name || r.platform_id;
            bindFavicon(piImg, r.platform_id, function () { pIcon.style.background = "var(--border)"; });
            pIcon.appendChild(piImg);
        }
        pLeft.appendChild(pIcon);

        var pName = document.createElement("span");
        pName.className = "card-platform-name card-platform-title";
        pName.textContent = (r.platform_name || r.platform_id || "").toUpperCase();
        pLeft.appendChild(pName);

        var prov = r._provenance;
        if (prov && Object.keys(prov).length) {
            var first = prov[Object.keys(prov)[0]] || {};
            var pbadge = document.createElement("span");
            pbadge.className = "nm-badge stream-prov" + (first.confidence === "low" ? " nm-badge-warn" : "");
            pbadge.textContent = first.confidence || "src";
            pbadge.title = Object.keys(prov).slice(0, 12).map(function (k) {
                var v = prov[k] || {};
                return k + ": " + (v.source || "?") + " @ " + (v.fetched_at || "?");
            }).join("\n");
            pLeft.appendChild(pbadge);
        }

        var profileUrl = r.profile_url || (r.profile && r.profile.profile_url) || "";
        if (profileUrl) {
            var pLink = document.createElement("a");
            pLink.className = "card-ext-link card-link-arrow";
            pLink.href = profileUrl;
            pLink.target = "_blank";
            pLink.rel = "noopener";
            pLink.textContent = "↗";
            pLink.title = "Open profile";
            pLeft.appendChild(pLink);
        }
        platformRow.appendChild(pLeft);

        var pStatus = document.createElement("span");
        pStatus.className = "card-status-badge card-status-pill card-status-found";
        pStatus.textContent = "FOUND";
        platformRow.appendChild(pStatus);
        body.appendChild(platformRow);

        function cardLink(el, url) {
            if (!url) return;
            el.style.cursor = "pointer";
            el.title = "Open profile";
            el.addEventListener("click", function (e) {
                e.preventDefault();
                window.open(url, "_blank", "noopener");
            });
        }

        // Identity Row: Avatar + Name + Handle
        var identityRow = document.createElement("div");
        identityRow.className = "card-identity card-profile-header";

        var avatar = document.createElement("div");
        avatar.className = "card-avatar";
        if (r.profile && r.profile.avatar_url) {
            var img = document.createElement("img");
            img.className = "card-profile-avatar";
            img.src = escapeUrl(r.profile.avatar_url);
            img.alt = (r.profile.display_name || r.profile.username || "").slice(0, 40);
            img.onerror = function () {
                avatar.innerHTML = "<span class='card-avatar-placeholder card-profile-avatar-placeholder'>" +
                    initials(r.profile.display_name || r.profile.username || "") + "</span>";
            };
            avatar.appendChild(img);
        } else {
            avatar.innerHTML = "<span class='card-avatar-placeholder card-profile-avatar-placeholder'>" +
                initials(r.profile.display_name || r.profile.username || "") + "</span>";
        }
        if (profileUrl) cardLink(avatar, profileUrl);
        identityRow.appendChild(avatar);

        var idInfo = document.createElement("div");
        idInfo.className = "card-identity-info card-profile-names";

        var displayName = (r.profile && r.profile.display_name) || (r.profile && r.profile.username) || r.platform_name || "";
        var nameEl = document.createElement("h3");
        nameEl.className = "card-name card-display-name";
        nameEl.textContent = displayName;
        if (profileUrl) cardLink(nameEl, profileUrl);
        idInfo.appendChild(nameEl);

        if (r.profile && r.profile.username) {
            var handleEl = document.createElement("p");
            handleEl.className = "card-handle";
            handleEl.textContent = "@" + r.profile.username;
            if (profileUrl) cardLink(handleEl, profileUrl);
            idInfo.appendChild(handleEl);
        }
        identityRow.appendChild(idInfo);
        body.appendChild(identityRow);

        // Bio / Description
        var bioText = (r.profile && r.profile.bio) || (r.profile && r.profile.description) || "";
        if (bioText) {
            var bioEl = document.createElement("p");
            bioEl.className = "card-bio";
            bioEl.textContent = bioText;
            body.appendChild(bioEl);
            if (bioText.length > 110) {
                var moreBioBtn = document.createElement("button");
                moreBioBtn.className = "bio-more-btn";
                moreBioBtn.type = "button";
                moreBioBtn.textContent = "show more";
                moreBioBtn.addEventListener("click", function () {
                    var isExp = bioEl.classList.toggle("expanded");
                    moreBioBtn.textContent = isExp ? "show less" : "show more";
                });
                body.appendChild(moreBioBtn);
            }
        }

        // Stats chips (Followers, Following, Posts, Repos, Karma)
        var p = r.profile || {};
        var stats = [];
        if (p.followers_count != null) stats.push({ label: "Followers", val: fmtCount(p.followers_count) });
        else if (p.follower_count != null) stats.push({ label: "Followers", val: fmtCount(p.follower_count) });
        if (p.following_count != null) stats.push({ label: "Following", val: fmtCount(p.following_count) });
        if (p.posts_count != null) stats.push({ label: "Posts", val: fmtCount(p.posts_count) });
        if (p.public_repos_count != null) stats.push({ label: "Repos", val: fmtCount(p.public_repos_count) });
        if (p.karma != null) stats.push({ label: "Karma", val: fmtCount(p.karma) });

        if (stats.length) {
            var statsWrap = document.createElement("div");
            statsWrap.className = "card-stats-row";
            stats.forEach(function (s) {
                var chip = document.createElement("span");
                chip.className = "card-stat-chip";
                chip.innerHTML = "<strong>" + escapeHtml(s.val) + "</strong> " + escapeHtml(s.label);
                statsWrap.appendChild(chip);
            });
            body.appendChild(statsWrap);
        }

        // Metadata list: Joined, Location, Last active
        var metaLines = [];
        if (p.joined_date) {
            metaLines.push({ label: "Joined:", val: p.joined_date });
        } else if (p.created_at) {
            metaLines.push({ label: "Joined:", val: formatJoinedDate(p.created_at) });
        }
        if (p.last_active) {
            metaLines.push({ label: "Last active:", val: timeAgo(p.last_active) });
        } else if (p.last_logoff) {
            metaLines.push({ label: "Last active:", val: timeAgo(p.last_logoff) });
        }
        if (p.location) {
            metaLines.push({ label: "Location:", val: p.location });
        }

        if (metaLines.length) {
            var metaList = document.createElement("div");
            metaList.className = "card-meta-list";
            metaLines.forEach(function (m) {
                var line = document.createElement("div");
                line.className = "card-meta-line";
                line.innerHTML = '<span class="meta-label">' + escapeHtml(m.label) + '</span> <span class="meta-val">' + escapeHtml(m.val) + '</span>';
                metaList.appendChild(line);
            });
            body.appendChild(metaList);
        }

        card.appendChild(body);

        // Source branch links (email aggregate)
        var sourceBranch = p.extra;
        if (sourceBranch && sourceBranch.source_links && typeof sourceBranch.source_links === "object") {
            var linksWrap = document.createElement("div");
            linksWrap.className = "card-extra source-branch-links";
            linksWrap.style.display = "";
            linksWrap.style.paddingTop = "8px";
            linksWrap.style.borderTop = "1px solid var(--border)";

            var linksHeader = document.createElement("div");
            linksHeader.className = "extra-row";
            linksHeader.style.fontWeight = "600";
            linksHeader.style.borderBottom = "none";
            linksHeader.style.paddingBottom = "4px";
            linksHeader.innerHTML = '<span class="extra-label">Source Links</span><span class="extra-value">Click to branch out</span>';
            linksWrap.appendChild(linksHeader);

            Object.keys(sourceBranch.source_links).forEach(function (srcKey) {
                var srcInfo = sourceBranch.source_links[srcKey];
                if (!srcInfo || !srcInfo.url) return;

                var row = document.createElement("div");
                row.className = "extra-row";
                row.style.display = "flex";
                row.style.justifyContent = "space-between";
                row.style.alignItems = "baseline";

                var labelSpan = document.createElement("span");
                labelSpan.className = "extra-label";
                labelSpan.textContent = (srcInfo.label || srcKey) + ":";

                var linkSpan = document.createElement("a");
                linkSpan.href = srcInfo.url;
                linkSpan.target = "_blank";
                linkSpan.rel = "noopener";
                linkSpan.className = "extra-value";
                linkSpan.style.color = "var(--accent)";
                linkSpan.style.textDecoration = "underline";
                linkSpan.style.cursor = "pointer";
                linkSpan.innerHTML = escapeHtml(srcInfo.url);
                if (srcInfo.note) {
                    linkSpan.title = srcInfo.note;
                }
                row.appendChild(labelSpan);
                row.appendChild(linkSpan);
                linksWrap.appendChild(row);
            });
            card.appendChild(linksWrap);
        }

        // Extra fields accordion (filtering out primary fields already displayed)
        var primaryKeys = {
            "display name": true,
            "username": true,
            "bio": true,
            "description": true,
            "location": true,
            "joined": true,
            "created": true,
            "last active": true,
            "avatar": true,
            "banner": true,
            "profile": true,
            "followers": true,
            "following": true,
            "posts": true,
            "repos": true,
            "karma": true
        };
        var extraFields = allFields(r).filter(function (f) {
            return !primaryKeys[f.label.toLowerCase()];
        });

        if (extraFields.length) {
            var moreBtn = document.createElement("button");
            moreBtn.className = "card-more-btn";
            moreBtn.type = "button";
            moreBtn.textContent = "+ " + extraFields.length + " more field" + (extraFields.length > 1 ? "s" : "");
            moreBtn.setAttribute("aria-expanded", "false");

            var extraWrap = document.createElement("div");
            extraWrap.className = "card-extra";
            extraWrap.style.display = "none";

            extraFields.forEach(function (f) {
                var row = document.createElement("div");
                row.className = "extra-row";
                var lbl = document.createElement("span");
                lbl.className = "extra-label";
                lbl.textContent = f.label;
                var val = document.createElement("span");
                val.className = "extra-value";
                if (f.value && typeof f.value === "string" && f.value.indexOf("http") === 0) {
                    val.innerHTML = '<a href="' + escapeAttr(f.value) + '" target="_blank" rel="noopener">' +
                        escapeHtml(f.value) + "</a>";
                } else {
                    val.textContent = f.value;
                }
                row.appendChild(lbl);
                row.appendChild(val);
                extraWrap.appendChild(row);
            });

            moreBtn.addEventListener("click", function () {
                var expanded = moreBtn.getAttribute("aria-expanded") === "true";
                moreBtn.setAttribute("aria-expanded", String(!expanded));
                extraWrap.style.display = expanded ? "none" : "";
                moreBtn.classList.toggle("expanded", !expanded);
                moreBtn.textContent = (expanded ? "+ " : "− ") + extraFields.length + " more field" + (extraFields.length > 1 ? "s" : "");
            });

            card.appendChild(extraWrap);
            card.appendChild(moreBtn);
        }

        return card;
    }

    /* ---------- Overview Widgets (Picture 3) ---------- */
    function renderOverviewWidgets() {
        if (!overviewWidgets) return;
        var hitsList = resultsOrder.map(function (id) { return resultsMap[id]; }).filter(function (r) { return r && r.exists; });
        if (!hitsList.length) {
            overviewWidgets.style.display = "none";
            return;
        }

        var avatars = [];
        var banners = [];
        var locations = {};
        var usernames = {};
        var names = {};
        var emails = {};
        var earliestDate = null;
        var latestDate = null;
        var emailRegex = /[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/g;

        hitsList.forEach(function (r) {
            var p = r.profile || {};
            if (p.avatar_url && p.avatar_url.indexOf("http") === 0) {
                avatars.push({ url: p.avatar_url, name: p.display_name || p.username || r.platform_name, platform: r.platform_name, platformId: r.platform_id });
            }
            if (p.banner_url && p.banner_url.indexOf("http") === 0) {
                banners.push({ url: p.banner_url, platform: r.platform_name, platformId: r.platform_id });
            }
            if (p.location) {
                locations[p.location] = (locations[p.location] || 0) + 1;
            }
            if (p.username) {
                usernames[p.username] = true;
            }
            if (p.display_name && p.display_name !== p.username) {
                names[p.display_name] = true;
            }

            // Emails extraction
            if (p.email) {
                emails[p.email.toLowerCase()] = true;
            }
            var textToScan = (p.bio || "") + " " + (p.description || "");
            var matches = textToScan.match(emailRegex);
            if (matches) {
                matches.forEach(function (em) {
                    emails[em.toLowerCase()] = true;
                });
            }

            // Timeline date tracking
            var d = p.created_at || p.joined_date;
            if (d) {
                var parsed = new Date(d);
                if (!isNaN(parsed.getTime()) && parsed.getFullYear() > 1990 && parsed.getFullYear() < 2035) {
                    if (!earliestDate || parsed < earliestDate) earliestDate = parsed;
                    if (!latestDate || parsed > latestDate) latestDate = parsed;
                }
            }
            var d2 = p.last_active || p.last_logoff;
            if (d2) {
                var parsed2 = new Date(d2);
                if (!isNaN(parsed2.getTime()) && parsed2.getFullYear() > 1990 && parsed2.getFullYear() < 2035) {
                    if (!latestDate || parsed2 > latestDate) latestDate = parsed2;
                }
            }
        });

        // Timeline stats display
        var timelineEl = document.getElementById("results-timeline");
        if (timelineEl) {
            if (earliestDate || latestDate) {
                var opt = { day: "numeric", month: "short", year: "numeric" };
                var firstStr = earliestDate ? earliestDate.toLocaleDateString("en-GB", opt) : "—";
                var lastStr = latestDate ? latestDate.toLocaleDateString("en-GB", opt) : "—";
                timelineEl.textContent = "First seen " + firstStr + " · Last seen " + lastStr;
            } else {
                timelineEl.textContent = "No public date signals";
            }
        }

        // Avatars widget
        var wAvatars = document.getElementById("widget-avatars");
        var wAvatarsTitle = document.getElementById("widget-avatars-title");
        var wAvatarsContent = document.getElementById("widget-avatars-content");
        if (wAvatars && wAvatarsTitle && wAvatarsContent) {
            if (avatars.length > 0) {
                wAvatars.style.display = "flex";
                wAvatarsTitle.textContent = "Profile pictures (" + avatars.length + ")";
                wAvatarsContent.innerHTML = "";
                avatars.slice(0, 24).forEach(function (av) {
                    var img = document.createElement("img");
                    img.className = "overview-avatar-thumb";
                    img.src = av.url;
                    img.alt = av.name;
                    img.title = av.name + " (" + av.platform + ")";
                    img.addEventListener("click", function () {
                        highlightPlatformCard(av.platformId);
                    });
                    wAvatarsContent.appendChild(img);
                });
            } else {
                wAvatars.style.display = "none";
            }
        }

        // Banners widget
        var wBanners = document.getElementById("widget-banners");
        var wBannersTitle = document.getElementById("widget-banners-title");
        var wBannersContent = document.getElementById("widget-banners-content");
        if (wBanners && wBannersTitle && wBannersContent) {
            if (banners.length > 0) {
                wBanners.style.display = "flex";
                wBannersTitle.textContent = "Banners (" + banners.length + ")";
                wBannersContent.innerHTML = "";
                banners.slice(0, 8).forEach(function (bn) {
                    var div = document.createElement("div");
                    div.className = "overview-banner-thumb";
                    div.style.backgroundImage = "url(" + escapeUrl(bn.url) + ")";
                    div.title = bn.platform;
                    div.addEventListener("click", function () {
                        highlightPlatformCard(bn.platformId);
                    });
                    wBannersContent.appendChild(div);
                });
            } else {
                wBanners.style.display = "none";
            }
        }

        // Emails widget (Picture 2)
        var wEmails = document.getElementById("widget-emails");
        var wEmailsTitle = document.getElementById("widget-emails-title");
        var wEmailsContent = document.getElementById("widget-emails-content");
        var emailKeys = Object.keys(emails);
        if (wEmails && wEmailsTitle && wEmailsContent) {
            if (emailKeys.length > 0) {
                wEmails.style.display = "flex";
                wEmailsTitle.textContent = "Emails (" + emailKeys.length + ")";
                wEmailsContent.innerHTML = "";
                emailKeys.slice(0, 10).forEach(function (em) {
                    var tag = document.createElement("button");
                    tag.className = "overview-tag";
                    tag.type = "button";
                    tag.textContent = em;
                    tag.title = em;
                    tag.addEventListener("click", function () {
                        if (quickFilterInput) {
                            quickFilterInput.value = em;
                            applyQuickFilter(em);
                        }
                    });
                    wEmailsContent.appendChild(tag);
                });
            } else {
                wEmails.style.display = "none";
            }
        }

        // Locations widget
        var wLoc = document.getElementById("widget-locations");
        var wLocTitle = document.getElementById("widget-locations-title");
        var wLocContent = document.getElementById("widget-locations-content");
        var locKeys = Object.keys(locations);
        if (wLoc && wLocTitle && wLocContent) {
            if (locKeys.length > 0) {
                wLoc.style.display = "flex";
                wLocTitle.textContent = "Locations (" + locKeys.length + ")";
                wLocContent.innerHTML = "";
                locKeys.slice(0, 15).forEach(function (loc) {
                    var tag = document.createElement("button");
                    tag.className = "overview-tag";
                    tag.type = "button";
                    tag.textContent = loc;
                    tag.title = loc;
                    tag.addEventListener("click", function () {
                        if (quickFilterInput) {
                            quickFilterInput.value = loc;
                            applyQuickFilter(loc);
                        }
                    });
                    wLocContent.appendChild(tag);
                });
            } else {
                wLoc.style.display = "none";
            }
        }

        // Usernames widget
        var wUser = document.getElementById("widget-usernames");
        var wUserTitle = document.getElementById("widget-usernames-title");
        var wUserContent = document.getElementById("widget-usernames-content");
        var userKeys = Object.keys(usernames);
        if (wUser && wUserTitle && wUserContent) {
            if (userKeys.length > 0) {
                wUser.style.display = "flex";
                wUserTitle.textContent = "Usernames (" + userKeys.length + ")";
                wUserContent.innerHTML = "";
                userKeys.slice(0, 10).forEach(function (u) {
                    var tag = document.createElement("span");
                    tag.className = "overview-tag";
                    tag.textContent = "@" + u;
                    tag.title = "@" + u;
                    wUserContent.appendChild(tag);
                });
            } else {
                wUser.style.display = "none";
            }
        }

        // Names widget
        var wNames = document.getElementById("widget-names");
        var wNamesTitle = document.getElementById("widget-names-title");
        var wNamesContent = document.getElementById("widget-names-content");
        // Drop parser noise: status strings are not names.
        var NAME_NOISE = /^(not found|user not found|no name|n\/a|signup|login|untitled)$/i;
        var nameKeys = Object.keys(names).filter(function (n) {
            return n && !NAME_NOISE.test(String(n).trim());
        });
        if (wNames && wNamesTitle && wNamesContent) {
            if (nameKeys.length > 0) {
                wNames.style.display = "flex";
                wNamesTitle.textContent = "Names (" + nameKeys.length + ")";
                wNamesContent.innerHTML = "";
                nameKeys.slice(0, 10).forEach(function (n) {
                    var tag = document.createElement("span");
                    tag.className = "overview-tag";
                    tag.textContent = n;
                    tag.title = n;
                    wNamesContent.appendChild(tag);
                });
            } else {
                wNames.style.display = "none";
            }
        }

        overviewWidgets.style.display = "grid";
    }

    function highlightPlatformCard(platformId) {
        if (!platformId) return;
        var card = resultsCards.querySelector('[data-platform="' + platformId + '"]');
        if (card) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            card.style.outline = "2px solid var(--accent)";
            setTimeout(function () {
                card.style.outline = "";
            }, 2000);
        }
    }

    function applyQuickFilter(term) {
        if (!term || !term.trim()) {
            resultsOrder = (currentFilter ? originalResultsOrder.filter(function (id) {
                return id === currentFilter;
            }) : originalResultsOrder.slice());
            if (quickFilterClear) quickFilterClear.style.display = "none";
        } else {
            term = term.trim().toLowerCase();
            if (quickFilterClear) quickFilterClear.style.display = "inline";
            var baseList = currentFilter ? originalResultsOrder.filter(function (id) {
                return id === currentFilter;
            }) : originalResultsOrder;

            resultsOrder = baseList.filter(function (id) {
                var r = resultsMap[id];
                if (!r) return false;
                var p = r.profile || {};
                var match = (r.platform_name && r.platform_name.toLowerCase().indexOf(term) !== -1) ||
                            (r.platform_id && r.platform_id.toLowerCase().indexOf(term) !== -1) ||
                            (p.display_name && p.display_name.toLowerCase().indexOf(term) !== -1) ||
                            (p.username && p.username.toLowerCase().indexOf(term) !== -1) ||
                            (p.bio && p.bio.toLowerCase().indexOf(term) !== -1) ||
                            (p.description && p.description.toLowerCase().indexOf(term) !== -1) ||
                            (p.location && p.location.toLowerCase().indexOf(term) !== -1);
                return match;
            });
        }
        renderCurrentView();
    }

    function sortResults(criterion) {
        currentSort = criterion;
        if (criterion === "default") {
            resultsOrder = originalResultsOrder.slice();
        } else if (criterion === "platform") {
            resultsOrder.sort(function (a, b) {
                var rA = resultsMap[a];
                var rB = resultsMap[b];
                var nA = (rA && (rA.platform_name || rA.platform_id) || "").toLowerCase();
                var nB = (rB && (rB.platform_name || rB.platform_id) || "").toLowerCase();
                return nA.localeCompare(nB);
            });
        } else if (criterion === "name") {
            resultsOrder.sort(function (a, b) {
                var rA = resultsMap[a];
                var rB = resultsMap[b];
                var nA = (rA && rA.profile && (rA.profile.display_name || rA.profile.username) || "").toLowerCase();
                var nB = (rB && rB.profile && (rB.profile.display_name || rB.profile.username) || "").toLowerCase();
                return nA.localeCompare(nB);
            });
        } else if (criterion === "followers") {
            resultsOrder.sort(function (a, b) {
                var rA = resultsMap[a];
                var rB = resultsMap[b];
                var fA = (rA && rA.profile && (rA.profile.followers_count || rA.profile.follower_count) || 0);
                var fB = (rB && rB.profile && (rB.profile.followers_count || rB.profile.follower_count) || 0);
                return fB - fA;
            });
        }
        renderCurrentView();
    }

    function exportResults(format) {
        var hits = resultsOrder.map(function (id) { return resultsMap[id]; }).filter(function (r) { return r && r.exists; });
        if (!hits.length) {
            alert("No results to export yet.");
            return;
        }
        var filename = "fingerprint_" + (currentQuery || "search") + "." + format;
        if (format === "json") {
            var blob = new Blob([JSON.stringify(hits, null, 2)], { type: "application/json" });
            downloadBlob(blob, filename);
        } else if (format === "csv") {
            var headers = ["Platform", "Name", "Username", "URL", "Location", "Followers", "Joined"];
            var rows = hits.map(function (r) {
                var p = r.profile || {};
                return [
                    r.platform_name || r.platform_id || "",
                    p.display_name || "",
                    p.username || "",
                    r.profile_url || "",
                    p.location || "",
                    p.followers_count || p.follower_count || "",
                    p.joined_date || p.created_at || ""
                ].map(function (val) {
                    return '"' + String(val).replace(/"/g, '""') + '"';
                }).join(",");
            });
            var csv = [headers.join(",")].concat(rows).join("\n");
            var blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
            downloadBlob(blob, filename);
        }
    }

    function downloadBlob(blob, filename) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
    }

    function initials(str) {
        if (!str) return "?";
        var parts = str.trim().split(/\s+/);
        if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
        return (parts[0].slice(0, 1) + parts[parts.length - 1].slice(0, 1)).toUpperCase();
    }

    function allFields(r) {
        var out = [];
        var p = r.profile || {};
        if (p.display_name) out.push({ label: "Display name", value: p.display_name });
        if (p.username) out.push({ label: "Username", value: "@" + p.username });
        if (p.bio) out.push({ label: "Bio", value: p.bio });
        if (p.description) out.push({ label: "Description", value: p.description });
        if (p.location) out.push({ label: "Location", value: p.location });
        if (p.website) out.push({ label: "Website", value: p.website });
        if (p.followers_count !== null && p.followers_count !== undefined) out.push({ label: "Followers", value: fmtCount(p.followers_count) });
        if (p.following_count !== null && p.following_count !== undefined) out.push({ label: "Following", value: fmtCount(p.following_count) });
        if (p.posts_count !== null && p.posts_count !== undefined) out.push({ label: "Posts", value: fmtCount(p.posts_count) });
        if (p.public_repos_count !== null && p.public_repos_count !== undefined) out.push({ label: "Repos", value: fmtCount(p.public_repos_count) });
        if (p.public_gists_count !== null && p.public_gists_count !== undefined) out.push({ label: "Gists", value: fmtCount(p.public_gists_count) });
        if (p.karma !== null && p.karma !== undefined) out.push({ label: "Karma", value: fmtCount(p.karma) });
        if (p.post_karma !== null && p.post_karma !== undefined) out.push({ label: "Post karma", value: fmtCount(p.post_karma) });
        if (p.comment_karma !== null && p.comment_karma !== undefined) out.push({ label: "Comment karma", value: fmtCount(p.comment_karma) });
        if (p.follower_count !== null && p.follower_count !== undefined) out.push({ label: "Followers", value: fmtCount(p.follower_count) });
        if (p.following_count !== null && p.following_count !== undefined) out.push({ label: "Following", value: fmtCount(p.following_count) });
        if (p.followers_count !== null && p.followers_count !== undefined) {
            // already added above, skip duplicate
        }
        if (p.created_at) out.push({ label: "Created", value: formatJoinedDate(p.created_at) });
        if (p.joined_date) out.push({ label: "Joined", value: p.joined_date });
        if (p.last_logoff) out.push({ label: "Last active", value: timeAgo(p.last_logoff) });
        if (p.last_active) out.push({ label: "Last active", value: timeAgo(p.last_active) });
        if (p.profile_url) out.push({ label: "Profile", value: p.profile_url });
        if (p.avatar_url) out.push({ label: "Avatar", value: p.avatar_url });
        if (p.banner_url) out.push({ label: "Banner", value: p.banner_url });
        if (p.is_private !== null && p.is_private !== undefined) out.push({ label: "Visibility", value: p.is_private ? "Private" : "Public" });
        if (p.playcount !== null && p.playcount !== undefined) out.push({ label: "Play count", value: fmtCount(p.playcount) });
        if (p.scrobbles !== null && p.scrobbles !== undefined) out.push({ label: "Scrobbles", value: fmtCount(p.scrobbles) });
        if (p.track_count !== null && p.track_count !== undefined) out.push({ label: "Tracks", value: fmtCount(p.track_count) });
        if (p.playlist_count !== null && p.playlist_count !== undefined) out.push({ label: "Playlists", value: fmtCount(p.playlist_count) });
        if (p.appreciation_count !== null && p.appreciation_count !== undefined) out.push({ label: "Appreciations", value: fmtCount(p.appreciation_count) });
        if (p.view_count !== null && p.view_count !== undefined) out.push({ label: "Views", value: fmtCount(p.view_count) });
        if (p.comments_received_count !== null && p.comments_received_count !== undefined) out.push({ label: "Comments", value: fmtCount(p.comments_received_count) });
        if (p.collaborations_count !== null && p.collaborations_count !== undefined) out.push({ label: "Collaborations", value: fmtCount(p.collaborations_count) });
        if (p.subscriber_count !== null && p.subscriber_count !== undefined) out.push({ label: "Subscribers", value: fmtCount(p.subscriber_count) });
        if (p.game_count !== null && p.game_count !== undefined) out.push({ label: "Games", value: fmtCount(p.game_count) });
        if (p.books_count !== null && p.books_count !== undefined) out.push({ label: "Books", value: fmtCount(p.books_count) });
        if (p.reviews_count !== null && p.reviews_count !== undefined) out.push({ label: "Reviews", value: fmtCount(p.reviews_count) });
        if (p.discogs_user && p.discogs_user !== "") out.push({ label: "Username", value: "@" + p.discogs_user });
        if (p.headline) out.push({ label: "Headline", value: p.headline });
        if (p.description) {
            // avoid duplicate with bio
        }

        // extra dict fields
        var extra = p.extra;
        if (extra && typeof extra === "object") {
            Object.keys(extra).forEach(function (k) {
                var v = extra[k];
                if (typeof v === "string" && v) {
                    out.push({ label: k.replace(/_/g, " ").replace(/\b\w/g, function (c) { return c.toUpperCase(); }), value: v });
                } else if (typeof v === "number" && !isNaN(v)) {
                    out.push({ label: k.replace(/_/g, " ").replace(/\b\w/g, function (c) { return c.toUpperCase(); }), value: fmtCount(v) });
                } else if (typeof v === "boolean") {
                    out.push({ label: k.replace(/_/g, " ").replace(/\b\w/g, function (c) { return c.toUpperCase(); }), value: v ? "Yes" : "No" });
                }
            });
        }

        // Dedupe by label
        var seen = {};
        return out.filter(function (f) {
            var key = f.label.toLowerCase();
            if (seen[key]) return false;
            seen[key] = true;
            return true;
        });
    }

    function escapeHtml(s) {
        return String(s)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function escapeAttr(s) {
        return escapeHtml(s);
    }

    function escapeUrl(s) {
        return String(s).replace(/\s/g, "%20");
    }

    /* ---------- Render table ---------- */
    function renderTable() {
        resultsTbody.innerHTML = "";
        resultsOrder.forEach(function (platformId) {
            var r = resultsMap[platformId];
            if (!r) return;
            if (!r.exists) return; // table rows only for hits
            resultsTbody.appendChild(buildTableRow(r));
        });
    }

    function buildTableRow(r) {
        var tr = document.createElement("tr");
        var p = r.profile || {};
        var platformHost = guessPlatformHost(r.platform_id);
        var profileUrl = r.profile_url || ("https://" + platformHost + "/" + (r.profile && r.profile.username ? r.profile.username : ""));

        // platform cell
        var tdPlat = document.createElement("td");
        var platWrap = document.createElement("div");
        platWrap.className = "trow-platform";
        var pi = document.createElement("span");
        pi.className = "trow-favicon";
        var piImg = document.createElement("img");
        piImg.alt = r.platform_name;
        bindFavicon(piImg, r.platform_id, function () { pi.style.background = "var(--border)"; });
        pi.appendChild(piImg);
        platWrap.appendChild(pi);
        var piName = document.createElement("span");
        piName.textContent = r.platform_name || r.platform_id;
        platWrap.appendChild(piName);
        tdPlat.appendChild(platWrap);
        tr.appendChild(tdPlat);

        // name (clickable to profile)
        var tdName = document.createElement("td");
        var nameEl = document.createElement("span");
        nameEl.className = "trow-name";
        nameEl.textContent = p.display_name || "—";
        if (profileUrl && p.display_name) {
            nameEl.style.cursor = "pointer";
            nameEl.title = "Open profile";
            nameEl.addEventListener("click", function (e) {
                e.preventDefault();
                window.open(profileUrl, "_blank", "noopener");
            });
        }
        tdName.appendChild(nameEl);
        tr.appendChild(tdName);

        // handle (clickable to profile)
        var tdHandle = document.createElement("td");
        var handleText = (p.username ? "@" + p.username : (p.did ? p.did : "—"));
        var handleEl = document.createElement("span");
        handleEl.className = "trow-handle";
        handleEl.textContent = handleText;
        if (profileUrl && (p.username || p.did)) {
            handleEl.style.cursor = "pointer";
            handleEl.title = "Open profile";
            handleEl.addEventListener("click", function (e) {
                e.preventDefault();
                window.open(profileUrl, "_blank", "noopener");
            });
        }
        tdHandle.appendChild(handleEl);
        tr.appendChild(tdHandle);

        // followers
        var tdFol = document.createElement("td");
        var folVal = p.followers_count !== null && p.followers_count !== undefined ? fmtCount(p.followers_count) :
                     p.follower_count !== null && p.follower_count !== undefined ? fmtCount(p.follower_count) : "—";
        tdFol.innerHTML = '<span class="trow-num">' + escapeHtml(folVal) + '</span>';
        tr.appendChild(tdFol);

        // location
        var tdLoc = document.createElement("td");
        tdLoc.className = "trow-muted";
        tdLoc.textContent = p.location || "—";
        tr.appendChild(tdLoc);

        // joined
        var tdJoined = document.createElement("td");
        tdJoined.className = "trow-muted";
        var joined = formatJoinedDate(p.created_at || p.joined_date || "");
        tdJoined.textContent = joined || "—";
        tr.appendChild(tdJoined);

        // active
        var tdActive = document.createElement("td");
        tdActive.className = "trow-muted";
        var active = p.last_logoff || p.last_active || "";
        tdActive.textContent = active ? timeAgo(active) : "—";
        tr.appendChild(tdActive);

        // link cell
        var tdLink = document.createElement("td");
        tdLink.style.width = "60px";
        if (profileUrl) {
            var a = document.createElement("a");
            a.href = profileUrl;
            a.target = "_blank";
            a.rel = "noopener";
            a.textContent = "Open";
            a.className = "trow-handle";
            a.style.textDecoration = "underline";
            a.style.textUnderlineOffset = "2px";
            tdLink.appendChild(a);
        }
        tr.appendChild(tdLink);

        return tr;
    }

    function escN(s) {
        // number-safe escape
        return String(s).replace(/[<>&"']/g, function (c) {
            return { "<":"&lt;", ">":"&gt;", "&":"&amp;", '"':"&quot;", "'":"&#39;" }[c];
        });
    }

    /* ---------- Platform filter sidebar ---------- */
    function buildPlatformList() {
        platformList.innerHTML = "";
        var sorted = Object.keys(platformHits).sort(function (a, b) {
            return (platformHits[b] || 0) - (platformHits[a] || 0) ||
                (allPlatformIds.indexOf(a) - allPlatformIds.indexOf(b));
        });

        // Also include platforms that were checked but had 0 hits (so filter shows all)
        resultsOrder.forEach(function (id) {
            if (!platformHits[id]) {
                platformHits[id] = 0;
            }
        });

        var allIds = resultsOrder.slice();
        allIds.forEach(function (id) {
            if (!platformHits[id]) platformHits[id] = 0;
        });

        var ordered = allIds.slice().sort(function (a, b) {
            return (platformHits[b] || 0) - (platformHits[a] || 0) ||
                (allIds.indexOf(a) - allIds.indexOf(b));
        });

        ordered.forEach(function (platformId) {
            var cnt = platformHits[platformId] || 0;
            var li = document.createElement("li");
            li.className = "platform-item" + (cnt > 0 ? " platform-item-hit" : "");
            if (currentFilter === platformId) {
                li.classList.add("selected");
            }
            var nameSpan = document.createElement("span");
            nameSpan.className = "platform-item-filter";
            nameSpan.textContent = (resultsMap[platformId] && resultsMap[platformId].platform_name) || platformId;
            li.appendChild(nameSpan);
            var cntSpan = document.createElement("span");
            cntSpan.className = "platform-item-count";
            cntSpan.textContent = cnt;
            li.appendChild(cntSpan);
            li.addEventListener("click", function () {
                if (currentFilter === platformId) {
                    currentFilter = null;
                } else {
                    currentFilter = platformId;
                }
                applyFilter();
            });
            platformList.appendChild(li);
        });

        clearFiltersBtn.style.display = currentFilter ? "" : "none";
    }

    var currentFilter = null;
    var originalResultsOrder = [];  // Preserve arrival order for filter reset

    function applyFilter() {
        var filtered = currentFilter
            ? (originalResultsOrder.length ? originalResultsOrder.filter(function (id) { return id === currentFilter; }) : resultsOrder.filter(function (id) { return id === currentFilter; }))
            : (originalResultsOrder.length ? originalResultsOrder.slice() : resultsOrder.slice());
        resultsOrder = filtered;
        renderCurrentView();
        buildPlatformList();
    }

    function renderCurrentView() {
        if (currentView === "cards") {
            resultsCards.style.display = resultsOrder.length ? "" : "none";
            resultsTableWrap.style.display = "none";
            renderCards();
        } else {
            resultsTableWrap.style.display = resultsOrder.length ? "" : "none";
            resultsCards.style.display = "none";
            renderTable();
        }
        if (resultsOrder.length === 0) {
            resultsCards.style.display = "none";
            resultsTableWrap.style.display = "none";
        }
    }

    clearFiltersBtn.addEventListener("click", function () {
        currentFilter = null;
        applyFilter();
    });

    /* ---------- View toggle ---------- */
    viewCards.addEventListener("click", function () {
        if (currentView === "cards") return;
        currentView = "cards";
        viewCards.classList.add("active");
        viewTable.classList.remove("active");
        viewCards.setAttribute("aria-pressed", "true");
        viewTable.setAttribute("aria-pressed", "false");
        renderCurrentView();
    });

    viewTable.addEventListener("click", function () {
        if (currentView === "table") return;
        currentView = "table";
        viewTable.classList.add("active");
        viewCards.classList.remove("active");
        viewTable.setAttribute("aria-pressed", "true");
        viewCards.setAttribute("aria-pressed", "false");
        renderCurrentView();
    });

    /* ---------- Search ---------- */
    function startSearch(query) {
        if (!query || !query.trim()) {
            searchInput.focus();
            return;
        }
        query = query.trim();
        if (currentSource) {
            try { currentSource.close(); } catch (err) { /* ignore */ }
            currentSource = null;
        }
        currentQuery = query;
        currentFilter = null;
        resultsMap = {};
        platformHits = {};
        resultsOrder = [];
        allPlatformIds = [];
        searchInProgress = true;
        searchInput.disabled = true;
        searchBtn.disabled = true;
        showLoading();

        var activeTab = document.querySelector(".tab-pill.active") || document.querySelector(".tab.active");
        var currentType = (activeTab && activeTab.getAttribute("data-tab")) || "username";
        var url = "/stream?q=" + encodeURIComponent(query) + "&type=" + encodeURIComponent(currentType);
        currentSource = new window.EventSource(url);

        currentSource.addEventListener("open", function () {
            // connected
        });

        currentSource.addEventListener("result", function (e) {
            var data;
            try { data = JSON.parse(e.data); } catch (err) { return; }
            if (!data || !data.platform_id) return;

            resultsMap[data.platform_id] = data;
            if (data.exists && !resultsOrder.some(function (id) { return id === data.platform_id; })) {
                resultsOrder.push(data.platform_id);
            } else if (!data.exists && !resultsOrder.some(function (id) { return id === data.platform_id; })) {
                resultsOrder.push(data.platform_id);
            }
            // Preserve original arrival order for filter reset
            originalResultsOrder = resultsOrder.slice();
            if (data.exists && data.platform_id) {
                platformHits[data.platform_id] = (platformHits[data.platform_id] || 0) + 1;
            } else if (data.platform_id && !platformHits[data.platform_id]) {
                platformHits[data.platform_id] = platformHits[data.platform_id] || 0;
            }
            renderStreamItem(data);
            // update stream count
            var hitCount = Object.keys(platformHits).filter(function (id) { return platformHits[id] > 0; }).length;
            streamCount.textContent = hitCount + " found";
        });

        currentSource.addEventListener("done", function (e) {
            var data;
            try { data = JSON.parse(e.data); } catch (err) { data = null; }
            if (currentSource) {
                try { currentSource.close(); } catch (err) { /* ignore */ }
            }
            currentSource = null;
            searchInProgress = false;
            searchInput.disabled = false;
            searchBtn.disabled = false;
            if (data && data.platform_hits) {
                Object.keys(data.platform_hits).forEach(function (key) {
                    if (!platformHits[key] || data.platform_hits[key] > platformHits[key]) {
                        platformHits[key] = data.platform_hits[key];
                    }
                });
            }
            showResults(data);
        });

        currentSource.addEventListener("error", function () {
            if (currentSource) {
                try { currentSource.close(); } catch (err) { /* ignore */ }
                currentSource = null;
            }
            searchInProgress = false;
            searchInput.disabled = false;
            searchBtn.disabled = false;
            showError("Connection to the search engine was lost. Check that the dashboard is running and try again.");
        });
    }

    searchBtn.addEventListener("click", function () {
        startSearch(searchInput.value);
    });

    var bundleBtn = document.getElementById("bundle-btn");
    if (bundleBtn) {
        bundleBtn.addEventListener("click", function () {
            var q = (searchInput.value || "").trim();
            if (!q) return;
            var activeTab = document.querySelector(".search-type-tab.is-active, .search-type-tab.active");
            var type = (activeTab && activeTab.getAttribute("data-tab")) || "username";
            window.location.href = "/api/bundle?q=" + encodeURIComponent(q) + "&type=" + encodeURIComponent(type);
        });
    }

    searchInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
            e.preventDefault();
            startSearch(searchInput.value);
        }
    });

    /* ---------- Theme toggle (dark/light mode) ---------- */
    var themeToggleBtn = document.getElementById("theme-toggle");
    if (themeToggleBtn) {
        themeToggleBtn.addEventListener("click", function () {
            document.documentElement.classList.toggle("dark");
            document.body.classList.toggle("dark");
            var isDark = document.body.classList.contains("dark");
            localStorage.setItem("fp-theme", isDark ? "dark" : "light");
            themeToggleBtn.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
            themeToggleBtn.title = isDark ? "Switch to light mode" : "Switch to dark mode";
            var icon = themeToggleBtn.querySelector(".theme-icon");
            if (icon) {
                icon.textContent = isDark ? "◑" : "◐";
            }
        });
    }

    /* ---------- Search type tabs ---------- */
    document.querySelectorAll(".tab, .tab-pill").forEach(function (tabBtn) {
        tabBtn.addEventListener("click", function () {
            // Remove active class from all tabs
            document.querySelectorAll(".tab, .tab-pill").forEach(function (t) {
                t.classList.remove("active");
                t.setAttribute("aria-selected", "false");
            });
            // Add active to clicked
            tabBtn.classList.add("active");
            tabBtn.setAttribute("aria-selected", "true");
            // Update input placeholder based on selected tab
            var selectedType = tabBtn.getAttribute("data-tab");
            if (selectedType === "email") {
                searchInput.placeholder = "Enter an email address...";
            } else if (selectedType === "phone") {
                searchInput.placeholder = "Enter a phone number (+1234567890)...";
            } else {
                searchInput.placeholder = "Enter a username...";
            }
        });
    });

    /* ---------- Example chips ---------- */
    document.querySelectorAll(".example-chip").forEach(function (chip) {
        chip.addEventListener("click", function () {
            var val = chip.getAttribute("data-query") || chip.getAttribute("data-example");
            if (val) {
                searchInput.value = val;
                startSearch(val);
            }
        });
    });

    /* ---------- History query buttons ---------- */
    document.querySelectorAll(".history-query-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
            var q = btn.getAttribute("data-query");
            if (q) {
                searchInput.value = q;
                startSearch(q);
            }
        });
    });

    /* ---------- Retry ---------- */
    retryBtn.addEventListener("click", function () {
        if (currentQuery) {
            startSearch(currentQuery);
        } else {
            searchInput.focus();
        }
    });

    /* ---------- Theme persistence (localStorage) ---------- */
    (function () {
        var savedTheme = localStorage.getItem("fp-theme");
        if (savedTheme === "dark") {
            document.documentElement.classList.add("dark");
            document.body.classList.add("dark");
        } else if (savedTheme === "light") {
            /* the server renders the page dark by default, so light has to be
               an explicit removal on both elements, not just "not added" */
            document.documentElement.classList.remove("dark");
            document.body.classList.remove("dark");
        }
        // Apply after init so the toggle icon matches
        var btn = document.getElementById("theme-toggle");
        if (btn) {
            var isDark = document.body.classList.contains("dark");
            btn.querySelector(".theme-icon").textContent = isDark ? "◑" : "◐";
            btn.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
            btn.title = isDark ? "Switch to light mode" : "Switch to dark mode";
        }
    })();

    /* ---------- Results Toolbar Controls (Picture 3) ---------- */
    if (quickFilterInput) {
        quickFilterInput.addEventListener("input", function () {
            applyQuickFilter(this.value);
        });
    }

    if (quickFilterClear) {
        quickFilterClear.addEventListener("click", function () {
            quickFilterInput.value = "";
            applyQuickFilter("");
        });
    }

    if (filterToggleBtn) {
        filterToggleBtn.addEventListener("click", function (e) {
            e.stopPropagation();
            var flyout = document.getElementById("platform-flyout");
            if (flyout) {
                var isOpen = flyout.style.display === "block";
                flyout.style.display = isOpen ? "none" : "block";
                filterToggleBtn.classList.toggle("active", !isOpen);
            } else if (platformSidebar) {
                var isHidden = platformSidebar.style.display === "none";
                platformSidebar.style.display = isHidden ? "" : "none";
                filterToggleBtn.classList.toggle("active", isHidden);
            }
        });
    }

    var platformFlyoutEl = document.getElementById("platform-flyout");
    if (platformFlyoutEl) {
        platformFlyoutEl.addEventListener("click", function (e) {
            e.stopPropagation();
        });
    }

    // Keyboard shortcut (⌘K or Ctrl+K) to focus search
    document.addEventListener("keydown", function (e) {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            if (searchInput) {
                searchInput.focus();
                searchInput.select();
            }
        }
    });

    if (sortBtn && sortMenu) {
        sortBtn.addEventListener("click", function (e) {
            e.stopPropagation();
            var isOpen = sortMenu.style.display === "flex";
            sortMenu.style.display = isOpen ? "none" : "flex";
            sortBtn.setAttribute("aria-expanded", String(!isOpen));
            if (exportMenu) exportMenu.style.display = "none";
            var flyout = document.getElementById("platform-flyout");
            if (flyout) flyout.style.display = "none";
        });

        document.querySelectorAll("#sort-menu .dropdown-item").forEach(function (item) {
            item.addEventListener("click", function () {
                var sortVal = item.getAttribute("data-sort");
                document.querySelectorAll("#sort-menu .dropdown-item").forEach(function (i) { i.classList.remove("active"); });
                item.classList.add("active");
                if (sortLabel) sortLabel.textContent = item.textContent;
                sortResults(sortVal);
                sortMenu.style.display = "none";
                sortBtn.setAttribute("aria-expanded", "false");
            });
        });
    }

    if (exportBtn && exportMenu) {
        exportBtn.addEventListener("click", function (e) {
            e.stopPropagation();
            var isOpen = exportMenu.style.display === "flex";
            exportMenu.style.display = isOpen ? "none" : "flex";
            exportBtn.setAttribute("aria-expanded", String(!isOpen));
            if (sortMenu) sortMenu.style.display = "none";
            var flyout = document.getElementById("platform-flyout");
            if (flyout) flyout.style.display = "none";
        });

        if (exportJsonBtn) {
            exportJsonBtn.addEventListener("click", function () {
                exportResults("json");
                exportMenu.style.display = "none";
                exportBtn.setAttribute("aria-expanded", "false");
            });
        }

        if (exportCsvBtn) {
            exportCsvBtn.addEventListener("click", function () {
                exportResults("csv");
                exportMenu.style.display = "none";
                exportBtn.setAttribute("aria-expanded", "false");
            });
        }
    }

    // Close dropdowns and flyouts on outside click
    document.addEventListener("click", function () {
        if (sortMenu) sortMenu.style.display = "none";
        if (exportMenu) exportMenu.style.display = "none";
        var flyout = document.getElementById("platform-flyout");
        if (flyout) flyout.style.display = "none";
        if (sortBtn) sortBtn.setAttribute("aria-expanded", "false");
        if (exportBtn) exportBtn.setAttribute("aria-expanded", "false");
    });

    /* ---------- Init ---------- */
    showEmpty();
})();
