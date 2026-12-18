// Question-screen tools: a note for the current question, a calculator and a lab values table.
// The test and review scripts announce the question on screen with a "qbank-item" event.
(function () {
  "use strict";
  const bar = document.getElementById("tools");
  if (!bar) return;
  const panels = {
    notes: document.getElementById("panel-notes"),
    calc: document.getElementById("panel-calc"),
    labs: document.getElementById("panel-labs"),
  };
  const buttons = {};
  bar.querySelectorAll("[data-panel]").forEach((b) => (buttons[b.dataset.panel] = b));
  let open = null;

  function show(name) {
    if (open === "notes") saveNote();
    open = name && name !== open ? name : null;
    Object.keys(panels).forEach((key) => {
      panels[key].hidden = key !== open;
      buttons[key].setAttribute("aria-expanded", String(key === open));
    });
    if (open === "notes") noteText.focus();
    else if (open === "labs") labSearch.focus();
    else if (open === "calc") panels.calc.querySelector('[data-key="="]').focus();
  }
  bar.addEventListener("click", (e) => {
    const b = e.target.closest("[data-panel]");
    if (b) show(b.dataset.panel);
  });
  Object.values(panels).forEach((panel) => {
    panel.querySelector("[data-close]").addEventListener("click", () => show(null));
    // Typing in a tool must not answer the question behind it.
    panel.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Escape") {
        const name = open;
        show(null);
        buttons[name].focus();
      } else if (panel === panels.calc) calcKeydown(e);
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || bar.offsetParent === null) return;
    if (e.target.closest && e.target.closest("input, textarea, select, dialog, .side")) return;
    const key = e.key.toLowerCase();
    if (key === "n") { e.preventDefault(); show("notes"); }
    else if (key === "l") { e.preventDefault(); show("labs"); }
    else if (key === "escape" && open) show(null);
  });

  // ------------------------------------------------------------------ notes
  const noteText = document.getElementById("note-text");
  const noteStatus = document.getElementById("note-status");
  const noteDot = buttons.notes.querySelector(".tool-dot");
  let item = null;
  let timer = null;

  function markNote() {
    noteDot.hidden = !(item && item.note);
    buttons.notes.classList.toggle("has-note", !!(item && item.note));
  }
  async function saveNote() {
    clearTimeout(timer);
    if (!item) return;
    const target = item;
    const text = noteText.value.trim();
    if (text === (target.note || "")) return;
    target.note = text;
    markNote();
    noteStatus.textContent = "Saving…";
    try {
      const res = await fetch("/api/items/" + target.id + "/note", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ note: text }),
      });
      if (!res.ok) throw new Error(String(res.status));
      if (item === target) noteStatus.textContent = "Saved";
    } catch (err) {
      if (item === target) noteStatus.textContent = "Not saved. Check your connection.";
    }
  }
  noteText.addEventListener("input", () => {
    noteStatus.textContent = "";
    clearTimeout(timer);
    timer = setTimeout(saveNote, 900);
  });
  noteText.addEventListener("blur", saveNote);
  window.addEventListener("pagehide", saveNote);

  document.addEventListener("qbank-item", (e) => {
    if (e.detail === item) return;
    saveNote();
    item = e.detail || null;
    noteText.value = (item && item.note) || "";
    noteStatus.textContent = "";
    markNote();
    if (open === "notes") show(null);
  });

  // ------------------------------------------------------------- calculator
  const screen = document.getElementById("calc-screen");
  let entry = "0"; // what is being typed
  let stored = null; // the left-hand number
  let op = null;
  let fresh = true; // the next digit starts a new number

  function format(n) {
    if (!isFinite(n)) return "Error";
    const rounded = Math.round(n * 1e10) / 1e10;
    const text = String(rounded);
    return text.length > 14 ? rounded.toPrecision(10).replace(/\.?0+(e|$)/, "$1") : text;
  }
  function apply(a, b, operator) {
    if (operator === "+") return a + b;
    if (operator === "-") return a - b;
    if (operator === "*") return a * b;
    return b === 0 ? NaN : a / b;
  }
  function press(key) {
    if (entry === "Error" && key !== "clear") entry = "0";
    if (/^[0-9]$/.test(key)) {
      entry = fresh || entry === "0" ? key : entry.length < 14 ? entry + key : entry;
      fresh = false;
    } else if (key === ".") {
      if (fresh) entry = "0.";
      else if (entry.indexOf(".") < 0) entry += ".";
      fresh = false;
    } else if (key === "back") {
      if (!fresh) entry = entry.length > 1 && entry !== "-0" ? entry.slice(0, -1) : "0";
      if (entry === "-") entry = "0";
    } else if (key === "sign") {
      if (entry !== "0") entry = entry.charAt(0) === "-" ? entry.slice(1) : "-" + entry;
    } else if (key === "sqrt") {
      entry = format(Math.sqrt(Number(entry)));
      fresh = true;
    } else if (key === "clear") {
      entry = "0"; stored = null; op = null; fresh = true;
    } else if ("+-*/".indexOf(key) >= 0) {
      if (op && !fresh) entry = format(apply(stored, Number(entry), op));
      stored = Number(entry);
      op = entry === "Error" ? null : key;
      fresh = true;
    } else if (key === "=") {
      if (op) entry = format(apply(stored, Number(entry), op));
      stored = null; op = null; fresh = true;
    }
    screen.textContent = entry.replace("-", "−");
    panels.calc.querySelectorAll(".op").forEach((b) => b.classList.toggle("on", fresh && b.dataset.key === op));
  }
  panels.calc.addEventListener("click", (e) => {
    const b = e.target.closest("[data-key]");
    if (b) press(b.dataset.key);
  });
  function calcKeydown(e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const map = { Enter: "=", "=": "=", Backspace: "back", Delete: "clear", x: "*", X: "*", ",": "." };
    const key = map[e.key] || e.key;
    if (/^[0-9.+\-*/=]$/.test(key) || key === "back" || key === "clear") {
      e.preventDefault();
      press(key);
    }
  }

  // ------------------------------------------------------------- lab values
  const labSearch = document.getElementById("lab-search");
  const labTabs = panels.labs.querySelectorAll("[data-lab-tab]");
  const labTables = panels.labs.querySelectorAll("[data-lab-group]");
  const labNone = panels.labs.querySelector(".lab-none");
  let labTab = "0";

  function drawLabs() {
    const q = labSearch.value.trim().toLowerCase();
    let any = false;
    panels.labs.classList.toggle("searching", !!q);
    labTables.forEach((table) => {
      let shown = 0;
      table.querySelectorAll("tr").forEach((row) => {
        const match = !q || row.textContent.toLowerCase().indexOf(q) >= 0;
        row.hidden = !match;
        if (match) shown += 1;
      });
      table.hidden = q ? shown === 0 : table.dataset.labGroup !== labTab;
      if (!table.hidden) any = true;
    });
    labNone.hidden = any;
    labTabs.forEach((t) => t.setAttribute("aria-selected", String(!q && t.dataset.labTab === labTab)));
  }
  labTabs.forEach((t) =>
    t.addEventListener("click", () => {
      labTab = t.dataset.labTab;
      labSearch.value = "";
      drawLabs();
    })
  );
  labSearch.addEventListener("input", drawLabs);
})();
