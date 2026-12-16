(function () {
  "use strict";

  var root = document.querySelector("[data-opportunities-url]");
  if (!root) return;

  var tableBody = root.querySelector("tbody");
  var search = document.getElementById("opportunity-search");
  var locationFilter = document.getElementById("opportunity-location-filter");
  var organizationFilter = document.getElementById("opportunity-organization-filter");
  var clearButton = document.getElementById("clear-opportunity-filters");
  var resultCount = document.getElementById("opportunity-results-count");
  var noMatches = document.getElementById("opportunity-filter-empty");
  var rows = [];

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function resetFilter(select) {
    Array.from(select.options).forEach(function (option, index) {
      if (index > 0) option.remove();
    });
  }

  function populateFilter(select, values) {
    resetFilter(select);
    values.sort(function (left, right) { return left.localeCompare(right); });
    values.forEach(function (value) {
      var option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      select.appendChild(option);
    });
  }

  function closingDate(value) {
    if (!value) return { text: "Not specified", label: "Closing date", iso: null };
    var date = new Date(value);
    if (Number.isNaN(date.getTime())) return { text: "Not specified", label: "Closing date", iso: null };
    return {
      text: date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }),
      label: "Deadline",
      iso: date.toISOString()
    };
  }

  function renderRows(opportunities) {
    tableBody.replaceChildren();

    if (!opportunities.length) {
      var empty = el("tr");
      var cell = el("td", "opportunity-calendar-empty");
      cell.colSpan = 6;
      cell.appendChild(el("strong", "", "No open internships right now"));
      cell.appendChild(el("span", "", "Check back later for new opportunities from the coordinator."));
      empty.appendChild(cell);
      tableBody.appendChild(empty);
      return;
    }

    opportunities.forEach(function (item) {
      var row = el("tr", "opportunity-calendar-row");
      row.dataset.search = [
        item.title,
        item.organization.name,
        item.organization.industry,
        item.location
      ].join(" ");
      row.dataset.organization = item.organization.name || "";
      row.dataset.location = item.location || "";

      var dateCell = el("td", "opportunity-calendar-date");
      var date = closingDate(item.closes_at);
      if (date.iso) {
        var time = el("time", "", date.text);
        time.dateTime = date.iso;
        dateCell.appendChild(time);
      } else {
        dateCell.appendChild(el("span", "opportunity-no-deadline", date.text));
      }
      dateCell.appendChild(el("small", "", date.label));

      var titleCell = el("td", "opportunity-calendar-title");
      titleCell.appendChild(el("strong", "", item.title));
      var details = el("details", "calendar-description");
      details.appendChild(el("summary", "", "Role details"));
      details.appendChild(el("p", "", item.description));
      titleCell.appendChild(details);

      var organizationCell = el("td", "opportunity-calendar-organization");
      organizationCell.appendChild(el("strong", "", item.organization.name));
      organizationCell.appendChild(el("small", "", item.organization.industry || "Organization"));

      var locationCell = el("td", "", item.location || "Not specified");
      var slotsCell = el("td", "opportunity-calendar-slots", String(item.slots));

      var actionCell = el("td", "opportunity-calendar-action");
      if (item.applied) {
        actionCell.appendChild(el("span", "already-applied", "Applied"));
      } else if (item.detail_url) {
        var link = el("a", "portal-submit opportunity-action", "View");
        link.href = item.detail_url;
        actionCell.appendChild(link);
      }

      [dateCell, titleCell, organizationCell, locationCell, slotsCell, actionCell].forEach(function (cell) {
        row.appendChild(cell);
      });
      tableBody.appendChild(row);
    });
  }

  function filterOpportunities() {
    var query = search.value.trim().toLocaleLowerCase();
    var location = locationFilter.value;
    var organization = organizationFilter.value;
    var visibleCount = 0;

    rows.forEach(function (row) {
      var matchesSearch = !query || row.dataset.search.toLocaleLowerCase().includes(query);
      var matchesLocation = !location || row.dataset.location === location;
      var matchesOrganization = !organization || row.dataset.organization === organization;
      var visible = matchesSearch && matchesLocation && matchesOrganization;
      row.hidden = !visible;
      if (visible) visibleCount++;
    });

    resultCount.textContent = String(visibleCount);
    noMatches.hidden = rows.length === 0 || visibleCount > 0;
  }

  fetch(root.dataset.opportunitiesUrl, {
    credentials: "same-origin",
    headers: { Accept: "application/json" }
  })
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    })
    .then(function (data) {
      renderRows(data.opportunities);
      rows = Array.from(tableBody.querySelectorAll("[data-search]"));
      populateFilter(
        locationFilter,
        Array.from(new Set(rows.map(function (row) { return row.dataset.location.trim(); }).filter(Boolean)))
      );
      populateFilter(
        organizationFilter,
        Array.from(new Set(rows.map(function (row) { return row.dataset.organization.trim(); }).filter(Boolean)))
      );
      filterOpportunities();
    })
    .catch(function () {
      rows = Array.from(tableBody.querySelectorAll("[data-search]"));
      populateFilter(
        locationFilter,
        Array.from(new Set(rows.map(function (row) { return row.dataset.location.trim(); }).filter(Boolean)))
      );
      populateFilter(
        organizationFilter,
        Array.from(new Set(rows.map(function (row) { return row.dataset.organization.trim(); }).filter(Boolean)))
      );
    });

  search.addEventListener("input", filterOpportunities);
  locationFilter.addEventListener("change", filterOpportunities);
  organizationFilter.addEventListener("change", filterOpportunities);
  clearButton.addEventListener("click", function () {
    search.value = "";
    locationFilter.value = "";
    organizationFilter.value = "";
    filterOpportunities();
    search.focus();
  });
})();
