// Sitting a test. Tutor: answer, see the explanation, move on. Timed: answer freely, results at the end.
(function () {
  "use strict";

  const root = document.getElementById("test");
  const stage = document.getElementById("stage");
  const actions = document.getElementById("actions");
  const qnav = document.getElementById("qnav");
  const countEl = document.getElementById("count");
  const fill = document.getElementById("progress-fill");
  const clock = document.getElementById("clock");
  const testId = root.dataset.test;
  const timed = root.dataset.mode === "timed";
  const LETTERS = ["A", "B", "C", "D", "E", "F"];

  let items = [];
  let answers = {}; // item id -> chosen index
  let index = 0;
  let picked = null; // tutor: chosen but not yet submitted
  let deadline = null;
  let done = false;

  const icon = (id) => document.getElementById(id).innerHTML;
  function esc(text) {
    return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function md(text) {
    return esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
  }
  async function post(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) throw new Error("Request failed: " + res.status);
    return res.json();
  }
  function go(url) {
    const a = document.createElement("a");
    a.href = url;
    document.body.appendChild(a);
    a.click();
  }

  const answered = (item) => answers[item.id] != null;
  const answeredCount = () => items.filter(answered).length;

  function setActions(html) {
    actions.innerHTML = '<div class="study-actions-inner">' + html + "</div>";
  }

  function drawNav() {
    qnav.innerHTML = items
      .map((item, i) => {
        let cls = "";
        if (answered(item)) cls = timed ? "answered" : answers[item.id] === item.payload.answer ? "right" : "wrong";
        return (
          '<button type="button" data-go="' + i + '" class="' + cls + '"' +
          (i === index ? ' aria-current="true"' : "") + ' aria-label="Question ' + (i + 1) + '">' + (i + 1) + "</button>"
        );
      })
      .join("");
    qnav.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => show(Number(b.dataset.go))));
    const pct = items.length ? Math.round((100 * answeredCount()) / items.length) : 0;
    fill.style.width = pct + "%";
    fill.parentElement.setAttribute("aria-valuenow", String(pct));
    countEl.textContent = "Question " + (index + 1) + " of " + items.length;
  }

  function show(i) {
    index = Math.max(0, Math.min(i, items.length - 1));
    picked = null;
    const item = items[index];
    const revealed = !timed && answered(item);
    const chosen = answers[item.id];
    const kicker =
      '<div class="kicker"><span class="label">Question ' + (index + 1) + " of " + items.length + "</span>" +
      '<i class="dot"></i><span class="label">' + esc(item.course) + "</span></div>";
    const choices = item.payload.choices
      .map((c, n) => {
        let cls = "choice";
        if (revealed && n === item.payload.answer) cls += " right";
        else if (revealed && n === chosen) cls += " wrong";
        const pressed = !revealed && chosen === n;
        return (
          '<li><button class="' + cls + '" type="button" data-choice="' + n + '" aria-pressed="' + pressed + '"' +
          (revealed ? " disabled" : "") + '><span class="letter">' + LETTERS[n] + '</span><span class="text">' + md(c.text) + "</span></button></li>"
        );
      })
      .join("");
    // Board-exam layout: the question on the left; once answered, the explanation opens on the right.
    let html = '<div class="exam' + (revealed ? " revealed" : "") + '"><div class="exam-q">' + kicker +
      '<p class="stem">' + md(item.payload.stem) + '</p><ol class="choices">' + choices + "</ol>";
    if (revealed) {
      const right = chosen === item.payload.answer;
      html +=
        '<p class="verdict ' + (right ? "right" : "wrong") + '"><b>' +
        (right ? icon("icon-check") + " Correct" : icon("icon-x") + " Incorrect") + "</b>" +
        "<span>" + (right ? "You chose " : "You chose " + LETTERS[chosen] + ". The answer is ") + LETTERS[item.payload.answer] + ".</span>" +
        (item.payload.difficulty ? '<span class="tag">' + esc(item.payload.difficulty) + "</span>" : "") + "</p>";
    }
    html += "</div>";
    if (revealed) {
      const whys = item.payload.choices
        .map((c, n) => (c.why ? "<p><b>Choice " + LETTERS[n] + (n === item.payload.answer ? " (correct)" : "") + ".</b> " + md(c.why) + "</p>" : ""))
        .join("");
      html +=
        '<aside class="exam-x" aria-label="Explanation"><p class="exam-tab">Explanation</p>' +
        '<section class="explanation">' + window.qbankFigure(item.payload.figure) + "<p>" + md(item.payload.explanation) + "</p>" + whys + "</section>" +
        (item.topic ? '<p class="exam-topic"><span class="label">Topic</span> ' + esc(item.topic) + "</p>" : "") + "</aside>";
    }
    html += "</div>";
    stage.innerHTML = html;
    document.dispatchEvent(new CustomEvent("qbank-item", { detail: item }));
    stage.scrollTop = 0;
    window.scrollTo({ top: 0 });
    stage.querySelectorAll("[data-choice]").forEach((b) => b.addEventListener("click", () => choose(Number(b.dataset.choice))));

    const last = index === items.length - 1;
    const end = '<button class="btn btn-quiet" type="button" id="finish">End test</button>';
    const back = '<button class="btn btn-quiet" type="button" id="prev"' + (index > 0 ? "" : " disabled") + ">" + icon("icon-back") + " Previous</button>";
    let main;
    if (timed) main = '<button class="btn btn-main" type="button" id="next">' + (last ? "Finish test" : "Next " + icon("icon-arrow")) + "</button>";
    else if (revealed) main = '<button class="btn btn-main" type="button" id="next">' + (last ? "See results" : "Next " + icon("icon-arrow")) + "</button>";
    else main = '<button class="btn btn-main" type="button" id="submit" disabled>Submit <kbd>Enter</kbd></button>';
    setActions(end + '<span class="exam-nav">' + back + main + "</span>");
    document.getElementById("finish").addEventListener("click", () => finish(false));
    const prev = document.getElementById("prev");
    if (prev) prev.addEventListener("click", () => show(index - 1));
    const next = document.getElementById("next");
    if (next) next.addEventListener("click", forward);
    const submitBtn = document.getElementById("submit");
    if (submitBtn) submitBtn.addEventListener("click", submit);
    drawNav();
  }

  function mark(n) {
    stage.querySelectorAll("[data-choice]").forEach((b, i) => b.setAttribute("aria-pressed", String(i === n)));
  }

  async function choose(n) {
    const item = items[index];
    if (done || n < 0 || n >= item.payload.choices.length) return;
    if (timed) {
      const value = answers[item.id] === n ? null : n; // press again to clear
      if (value === null) delete answers[item.id];
      else answers[item.id] = value;
      mark(value);
      drawNav();
      post("/api/tests/" + testId + "/answer", { item: item.id, choice: value }).catch(() => {});
    } else if (!answered(item)) {
      picked = n;
      mark(n);
      document.getElementById("submit").disabled = false;
    }
  }

  async function submit() {
    const item = items[index];
    if (timed || picked == null || answered(item)) return;
    answers[item.id] = picked;
    post("/api/tests/" + testId + "/answer", { item: item.id, choice: picked }).catch(() => {});
    show(index);
    document.getElementById("next").focus({ preventScroll: true });
  }

  function forward() {
    if (index < items.length - 1) show(index + 1);
    else finish(false);
  }

  async function finish(force) {
    if (done) return;
    const left = items.length - answeredCount();
    if (!force && left && !confirm(left + (left === 1 ? " question is" : " questions are") + " unanswered and will count as missed. Finish anyway?")) return;
    done = true;
    try {
      const result = await post("/api/tests/" + testId + "/finish");
      go(result.url);
    } catch (err) {
      done = false;
      setActions('<span class="hint-row" style="margin:0">That didn\'t save. Check your connection.</span><button class="btn btn-main" type="button" id="retry">Try again</button>');
      document.getElementById("retry").addEventListener("click", () => finish(true));
    }
  }
  function tick() {
    const left = Math.max(0, Math.round((deadline - Date.now()) / 1000));
    const m = Math.floor(left / 60), s = left % 60;
    clock.querySelector("span").textContent = m + ":" + String(s).padStart(2, "0");
    clock.classList.toggle("low", left <= 60);
    if (left <= 0) return finish(true);
    setTimeout(tick, 500);
  }

  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || done || !items.length) return;
    if (e.target.closest && e.target.closest("input, textarea, select, .side")) return;
    const key = e.key.toLowerCase();
    const letter = "abcdef".indexOf(key);
    if (key.length === 1 && letter >= 0) {
      e.preventDefault();
      choose(letter);
    } else if (key === "enter") {
      e.preventDefault();
      if (document.getElementById("submit")) submit();
      else forward();
    } else if (key === "arrowright" && (timed || answered(items[index]))) {
      if (index < items.length - 1) show(index + 1);
    } else if (key === "arrowleft") {
      show(index - 1);
    }
  });

  async function start() {
    try {
      const res = await fetch("/api/tests/" + testId);
      if (res.status === 401) return go("/login");
      const data = await res.json();
      if (data.finished) return go("/tests/" + testId);
      items = data.items;
      for (const key of Object.keys(data.answers)) answers[key] = data.answers[key];
      if (!items.length) {
        stage.innerHTML = '<p class="study-loading">These questions have been removed.</p>';
        return;
      }
      if (timed && data.secondsLeft != null) {
        deadline = Date.now() + data.secondsLeft * 1000;
        tick();
      }
      const firstOpen = items.findIndex((i) => !answered(i));
      show(firstOpen < 0 ? items.length - 1 : firstOpen);
    } catch (err) {
      stage.innerHTML = '<p class="study-loading">Couldn\'t load your test. Refresh to try again.</p>';
    }
  }
  start();
})();
