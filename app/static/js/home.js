// Home: the study calendar, and arranging the widgets (expand, hide, add back, reorder).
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
    function describe(key) {
      const [y, m, d] = key.split("-").map(Number);
      const name = key === data.today ? "Today" : DAYS[new Date(y, m - 1, d).getDay()] + " " + d + " " + MONTHS[m - 1].slice(0, 3);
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
        if (data.studied[key]) cls += " studied";
        else if (data.due[key] && key >= data.today) cls += " due";
        if (key === data.today) cls += " today";
        html +=
          '<button type="button" class="' + cls + '" data-day="' + key + '" aria-pressed="' + (key === picked) + '">' +
          d + (data.due[key] && key >= data.today ? '<i aria-hidden="true"></i>' : "") + "</button>";
      }
      grid.innerHTML = html;
      detail.innerHTML = describe(picked);
    }
    grid.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-day]");
      if (!btn) return;
      picked = btn.dataset.day;
      grid.querySelectorAll("[data-day]").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      detail.innerHTML = describe(picked);
    });
    function step(by) {
      month += by;
      if (month < 0) { month = 11; year -= 1; }
      if (month > 11) { month = 0; year += 1; }
      draw();
    }
    document.getElementById("cal-prev").addEventListener("click", () => step(-1));
    document.getElementById("cal-next").addEventListener("click", () => step(1));

    const upcoming = Object.keys(data.due).filter((k) => k >= data.today).sort().slice(0, 5);
    ahead.innerHTML = upcoming.length
      ? upcoming.map((k) => "<li>" + describe(k).replace(/ · .*$/, "").replace(/<\/b> .*$/, "</b>") + "<span>" + plural(data.due[k], "review") + "</span></li>").join("")
      : "<li>Nothing scheduled yet. Reviews appear here once you've studied.</li>";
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

  function setEditing(on) {
    document.body.classList.toggle("editing", on);
    bar.hidden = !on;
    toggle.setAttribute("aria-pressed", String(on));
    toggle.querySelector("span").textContent = on ? "Done" : "Customise";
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
