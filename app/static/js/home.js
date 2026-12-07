// Home: the study calendar, and opening a widget full page, and arranging the widgets (widen, hide, add back, reorder).
(function () {
  "use strict";

  // ---------------------------------------------------------------- calendar
  const grid = document.getElementById("cal-grid");
  if (grid) {
    const data = JSON.parse(document.getElementById("cal-data").textContent);
    const $ = (id) => document.getElementById(id);
    const monthEl = $("cal-month"), dayEl = $("cal-day"), detail = $("cal-detail"), ahead = $("cal-ahead");
    const form = $("cal-add"), openBtn = $("cal-add-open"), todayBtn = $("cal-today"), nextEvent = $("next-event");
    const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
    const KINDS = { exam: "Exam", deadline: "Deadline", other: "Date" };
    const iso = (y, m, d) => y + "-" + String(m + 1).padStart(2, "0") + "-" + String(d).padStart(2, "0");
    const parts = (key) => key.split("-").map(Number);
    const esc = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
    const eventsOn = (key) => data.events.filter((e) => e.day === key);
    const dueOn = (key) => (key >= data.today && data.due[key]) || 0;
    const dayNumber = (key) => { const [y, m, d] = parts(key); return Math.round(Date.UTC(y, m - 1, d) / 864e5); };
    function countdown(key) {
      const left = dayNumber(key) - dayNumber(data.today);
      return left === 0 ? "today" : left === 1 ? "tomorrow" : left > 0 ? "in " + left + " days" : left === -1 ? "yesterday" : -left + " days ago";
    }
    function dayName(key, short) {
      const [y, m, d] = parts(key);
      const name = DAYS[new Date(y, m - 1, d).getDay()];
      return (short ? name.slice(0, 3) : name) + " " + d + " " + MONTHS[m - 1].slice(0, 3);
    }
    const [ty, tm] = parts(data.today);
    let year = ty, month = tm - 1, picked = data.today;

    // One row, used for both the picked day and Coming up, so the marks match the calendar.
    const row = (kind, main, side, extra) =>
      '<li><i class="k k-' + kind + '" aria-hidden="true"></i><span class="what">' + main + '</span><span class="when">' + side + "</span>" + (extra || "") + "</li>";

    function draw() {
      monthEl.textContent = MONTHS[month] + " " + year;
      todayBtn.hidden = year === ty && month === tm - 1 && picked === data.today;
      const first = (new Date(year, month, 1).getDay() + 6) % 7; // Monday first
      const days = new Date(year, month + 1, 0).getDate();
      let html = "";
      for (let i = 0; i < first; i++) html += '<span class="cal-day blank" aria-hidden="true"></span>';
      for (let d = 1; d <= days; d++) {
        const key = iso(year, month, d);
        const marked = eventsOn(key), due = dueOn(key), studied = data.studied[key] || 0;
        let cls = "cal-day", says = [];
        if (marked.length) { cls += " event"; says = says.concat(marked.map((e) => e.title)); }
        else if (studied) cls += " studied";
        if (studied) says.push(plural(studied, "answer") + " given");
        if (due) says.push(plural(due, "review") + " due");
        if (key === data.today) cls += " today";
        html +=
          '<button type="button" class="' + cls + '" data-day="' + key + '" aria-pressed="' + (key === picked) + '"' +
          ' aria-label="' + esc(dayName(key) + (says.length ? ": " + says.join(", ") : "")) + '">' +
          d + (due ? '<i aria-hidden="true"></i>' : "") + "</button>";
      }
      grid.innerHTML = html;
      showDay();
    }

    function showDay() {
      dayEl.textContent = picked === data.today ? "Today, " + dayName(picked, true) : dayName(picked);
      const studied = data.studied[picked] || 0, due = dueOn(picked);
      let html = eventsOn(picked).map((e) =>
        row("event", "<b>" + esc(e.title) + "</b>", KINDS[e.kind] + " · " + countdown(e.day),
          '<button type="button" class="icon-btn" data-remove="' + e.id + '" aria-label="Remove ' + esc(e.title) + '">&times;</button>')).join("");
      if (due) html += row("due", plural(due, "review") + " due", picked === data.today ? '<a href="/study">Start</a>' : countdown(picked));
      if (studied) html += row("studied", plural(studied, "answer") + " given", "");
      detail.innerHTML = html || '<li class="none">' + (picked < data.today ? "Nothing studied this day." : "Nothing on this day yet.") + "</li>";
      form.elements.day.value = picked;
    }

    function showAhead() {
      const rows = [];
      data.events.filter((e) => e.day >= data.today).forEach((e) =>
        rows.push({ day: e.day, first: 0, html: row("event", "<b>" + esc(e.title) + "</b>", countdown(e.day)) }));
      Object.keys(data.due).filter((k) => k >= data.today).forEach((k) =>
        rows.push({ day: k, first: 1, html: row("due", plural(data.due[k], "review"), countdown(k)) }));
      rows.sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.first - b.first));
      ahead.innerHTML = rows.length
        ? rows.slice(0, 6).map((r) => r.html.replace("<li>", '<li data-go="' + r.day + '" tabindex="0" role="button">')).join("")
        : '<li class="none">Nothing scheduled yet. Reviews and the dates you add appear here.</li>';
      const next = data.events.filter((e) => e.day >= data.today)[0];
      if (nextEvent) {
        nextEvent.hidden = !next;
        if (next) nextEvent.innerHTML = KINDS[next.kind] + " coming up<b>" + esc(next.title) + "</b>" + countdown(next.day);
      }
    }

    function pick(key) {
      const [y, m] = parts(key);
      picked = key;
      year = y;
      month = m - 1;
      draw();
    }
    grid.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-day]");
      if (btn) pick(btn.dataset.day);
    });
    const go = (e) => {
      const li = e.target.closest("[data-go]");
      if (li && (e.type === "click" || e.key === "Enter")) pick(li.dataset.go);
    };
    ahead.addEventListener("click", go);
    ahead.addEventListener("keydown", go);
    function step(by) {
      month += by;
      if (month < 0) { month = 11; year -= 1; }
      if (month > 11) { month = 0; year += 1; }
      draw();
    }
    $("cal-prev").addEventListener("click", () => step(-1));
    $("cal-next").addEventListener("click", () => step(1));
    todayBtn.addEventListener("click", () => pick(data.today));

    // Adding: a button opens a short form that says exactly what will be added and when.
    function setAdding(on) {
      form.hidden = !on;
      openBtn.hidden = on;
      openBtn.setAttribute("aria-expanded", String(on));
      if (on) { form.elements.day.value = picked; form.elements.title.focus(); }
    }
    openBtn.addEventListener("click", () => setAdding(true));
    $("cal-add-cancel").addEventListener("click", () => { setAdding(false); openBtn.focus(); });
    form.elements.day.addEventListener("change", () => {
      if (/^\d{4}-\d{2}-\d{2}$/.test(form.elements.day.value)) pick(form.elements.day.value);
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const title = form.elements.title.value.trim();
      const day = form.elements.day.value;
      if (!title || !day) return;
      fetch("/api/events", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title, kind: form.elements.kind.value, day: day }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((saved) => {
          if (!saved) return;
          data.events.push(saved);
          data.events.sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.id - b.id));
          form.elements.title.value = "";
          setAdding(false);
          pick(saved.day);
          showAhead();
        });
    });
    detail.addEventListener("click", (e) => {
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

// ---------------------------------------------------------------- new-course drop zone
// Drop or choose files, name the course, go. Everything is posted to /new in one step.
(function () {
  "use strict";
  const zone = document.getElementById("home-drop");
  if (!zone) return;
  const input = document.getElementById("home-files");
  const empty = document.getElementById("home-drop-empty");
  const ready = document.getElementById("home-drop-ready");
  const list = document.getElementById("home-drop-list");
  const count = document.getElementById("home-drop-count");
  const name = document.getElementById("home-course-name");
  const busy = document.getElementById("home-drop-busy");
  const pick = document.getElementById("home-course-id");
  const go = document.getElementById("home-drop-go");

  // "A new course" asks for a name; an existing course needs nothing more.
  function choose() {
    const fresh = !pick.value;
    name.hidden = !fresh;
    name.required = fresh;
    go.textContent = fresh ? "Make course" : "Add to course";
  }
  pick.addEventListener("change", () => {
    choose();
    if (!pick.value) name.focus();
  });

  // A sensible first guess at the course name, from the first file's name.
  function guess(file) {
    return file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ")
      .replace(/\b(week|wk|lecture|lec)\s*\d+\b/gi, "").replace(/\s+/g, " ").trim().slice(0, 120);
  }
  function show() {
    const files = Array.from(input.files);
    const has = files.length > 0;
    empty.hidden = has;
    ready.hidden = !has;
    zone.classList.toggle("ready", has);
    if (!has) return;
    count.textContent = files.length + (files.length === 1 ? " file ready" : " files ready");
    list.textContent = "";
    files.forEach((f) => { const li = document.createElement("li"); li.textContent = f.name; list.appendChild(li); });
    if (!name.value) name.value = guess(files[0]);
    choose();
    if (!pick.value) { name.focus(); name.select(); }
  }
  zone.addEventListener("click", (e) => {
    if (zone.classList.contains("ready") || e.target.closest("a")) return;
    input.click();
  });
  input.addEventListener("change", show);
  ["dragenter", "dragover"].forEach((type) => zone.addEventListener(type, (e) => {
    e.preventDefault();
    zone.classList.add("over");
  }));
  ["dragleave", "drop"].forEach((type) => zone.addEventListener(type, (e) => {
    e.preventDefault();
    zone.classList.remove("over");
  }));
  zone.addEventListener("drop", (e) => {
    if (!e.dataTransfer || !e.dataTransfer.files.length) return;
    input.files = e.dataTransfer.files;
    show();
  });
  document.getElementById("home-drop-cancel").addEventListener("click", () => {
    input.value = "";
    name.value = "";
    pick.value = "";
    show();
  });
  zone.addEventListener("submit", () => { busy.hidden = false; });
})();
