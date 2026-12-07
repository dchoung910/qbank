// Test builder: live question counts as the scope and filters change.
(function () {
  "use strict";
  const form = document.getElementById("builder");
  if (!form) return;
  const pool = JSON.parse(document.getElementById("pool").textContent);
  const lecture = form.querySelector('input[name="lecture"]');
  const summary = document.getElementById("build-summary");
  const start = document.getElementById("build-start");

  // A course's own checkbox ticks or clears all of its weeks.
  form.querySelectorAll(".scope-course").forEach((course) => {
    const all = course.querySelector("[data-all]");
    const weeks = Array.from(course.querySelectorAll('input[name="scope"]'));
    const sync = () => {
      const on = weeks.filter((w) => w.checked).length;
      all.checked = on === weeks.length;
      all.indeterminate = on > 0 && on < weeks.length;
    };
    all.addEventListener("change", () => {
      weeks.forEach((w) => (w.checked = all.checked));
      update();
    });
    weeks.forEach((w) => w.addEventListener("change", sync));
    sync();
  });

  function inScope() {
    if (lecture) return pool.filter((q) => String(q.source) === lecture.value);
    const picked = new Set(
      Array.from(form.querySelectorAll('input[name="scope"]:checked')).map((i) => i.value)
    );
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
    start.disabled = size === 0;
    if (!scope.length) summary.textContent = "Pick a course or a week to begin.";
    else if (!size) summary.textContent = "No questions match that yet.";
    else {
      summary.innerHTML =
        "<b>" + size + "</b> " + (size === 1 ? "question" : "questions") +
        (timed ? " · <b>" + Math.ceil((size * 90) / 60) + "</b> minutes on the clock" : " · no clock") +
        (want && available < want ? " (that's all there are)" : "");
    }
  }

  form.addEventListener("change", update);
  update();
})();
