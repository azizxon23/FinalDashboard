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

  function sidebarForm(nativeApply) {
    const params = new URLSearchParams(location.search);
    const value = key => params.get(key) || defaults[key];
    const form = document.createElement("form");
    form.id = "weather-sidebar-form";
    form.innerHTML = `
      <label>Starting date <input name="from" placeholder="DD.MM.YYYY" required></label>
      <label>End Date <input name="through" placeholder="DD.MM.YYYY" required></label>
      <label>Group charts by
        <select name="grain">
          <option value="day">Daily</option><option value="week">Weekly</option>
          <option value="month">Monthly</option>
        </select>
      </label>
      <label>Water available (L) <input name="water" type="number" step="0.01" min="0.01" max="1000000" required></label>
      <label>Plot area (m²) <input name="area" type="number" step="0.01" min="0.01" max="1000000" required></label>
      <p role="alert" hidden></p>`;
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
      message.hidden = true;
      const next = new URL(location.href);
      next.searchParams.set("weather_from", start);
      next.searchParams.set("weather_until", offsetDay(end, 1));
      next.searchParams.set("weather_grain", fields.grain.value);
      next.searchParams.set("weather_water", fields.water.value);
      next.searchParams.set("weather_area", fields.area.value);
      if (nativeApply.disabled) {
        location.assign(next);
        return;
      }
      // Wait for Superset to persist its native choices before refreshing the URL.
      const replaceState = history.replaceState;
      const finish = () => {
        history.replaceState = replaceState;
        clearTimeout(timeout);
      };
      const button = document.getElementById("weather-sidebar-apply");
      button.disabled = true;
      const timeout = setTimeout(() => {
        finish();
        button.disabled = false;
        message.textContent = "Filters could not be applied. Please try again.";
        message.hidden = false;
      }, 12000);
      history.replaceState = function (...args) {
        const result = replaceState.apply(this, args);
        const saved = new URL(location.href);
        if (saved.searchParams.has("native_filters_key")) {
          finish();
          for (const key of Object.keys(defaults)) {
            saved.searchParams.set(key, next.searchParams.get(key));
          }
          location.assign(saved);
        }
        return result;
      };
      nativeApply.click();
    });
    return form;
  }

  function matchNativeColors(form) {
    const native = document.querySelector('[aria-label="NATIVE_FILTER-scenario"] .ant-select-selector');
    if (!native) return;
    const style = getComputedStyle(native);
    const colors = {
      "--weather-input-bg": style.backgroundColor,
      "--weather-input-text": style.color,
      "--weather-input-border": style.borderTopColor,
    };
    for (const [name, value] of Object.entries(colors)) {
      if (form.style.getPropertyValue(name) !== value) form.style.setProperty(name, value);
    }
  }

  function mount() {
    const existing = document.getElementById("weather-sidebar-form");
    if (existing) {
      matchNativeColors(existing);
      return;
    }
    const district = document.getElementById("filter-name-NATIVE_FILTER-location");
    const scenario = document.getElementById("filter-name-NATIVE_FILTER-scenario");
    const series = document.getElementById("filter-name-NATIVE_FILTER-series");
    if (!district || !scenario || !series) return;
    let list = scenario.parentElement;
    while (list && !list.contains(district)) list = list.parentElement;
    if (!list || !list.contains(series)) return;
    const scenarioRow = [...list.children].find(child => child.contains(scenario));
    let panel = list.parentElement;
    while (panel && getComputedStyle(panel).overflowY !== "auto") panel = panel.parentElement;
    if (!panel || !scenarioRow) return;
    const actions = [...panel.parentElement.querySelectorAll("button")];
    const nativeApply = actions.find(button => button.textContent.trim() === "Apply filters");
    if (!nativeApply) return;

    const form = sidebarForm(nativeApply);
    matchNativeColors(form);
    list.insertBefore(form, scenarioRow);
    const apply = document.createElement("button");
    apply.id = "weather-sidebar-apply";
    apply.type = "submit";
    apply.setAttribute("form", "weather-sidebar-form");
    apply.className = nativeApply.className;
    apply.textContent = "Apply filters";
    nativeApply.before(apply);
    for (const button of actions) {
      if (button === nativeApply || button.textContent.trim() === "Clear all") button.hidden = true;
    }
  }

  mount();
  new MutationObserver(mount).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "data-theme"] });
})();
