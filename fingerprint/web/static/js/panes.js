/* NOMEN panes — People Search, Data Search, History, Settings.
 *
 * The social pane keeps its own machinery in app.js; this file owns everything
 * that was previously a dead sidebar anchor. No framework, no build step.
 */
(function () {
    "use strict";

    var PANES = ["social", "people", "data", "ip", "graph", "watchlist", "batch", "history", "settings"];
    var navItems = document.querySelectorAll(".sidebar-nav-item");
    var currentPane = "social";

    /* ---------------- pane routing ---------------- */

    function paneFromHash() {
        var h = (location.hash || "").replace("#", "").trim();
        return PANES.indexOf(h) >= 0 ? h : "social";
    }

    function showPane(name, push) {
        if (PANES.indexOf(name) < 0) name = "social";
        currentPane = name;
        document.querySelectorAll(".nm-pane").forEach(function (el) {
            el.classList.toggle("is-active", el.getAttribute("data-pane") === name);
        });
        navItems.forEach(function (a) {
            var target = (a.getAttribute("href") || "").replace("#", "");
            a.classList.toggle("active", target === name || (name === "social" && a.getAttribute("href") === "/"));
        });
        if (push && location.hash !== "#" + name && name !== "social") {
            history.replaceState(null, "", "#" + name);
        } else if (push && name === "social") {
            history.replaceState(null, "", location.pathname);
        }
        if (name === "history") loadHistory();
        if (name === "settings") loadSettings();
    }

    navItems.forEach(function (item) {
        item.addEventListener("click", function (e) {
            var href = item.getAttribute("href") || "";
            if (href.charAt(0) !== "#") return; // brand link
            e.preventDefault();
            showPane(href.slice(1), true);
        });
    });

    window.addEventListener("hashchange", function () { showPane(paneFromHash(), false); });

    /* ---------------- streaming search helper ---------------- */

    function streamSearch(query, type, onResult) {
        return new Promise(function (resolve) {
            var url = "/stream?q=" + encodeURIComponent(query) + "&type=" + encodeURIComponent(type);
            var src = new EventSource(url);
            var summary = null;
            src.addEventListener("result", function (e) {
                try { onResult(JSON.parse(e.data)); } catch (err) { /* ignore malformed frame */ }
            });
            src.addEventListener("done", function (e) {
                try { summary = JSON.parse(e.data); } catch (err) { summary = null; }
                src.close();
                resolve(summary);
            });
            src.addEventListener("error", function () {
                src.close();
                resolve(summary || { error: "Stream failed — is the local node still running?" });
            });
        });
    }

    /* ---------------- card rendering ---------------- */

    function esc(s) {
        return String(s == null ? "" : s).replace(/[<>&"']/g, function (c) {
            return { "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&#39;" }[c];
        });
    }

    function kv(label, value, mono) {
        if (value === null || value === undefined || value === "") return "";
        return '<div class="nm-kv-row"><span class="nm-kv-key">' + esc(label) + "</span>" +
            '<span class="nm-kv-val' + (mono ? " mono" : "") + '">' + esc(value) + "</span></div>";
    }

    function cardHead(title, subtitle, status) {
        var badgeClass = status === true ? "found" : status === false ? "miss" : "error";
        var badgeText = status === true ? "found" : status === false ? "no match" : "unresolved";
        return '<div class="nm-card-head"><span class="nm-card-title">' + esc(title) + "</span>" +
            '<span class="nm-badge ' + badgeClass + '">' + badgeText + "</span>" +
            (subtitle ? '<span class="nm-card-sub">' + esc(subtitle) + "</span>" : "") + "</div>";
    }

    function listBlock(label, items) {
        if (!items || !items.length) return "";
        return '<div class="nm-section-label">' + esc(label) + '</div><ul class="nm-list">' +
            items.map(function (i) { return "<li>" + i + "</li>"; }).join("") + "</ul>";
    }

    function renderPeopleCard(r) {
        var p = r.profile || {};
        var extra = p.extra || {};
        var matches = extra.matches || [];
        var html = cardHead(r.platform_name || "People Search", p.display_name || "", r.exists);
        if (r.error) html += '<p class="nm-error">' + esc(r.error) + "</p>";
        html += '<div class="nm-kv">' +
            kv("Name", p.display_name) +
            kv("Place hint", p.location) +
            kv("Candidates probed", (extra.candidates || []).length) +
            kv("Exact handle matches", extra.exact_matches) +
            kv("Blocked probes", extra.blocked_probes) +
            kv("Platforms hit", (extra.platforms_hit || []).join(", ")) +
            "</div>";
        if (matches.length) {
            html += listBlock("Matches", matches.map(function (m) {
                var tag = m.exact ? '<span class="nm-badge found">exact</span>' : '<span class="nm-badge">similar</span>';
            return tag + ' <a class="nm-link" href="' + esc(m.url || "#") + '" target="_blank" rel="noopener">' +
                    esc(m.platform + " · @" + m.handle) + "</a>" +
                    (m.name ? " — " + esc(m.name) : "") +
                    (m.candidate ? ' <span class="nm-card-sub">(from ' + esc(m.candidate) + ")</span>" : "");
            }));
        }
        html += listBlock("Handle shapes tried", (extra.candidates || []).map(function (c) {
            return '<span class="nm-kv-val mono">' + esc(c) + "</span>";
        }));
        return '<div class="nm-card">' + html + "</div>";
    }

    function renderDataCard(r) {
        var p = r.profile || {};
        var e = p.extra || {};
        var dns = e.dns || {}, http_ = e.http || {}, tls = e.tls || {}, who = e.whois || {};
        var html = cardHead(r.platform_name || "Data Search", p.username || "", r.exists);
        if (r.error) html += '<p class="nm-error">' + esc(r.error) + "</p>";
        html += '<div class="nm-kv">' +
            kv("HTTP", [http_.status, http_.server].filter(Boolean).join(" · "), true) +
            kv("TLS issuer", tls.tls_issuer) +
            kv("TLS expires", tls.tls_expires) +
            kv("Registrar", who.registrar) +
            kv("Created", who.created) +
            kv("Expires", who.expires) +
            kv("Registrant", who.registrant) +
            "</div>";
        ["A", "AAAA", "MX", "NS", "TXT", "CNAME"].forEach(function (k) {
            if (dns[k] && dns[k].length) {
                html += listBlock("DNS " + k, dns[k].map(function (v) {
                    return '<span class="nm-kv-val mono">' + esc(v) + "</span>";
                }));
            }
        });
        if (http_.title) html += '<div class="nm-section-label">Page title</div><p class="nm-kv-val">' + esc(http_.title) + "</p>";
        if (p.bio) html += '<p class="nm-card-sub" style="margin-top:12px">' + esc(p.bio) + "</p>";
        var missing = [];
        if (!Object.keys(dns).length) missing.push("no DNS answers");
        if (!tls.tls_issuer) missing.push("no TLS certificate");
        if (!who.registrar && !who.error) missing.push("no WHOIS registrar");
        if (missing.length) html += '<p class="nm-hint" style="margin-top:12px">Gaps: ' + esc(missing.join(", ")) + "</p>";
        return '<div class="nm-card">' + html + "</div>";
    }

    /* ---------------- People Search ---------------- */

    var peopleBtn = document.getElementById("people-search-btn");
    var peopleOut = document.getElementById("people-results");

    if (peopleBtn) {
        peopleBtn.addEventListener("click", async function () {
            var first = (document.getElementById("people-first").value || "").trim();
            var last = (document.getElementById("people-last").value || "").trim();
            var city = (document.getElementById("people-city").value || "").trim();
            var state = (document.getElementById("people-state").value || "").trim();
            var zip = (document.getElementById("people-zip").value || "").trim();

            if (!first || !last) {
                peopleOut.innerHTML = '<p class="nm-error">First and last name are required.</p>';
                return;
            }
            var q = first + " " + last;
            if (city || state || zip) q += "|" + [city, state, zip].join("|");

            peopleOut.innerHTML = '<p class="nm-loading">Deriving handles and probing GitHub, Reddit, Dev.to…</p>';
            peopleBtn.disabled = true;
            var cards = [];
            await streamSearch(q, "name", function (r) { cards.push(renderPeopleCard(r)); });
            peopleBtn.disabled = false;
            peopleOut.innerHTML = cards.length ? cards.join("") : '<p class="nm-empty">No response from the local node.</p>';
        });
        ["people-first", "people-last", "people-city", "people-state", "people-zip"].forEach(function (id) {
            document.getElementById(id).addEventListener("keydown", function (e) {
                if (e.key === "Enter") peopleBtn.click();
            });
        });
    }

    /* ---------------- Address lookup (inside People pane) ---------------- */

    function renderAddressCard(r) {
        var p = r.profile || {};
        var e = p.extra || {};
        var html = cardHead(r.platform_name || "Address Search", p.display_name || "", r.exists);
        if (r.error) html += '<p class="nm-error">' + esc(r.error) + "</p>";
        html += '<div class="nm-kv">' +
            kv("Latitude", e.latitude, true) +
            kv("Longitude", e.longitude, true) +
            kv("OSM id", e.osm, true) +
            kv("Category", e.category) +
            kv("Postcode", e.postcode) +
            kv("Country", e.country) +
            "</div>";
        if (p.bio) html += '<p class="nm-card-sub" style="margin-top:12px">' + esc(p.bio) + "</p>";
        if (e.map_url) {
            html += '<p style="margin-top:10px"><a class="nm-link" href="' + esc(e.map_url) +
                '" target="_blank" rel="noopener">Open in OpenStreetMap</a></p>';
        }
        return '<div class="nm-card">' + html + "</div>";
    }

    var addrBtn = document.getElementById("addr-search-btn");
    var addrOut = document.getElementById("addr-results");
    if (addrBtn) {
        var runAddr = async function () {
            var q = (document.getElementById("addr-query").value || "").trim();
            if (q.length < 4) {
                addrOut.innerHTML = '<p class="nm-error">Enter at least a street or a city.</p>';
                return;
            }
            addrOut.innerHTML = '<p class="nm-loading">Geocoding…</p>';
            addrBtn.disabled = true;
            var cards = [];
            await streamSearch(q, "address", function (r) { cards.push(renderAddressCard(r)); });
            addrBtn.disabled = false;
            addrOut.innerHTML = cards.length ? cards.join("") : '<p class="nm-empty">No response from the local node.</p>';
        };
        addrBtn.addEventListener("click", runAddr);
        document.getElementById("addr-query").addEventListener("keydown", function (e) {
            if (e.key === "Enter") runAddr();
        });
    }

    /* ---------------- Data Search ---------------- */

    var dataBtn = document.getElementById("data-search-btn");
    var dataOut = document.getElementById("data-results");

    if (dataBtn) {
        dataBtn.addEventListener("click", async function () {
            var q = (document.getElementById("data-query").value || "").trim();
            if (!q) {
                dataOut.innerHTML = '<p class="nm-error">Enter a domain, email or URL.</p>';
                return;
            }
            dataOut.innerHTML = '<p class="nm-loading">Resolving DNS, certificate, HTTP and WHOIS…</p>';
            dataBtn.disabled = true;
            var cards = [];
            await streamSearch(q, "domain", function (r) { cards.push(renderDataCard(r)); });
            dataBtn.disabled = false;
            dataOut.innerHTML = cards.length ? cards.join("") : '<p class="nm-empty">No response from the local node.</p>';
        });
        document.getElementById("data-query").addEventListener("keydown", function (e) {
            if (e.key === "Enter") dataBtn.click();
        });
    }


    /* ---------------- IP Search ---------------- */

    function mapEmbed(lat, lon) {
        if (lat === null || lat === undefined || lon === null || lon === undefined) return "";
        var d = 0.06, w = 0.09;
        var bbox = [lon - w, lat - d, lon + w, lat + d].join(",");
        var src = "https://www.openstreetmap.org/export/embed.html?bbox=" + encodeURIComponent(bbox) +
            "&layer=mapnik&marker=" + encodeURIComponent(lat + "," + lon);
        return '<div class="nm-map"><iframe src="' + esc(src) + '" loading="lazy" title="Map of ' +
            esc(lat + ", " + lon) + '"></iframe></div>';
    }

    function renderIpCard(r) {
        var p = r.profile || {};
        var e = p.extra || {};
        var html = cardHead(r.platform_name || "IP Search", p.username || "", r.exists);
        if (r.error) html += '<p class="nm-error">' + esc(r.error) + "</p>";
        html += '<div class="nm-kv">' +
            kv("City", e.city) +
            kv("Region", e.region) +
            kv("Postal", e.postal) +
            kv("Country", e.country) +
            kv("Coordinates", (e.latitude != null ? e.latitude + ", " + e.longitude : null), true) +
            kv("ASN", e.asn, true) +
            kv("Organisation", e.org) +
            kv("ISP", e.isp) +
            kv("Reverse DNS", e.reverse_dns, true) +
            kv("Timezone", e.timezone) +
            kv("Hosting / proxy / mobile",
                [e.hosting ? "hosting" : null, e.proxy ? "proxy" : null, e.mobile ? "mobile" : null]
                    .filter(Boolean).join(" / ")) +
            kv("Netblock", [e.netblock_cidr, e.netname].filter(Boolean).join(" · ")) +
            kv("Netblock owner", e.netblock_org) +
            (e.resolved_from ? kv("Resolved from", e.resolved_from, true) : "") +
            "</div>";
        html += mapEmbed(e.latitude, e.longitude);
        if (e.accuracy_note) html += '<p class="nm-hint" style="margin-top:10px">' + esc(e.accuracy_note) + "</p>";
        if (e.map_url) {
            html += '<p style="margin-top:8px"><a class="nm-link" href="' + esc(e.map_url) +
                '" target="_blank" rel="noopener">Open in OpenStreetMap</a></p>';
        }
        return '<div class="nm-card">' + html + "</div>";
    }

    var ipBtn = document.getElementById("ip-search-btn");
    var ipOut = document.getElementById("ip-results");
    if (ipBtn) {
        var runIp = async function () {
            var q = (document.getElementById("ip-query").value || "").trim();
            if (!q) {
                ipOut.innerHTML = '<p class="nm-error">Enter an IP address or hostname.</p>';
                return;
            }
            ipOut.innerHTML = '<p class="nm-loading">Resolving, geolocating and pulling the netblock…</p>';
            ipBtn.disabled = true;
            var cards = [];
            await streamSearch(q, "ip", function (r) { cards.push(renderIpCard(r)); });
            ipBtn.disabled = false;
            ipOut.innerHTML = cards.length ? cards.join("") : '<p class="nm-empty">No response from the local node.</p>';
        };
        ipBtn.addEventListener("click", runIp);
        document.getElementById("ip-query").addEventListener("keydown", function (e) {
            if (e.key === "Enter") runIp();
        });
    }

    /* ---------------- History ---------------- */

    var histState = { type: "all", q: "" };
    var histBody = document.getElementById("hist-body");
    var histCount = document.getElementById("hist-count");
    var histOut = document.getElementById("hist-table-wrap");

    function ago(iso) {
        if (!iso) return "";
        var then = new Date(iso).getTime();
        if (isNaN(then)) return iso.slice(0, 16).replace("T", " ");
        var s = Math.max(1, Math.round((Date.now() - then) / 1000));
        if (s < 60) return s + "s ago";
        if (s < 3600) return Math.round(s / 60) + "m ago";
        if (s < 86400) return Math.round(s / 3600) + "h ago";
        return Math.round(s / 86400) + "d ago";
    }

    async function loadHistory() {
        if (!histBody) return;
        var url = "/api/history?type=" + encodeURIComponent(histState.type) + "&q=" + encodeURIComponent(histState.q);
        histBody.innerHTML = '<tr><td colspan="5" class="nm-hint">Loading…</td></tr>';
        var data;
        try {
            data = await (await fetch(url)).json();
        } catch (err) {
            histBody.innerHTML = '<tr><td colspan="5" class="nm-error">History unavailable.</td></tr>';
            return;
        }
        var rows = data.rows || [];
        var counts = data.counts || {};
        var total = Object.keys(counts).reduce(function (a, k) { return a + counts[k]; }, 0);
        if (histCount) histCount.textContent = total + " past search" + (total === 1 ? "" : "es");
        document.querySelectorAll("[data-hist-type]").forEach(function (btn) {
            var t = btn.getAttribute("data-hist-type");
            btn.classList.toggle("is-active", t === histState.type);
            var n = t === "all" ? total : (counts[t] || 0);
            var label = { ip: "IP", ipaddress: "IP" }[t] || (t.charAt(0).toUpperCase() + t.slice(1));
            btn.textContent = label + (n ? " · " + n : "");
        });
        if (!rows.length) {
            histBody.innerHTML = '<tr><td colspan="5" class="nm-empty" style="margin:0">No searches match this filter.</td></tr>';
            return;
        }
        histBody.innerHTML = rows.map(function (r) {
            return "<tr>" +
                '<td><button class="nm-q-btn" data-requery="' + esc(r.query) + '" data-qtype="' + esc(r.query_type) + '">' + esc(r.query) + "</button></td>" +
                '<td><span class="nm-badge">' + esc(r.query_type) + "</span></td>" +
                "<td>" + r.hits + " / " + r.total + "</td>" +
                '<td><span class="nm-badge found">done</span></td>' +
                '<td class="nm-card-sub">' + esc(ago(r.started_at)) + "</td>" +
                '<td><button class="nm-row-del" data-del="' + r.id + '" title="Delete row">×</button></td>' +
                "</tr>";
        }).join("");

        histBody.querySelectorAll("[data-del]").forEach(function (btn) {
            btn.addEventListener("click", async function () {
                await fetch("/api/history/" + btn.getAttribute("data-del"), { method: "DELETE" });
                loadHistory();
            });
        });
        histBody.querySelectorAll("[data-requery]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                var q = btn.getAttribute("data-requery");
                var t = btn.getAttribute("data-qtype");
                if (t === "name") {
                    showPane("people", true);
                    var chunks = q.split("|");
                    var parts = chunks[0].split(" ");
                    document.getElementById("people-first").value = parts[0] || "";
                    document.getElementById("people-last").value = parts.slice(1).join(" ") || "";
                    document.getElementById("people-city").value = chunks[1] || "";
                    document.getElementById("people-state").value = chunks[2] || "";
                    document.getElementById("people-zip").value = chunks[3] || "";
                } else if (t === "domain") {
                    showPane("data", true);
                    document.getElementById("data-query").value = q;
                    document.getElementById("data-search-btn").click();
                } else if (t === "address") {
                    showPane("people", true);
                    var addrInput = document.getElementById("addr-query");
                    if (addrInput) { addrInput.value = q; addrInput.focus(); }
                } else if (t === "ip" || t === "ipaddress") {
                    showPane("ip", true);
                    var ipInput = document.getElementById("ip-query");
                    if (ipInput) { ipInput.value = q; ipInput.focus(); }
                } else {
                    showPane("social", true);
                    var input = document.getElementById("search-input");
                    var tab = document.getElementById("tab-" + t);
                    if (tab) tab.click();
                    if (input) { input.value = q; input.focus(); }
                }
            });
        });
    }

    document.querySelectorAll("[data-hist-type]").forEach(function (btn) {
        btn.addEventListener("click", function () {
            histState.type = btn.getAttribute("data-hist-type");
            loadHistory();
        });
    });

    var histSearch = document.getElementById("hist-filter");
    if (histSearch) {
        var tId = null;
        histSearch.addEventListener("input", function () {
            clearTimeout(tId);
            tId = setTimeout(function () {
                histState.q = histSearch.value.trim();
                loadHistory();
            }, 220);
        });
    }

    var histClear = document.getElementById("hist-clear");
    if (histClear) {
        histClear.addEventListener("click", async function () {
            if (!window.confirm("Delete every row in search history? This cannot be undone.")) return;
            await fetch("/api/history", { method: "DELETE" });
            loadHistory();
        });
    }

    /* ---------------- Settings ---------------- */

    var settingsLoaded = false;

    function setSwitch(el, on) { el.setAttribute("aria-checked", on ? "true" : "false"); }

    async function loadSettings() {
        var data;
        try {
            data = await (await fetch("/api/settings")).json();
        } catch (err) { return; }
        var hist = document.getElementById("set-history");
        if (hist) setSwitch(hist, !!data.history_enabled);
        var gr = document.getElementById("set-graph");
        if (gr) setSwitch(gr, data.graph_enabled !== false);
        var to = document.getElementById("set-timeout");
        if (to) to.value = data.timeout;
        var cc = document.getElementById("set-concurrency");
        if (cc) cc.value = data.concurrency;
        var keys = data.api_keys || {};
        ["hibp", "dehashed", "github"].forEach(function (k) {
            var el = document.getElementById("set-key-" + k);
            if (el) el.value = keys[k] || "";
        });
        settingsLoaded = true;
    }

    var histSwitch = document.getElementById("set-history");
    if (histSwitch) {
        histSwitch.addEventListener("click", function () {
            setSwitch(histSwitch, histSwitch.getAttribute("aria-checked") !== "true");
        });
    }

    var graphSwitch = document.getElementById("set-graph");
    if (graphSwitch) {
        graphSwitch.addEventListener("click", function () {
            setSwitch(graphSwitch, graphSwitch.getAttribute("aria-checked") !== "true");
        });
    }

    var saveBtn = document.getElementById("settings-save");
    if (saveBtn) {
        saveBtn.addEventListener("click", async function () {
            var note = document.getElementById("settings-note");
            var payload = {
                history_enabled: histSwitch ? histSwitch.getAttribute("aria-checked") === "true" : true,
                graph_enabled: graphSwitch ? graphSwitch.getAttribute("aria-checked") === "true" : true,
                timeout: parseFloat(document.getElementById("set-timeout").value || "15"),
                concurrency: parseInt(document.getElementById("set-concurrency").value || "15", 10),
                api_keys: {
                    hibp: document.getElementById("set-key-hibp").value,
                    dehashed: document.getElementById("set-key-dehashed").value,
                    github: document.getElementById("set-key-github").value
                }
            };
            try {
                var res = await fetch("/api/settings", {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                });
                if (!res.ok) throw new Error("HTTP " + res.status);
                await loadSettings();
                note.textContent = "Saved.";
                note.classList.remove("is-err");
            } catch (err) {
                note.textContent = "Save failed: " + err.message;
                note.classList.add("is-err");
            }
            setTimeout(function () { note.textContent = ""; }, 2600);
        });
    }

    /* ---------------- boot ---------------- */
    document.addEventListener("DOMContentLoaded", function () {
        showPane(paneFromHash(), false);
    });
    if (document.readyState !== "loading") showPane(paneFromHash(), false);
})();
