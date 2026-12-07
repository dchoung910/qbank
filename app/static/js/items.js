// Shared by the course, lecture and results pages: confirm, auto-submit, edit and delete rows.
(function () {
  "use strict";

  document.querySelectorAll("[data-autosubmit]").forEach((el) =>
    el.addEventListener("change", () => el.form.submit())
  );

  // Confirm before anything destructive.
  document.querySelectorAll("form[data-confirm]").forEach((f) =>
    f.addEventListener("submit", (e) => {
      if (!confirm(f.dataset.confirm)) e.preventDefault();
    })
  );

  document.querySelectorAll("[data-delete]").forEach((btn) =>
    btn.addEventListener("click", async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (!confirm("Delete this for good?")) return;
      const res = await fetch("/api/items/" + btn.dataset.delete + "/delete", { method: "POST" });
      if (res.ok) btn.closest("[data-item]").remove();
    })
  );

  document.querySelectorAll("[data-edit]").forEach((btn) =>
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      window.QBankEdit.open(JSON.parse(btn.dataset.edit), () => location.reload());
    })
  );
})();
