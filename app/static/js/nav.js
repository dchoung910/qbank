// Left menu: course search, the new-course field, and the drawer on small screens.
(function () {
  "use strict";
  const side = document.getElementById("side");
  if (!side) return;

  const search = document.getElementById("side-search");
  const links = Array.from(document.querySelectorAll("#side-courses .side-link"));
  const none = document.getElementById("side-none");
  search.addEventListener("input", () => {
    const q = search.value.trim().toLowerCase();
    let shown = 0;
    for (const link of links) {
      const match = !q || link.dataset.name.includes(q);
      link.hidden = !match;
      if (match) shown += 1;
    }
    none.hidden = shown > 0 || !links.length;
  });
  search.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    const first = links.find((l) => !l.hidden);
    if (first) first.click();
  });

  const fresh = document.getElementById("new-course");
  fresh.addEventListener("toggle", () => {
    if (fresh.open) fresh.querySelector("input").focus();
  });
  if (location.hash === "#new-course") fresh.open = true;
  window.addEventListener("hashchange", () => {
    if (location.hash === "#new-course") fresh.open = true;
  });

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
})();
