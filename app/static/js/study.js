// The study session: one item at a time, cards and questions through the same queue.
(function () {
  "use strict";

  const root = document.getElementById("study");
  const stage = document.getElementById("stage");
  const actions = document.getElementById("actions");
  const countEl = document.getElementById("count");
  const fill = document.getElementById("progress-fill");
  const bar = fill.parentElement;

  const courseId = root.dataset.course;
  const lectureId = root.dataset.lecture;
  const practice = root.dataset.mode === "practice";
  const back = root.dataset.back;
  const LETTERS = ["A", "B", "C", "D", "E", "F"];
  const RATINGS = [
    { value: 1, name: "Again", cls: "again" },
    { value: 2, name: "Hard", cls: "hard" },
    { value: 3, name: "Good", cls: "good" },
    { value: 4, name: "Easy", cls: "easy" },
  ];

  let queue = [];
  let current = null;
  let phase = "loading"; // loading | front | back | choosing | answered | done
  let total = 0;
  let finished = 0;
  let recalled = 0;
  let answeredCount = 0;
  let pending = null; // an answered question whose review hasn't been sent yet
  let busy = false;

  const icon = (id) => document.getElementById(id).innerHTML;

  function esc(text) {
    return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  // Generated text is plain, with **bold** as its only formatting.
  function md(text) {
    return esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
  }

  async function post(url, body, keepalive) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
      keepalive: !!keepalive,
    });
    if (res.status === 401) {
      location.href = "/login";
      throw new Error("signed out");
    }
    if (!res.ok) throw new Error("Request failed: " + res.status);
    return res.json();
  }

  function setActions(html) {
    actions.innerHTML = html ? '<div class="study-actions-inner">' + html + "</div>" : "";
  }

  function updateProgress() {
    const pct = total ? Math.round((100 * finished) / total) : 0;
    fill.style.width = pct + "%";
    bar.setAttribute("aria-valuenow", String(pct));
    countEl.textContent = total && phase !== "done" ? Math.min(finished + 1, total) + " of " + total : "";
  }

  function kicker(item) {
    const parts = ['<span class="label">' + (item.kind === "card" ? "Flashcard" : "Question") + "</span>"];
    if (item.topic) parts.push('<i class="dot"></i><span class="label">' + esc(item.topic) + "</span>");
    if (!courseId) parts.push('<i class="dot"></i><span class="label">' + esc(item.course) + "</span>");
    if (item.kind === "question" && item.payload.difficulty) {
      parts.push('<i class="dot"></i><span class="label">' + esc(item.payload.difficulty) + "</span>");
    }
    if (item.isNew) parts.push('<i class="dot"></i><span class="label new">New</span>');
    return '<div class="kicker">' + parts.join("") + "</div>";
  }

  // ------------------------------------------------------------------ cards

  function showCard(item) {
    phase = "front";
    stage.innerHTML = kicker(item) + '<h1 class="card-front">' + md(item.payload.front) + "</h1>";
    setActions(
      '<span></span><button class="btn btn-main" id="reveal" type="button">Show answer <kbd>Space</kbd></button>'
    );
    document.getElementById("reveal").addEventListener("click", reveal);
    document.getElementById("reveal").focus({ preventScroll: true });
  }

  function reveal() {
    if (phase !== "front") return;
    phase = "back";
    const backEl = document.createElement("div");
    backEl.className = "card-back";
    backEl.innerHTML = md(current.payload.back);
    stage.appendChild(backEl);
    const buttons = RATINGS.map(
      (r) =>
        '<button class="rating ' + r.cls + '" type="button" data-rating="' + r.value + '">' +
        "<b>" + r.name + "</b><span>" + esc(current.preview[r.value]) + "</span></button>"
    ).join("");
    setActions(
      '<div class="ratings" role="group" aria-label="How well did you remember?">' + buttons + "</div>" +
        '<div class="hint-row"><span>Keys <kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> <kbd>4</kbd> · the time is when you\'ll see it next</span>' +
        '<span class="hint-links"><button class="link-btn" type="button" id="edit">Edit</button>' +
        '<button class="link-btn" type="button" id="remove">Remove</button></span></div>'
    );
    actions.querySelectorAll("[data-rating]").forEach((b) => b.addEventListener("click", () => rate(Number(b.dataset.rating))));
    document.getElementById("remove").addEventListener("click", removeCurrent);
    document.getElementById("edit").addEventListener("click", editCurrent);
    actions.querySelector(".rating.good").focus({ preventScroll: true });
  }

  async function rate(rating) {
    if (phase !== "back" || busy) return;
    busy = true;
    const item = current;
    try {
      const result = await post("/api/items/" + item.id + "/review", { rating: rating });
      answeredCount += 1;
      if (rating > 1) recalled += 1;
      requeueIfNeeded(item, result);
      advance();
    } catch (err) {
      showError();
    } finally {
      busy = false;
    }
  }

  // -------------------------------------------------------------- questions

  function showQuestion(item) {
    phase = "choosing";
    const choices = item.payload.choices
      .map(
        (c, i) =>
          '<li><button class="choice" type="button" data-choice="' + i + '" aria-pressed="false">' +
          '<span class="letter">' + LETTERS[i] + '</span><span class="text">' + md(c.text) + "</span></button></li>"
      )
      .join("");
    stage.innerHTML = kicker(item) + '<p class="stem">' + md(item.payload.stem) + '</p><ol class="choices">' + choices + "</ol>";
    setActions(
      '<span class="hint-row" style="margin:0"><span>Pick with <kbd>A</kbd>–<kbd>E</kbd></span></span>' +
        '<button class="btn btn-main" id="submit" type="button" disabled>Submit <kbd>Enter</kbd></button>'
    );
    stage.querySelectorAll("[data-choice]").forEach((b) => b.addEventListener("click", () => select(Number(b.dataset.choice))));
    document.getElementById("submit").addEventListener("click", submit);
  }

  function select(index) {
    if (phase !== "choosing") return;
    const buttons = stage.querySelectorAll("[data-choice]");
    if (index < 0 || index >= buttons.length) return;
    buttons.forEach((b, i) => b.setAttribute("aria-pressed", i === index ? "true" : "false"));
    current.chosen = index;
    document.getElementById("submit").disabled = false;
  }

  function submit() {
    if (phase !== "choosing" || current.chosen == null) return;
    phase = "answered";
    const item = current;
    const answer = item.payload.answer;
    const correct = item.chosen === answer;
    pending = { item: item, choice: item.chosen, unsure: false };

    stage.querySelectorAll("[data-choice]").forEach((b, i) => {
      b.disabled = true;
      b.setAttribute("aria-pressed", "false");
      if (i === answer) b.classList.add("right");
      else if (i === item.chosen) b.classList.add("wrong");
      const why = item.payload.choices[i].why;
      if (why) b.querySelector(".text").insertAdjacentHTML("beforeend", '<span class="why">' + md(why) + "</span>");
    });

    const verdict = document.createElement("p");
    verdict.className = "verdict " + (correct ? "right" : "wrong");
    verdict.innerHTML = correct
      ? icon("icon-check") + " Correct"
      : icon("icon-x") + " Incorrect <span>The answer is " + LETTERS[answer] + ".</span>";
    stage.querySelector(".choices").before(verdict);

    const explanation = document.createElement("section");
    explanation.className = "explanation";
    explanation.innerHTML = '<p class="label">Explanation</p><p>' + md(item.payload.explanation) + "</p>";
    stage.appendChild(explanation);

    const guess =
      correct && !practice
        ? '<button class="btn btn-quiet" id="guess" type="button" aria-pressed="false">I guessed <kbd>G</kbd></button>'
        : "";
    setActions(
      '<span class="answered-left">' + guess +
        '<span class="hint-links"><button class="link-btn" type="button" id="edit">Edit</button>' +
        '<button class="link-btn" type="button" id="remove">Remove</button></span></span>' +
        '<button class="btn btn-main" id="next" type="button">Next ' + icon("icon-arrow") + "</button>"
    );
    document.getElementById("edit").addEventListener("click", editCurrent);
    document.getElementById("remove").addEventListener("click", removeCurrent);
    const guessBtn = document.getElementById("guess");
    if (guessBtn) guessBtn.addEventListener("click", toggleGuess);
    document.getElementById("next").addEventListener("click", next);
    document.getElementById("next").focus({ preventScroll: true });
    verdict.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function toggleGuess() {
    const btn = document.getElementById("guess");
    if (!btn || !pending) return;
    pending.unsure = !pending.unsure;
    btn.setAttribute("aria-pressed", String(pending.unsure));
  }

  function pendingBody() {
    return { choice: pending.choice, unsure: pending.unsure, practice: practice };
  }

  async function next() {
    if (phase !== "answered" || busy || !pending) return;
    busy = true;
    const sent = pending;
    try {
      const result = await post("/api/items/" + sent.item.id + "/review", pendingBody());
      pending = null;
      answeredCount += 1;
      if (result.correct) recalled += 1;
      requeueIfNeeded(sent.item, result);
      advance();
    } catch (err) {
      showError();
    } finally {
      busy = false;
    }
  }

  // An answered question still counts if the tab is closed before "Next".
  window.addEventListener("pagehide", () => {
    if (pending) {
      post("/api/items/" + pending.item.id + "/review", pendingBody(), true).catch(() => {});
      pending = null;
    }
  });

  // ------------------------------------------------------------------- flow

  function requeueIfNeeded(item, result) {
    if (!result.requeue) return;
    item.preview = result.preview || item.preview;
    item.isNew = false;
    item.chosen = null;
    queue.push(item);
    total += 1;
  }

  // Fix the item on screen, then show it again exactly where the student was.
  function editCurrent() {
    if (!current || busy) return;
    const item = current;
    const wasAnswered = phase === "answered";
    const chosen = item.chosen;
    const unsure = pending ? pending.unsure : false;
    phase = "editing";
    window.QBankEdit.open(item, (updated) => {
      item.payload = updated.payload;
      item.topic = updated.topic;
      restore();
    }, restore);
    function restore() {
      if (current !== item) return;
      if (item.kind === "card") {
        showCard(item);
        reveal();
      } else {
        showQuestion(item);
        if (wasAnswered && chosen != null) {
          select(Math.min(chosen, item.payload.choices.length - 1));
          submit();
          if (unsure) toggleGuess();
        }
      }
    }
  }

  async function removeCurrent() {
    if (busy || !current) return;
    if (!confirm("Remove this " + (current.kind === "card" ? "card" : "question") + " from the course for good?")) return;
    pending = null;
    busy = true;
    try {
      await post("/api/items/" + current.id + "/delete");
      queue = queue.filter((i) => i.id !== current.id);
      total = Math.max(total - 1, finished);
      finished -= 1; // advance() adds one back
      advance();
    } catch (err) {
      showError();
    } finally {
      busy = false;
    }
  }

  function advance() {
    finished += 1;
    current = queue.shift() || null;
    if (!current) return showDone();
    updateProgress();
    window.scrollTo({ top: 0 });
    stage.scrollTop = 0;
    if (current.kind === "card") showCard(current);
    else showQuestion(current);
  }

  function showDone() {
    phase = "done";
    finished = total;
    updateProgress();
    const pct = answeredCount ? Math.round((100 * recalled) / answeredCount) : 0;
    stage.innerHTML =
      '<section class="done"><h1>' + (practice ? "Practice <em>done.</em>" : "Done <em>for now.</em>") + "</h1>" +
      "<p>" + (practice
        ? "Practice doesn't change your schedule, so everything is still due when it was."
        : "Everything due has been seen. Come back later today or tomorrow and the next ones will be waiting.") + "</p>" +
      '<dl class="done-stats"><div><dt class="label">Answered</dt><dd>' + answeredCount + "</dd></div>" +
      '<div><dt class="label">' + (practice ? "Correct" : "Recalled") + "</dt><dd>" + pct + "%</dd></div></dl>" +
      '<div class="done-actions"><a class="btn btn-main" href="' + esc(back) + '">' + (lectureId ? "Back to lecture" : courseId ? "Back to course" : "Back home") + "</a>" +
      (practice ? '<a class="link-btn" href="' + esc(location.href) + '">Another round</a>' : "") + "</div></section>";
    setActions("");
  }

  function showEmpty(nextLabel) {
    phase = "done";
    countEl.textContent = "";
    const practiceHref = "/tests" + (courseId ? "?course=" + courseId : "");
    stage.innerHTML =
      '<section class="done"><h1>' + (practice ? "No questions <em>yet.</em>" : "Nothing due <em>right now.</em>") + "</h1>" +
      "<p>" + (practice
        ? "Add a lecture to this course and questions will appear here."
        : nextLabel
          ? "Your next review is in about " + esc(nextLabel) + ". Until then, add material or build a test."
          : "Add a lecture to a course and your first cards will be ready in a few minutes.") + "</p>" +
      '<div class="done-actions"><a class="btn btn-main" href="' + esc(back) + '">' + (lectureId ? "Back to lecture" : courseId ? "Back to course" : "Back home") + "</a>" +
      (!practice && nextLabel ? '<a class="link-btn" href="' + practiceHref + '">Build a test</a>' : "") + "</div></section>";
    setActions("");
  }

  function showError() {
    setActions(
      '<span class="hint-row" style="margin:0">That didn\'t save. Check your connection.</span>' +
        '<button class="btn btn-main" type="button" id="retry">Try again</button>'
    );
    document.getElementById("retry").addEventListener("click", () => {
      if (phase === "back") reveal2();
      else if (phase === "answered") next();
      else location.reload();
    });
  }
  // Rebuild the rating row after a failed save.
  function reveal2() {
    phase = "front";
    stage.querySelector(".card-back")?.remove();
    reveal();
  }

  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.repeat) return;
    if (e.target.closest && e.target.closest("input, textarea, select, dialog, .side")) return;
    const key = e.key.toLowerCase();
    if (phase === "front" && (key === " " || key === "enter")) {
      e.preventDefault();
      reveal();
    } else if (phase === "back" && "1234".includes(key) && key.length === 1) {
      e.preventDefault();
      rate(Number(key));
    } else if (phase === "back" && key === " ") {
      e.preventDefault();
      rate(3);
    } else if (phase === "choosing") {
      const byLetter = "abcde".indexOf(key);
      const byNumber = "12345".indexOf(key);
      if (key.length === 1 && (byLetter >= 0 || byNumber >= 0)) {
        e.preventDefault();
        select(byLetter >= 0 ? byLetter : byNumber);
      } else if (key === "enter" && current.chosen != null) {
        e.preventDefault();
        submit();
      }
    } else if (phase === "answered") {
      if (key === "enter" || key === " ") {
        e.preventDefault();
        next();
      } else if (key === "g") {
        toggleGuess();
      }
    }
  });

  async function start() {
    const params = new URLSearchParams({ mode: practice ? "practice" : "due" });
    if (courseId) params.set("course", courseId);
    if (lectureId) params.set("lecture", lectureId);
    try {
      const res = await fetch("/api/queue?" + params.toString());
      if (res.status === 401) return (location.href = "/login");
      const data = await res.json();
      queue = data.items;
      total = queue.length;
      if (!total) return showEmpty(data.next);
      finished = -1;
      advance();
    } catch (err) {
      stage.innerHTML = '<p class="study-loading">Couldn\'t load your session. Refresh to try again.</p>';
    }
  }

  start();
})();
