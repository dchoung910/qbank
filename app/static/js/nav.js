// Menu and top bar: collapsing the menu, the drawer on small screens, search, and sorting courses.
(function () {
  "use strict";
  const side = document.getElementById("side");
  if (!side) return;
  const remember = (name, value) => {
    try { document.cookie = name + "=" + value + ";path=/;max-age=31536000;samesite=lax"; } catch (e) { /* preview */ }
  };

  // ------------------------------------------------------- collapse to icons
  const toggle = document.getElementById("side-toggle");
  function setMini(on) {
    side.classList.toggle("mini", on);
    toggle.setAttribute("aria-expanded", String(!on));
    toggle.setAttribute("aria-label", on ? "Expand menu" : "Collapse menu");
  }
  setMini(side.classList.contains("mini"));
  toggle.addEventListener("click", () => {
    const on = !side.classList.contains("mini");
    setMini(on);
    remember("side", on ? "mini" : "full");
    setTimeout(() => window.dispatchEvent(new Event("resize")), 260);
  });

  // ------------------------------------------------- drawer on small screens
  const open = document.getElementById("side-open");
  const scrim = document.getElementById("side-scrim");
  function setOpen(on) {
    side.classList.toggle("open", on);
    scrim.hidden = !on;
    open.setAttribute("aria-expanded", String(on));
  }
  open.addEventListener("click", () => setOpen(true));
  document.getElementById("side-close").addEventListener("click", () => setOpen(false));
  scrim.addEventListener("click", () => setOpen(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setOpen(false);
  });

  // ------------------------------------------------------------ sort courses
  const orders = {
    recent: (a, b) => b.dataset.recent - a.dataset.recent || b.dataset.new - a.dataset.new,
    name: (a, b) => a.dataset.name.localeCompare(b.dataset.name),
    due: (a, b) => b.dataset.due - a.dataset.due || b.dataset.recent - a.dataset.recent,
    new: (a, b) => b.dataset.new - a.dataset.new,
  };
  const selects = Array.from(document.querySelectorAll("[data-course-sort]"));
  function sortCourses(how) {
    document.querySelectorAll("[data-sortable]").forEach((list) => {
      const rows = Array.from(list.querySelectorAll("[data-recent]")).sort(orders[how] || orders.recent);
      rows.reverse().forEach((row) => list.prepend(row));
    });
    selects.forEach((s) => (s.value = how));
  }
  selects.forEach((s) =>
    s.addEventListener("change", () => {
      sortCourses(s.value);
      remember("csort", s.value);
    })
  );

  // ------------------------------------------------------------------ search
  const input = document.getElementById("search");
  const panel = document.getElementById("search-results");
  const data = JSON.parse(document.getElementById("search-data").textContent);
  const esc = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let at = -1;
  const options = () => Array.from(panel.querySelectorAll("a"));
  function close() {
    panel.hidden = true;
    input.setAttribute("aria-expanded", "false");
    at = -1;
  }
  function mark(next) {
    const all = options();
    if (!all.length) return;
    at = (next + all.length) % all.length;
    all.forEach((o, i) => o.setAttribute("aria-selected", String(i === at)));
    all[at].scrollIntoView({ block: "nearest" });
  }
  function search() {
    const q = input.value.trim().toLowerCase();
    if (!q) return close();
    const courses = data.courses.map((name, i) => ({ name: name, id: data.ids[i] })).filter((c) => c.name.toLowerCase().includes(q)).slice(0, 5);
    const lectures = data.lectures.filter((l) => l.title.toLowerCase().includes(q)).slice(0, 7);
    let html = "";
    if (courses.length) html += '<p class="label">Courses</p>' + courses.map((c) => '<a role="option" href="/courses/' + c.id + '"><b>' + esc(c.name) + "</b></a>").join("");
    if (lectures.length) html += '<p class="label">Lectures</p>' + lectures.map((l) => '<a role="option" href="/lectures/' + l.id + '"><b>' + esc(l.title) + "</b><span>" + esc(l.course) + "</span></a>").join("");
    panel.innerHTML = html || '<p class="search-none">Nothing matches. Try a course or lecture name.</p>';
    panel.hidden = false;
    input.setAttribute("aria-expanded", "true");
    at = -1;
  }
  input.addEventListener("input", search);
  input.addEventListener("focus", search);
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); mark(at + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); mark(at - 1); }
    else if (e.key === "Enter") { const all = options(); const pick = all[at] || all[0]; if (pick) pick.click(); }
    else if (e.key === "Escape") { close(); input.blur(); }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#top-search")) close();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) && !document.activeElement.isContentEditable) {
      e.preventDefault();
      input.focus();
    }
  });
})();
