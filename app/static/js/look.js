// Two looks for the same app: "lab" (dark room, the default) and "paper" (a grid-paper notebook).
// Runs in the head so the page never flashes the wrong one. The choice is kept in a cookie, in
// localStorage, and in window.name as a last resort for places where neither is allowed.
(function () {
  "use strict";
  var root = document.documentElement;
  var KEY = "qbank-look";

  function read() {
    var m = document.cookie.match(/(?:^|; )look=(\w+)/);
    if (m) return m[1];
    try { var v = localStorage.getItem(KEY); if (v) return v; } catch (e) { /* not allowed here */ }
    m = /qbank-look:(\w+)/.exec(window.name || "");
    return m ? m[1] : (root.classList.contains("paper") ? "paper" : "lab");
  }

  function apply(look) {
    root.classList.toggle("paper", look === "paper");
    document.querySelectorAll("[data-look]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.look === look));
    });
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta && look === "paper") meta.content = "light";
    window.dispatchEvent(new Event("qbank-look"));
  }

  function save(look) {
    try { document.cookie = "look=" + look + ";path=/;max-age=31536000;samesite=lax"; } catch (e) { /* preview */ }
    try { localStorage.setItem(KEY, look); } catch (e) { /* preview */ }
    try { window.name = "qbank-look:" + look; } catch (e) { /* preview */ }
  }

  var look = read() === "paper" ? "paper" : "lab";
  apply(look);

  document.addEventListener("DOMContentLoaded", function () { apply(look); });
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("button[data-look]");
    if (!b) return;
    look = b.dataset.look === "paper" ? "paper" : "lab";
    save(look);
    apply(look);
    try { if (window.parent !== window) window.parent.postMessage({ qbankLook: look }, "*"); } catch (e2) { /* alone */ }
  });
  // The preview's own bar can switch the look of the page it is showing.
  window.addEventListener("message", function (e) {
    if (e.source !== window.parent || !e.data || typeof e.data.setQbankLook !== "string") return;
    look = e.data.setQbankLook === "paper" ? "paper" : "lab";
    save(look);
    apply(look);
  });
})();
