/* NOMEN — brand interactions (pointer spotlight, command focus) */
(function () {
    "use strict";

    var SPOT = ".results-card, .step-card, .cap-card, .security-card";

    document.addEventListener("pointermove", function (e) {
        var el = e.target.closest ? e.target.closest(SPOT) : null;
        if (!el) return;
        var r = el.getBoundingClientRect();
        el.style.setProperty("--mx", (e.clientX - r.left) + "px");
        el.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });

    document.addEventListener("keydown", function (e) {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            var input = document.getElementById("search-input");
            if (input) { input.focus(); input.select(); }
        }
    });
})();
