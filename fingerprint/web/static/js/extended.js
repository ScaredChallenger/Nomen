/* NOMEN extended surfaces — graph, watchlist, infra tools, org chart, OPSEC.
 * Split from panes.js so the pane router stays small. Every string interpolated
 * into HTML passes through esc(); nothing here builds markup from raw input.
 */
(function () {
    "use strict";

    function esc(s) {
        return String(s == null ? "" : s).replace(/[<>&"']/g, function (c) {
            return { "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&#39;" }[c];
        });
    }

    async function getJson(url) {
        var res = await fetch(url);
        return res.json();
    }

    function kv(label, value) {
        if (value === null || value === undefined || value === "") return "";
        return '<div class="nm-kv-row"><span class="nm-kv-key">' + esc(label) + "</span>" +
            '<span class="nm-kv-val">' + esc(typeof value === "object" ? JSON.stringify(value) : value) + "</span></div>";
    }

    function panel(title, body, badge) {
        return '<div class="nm-card"><div class="nm-card-head"><span class="nm-card-title">' + esc(title) + "</span>" +
            (badge ? '<span class="nm-badge ' + badge.cls + '">' + esc(badge.text) + "</span>" : "") +
            "</div>" + body + "</div>";
    }

    function listBlock(label, items) {
        if (!items || !items.length) return "";
        return '<div class="nm-section-label">' + esc(label) + '</div><ul class="nm-list">' +
            items.map(function (i) { return "<li>" + i + "</li>"; }).join("") + "</ul>";
    }

    /* ---------------- entity graph ---------------- */

    var graphNodes = document.getElementById("graph-nodes");
    var graphDetail = document.getElementById("graph-detail");

    function kindClass(kind) {
        return "nm-node-chip nm-node-" + esc(kind);
    }

    async function loadGraph() {
        if (!graphNodes) return;
        var data;
        try {
            data = await getJson("/api/graph/recent?limit=60");
        } catch (err) {
            graphNodes.innerHTML = '<p class="nm-error">Graph unavailable.</p>';
            return;
        }
        var stats = await getJson("/api/graph/stats");
        var stat = document.getElementById("graph-stats");
        if (stat) {
            stat.textContent = stats.nodes + " nodes · " + stats.edges + " edges" +
                (stats.by_kind ? " · " + Object.keys(stats.by_kind).map(function (k) { return k + " " + stats.by_kind[k]; }).join(", ") : "");
        }
        var nodes = data.nodes || [];
        if (!nodes.length) {
            graphNodes.innerHTML = '<p class="nm-empty" style="margin:0">No nodes yet. Run a search and the graph fills itself.</p>';
            return;
        }
        graphNodes.innerHTML = nodes.map(function (n) {
            return '<button type="button" class="' + kindClass(n.kind) + '" data-node="' + esc(n.id) + '">' +
                esc(n.label || n.value) + '<span class="nm-node-kind">' + esc(n.kind) + "</span></button>";
        }).join("");
        graphNodes.querySelectorAll("[data-node]").forEach(function (btn) {
            btn.addEventListener("click", function () { openNode(btn.getAttribute("data-node")); });
        });
    }

    async function openNode(nid) {
        graphDetail.innerHTML = '<p class="nm-loading">Loading neighbourhood…</p>';
        var data;
        try {
            data = await getJson("/api/graph/node/" + encodeURIComponent(nid));
        } catch (err) {
            graphDetail.innerHTML = '<p class="nm-error">Could not load that node.</p>';
            return;
        }
        if (data.error || data.detail) {
            graphDetail.innerHTML = '<p class="nm-error">' + esc(data.error || data.detail) + "</p>";
            return;
        }
        var all = data.edges || [];
        var shown = all.slice(0, 10).map(function (e) {
            var other = e.src === nid ? e.dst : e.src;
            return esc(e.relation) + " → " + esc(other) + (e.source ? ' <span class="nm-card-sub">(' + esc(e.source) + ")</span>" : "");
        });
        if (all.length > shown.length) {
            shown.push('<span class="nm-card-sub">+' + (all.length - shown.length) + " more relations</span>");
        }
        var body = '<div class="nm-kv">' +
            kv("Node", data.root) +
            kv("Entities", (data.nodes || []).length) +
            kv("Relations", all.length) +
            "</div>";

        // pivots first: a long neighbourhood used to push them below the fold
        var sug = data.suggestions || [];
        if (sug.length) {
            body += '<div class="nm-section-label">Next pivots</div><div class="nm-form-actions">' +
                sug.map(function (s, i) {
                    return '<button type="button" class="nm-btn nm-btn-ghost" data-pivot="' + i + '">' +
                        esc(s.type + ": " + s.query) + "</button>";
                }).join("") + "</div>";
        }
        body += listBlock("Edges", shown);
        graphDetail.innerHTML = panel("Neighbourhood", body, { cls: "found", text: "linked" });
        graphDetail.querySelectorAll("[data-pivot]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                var s = sug[parseInt(btn.getAttribute("data-pivot"), 10)];
                if (!s) return;
                var paneByType = { email: "social", username: "social", phone: "social", name: "people",
                                   domain: "data", data: "data", ip: "ip", address: "people" };
                var pane = paneByType[s.type] || "social";
                location.hash = "#" + pane;
                setTimeout(function () {
                    var inputId = { social: "search-input", people: "people-first", data: "data-query", ip: "ip-query" }[pane];
                    var tab = document.getElementById("tab-" + s.type);
                    if (tab) tab.click();
                    var input = document.getElementById(inputId);
                    if (input) {
                        input.value = s.type === "name" ? s.query.split(" ")[0] : s.query;
                        input.focus();
                    }
                }, 250);
            });
        });
    }

    var graphRefresh = document.getElementById("graph-refresh");
    if (graphRefresh) graphRefresh.addEventListener("click", loadGraph);

    var graphClear = document.getElementById("graph-clear");
    if (graphClear) {
        graphClear.addEventListener("click", async function () {
            if (!window.confirm("Delete every node and edge in the graph?")) return;
            await fetch("/api/graph", { method: "DELETE" });
            graphDetail.innerHTML = "";
            loadGraph();
        });
    }

    /* ---------------- watchlist ---------------- */

    var watchBody = document.getElementById("watch-body");
    var watchDetail = document.getElementById("watch-detail");

    function fmt(iso) {
        if (!iso) return "never";
        return String(iso).replace("T", " ").slice(0, 16);
    }

    async function loadWatchlist() {
        if (!watchBody) return;
        var data;
        try {
            data = await getJson("/api/watchlist");
        } catch (err) {
            watchBody.innerHTML = '<tr><td colspan="5" class="nm-error">Watchlist unavailable.</td></tr>';
            return;
        }
        var rows = data.targets || [];
        if (!rows.length) {
            watchBody.innerHTML = '<tr><td colspan="5" class="nm-empty" style="margin:0">No targets yet.</td></tr>';
            return;
        }
        watchBody.innerHTML = rows.map(function (t) {
            return "<tr><td class=\"nm-kv-val\">" + esc(t.query) + "</td>" +
                '<td><span class="nm-badge">' + esc(t.query_type) + "</span></td>" +
                '<td class="nm-card-sub">' + esc(fmt(t.added_at)) + "</td>" +
                '<td class="nm-card-sub">' + esc(fmt(t.last_run)) + "</td>" +
                '<td style="white-space:nowrap">' +
                '<button class="nm-row-del" data-wrun="' + t.id + '" title="Run now">▶</button> ' +
                '<button class="nm-row-del" data-whist="' + t.id + '" title="History">↺</button> ' +
                '<button class="nm-row-del" data-wdel="' + t.id + '" title="Remove">×</button>' +
                "</td></tr>";
        }).join("");

        watchBody.querySelectorAll("[data-wrun]").forEach(function (b) {
            b.addEventListener("click", async function () {
                watchDetail.innerHTML = '<p class="nm-loading">Sweeping…</p>';
                var res = await (await fetch("/api/watchlist/" + b.getAttribute("data-wrun") + "/run", { method: "POST" })).json();
                renderDiff(res);
                loadWatchlist();
            });
        });
        watchBody.querySelectorAll("[data-whist]").forEach(function (b) {
            b.addEventListener("click", async function () {
                var res = await getJson("/api/watchlist/" + b.getAttribute("data-whist") + "/history");
                var rows2 = (res.rows || []).map(function (r) {
                    return esc(fmt(r.run_at)) + " · " + esc(r.hits) + "/" + esc(r.total);
                });
                watchDetail.innerHTML = panel("Run history", listBlock("Runs", rows2) ||
                    '<p class="nm-empty">No runs recorded.</p>');
            });
        });
        watchBody.querySelectorAll("[data-wdel]").forEach(function (b) {
            b.addEventListener("click", async function () {
                await fetch("/api/watchlist/" + b.getAttribute("data-wdel"), { method: "DELETE" });
                loadWatchlist();
            });
        });
    }

    function renderDiff(res) {
        if (!watchDetail) return;
        if (res.error) {
            watchDetail.innerHTML = '<p class="nm-error">' + esc(res.error) + "</p>";
            return;
        }
        var ch = res.changes || {};
        var badge = (ch.added || []).length || (ch.removed || []).length || (ch.changed || []).length
            ? { cls: "found", text: "changed" } : { cls: "", text: res.first_run ? "baseline" : "unchanged" };
        var body = '<div class="nm-kv">' +
            kv("Target", res.query) +
            kv("Hits", res.hits) +
            kv("Sources", res.total) +
            kv("Run at", fmt(res.run_at)) +
            "</div>" +
            listBlock("Added", (ch.added || []).map(esc)) +
            listBlock("Removed", (ch.removed || []).map(esc)) +
            listBlock("Changed", (ch.changed || []).map(esc));
        watchDetail.innerHTML = panel("Diff", body, badge);
    }

    var watchAdd = document.getElementById("watch-add");
    if (watchAdd) {
        watchAdd.addEventListener("click", async function () {
            var q = (document.getElementById("watch-query").value || "").trim();
            var t = document.getElementById("watch-type").value;
            if (!q) return;
            await fetch("/api/watchlist", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ query: q, query_type: t })
            });
            document.getElementById("watch-query").value = "";
            loadWatchlist();
        });
    }

    var watchRunAll = document.getElementById("watch-run");
    if (watchRunAll) {
        watchRunAll.addEventListener("click", async function () {
            watchDetail.innerHTML = '<p class="nm-loading">Sweeping every target…</p>';
            var res = await (await fetch("/api/watchlist/run", { method: "POST" })).json();
            var runs = (res.runs || []).map(function (r) {
                var c = r.changes || {};
                return esc(r.query) + ": +" + ((c.added || []).length) + " -" + ((c.removed || []).length) +
                    " ~" + ((c.changed || []).length);
            });
            watchDetail.innerHTML = panel("Run all", listBlock("Targets", runs) ||
                '<p class="nm-empty">Nothing to run.</p>', { cls: "found", text: (res.changed || 0) + " changed" });
            loadWatchlist();
        });
    }

    /* ---------------- extended infra ---------------- */

    var infraOut = document.getElementById("infra-results");

    function flatten(data, skip) {
        var rows = [];
        Object.keys(data || {}).forEach(function (k) {
            if (skip && skip.indexOf(k) >= 0) return;
            var v = data[k];
            if (v === null || v === undefined || v === "") return;
            if (Array.isArray(v)) {
                rows.push({ label: k, value: v.slice(0, 12).map(function (x) {
                    return typeof x === "object" ? JSON.stringify(x) : x;
                }).join(", ") });
            } else if (typeof v === "object") {
                rows.push({ label: k, value: JSON.stringify(v).slice(0, 240) });
            } else {
                rows.push({ label: k, value: v });
            }
        });
        return rows;
    }

    function renderInfra(title, data, url) {
        if (!infraOut) return;
        if (data.error) {
            infraOut.innerHTML = '<p class="nm-error">' + esc(title) + ": " + esc(data.error) + "</p>";
            return;
        }
        var rows = flatten(data, ["source", "fetched_at"]).map(function (r) { return kv(r.label, r.value); });
        var badge = url ? { cls: "found", text: "live" } : { cls: "", text: "record" };
        infraOut.innerHTML = panel(title, '<div class="nm-kv">' + rows.join("") + "</div>", badge);
    }

    document.querySelectorAll("[data-infra]").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            var kind = btn.getAttribute("data-infra");
            var raw = (document.getElementById("data-query").value || "").trim();
            if (!raw) {
                infraOut.innerHTML = '<p class="nm-error">Enter a domain or IP above first.</p>';
                return;
            }
            var host = raw.replace(/^[a-z]+:\/\//i, "").split("/")[0].split("?")[0];
            var url, title;
            if (kind === "crtsh") { url = "/api/sources/crtsh?domain=" + encodeURIComponent(host); title = "crt.sh subdomains"; }
            if (kind === "mail") { url = "/api/sources/mail?domain=" + encodeURIComponent(host); title = "Mail chain"; }
            if (kind === "tls") { url = "/api/sources/tls?host=" + encodeURIComponent(host); title = "TLS certificate"; }
            if (kind === "favicon") { url = "/api/sources/favicon?target=" + encodeURIComponent(host); title = "Favicon hash"; }
            if (kind === "netblock") { url = "/api/sources/netblock?ip=" + encodeURIComponent(host); title = "Netblock neighbours"; }
            if (kind === "origin") {
                infraOut.innerHTML = '<p class="nm-loading">Hunting origin candidates (crt.sh, favicon, TLS)…</p>';
                btn.disabled = true;
                try {
                    renderOrigin(await getJson("/api/origin?domain=" + encodeURIComponent(host) + "&hosts=12&budget=35"));
                } catch (err) {
                    infraOut.innerHTML = '<p class="nm-error">Origin hunt failed.</p>';
                }
                btn.disabled = false;
                return;
            }
            if (!url) return;
            infraOut.innerHTML = '<p class="nm-loading">' + esc(title) + "…</p>";
            btn.disabled = true;
            try {
                renderInfra(title, await getJson(url), url);
            } catch (err) {
                infraOut.innerHTML = '<p class="nm-error">' + esc(title) + " failed.</p>";
            }
            btn.disabled = false;
        });
    });


    /* ---------------- origin hunt ---------------- */

    function renderOrigin(data) {
        if (!data || data.error) {
            infraOut.innerHTML = '<p class="nm-error">Origin hunt: ' + esc((data && data.error) || "no data") + "</p>";
            return;
        }
        var apex = data.apex || {};
        var rows = [
            kv("Checked hosts", data.checked),
            kv("Degraded", data.degraded ? "yes, crt.sh unavailable" : "no"),
            kv("Apex IPs", (apex.ips || []).join(", "), true),
            kv("Apex favicon hash", apex.favicon_mmh3, true),
            kv("Apex cert serial", (apex.cert || {}).serial, true)
        ];
        var cands = (data.candidates || []).slice().sort(function (a, b) { return b.score - a.score; });
        var body = '<div class="nm-kv">' + rows.join("") + "</div>";
        if (cands.length) {
            body += '<div class="nm-section-label">Candidates, best first</div><ul class="nm-list">' +
                cands.map(function (c) {
                    var cdn = c.cdn ? ' <span class="nm-badge">' + esc(c.cdn_name || "cdn") + "</span>" : ' <span class="nm-badge found">direct</span>';
                    return '<strong>' + esc(c.host) + "</strong> · score " + c.score + cdn +
                        '<div class="nm-card-sub">' + esc((c.reasons || []).join(", ")) +
                        (c.ips && c.ips.length ? " · " + esc(c.ips.join(", ")) : "") + "</div>";
                }).join("") + "</ul>";
        } else {
            body += '<p class="nm-empty">No candidate hosts probed. See gaps.</p>';
        }
        if (data.clusters && data.clusters.length) {
            body += listBlock("Clusters", data.clusters.map(function (cl) {
                return esc(cl.key + ": " + cl.value) + " → " + esc((cl.hosts || []).join(", "));
            }));
        }
        body += listBlock("Gaps", (data.gaps || []).map(esc));
        infraOut.innerHTML = panel("Origin hunt · " + esc(data.domain), body, { cls: "found", text: "crt.sh + tls" });
    }

    /* ---------------- batch lane ---------------- */

    var batchJobs = document.getElementById("batch-jobs");
    var batchDetail = document.getElementById("batch-detail");
    var batchTimer = null;

    function jobBadge(state) {
        var cls = state === "done" ? "found" : state === "cancelled" ? "error" : "";
        return '<span class="nm-badge ' + cls + '">' + esc(state) + "</span>";
    }

    async function loadBatchJobs() {
        if (!batchJobs) return;
        var data = await getJson("/api/batch?limit=10");
        var jobs = data.jobs || [];
        if (!jobs.length) {
            batchJobs.innerHTML = '<tr><td colspan="6" class="nm-empty" style="margin:0">No batches yet.</td></tr>';
            return;
        }
        batchJobs.innerHTML = jobs.map(function (j) {
            return "<tr><td class=\"nm-kv-val\">" + esc((j.job_id || "").slice(0, 8)) + "</td>" +
                '<td><span class="nm-badge nm-badge-plain">' + esc(j.query_type) + "</span></td>" +
                "<td>" + (j.done || 0) + " / " + (j.total || 0) + "</td>" +
                "<td>" + jobBadge(j.state) + "</td>" +
                '<td class="nm-card-sub">' + esc(fmt(j.started_at)) + "</td>" +
                '<td><button class="nm-row-del" data-job="' + esc(j.job_id) + '" title="Open">▶</button></td></tr>';
        }).join("");
        batchJobs.querySelectorAll("[data-job]").forEach(function (b) {
            b.addEventListener("click", function () { openBatch(b.getAttribute("data-job")); });
        });
    }

    async function openBatch(jobId) {
        var st = await getJson("/api/batch/" + encodeURIComponent(jobId));
        if (!st || st.error) {
            batchDetail.innerHTML = '<p class="nm-error">' + esc((st && st.error) || "unknown job") + "</p>";
            return;
        }
        var res = await getJson("/api/batch/" + encodeURIComponent(jobId) + "/results");
        if (st.error) {
            batchDetail.innerHTML = '<p class="nm-error">' + esc(st.error) + "</p>";
            return;
        }
        var hasErrors = (st.items || []).some(function (it) { return !!it.error; });
        var items = (st.items || []).map(function (it) {
            var state = it.state === "done" ? '<span class="nm-badge found">done</span>'
                : it.state === "running" ? '<span class="nm-badge">running</span>'
                : '<span class="nm-badge">' + esc(it.state) + "</span>";
            return esc(it.query) + " · " + esc(it.hits) + "/" + esc(it.total) + " " + state +
                (it.error ? ' <span class="nm-error">' + esc(it.error) + "</span>" : "");
        });
        var body = '<div class="nm-kv">' +
            kv("Job", jobId) + kv("State", st.state) + kv("Progress", (st.done || 0) + " / " + (st.total || 0)) +
            kv("Hits", st.hits) + "</div>" + listBlock("Items", items);
        body += '<div class="nm-form-actions"><a class="nm-btn nm-btn-ghost" href="/api/batch/' +
            encodeURIComponent(jobId) + '/export">Download CSV</a>' +
            (st.state === "running" ? '<button class="nm-btn nm-btn-ghost" id="batch-cancel" type="button">Cancel job</button>' : "") +
            (hasErrors && st.state !== "running" ? '<button class="nm-btn nm-btn-ghost" id="batch-retry" type="button">Retry failed</button>' : "") +
            "</div>";
        batchDetail.innerHTML = panel("Batch " + jobId.slice(0, 8), body,
            { cls: st.state === "done" ? "found" : "", text: st.state });
        var cancelBtn = document.getElementById("batch-cancel");
        if (cancelBtn) {
            cancelBtn.addEventListener("click", async function () {
                await fetch("/api/batch/" + encodeURIComponent(jobId) + "/cancel", { method: "POST" });
                openBatch(jobId);
            });
        }
        var retryBtn = document.getElementById("batch-retry");
        if (retryBtn) {
            retryBtn.addEventListener("click", async function () {
                var res = await (await fetch("/api/batch/" + encodeURIComponent(jobId) + "/retry", { method: "POST" })).json();
                openBatch(jobId);
            });
        }
        if (st.state === "running" || st.state === "queued") {
            clearTimeout(batchTimer);
            batchTimer = setTimeout(function () { openBatch(jobId); loadBatchJobs(); }, 3000);
        }
    }

    var batchSubmit = document.getElementById("batch-submit");
    if (batchSubmit) {
        batchSubmit.addEventListener("click", async function () {
            var raw = document.getElementById("batch-items").value || "";
            var type = document.getElementById("batch-type").value;
            var pacing = parseFloat(document.getElementById("batch-pacing").value || "2");
            var note = document.getElementById("batch-note");
            var items = raw.split("\n").map(function (x) { return x.trim(); }).filter(Boolean);
            if (!items.length) {
                note.textContent = "Paste at least one target.";
                note.className = "nm-hint nm-error";
                return;
            }
            batchSubmit.disabled = true;
            note.textContent = "Queued " + items.length + " items…";
            note.className = "nm-hint";
            var res = await (await fetch("/api/batch", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ items: items, query_type: type, pacing_s: pacing })
            })).json();
            batchSubmit.disabled = false;
            if (res.error) {
                note.textContent = res.error;
                note.className = "nm-hint nm-error";
                return;
            }
            note.textContent = "Job " + res.job_id.slice(0, 8) + " started with " + res.count + " items.";
            loadBatchJobs();
            openBatch(res.job_id);
        });
    }

    /* ---------------- org chart ---------------- */

    var orgBtn = document.getElementById("org-build");
    if (orgBtn) {
        orgBtn.addEventListener("click", async function () {
            var domain = (document.getElementById("org-domain").value || "").trim();
            var org = (document.getElementById("org-github").value || "").trim();
            var out = document.getElementById("org-results");
            if (!domain) {
                out.innerHTML = '<p class="nm-error">A company domain is required.</p>';
                return;
            }
            out.innerHTML = '<p class="nm-loading">Merging PGP UIDs and GitHub members…</p>';
            orgBtn.disabled = true;
            var data = await getJson("/api/sources/orgchart?domain=" + encodeURIComponent(domain) +
                (org ? "&org=" + encodeURIComponent(org) : ""));
            orgBtn.disabled = false;
            if (data.error) {
                out.innerHTML = '<p class="nm-error">' + esc(data.error) + "</p>";
                return;
            }
            var people = (data.people || []).map(function (p) {
                return esc(p.name || p.handle) + (p.role_hint ? ' <span class="nm-badge">' + esc(p.role_hint) + "</span>" : "") +
                    (p.emails && p.emails.length ? ' <span class="nm-card-sub">' + esc(p.emails.slice(0, 2).join(", ")) + "</span>" : "");
            });
            out.innerHTML = panel("Org chart", listBlock("People (" + (data.count || 0) + ")", people) +
                listBlock("Gaps", (data.gaps || []).map(esc)), { cls: "found", text: "public sources" });
        });
    }

    /* ---------------- OPSEC ---------------- */

    async function loadOpsec() {
        var statusEl = document.getElementById("opsec-status");
        if (!statusEl) return;
        var data = await getJson("/api/opsec/status");
        var st = data.status || {};
        statusEl.textContent = (st.proxies || 0) + " proxies · " + (st.burns || 0) + " burns · " +
            ((st.active && st.active.burns) || 0) + " active";
        var leak = await getJson("/api/opsec/leak?source=direct");
        var badge = document.getElementById("opsec-leak-badge");
        if (badge) {
            badge.textContent = leak.risk || "unknown";
            badge.className = "nm-badge " + (leak.risk === "high" ? "error" : leak.risk === "medium" ? "" : "found");
        }
        var burnsBody = document.getElementById("opsec-burns");
        if (burnsBody) {
            var burns = data.burns || [];
            burnsBody.innerHTML = burns.length ? burns.map(function (b) {
                var expired = b.expired || (Date.parse(b.expires_at) || 0) < Date.now();
                var badge = expired ? '<span class="nm-badge">expired</span>' : '<span class="nm-badge found">active</span>';
                return "<tr><td class=\"nm-kv-val\">" + esc(b.identity) + "</td>" +
                    '<td><span class="nm-badge nm-badge-plain">' + esc(b.target) + "</span></td>" +
                    '<td class="nm-card-sub">' + esc(fmt(b.expires_at)) + " " + badge + "</td>" +
                    '<td><button class="nm-row-del" data-burn="' + b.id + '" title="Clear">×</button></td></tr>';
            }).join("") : '<tr><td colspan="4" class="nm-empty" style="margin:0">No burns recorded.</td></tr>';
            burnsBody.querySelectorAll("[data-burn]").forEach(function (b) {
                b.addEventListener("click", async function () {
                    await fetch("/api/opsec/burn/" + b.getAttribute("data-burn"), { method: "DELETE" });
                    loadOpsec();
                });
            });
        }
    }

    var proxyList = document.getElementById("opsec-proxies");

    async function loadProxies() {
        if (!proxyList) return;
        var data = await getJson("/api/opsec/proxies");
        var rows = data.proxies || [];
        if (!rows.length) {
            proxyList.innerHTML = '<li class="nm-card-sub">No proxies. Every request leaves from this machine.</li>';
            return;
        }
        proxyList.innerHTML = rows.map(function (p) {
            return "<li>" + esc(p.url) +
                (p.source_tags && p.source_tags.length ? ' <span class="nm-badge nm-badge-plain">' + esc(p.source_tags.join(", ")) + "</span>" : "") +
                ' <button class="nm-row-del" data-proxy="' + esc(p.url) + '" title="Remove">×</button></li>';
        }).join("");
        proxyList.querySelectorAll("[data-proxy]").forEach(function (b) {
            b.addEventListener("click", async function () {
                await fetch("/api/opsec/proxies?url=" + encodeURIComponent(b.getAttribute("data-proxy")), { method: "DELETE" });
                loadProxies(); loadOpsec();
            });
        });
    }

    var proxyAdd = document.getElementById("proxy-add");
    if (proxyAdd) {
        proxyAdd.addEventListener("click", async function () {
            var url = (document.getElementById("proxy-url").value || "").trim();
            var tags = (document.getElementById("proxy-tags").value || "").trim();
            if (!url) return;
            var res = await (await fetch("/api/opsec/proxies", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ url: url, source_tags: tags ? tags.split(",") : [] })
            })).json();
            if (res.error) return;
            document.getElementById("proxy-url").value = "";
            document.getElementById("proxy-tags").value = "";
            loadProxies(); loadOpsec();
        });
    }

    async function loadAlerts() {
        var sw = document.getElementById("set-alerts");
        if (!sw) return;
        var cfg = await getJson("/api/alerts");
        sw.setAttribute("aria-checked", cfg.enabled ? "true" : "false");
        var topic = document.getElementById("set-ntfy");
        var hook = document.getElementById("set-webhook");
        var iv = document.getElementById("set-interval");
        if (topic) topic.value = cfg.ntfy_topic || "";
        if (hook) hook.value = cfg.webhook_url || "";
        if (iv) iv.value = cfg.interval_hours || 0;
    }

    var alertsSwitch = document.getElementById("set-alerts");
    if (alertsSwitch) {
        alertsSwitch.addEventListener("click", function () {
            alertsSwitch.setAttribute("aria-checked",
                alertsSwitch.getAttribute("aria-checked") === "true" ? "false" : "true");
        });
    }

    async function saveAlerts() {
        var sw = document.getElementById("set-alerts");
        if (!sw) return;
        await fetch("/api/alerts", {
            method: "PUT", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                enabled: sw.getAttribute("aria-checked") === "true",
                ntfy_topic: (document.getElementById("set-ntfy").value || "").trim(),
                webhook_url: (document.getElementById("set-webhook").value || "").trim(),
                interval_hours: parseFloat(document.getElementById("set-interval").value || "0") || 0
            })
        });
    }

    var settingsSaveBtn = document.getElementById("settings-save");
    if (settingsSaveBtn) {
        settingsSaveBtn.addEventListener("click", function () { saveAlerts(); });
    }

    var opsecRefresh = document.getElementById("opsec-refresh");
    if (opsecRefresh) opsecRefresh.addEventListener("click", loadOpsec);

    var burnAdd = document.getElementById("burn-add");
    if (burnAdd) {
        burnAdd.addEventListener("click", async function () {
            var identity = (document.getElementById("burn-identity").value || "").trim();
            var target = (document.getElementById("burn-target").value || "").trim();
            var ttl = parseInt(document.getElementById("burn-ttl").value || "24", 10);
            var note = document.getElementById("burn-note");
            if (!identity || !target) {
                note.textContent = "Identity and target are both required.";
                note.className = "nm-hint nm-error";
                return;
            }
            var res = await (await fetch("/api/opsec/burn", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ identity: identity, target: target, ttl_hours: ttl, reason: "manual" })
            })).json();
            if (res.error) {
                note.textContent = res.error;
                note.className = "nm-hint nm-error";
                return;
            }
            note.textContent = "Burned " + identity + " on " + target + " until " + fmt(res.expires_at) + ".";
            note.className = "nm-hint";
            document.getElementById("burn-identity").value = "";
            document.getElementById("burn-target").value = "";
            loadOpsec();
        });
    }

    /* ---------------- boot ---------------- */
    document.addEventListener("DOMContentLoaded", function () {
        var hash = (location.hash || "").replace("#", "");
        if (hash === "graph") loadGraph();
        if (hash === "watchlist") loadWatchlist();
        if (hash === "batch") loadBatchJobs();
        if (hash === "settings") { loadOpsec(); loadAlerts(); loadProxies(); }
    });
    window.addEventListener("hashchange", function () {
        var hash = (location.hash || "").replace("#", "");
        if (hash === "graph") loadGraph();
        if (hash === "watchlist") loadWatchlist();
        if (hash === "batch") loadBatchJobs();
        if (hash === "settings") { loadOpsec(); loadAlerts(); loadProxies(); }
    });
    if (document.readyState !== "loading") {
        var h = (location.hash || "").replace("#", "");
        if (h === "graph") loadGraph();
        if (h === "watchlist") loadWatchlist();
        if (h === "batch") loadBatchJobs();
        if (h === "settings") { loadOpsec(); loadAlerts(); loadProxies(); }
    }
})();
