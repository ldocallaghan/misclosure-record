// Draws each track's strip from the embedded records and today's date.
// A day with no record is a gap. Only textContent and attributes are set.
"use strict";

const LABELS = {
  equal: "every value equal, no call failed",
  differs: "values not equal or calls failed",
  incomplete: "run not complete",
  invalid: "run invalid: the canary did not hold",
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

// One cell per day: the day's record; a gap when a day after the track's first
// record has none; and before the first record, a cell that says so.
function cells(days, today, count) {
  const first = Object.keys(days).sort()[0];
  return lastDays(today, count).map((day) => {
    const rec = days[day];
    if (!rec && (first === undefined || day < first)) {
      return { day, state: "before", label: LABELS.before, changed: [], file: null };
    }
    if (!rec) return { day, state: "gap", label: LABELS.gap, changed: [], file: null };
    return { day, state: rec.state, label: LABELS[rec.state], changed: rec.changed, file: rec.file };
  });
}

// Whole days from the newest record to today.
function daysSince(newest, today) {
  if (!newest) return null;
  const a = Date.UTC(+newest.slice(0, 4), +newest.slice(5, 7) - 1, +newest.slice(8, 10));
  const b = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  return Math.round((b - a) / 86400000);
}

function draw(doc, data, today) {
  for (const strip of doc.querySelectorAll("[data-track]")) {
    const days = data.tracks[strip.getAttribute("data-track")] || {};
    strip.style.gridTemplateColumns = "repeat(" + data.days + ", 1fr)";
    for (const c of cells(days, today, data.days)) {
      const el = doc.createElement(c.file ? "a" : "span");
      if (c.file) el.setAttribute("href", "records/" + c.file);
      el.setAttribute("role", "listitem");
      el.className = "cell " + c.state + (c.changed.length ? " changed" : "");
      let text = c.day + ": " + c.label;
      if (c.changed.length) text += ". Changed: " + c.changed.join("; ");
      el.setAttribute("title", text);
      el.setAttribute("aria-label", text);
      strip.appendChild(el);
    }
  }
  const age = doc.getElementById("age");
  const n = daysSince(data.newest, today);
  if (age && n !== null) {
    age.textContent = n === 0 ? "That is today." : n === 1 ? "That is 1 day ago." : "That is " + n + " days ago.";
    if (n > 1) age.className = "stale";
  }
}

if (typeof document !== "undefined") {
  const data = JSON.parse(document.getElementById("data").textContent);
  draw(document, data, new Date());
}

if (typeof module !== "undefined") {
  module.exports = { lastDays, cells, daysSince };
}
