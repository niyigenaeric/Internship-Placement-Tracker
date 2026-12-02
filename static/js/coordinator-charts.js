/*
 * Coordinator analytics charts.
 * Reads /coordinator/api/chart-data/ and draws simple, accessible charts
 * with plain DOM and SVG. No external libraries are needed.
 */
(function () {
  "use strict";

  var root = document.querySelector("[data-chart-url]");
  if (!root) return;

  var SVG = "http://www.w3.org/2000/svg";

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function note(target, message) {
    target.replaceChildren(el("p", "chart-empty", message));
  }

  // Horizontal bars: good for categories with long names.
  function barList(target, rows) {
    var max = Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([1]));
    var total = rows.reduce(function (sum, r) { return sum + r.value; }, 0);
    if (!total) return note(target, "No data yet.");
    var list = el("ul", "bar-list");
    rows.forEach(function (row) {
      var item = el("li", "bar-row");
      item.appendChild(el("span", "bar-label", row.label));
      var track = el("span", "bar-track");
      var fill = el("span", "bar-fill");
      fill.style.width = (row.value / max) * 100 + "%";
      track.appendChild(fill);
      item.appendChild(track);
      item.appendChild(el("span", "bar-value", String(row.value)));
      list.appendChild(item);
    });
    target.replaceChildren(list);
  }

  // Vertical columns drawn as SVG: good for a short time series.
  function columns(target, rows) {
    if (!rows.length) return note(target, "No applications in the last six months.");
    var width = 360, height = 170, pad = 26;
    var max = Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([1]));
    var slot = (width - pad * 2) / rows.length;
    var barWidth = Math.min(44, slot * 0.6);

    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Applications per month");
    svg.setAttribute("class", "column-chart");

    rows.forEach(function (row, i) {
      var h = (row.value / max) * (height - pad * 2);
      var x = pad + i * slot + (slot - barWidth) / 2;
      var y = height - pad - h;

      var rect = document.createElementNS(SVG, "rect");
      rect.setAttribute("x", x);
      rect.setAttribute("y", y);
      rect.setAttribute("width", barWidth);
      rect.setAttribute("height", h);
      rect.setAttribute("rx", 4);
      rect.setAttribute("class", "column-bar");
      svg.appendChild(rect);

      var value = document.createElementNS(SVG, "text");
      value.setAttribute("x", x + barWidth / 2);
      value.setAttribute("y", y - 5);
      value.setAttribute("text-anchor", "middle");
      value.setAttribute("class", "column-value");
      value.textContent = row.value;
      svg.appendChild(value);

      var label = document.createElementNS(SVG, "text");
      label.setAttribute("x", x + barWidth / 2);
      label.setAttribute("y", height - 8);
      label.setAttribute("text-anchor", "middle");
      label.setAttribute("class", "column-label");
      label.textContent = row.label;
      svg.appendChild(label);
    });
    target.replaceChildren(svg);
  }

  function draw(data) {
    var map = {
      "applications-status": function (t) { barList(t, data.applications_by_status); },
      "applications-month": function (t) { columns(t, data.applications_by_month); },
      "placements-status": function (t) { barList(t, data.placements_by_status); },
      "students-verification": function (t) { barList(t, data.students_by_verification); },
      "top-organizations": function (t) { barList(t, data.top_organizations); },
    };
    root.querySelectorAll("[data-chart]").forEach(function (target) {
      var render = map[target.dataset.chart];
      if (render) render(target);
    });
  }

  fetch(root.dataset.chartUrl, {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  })
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    })
    .then(draw)
    .catch(function () {
      root.querySelectorAll("[data-chart]").forEach(function (target) {
        note(target, "Charts could not be loaded. Refresh the page to try again.");
      });
    });
})();
