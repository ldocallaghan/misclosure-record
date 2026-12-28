// Draws each track's strip from the embedded records and today's date.
// A day with no record is a gap. Only textContent and attributes are set.
"use strict";

const LABELS = {
  equal: "exact agreement, no failures",
  differs: "non-exact comparisons or failures",
  incomplete: "incomplete record",
  invalid: "invalid record (canary)",
  gap: "no record",
  before: "before the first record",
};

// The UTC dates of the `count` days that end today, oldest first.
function lastDays(today, count) {
  const end = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  const out = [];
  for (let i = count - 1; i >= 0; i--) {
    out.push(new Date(end - i * 86400000).toISOString().slice(0, 10));
  }
  return out;
}

// One cell per day: the day's newest record; a gap when a day after the track's
// first record has none; and before the first record, a cell that says so.
// A day is mixed when it also holds a record in another state.
function cells(days, today, count) {
  const first = Object.keys(days).sort()[0];
  return lastDays(today, count).map((day) => {
    const rec = days[day];
    if (!rec && (first === undefined || day < first)) {
      return { day, state: "before", label: LABELS.before, changed: [], file: null, mixed: false, records: [] };
    }
    if (!rec) return { day, state: "gap", label: LABELS.gap, changed: [], file: null, mixed: false, records: [] };
    return {
      day,
      state: rec.state,
      label: LABELS[rec.state],
      changed: rec.changed,
      file: rec.file,
      mixed: rec.mixed === true,
      records: rec.records || [],
    };
  });
}

// The cell's title: the day and its newest state, any version change, and,
// when the day holds more than one record, each record's time and state.
function title(c) {
  let text = c.day + ": " + c.label;
  if (c.changed.length) text += ". Changed: " + c.changed.join("; ");
  if (c.records.length > 1) {
    text += ". " + c.records.length + " records this day, oldest first: " +
      c.records.map((r) => r.time.slice(11, 19) + " UTC, " + LABELS[r.state]).join("; ");
  }
  return text;
}

// Whole days from the newest record to today.
function daysSince(newest, today) {
  if (!newest) return null;
  const a = Date.UTC(+newest.slice(0, 4), +newest.slice(5, 7) - 1, +newest.slice(8, 10));
  const b = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  return Math.round((b - a) / 86400000);
}

// Label the shared UTC scale without crowding the individual day links.
function dateTicks(today, count) {
  const days = lastDays(today, count);
  const step = Math.ceil(count / 6);
  const format = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
  return days.flatMap((day, i) => {
    if (i !== 0 && i !== count - 1 && (i % step !== 0 || count - i < step / 2)) return [];
    return [{ column: i + 1, label: format.format(new Date(day)) }];
  });
}

function draw(doc, data, today) {
  const dates = doc.getElementById("dates");
  dates.style.gridTemplateColumns = "repeat(" + data.days + ", 1fr)";
  for (const tick of dateTicks(today, data.days)) {
    const label = doc.createElement("span");
    label.style.gridColumn = tick.column;
    label.textContent = tick.label;
    dates.appendChild(label);
  }
  for (const strip of doc.querySelectorAll("[data-track]")) {
    const days = data.tracks[strip.getAttribute("data-track")] || {};
    strip.style.gridTemplateColumns = "repeat(" + data.days + ", 1fr)";
    for (const c of cells(days, today, data.days)) {
      const el = doc.createElement(c.file ? "a" : "span");
      if (c.file) el.setAttribute("href", "records/" + c.file);
      el.className = "cell " + c.state + (c.changed.length ? " changed" : "") + (c.mixed ? " mixed" : "");
      const text = title(c);
      el.setAttribute("title", text);
      el.setAttribute("aria-label", text);
      strip.appendChild(el);
    }
  }
  doc.querySelector(".history").hidden = false;
  const timeline = doc.querySelector(".timeline");
  timeline.scrollLeft = timeline.scrollWidth;
  // Keep keyboard focus clear of the sticky track names on narrow screens.
  timeline.addEventListener("focusin", (event) => {
    if (event.target.matches("a.cell")) {
      event.target.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  });
  const age = doc.getElementById("age");
  const n = daysSince(data.newest, today);
  if (age && n !== null) {
    age.textContent = n === 0 ? "Today" : n === 1 ? "1 day ago" : n + " days ago";
    if (n > 1) age.className = "stale";
  }
}

if (typeof document !== "undefined") {
  const data = JSON.parse(document.getElementById("data").textContent);
  draw(document, data, new Date());
}

if (typeof module !== "undefined") {
  module.exports = { lastDays, cells, title, daysSince, dateTicks };
}
