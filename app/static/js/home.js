// Home: the study calendar, and opening a widget full page, and arranging the widgets (widen, hide, add back, reorder).
(function () {
  "use strict";

  // ---------------------------------------------------------------- calendar
  const grid = document.getElementById("cal-grid");
  if (grid) {
    const data = JSON.parse(document.getElementById("cal-data").textContent);
    const monthEl = document.getElementById("cal-month");
    const detail = document.getElementById("cal-detail");
    const ahead = document.getElementById("cal-ahead");
    const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
    const iso = (y, m, d) => y + "-" + String(m + 1).padStart(2, "0") + "-" + String(d).padStart(2, "0");
    const [ty, tm, td] = data.today.split("-").map(Number);
    let year = ty, month = tm - 1, picked = data.today;

    const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
    const KINDS = { exam: "Exam", deadline: "Deadline", other: "Date" };
    const esc = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const eventsOn = (key) => data.events.filter((e) => e.day === key);
    const dayNumber = (key) => { const [y, m, d] = key.split("-").map(Number); return Math.round(Date.UTC(y, m - 1, d) / 864e5); };
    function countdown(key) {
      const left = dayNumber(key) - dayNumber(data.today);
      return left === 0 ? "today" : left === 1 ? "tomorrow" : left > 0 ? "in " + left + " days" : left === -1 ? "yesterday" : -left + " days ago";
    }
    const dayName = (key) => {
      const [y, m, d] = key.split("-").map(Number);
      return key === data.today ? "Today" : DAYS[new Date(y, m - 1, d).getDay()] + " " + d + " " + MONTHS[m - 1].slice(0, 3);
    };
    const eventsEl = document.getElementById("cal-events");
    const addForm = document.getElementById("cal-add");
    const addDay = document.getElementById("cal-add-day");
    const nextEvent = document.getElementById("next-event");
    function describe(key) {
      const name = dayName(key);
      const studied = data.studied[key] || 0, due = data.due[key] || 0;
      const parts = [];
      if (studied) parts.push(plural(studied, "answer") + " given");
      if (due) parts.push(plural(due, "review") + " due");
      if (!parts.length) parts.push(key < data.today ? "no studying" : "nothing due yet");
      return "<b>" + name + "</b> " + parts.join(" · ");
    }

    function draw() {
      monthEl.textContent = MONTHS[month] + " " + year;
      const first = (new Date(year, month, 1).getDay() + 6) % 7; // Monday first
      const days = new Date(year, month + 1, 0).getDate();
      let html = "";
      for (let i = 0; i < first; i++) html += '<span class="cal-day blank" aria-hidden="true"></span>';
      for (let d = 1; d <= days; d++) {
        const key = iso(year, month, d);
        let cls = "cal-day";
        const marked = eventsOn(key);
        if (marked.length) cls += " event";
        else if (data.studied[key]) cls += " studied";
        else if (data.due[key] && key >= data.today) cls += " due";
        if (key === data.today) cls += " today";
        html +=
          '<button type="button" class="' + cls + '" data-day="' + key + '" aria-pressed="' + (key === picked) + '"' +
          (marked.length ? ' title="' + esc(marked.map((e) => e.title).join(", ")) + '"' : "") + ">" +
          d + (data.due[key] && key >= data.today ? '<i aria-hidden="true"></i>' : "") + "</button>";
      }
      grid.innerHTML = html;
      showDay();
    }
    function showDay() {
      detail.innerHTML = describe(picked);
      eventsEl.innerHTML = eventsOn(picked).map((e) =>
        '<li><span class="pill pill-sun">' + KINDS[e.kind] + "</span><b>" + esc(e.title) + "</b><span>" + countdown(e.day) + "</span>" +
        '<button type="button" class="icon-btn" data-remove="' + e.id + '" aria-label="Remove ' + esc(e.title) + '">&times;</button></li>').join("");
      addDay.textContent = "Adds to " + dayName(picked) + ". Pick another day in the calendar to change it.";
    }
    function showAhead() {
      const rows = [];
      data.events.filter((e) => e.day >= data.today).forEach((e) =>
        rows.push({ day: e.day, first: 0, html: '<li class="is-event"><b>' + esc(e.title) + "</b><span>" + KINDS[e.kind] + " · " + countdown(e.day) + "</span></li>" }));
      Object.keys(data.due).filter((k) => k >= data.today).forEach((k) =>
        rows.push({ day: k, first: 1, html: "<li><b>" + dayName(k) + "</b><span>" + plural(data.due[k], "review") + "</span></li>" }));
      rows.sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.first - b.first));
      ahead.innerHTML = rows.length
        ? rows.slice(0, 6).map((r) => r.html).join("")
        : "<li>Nothing scheduled yet. Reviews and the dates you add appear here.</li>";
      const next = data.events.filter((e) => e.day >= data.today)[0];
      if (nextEvent) {
        nextEvent.hidden = !next;
        if (next) nextEvent.innerHTML = KINDS[next.kind] + " coming up<b>" + esc(next.title) + "</b>" + countdown(next.day);
      }
    }
    eventsEl.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-remove]");
      if (!btn) return;
      const id = Number(btn.dataset.remove);
      fetch("/api/events/" + id + "/delete", { method: "POST" }).then((r) => {
        if (!r.ok) return;
        data.events = data.events.filter((ev) => ev.id !== id);
        draw();
        showAhead();
      });
    });
    addForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const title = addForm.elements.title.value.trim();
      if (!title) return;
      fetch("/api/events", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title, kind: addForm.elements.kind.value, day: picked }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((saved) => {
          if (!saved) return;
          data.events.push(saved);
          data.events.sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.id - b.id));
          addForm.elements.title.value = "";
          draw();
          showAhead();
        });
    });
    grid.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-day]");
      if (!btn) return;
      picked = btn.dataset.day;
      grid.querySelectorAll("[data-day]").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      showDay();
    });
    function step(by) {
      month += by;
      if (month < 0) { month = 11; year -= 1; }
      if (month > 11) { month = 0; year += 1; }
      draw();
    }
    document.getElementById("cal-prev").addEventListener("click", () => step(-1));
    document.getElementById("cal-next").addEventListener("click", () => step(1));

    showAhead();
    draw();
  }

  // ----------------------------------------------------------------- widgets
  const board = document.getElementById("widgets");
  const bar = document.getElementById("edit-bar");
  const tray = document.getElementById("edit-tray");
  const toggle = document.getElementById("customise");
  if (!board) return;
  const all = () => Array.from(board.querySelectorAll(".widget"));

  let timer = null;
  function save() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const widgets = all();
      fetch("/api/home", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          order: widgets.map((w) => w.dataset.widget),
          hidden: widgets.filter((w) => w.hidden).map((w) => w.dataset.widget),
          wide: widgets.filter((w) => w.classList.contains("wide")).map((w) => w.dataset.widget),
        }),
      }).catch(() => {});
    }, 250);
  }

  function drawTray() {
    const hidden = all().filter((w) => w.hidden);
    tray.innerHTML = hidden.length
      ? hidden.map((w) => '<button type="button" class="tray-chip" data-show="' + w.dataset.widget + '">+ ' + w.dataset.name + "</button>").join("")
      : '<span class="tray-none">Every widget is showing.</span>';
  }
  tray.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-show]");
    if (!chip) return;
    const widget = board.querySelector('[data-widget="' + chip.dataset.show + '"]');
    widget.hidden = false;
    board.appendChild(widget); // comes back at the end, where it's easy to find
    drawTray();
    save();
    widget.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });

  board.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const widget = btn.closest(".widget");
    const shown = all().filter((w) => !w.hidden);
    const at = shown.indexOf(widget);
    if (btn.dataset.act === "open") return setOpen(widget.classList.contains("open") ? null : widget);
    if (btn.dataset.act === "size") {
      const wide = widget.classList.toggle("wide");
      btn.setAttribute("aria-pressed", String(wide));
    } else if (btn.dataset.act === "hide") {
      widget.hidden = true;
      drawTray();
    } else if (btn.dataset.act === "earlier" && at > 0) {
      shown[at - 1].before(widget);
      btn.focus();
    } else if (btn.dataset.act === "later" && at < shown.length - 1) {
      shown[at + 1].after(widget);
      btn.focus();
    }
    save();
  });

  // Opening a widget lets it take over the whole page, beside the menu. Escape or the same button puts it back.
  let opened = null;
  function setOpen(widget) {
    if (opened) {
      opened.classList.remove("open");
      opened.querySelector('[data-act="open"]').setAttribute("aria-expanded", "false");
      opened.querySelector('[data-act="open"]').focus();
    }
    opened = widget;
    document.body.classList.toggle("widget-open", Boolean(widget));
    if (!widget) return;
    const page = board.closest("main") || board.parentElement;
    widget.style.setProperty("--open-left", Math.max(0, page.getBoundingClientRect().left) + "px");
    board.classList.remove("rise", "rise-2"); // an animated parent would trap position:fixed
    widget.classList.add("open");
    widget.scrollTop = 0;
    widget.querySelector('[data-act="open"]').setAttribute("aria-expanded", "true");
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && opened) setOpen(null);
  });
  window.addEventListener("resize", () => {
    if (opened) opened.style.setProperty("--open-left", Math.max(0, (board.closest("main") || board.parentElement).getBoundingClientRect().left) + "px");
  });

  function setEditing(on) {
    document.body.classList.toggle("editing", on);
    bar.hidden = !on;
    toggle.setAttribute("aria-pressed", String(on));
    toggle.querySelector("span").textContent = on ? "Done" : "Customise";
    if (on) setOpen(null);
    all().forEach((w) => (w.draggable = on));
    if (on) drawTray();
  }
  toggle.addEventListener("click", () => setEditing(!document.body.classList.contains("editing")));
  document.getElementById("customise-done").addEventListener("click", () => setEditing(false));

  // Drag to reorder while customising.
  let dragged = null;
  board.addEventListener("dragstart", (e) => {
    const widget = e.target.closest && e.target.closest(".widget");
    if (!widget || !document.body.classList.contains("editing")) return e.preventDefault();
    dragged = widget;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", widget.dataset.widget);
    requestAnimationFrame(() => widget.classList.add("dragging"));
  });
  board.addEventListener("dragover", (e) => {
    if (!dragged) return;
    e.preventDefault();
    const over = e.target.closest(".widget");
    if (!over || over === dragged) return;
    const box = over.getBoundingClientRect();
    const after = e.clientX > box.left + box.width / 2;
    if (after) over.after(dragged);
    else over.before(dragged);
  });
  board.addEventListener("dragend", () => {
    if (!dragged) return;
    dragged.classList.remove("dragging");
    dragged = null;
    save();
  });
})();
