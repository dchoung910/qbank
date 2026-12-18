// Simple figures for explanations: a flow of steps joined by arrows, or a comparison table.
// The figure is data stored on the question; this turns it into markup.
(function () {
  "use strict";
  const esc = (text) => String(text == null ? "" : text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  window.qbankFigure = function (fig) {
    if (!fig) return "";
    let body = "";
    if (fig.kind === "flow" && Array.isArray(fig.steps)) {
      body = '<ol class="fig-flow">' + fig.steps.map((s, i) =>
        '<li class="' + (i === fig.highlight ? "key" : "") + '"><b>' + esc(s.label) + "</b>" + (s.detail ? "<span>" + esc(s.detail) + "</span>" : "") + "</li>").join("") + "</ol>";
    } else if (fig.kind === "table" && Array.isArray(fig.rows)) {
      body = '<div class="fig-scroll"><table class="fig-table"><thead><tr>' + fig.columns.map((c) => "<th>" + esc(c) + "</th>").join("") + "</tr></thead><tbody>" +
        fig.rows.map((row, i) => '<tr class="' + (i === fig.highlight ? "key" : "") + '">' + row.map((cell, n) => (n ? "<td>" : '<th scope="row">') + esc(cell) + (n ? "</td>" : "</th>")).join("") + "</tr>").join("") +
        "</tbody></table></div>";
    } else return "";
    return '<figure class="fig">' + (fig.title ? "<figcaption>" + esc(fig.title) + "</figcaption>" : "") + body + "</figure>";
  };
})();
