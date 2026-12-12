(() => {
  const startOfYear = "2025-01-01";
  const lastDay = "2025-12-31";
  const defaults = {
    weather_from: startOfYear,
    weather_until: "2026-01-01",
    weather_grain: "month",
    weather_water: "10",
    weather_area: "1",
  };
  function offsetDay(value, days) {
    const date = new Date(value + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() + days);
    return date.toISOString().slice(0, 10);
  }

  function parseDate(value) {
    const match = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(value.trim());
    if (!match) return null;
    const iso = [match[3], match[2], match[1]].join("-");
    if (iso < startOfYear || iso > lastDay) return null;
    const date = new Date(iso + "T00:00:00Z");
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === iso ? iso : null;
  }

  function displayDate(value) {
    return value.split("-").reverse().join(".");
  }

  function sidebarForm() {
    const params = new URLSearchParams(location.search);
    const value = key => params.get(key) || defaults[key];
    const form = document.createElement("form");
    form.id = "weather-sidebar-form";
    form.innerHTML = `
      <label>Start date <input name="from" placeholder="DD.MM.YYYY" required></label>
      <label>End date <input name="through" placeholder="DD.MM.YYYY" required></label>
      <small>DD.MM.YYYY, both dates included</small>
      <label>Group charts by
        <select name="grain">
          <option value="day">Daily</option><option value="week">Weekly</option>
          <option value="month">Monthly</option>
        </select>
      </label>
      <label>Water available (L) <input name="water" type="number" step="0.01" min="0.01" max="1000000" required></label>
      <label>Plot area (m²) <input name="area" type="number" step="0.01" min="0.01" max="1000000" required></label>
      <small>Ground surface receiving the water</small>
      <p role="alert" hidden></p>
      <button type="submit">Apply dates and prediction</button>`;
    const fields = form.elements;
    fields.from.value = displayDate(value("weather_from"));
    const exclusive = value("weather_until");
    fields.through.value = displayDate(/^202[56]-\d{2}-\d{2}$/.test(exclusive)
      && Number.isFinite(Date.parse(exclusive)) ? offsetDay(exclusive, -1) : lastDay);
    fields.grain.value = value("weather_grain");
    fields.water.value = value("weather_water");
    fields.area.value = value("weather_area");

    form.addEventListener("submit", event => {
      event.preventDefault();
      const start = parseDate(fields.from.value);
      const end = parseDate(fields.through.value);
      const message = form.querySelector("[role=alert]");
      if (!start || !end || start > end) {
        message.textContent = "Enter valid 2025 dates in order using DD.MM.YYYY.";
        message.hidden = false;
        return;
      }
      // Keep Superset's key for the applied native district and scenario filters.
      const next = new URL(location.href);
      next.searchParams.set("weather_from", start);
      next.searchParams.set("weather_until", offsetDay(end, 1));
      next.searchParams.set("weather_grain", fields.grain.value);
      next.searchParams.set("weather_water", fields.water.value);
      next.searchParams.set("weather_area", fields.area.value);
      location.assign(next);
    });
    return form;
  }

  function mount() {
    if (document.getElementById("weather-sidebar-form")) return;
    // The district label is generated from the configured native filter ID.
    const district = document.getElementById("filter-name-NATIVE_FILTER-location");
    let panel = district?.parentElement;
    while (panel && getComputedStyle(panel).overflowY !== "auto") {
      panel = panel.parentElement;
    }
    if (panel && panel !== document.body) panel.prepend(sidebarForm());
  }

  mount();
  new MutationObserver(mount).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
})();
