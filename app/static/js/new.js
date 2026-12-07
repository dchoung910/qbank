// New study material: the whole page is a drop target.
(function () {
  "use strict";
  const form = document.getElementById("new-form");
  const zone = document.getElementById("bigdrop");
  const input = document.getElementById("file-input");
  const make = document.getElementById("make");
  const select = document.getElementById("course-id");
  const nameInput = document.getElementById("course-name");
  const paste = document.getElementById("paste");
  const pasteText = document.getElementById("paste-text");
  const togglePaste = document.getElementById("toggle-paste");
  const list = document.getElementById("file-list");

  let files = [];

  function size(bytes) {
    if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
    return (bytes / 1024 / 1024).toFixed(1) + " MB";
  }

  function sync() {
    // Keep the real file input in step with the list on screen.
    const dt = new DataTransfer();
    files.forEach((f) => dt.items.add(f));
    input.files = dt.files;

    document.getElementById("bigdrop-empty").hidden = files.length > 0;
    document.getElementById("bigdrop-files").hidden = files.length === 0;
    document.getElementById("file-count").textContent = files.length + (files.length === 1 ? " file" : " files");
    list.textContent = "";
    files.forEach((file, index) => {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "file-name";
      name.textContent = file.name;
      const meta = document.createElement("span");
      meta.className = "file-size";
      meta.textContent = size(file.size);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "icon-btn";
      remove.setAttribute("aria-label", "Remove " + file.name);
      remove.textContent = "\u00d7";
      remove.addEventListener("click", (e) => {
        e.stopPropagation();
        files.splice(index, 1);
        sync();
      });
      li.append(name, meta, remove);
      list.appendChild(li);
    });
    ready();
  }

  function ready() {
    const hasMaterial = files.length > 0 || pasteText.value.trim().length > 0;
    const hasCourse = select.value !== "" || nameInput.value.trim().length > 0;
    make.disabled = !(hasMaterial && hasCourse);
  }

  function add(fileList) {
    for (const file of fileList) {
      if (!files.some((f) => f.name === file.name && f.size === file.size)) files.push(file);
    }
    sync();
    if (select.value === "" && !nameInput.value) nameInput.focus();
    else make.focus();
  }

  zone.addEventListener("click", () => input.click());
  zone.addEventListener("keydown", (e) => {
    if (e.target === zone && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      input.click();
    }
  });
  input.addEventListener("change", () => add(Array.from(input.files)));

  function courseMode() {
    nameInput.hidden = select.value !== "";
    if (!nameInput.hidden && document.activeElement === select) nameInput.focus();
    ready();
  }
  select.addEventListener("change", courseMode);
  nameInput.addEventListener("input", ready);
  pasteText.addEventListener("input", ready);
  courseMode();

  togglePaste.addEventListener("click", () => {
    paste.hidden = !paste.hidden;
    togglePaste.setAttribute("aria-expanded", String(!paste.hidden));
    if (!paste.hidden) pasteText.focus();
  });

  let depth = 0;
  const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files");
  window.addEventListener("dragenter", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth += 1;
    zone.classList.add("over");
  });
  window.addEventListener("dragover", (e) => {
    if (hasFiles(e)) e.preventDefault();
  });
  window.addEventListener("dragleave", (e) => {
    if (!hasFiles(e)) return;
    depth = Math.max(depth - 1, 0);
    if (!depth) zone.classList.remove("over");
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth = 0;
    zone.classList.remove("over");
    add(Array.from(e.dataTransfer.files));
  });

  form.addEventListener("submit", () => {
    document.querySelector(".new-bar").hidden = true;
    const busy = document.getElementById("drop-busy");
    busy.hidden = false;
    busy.querySelector("span").textContent = files.length
      ? "Reading " + files.length + (files.length === 1 ? " file\u2026" : " files\u2026")
      : "Sending\u2026";
  });
})();
