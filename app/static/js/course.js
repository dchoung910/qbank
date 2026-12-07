// Course page: drag-and-drop upload, paste toggle, live status of sources being processed.
(function () {
  "use strict";

  const main = document.querySelector("main.course");
  const form = document.getElementById("drop");
  const input = document.getElementById("file-input");
  const busy = document.getElementById("drop-busy");
  const paste = document.getElementById("paste");
  const togglePaste = document.getElementById("toggle-paste");

  function sending(count) {
    document.getElementById("drop-main").hidden = true;
    paste.hidden = true;
    busy.hidden = false;
    busy.querySelector("span").textContent =
      count ? "Reading " + count + (count === 1 ? " file…" : " files…") : "Sending…";
  }

  document.getElementById("choose-files").addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    if (input.files.length) {
      sending(input.files.length);
      form.submit();
    }
  });

  togglePaste.addEventListener("click", () => {
    paste.hidden = !paste.hidden;
    togglePaste.setAttribute("aria-expanded", String(!paste.hidden));
    if (!paste.hidden) document.getElementById("paste-title").focus();
  });
  form.addEventListener("submit", (e) => {
    if (!document.getElementById("paste-text").value.trim() && !input.files.length) {
      e.preventDefault();
      document.getElementById("paste-text").focus();
      return;
    }
    sending(input.files.length);
  });

  // Dropping anywhere on the page works; the panel lights up to show where it lands.
  let depth = 0;
  const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files");
  window.addEventListener("dragenter", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth += 1;
    form.classList.add("over");
  });
  window.addEventListener("dragover", (e) => {
    if (hasFiles(e)) e.preventDefault();
  });
  window.addEventListener("dragleave", (e) => {
    if (!hasFiles(e)) return;
    depth = Math.max(depth - 1, 0);
    if (!depth) form.classList.remove("over");
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth = 0;
    form.classList.remove("over");
    if (!e.dataTransfer.files.length) return;
    input.files = e.dataTransfer.files;
    sending(input.files.length);
    form.submit();
  });

  // Confirm before anything destructive.
  document.querySelectorAll("form[data-confirm]").forEach((f) =>
    f.addEventListener("submit", (e) => {
      if (!confirm(f.dataset.confirm)) e.preventDefault();
    })
  );

  // Delete a card or question from the browse lists.
  document.querySelectorAll("[data-delete]").forEach((btn) =>
    btn.addEventListener("click", async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (!confirm("Delete this for good?")) return;
      const res = await fetch("/api/items/" + btn.dataset.delete + "/delete", { method: "POST" });
      if (res.ok) btn.closest("[data-item]").remove();
    })
  );

  // Edit a card or question from the browse lists.
  document.querySelectorAll("[data-edit]").forEach((btn) =>
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      window.QBankEdit.open(JSON.parse(btn.dataset.edit), () => location.reload());
    })
  );

  // While something is being written, poll and refresh when it finishes.
  if (main.dataset.processing === "true") {
    const timer = setInterval(async () => {
      try {
        const res = await fetch("/api/courses/" + main.dataset.course + "/status");
        if (!res.ok) return;
        const data = await res.json();
        let changed = false;
        for (const s of data.sources) {
          const row = document.querySelector('[data-source="' + s.id + '"]');
          if (!row) continue;
          if (row.dataset.status === "processing" && s.status !== "processing") changed = true;
          const label = row.querySelector("[data-progress]");
          if (label && s.progress) label.textContent = s.progress;
        }
        if (changed) {
          clearInterval(timer);
          location.reload();
        }
      } catch (err) {
        /* offline for a moment; try again on the next tick */
      }
    }, 3000);
  }
})();
