// Tests: the New test / All tests tabs, and the custom builder's live counts.
(function () {
  "use strict";

  // ------------------------------------------------- unfinished-test banner
  // The x only hides the reminder; the test itself stays in All tests.
  const resume = document.getElementById("resume");
  if (resume) {
    const key = "qbank-resume-hidden";
    let hidden = "";
    try { hidden = localStorage.getItem(key) || ""; } catch (e) { /* storage unavailable */ }
    if (hidden === resume.dataset.test) resume.hidden = true;
    document.getElementById("resume-x").addEventListener("click", () => {
      resume.hidden = true;
      try { localStorage.setItem(key, resume.dataset.test); } catch (e) { /* storage unavailable */ }
    });
  }

  // ---------------------------------------------------------------- tabs
  const tabs = Array.from(document.querySelectorAll(".tests-tabs [role=tab]"));
  function show(name) {
    tabs.forEach((tab) => {
      const on = tab.getAttribute("href") === "#" + name;
      if (on) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
      document.getElementById(tab.getAttribute("aria-controls")).hidden = !on;
    });
  }
  tabs.forEach((tab) =>
    tab.addEventListener("click", (e) => {
      e.preventDefault();
      const name = tab.getAttribute("href").slice(1);
      show(name);
      try { history.replaceState(null, "", "#" + name); } catch (err) { /* preview */ }
    })
  );
  if (tabs.length) show(location.hash === "#history" ? "history" : "new");

  // ------------------------------------------------------------- builder
  const form = document.getElementById("builder");
  if (!form) return;
  const pool = JSON.parse(document.getElementById("pool").textContent);
  const lecture = form.querySelector('input[name="lecture"]');
  const summary = document.getElementById("build-summary");
  const start = document.getElementById("build-start");
  const paceField = document.getElementById("pace-field");
  const plural = (n) => n + (n === 1 ? " question" : " questions");

  // A course's own checkbox ticks or clears all of its weeks; "Pick weeks" opens them.
  form.querySelectorAll(".scope-course").forEach((course) => {
    const all = course.querySelector("[data-all]");
    const weeks = Array.from(course.querySelectorAll('input[name="scope"]'));
    const picked = course.querySelector("[data-picked]");
    const more = course.querySelector("[data-weeks]");
    const sync = () => {
      const on = weeks.filter((w) => w.checked);
      all.checked = on.length === weeks.length;
      all.indeterminate = on.length > 0 && on.length < weeks.length;
      const n = pool.filter((q) => on.some((w) => w.value === q.course + ":" + q.week)).length;
      picked.textContent = all.indeterminate ? n + " of " + plural(Number(picked.dataset.total)) : plural(Number(picked.dataset.total));
    };
    all.addEventListener("change", () => {
      weeks.forEach((w) => (w.checked = all.checked));
      sync();
    });
    weeks.forEach((w) => w.addEventListener("change", sync));
    if (more) {
      more.addEventListener("click", () => {
        const open = course.classList.toggle("open");
        more.setAttribute("aria-expanded", String(open));
        more.textContent = open ? "Hide weeks" : "Pick weeks";
      });
      if (course.classList.contains("open")) more.textContent = "Hide weeks";
    }
    sync();
  });

  function inScope() {
    if (lecture) return pool.filter((q) => String(q.source) === lecture.value);
    const picked = new Set(Array.from(form.querySelectorAll('input[name="scope"]:checked')).map((i) => i.value));
    return pool.filter((q) => picked.has(q.course + ":" + q.week));
  }

  function update() {
    const scope = inScope();
    const n = {
      all: scope.length,
      unseen: scope.filter((q) => q.status === "unseen").length,
      missed: scope.filter((q) => q.status === "missed").length,
    };
    form.querySelectorAll("[data-n]").forEach((el) => (el.textContent = n[el.dataset.n]));
    const which = form.querySelector('input[name="which"]:checked').value;
    const want = Number(form.querySelector('input[name="count"]:checked').value);
    const available = n[which];
    const size = want ? Math.min(want, available) : available;
    const timed = form.querySelector('input[name="mode"]:checked').value === "timed";
    const pace = Number(form.querySelector('input[name="pace"]:checked').value);
    paceField.hidden = !timed;
    start.disabled = size === 0;
    if (!scope.length) summary.textContent = "Pick a course or a week to begin.";
    else if (!size) summary.textContent = "No questions match that yet.";
    else {
      summary.innerHTML =
        "<b>" + size + "</b> " + (size === 1 ? "question" : "questions") +
        (timed ? " · <b>" + Math.ceil((size * pace) / 60) + "</b> minutes on the clock" : " · no clock") +
        (want && available < want ? " (that's all there are)" : "");
    }
  }

  form.addEventListener("change", update);
  update();
})();
