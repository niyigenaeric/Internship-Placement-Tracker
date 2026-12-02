/*
 * Coordinator portal: small progressive enhancements.
 * Everything here is optional; the pages work without JavaScript.
 *
 * 1. Live sidebar badges: refreshes the pending counts every minute.
 * 2. Filter forms marked data-auto-submit apply as you type or choose.
 * 3. Press "/" to jump to the search box.
 */
(function () {
  "use strict";

  /* ---- 1. Live sidebar badges -------------------------------------- */
  var sidebar = document.querySelector("[data-live-counts-url]");
  var POLL_MS = 60 * 1000;
  var timer = null;

  function setBadge(link, count) {
    var badge = link.querySelector(".nav-count");
    if (!count) {
      if (badge) badge.remove();
      return;
    }
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "nav-count";
      link.appendChild(badge);
    }
    badge.textContent = String(count);
  }

  function refreshCounts() {
    if (!sidebar || document.hidden) return;
    fetch(sidebar.dataset.liveCountsUrl, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then(function (response) {
        // A redirect or 403 means the session ended: stop polling quietly.
        if (!response.ok || response.redirected) throw new Error("stop");
        return response.json();
      })
      .then(function (counts) {
        sidebar.querySelectorAll("[data-count-key]").forEach(function (link) {
          setBadge(link, counts[link.dataset.countKey] || 0);
        });
      })
      .catch(function (error) {
        if (error && error.message === "stop") window.clearInterval(timer);
        else console.warn("Coordinator counts could not be refreshed.", error);
      });
  }

  if (sidebar) {
    timer = window.setInterval(refreshCounts, POLL_MS);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) refreshCounts();
    });
  }

  /* ---- 2. Auto-submitting filter forms ------------------------------ */
  document.querySelectorAll("form[data-auto-submit]").forEach(function (form) {
    var delay = null;
    var search = form.querySelector("input[type='search']");

    form.addEventListener("input", function (event) {
      if (event.target.tagName !== "INPUT") return;
      window.clearTimeout(delay);
      delay = window.setTimeout(function () {
        form.requestSubmit();
      }, 450);
    });
    form.addEventListener("change", function (event) {
      if (event.target.tagName === "SELECT") form.requestSubmit();
    });

    // Put the cursor back in the search box after the page reloads.
    if (search && new URLSearchParams(window.location.search).has("q")) {
      search.focus();
      var end = search.value.length;
      search.setSelectionRange(end, end);
    }
  });

  /* ---- 3. "/" focuses the search box -------------------------------- */
  document.addEventListener("keydown", function (event) {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    var tag = (event.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    var search = document.querySelector("form[data-auto-submit] input[type='search']");
    if (!search) return;
    event.preventDefault();
    search.focus();
  });
})();
