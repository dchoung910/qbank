// One-tap fixing: a dialog to edit a card or question in place.
// Usage: QBankEdit.open({ id, kind, topic, payload }, function (updated) { ... })
window.QBankEdit = (function () {
  "use strict";
  const LETTERS = ["A", "B", "C", "D", "E", "F"];
  let dialog = null;

  function field(label, name, value, rows) {
    const wrap = document.createElement("label");
    wrap.className = "edit-field";
    const span = document.createElement("span");
    span.className = "label";
    span.textContent = label;
    const input = document.createElement(rows ? "textarea" : "input");
    if (rows) input.rows = rows;
    input.name = name;
    input.value = value || "";
    wrap.append(span, input);
    return wrap;
  }

  function open(item, onSaved, onCancel) {
    let saved = false;
    if (dialog) dialog.remove();
    dialog = document.createElement("dialog");
    dialog.className = "edit";
    const form = document.createElement("form");
    form.method = "dialog";
    const title = document.createElement("h2");
    title.textContent = item.kind === "card" ? "Edit card" : "Edit question";
    form.appendChild(title);

    const p = item.payload;
    if (item.kind === "card") {
      form.append(field("Front", "front", p.front, 3), field("Back", "back", p.back, 4));
    } else {
      form.appendChild(field("Question", "stem", p.stem, 7));
      const set = document.createElement("fieldset");
      const legend = document.createElement("legend");
      legend.className = "label";
      legend.textContent = "Options \u00b7 select the correct one";
      set.appendChild(legend);
      p.choices.forEach((choice, i) => {
        const row = document.createElement("div");
        row.className = "edit-choice";
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "answer";
        radio.value = String(i);
        radio.checked = i === p.answer;
        radio.setAttribute("aria-label", "Option " + LETTERS[i] + " is correct");
        const letter = document.createElement("b");
        letter.textContent = LETTERS[i];
        const text = document.createElement("input");
        text.name = "choice-" + i;
        text.value = choice.text;
        text.setAttribute("aria-label", "Option " + LETTERS[i]);
        const why = document.createElement("textarea");
        why.name = "why-" + i;
        why.rows = 2;
        why.value = choice.why || "";
        why.placeholder = "Why it is right or wrong";
        why.setAttribute("aria-label", "Why option " + LETTERS[i] + " is right or wrong");
        row.append(radio, letter, text, why);
        set.appendChild(row);
      });
      form.append(set, field("Explanation", "explanation", p.explanation, 5));
    }
    form.appendChild(field("Topic", "topic", item.topic));

    const error = document.createElement("p");
    error.className = "edit-error";
    error.hidden = true;
    const actions = document.createElement("div");
    actions.className = "edit-actions";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "btn btn-quiet";
    cancel.textContent = "Cancel";
    cancel.addEventListener("click", () => dialog.close());
    const save = document.createElement("button");
    save.type = "submit";
    save.className = "btn btn-main";
    save.textContent = "Save";
    actions.append(cancel, save);
    form.append(error, actions);
    dialog.appendChild(form);
    document.body.appendChild(dialog);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const data = new FormData(form);
      const body = { topic: data.get("topic") };
      if (item.kind === "card") {
        body.front = data.get("front");
        body.back = data.get("back");
      } else {
        body.stem = data.get("stem");
        body.explanation = data.get("explanation");
        body.answer = Number(data.get("answer"));
        body.choices = p.choices.map((_, i) => ({ text: data.get("choice-" + i), why: data.get("why-" + i) }));
      }
      save.disabled = true;
      try {
        const res = await fetch("/api/items/" + item.id, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (!res.ok) {
          const detail = res.status === 422 ? (await res.json()).detail : null;
          throw new Error(typeof detail === "string" ? detail : "That didn\u2019t save. Try again.");
        }
        const result = await res.json();
        saved = true;
        dialog.close();
        onSaved({ payload: result.payload, topic: result.topic });
      } catch (err) {
        error.textContent = err.message;
        error.hidden = false;
      } finally {
        save.disabled = false;
      }
    });

    dialog.addEventListener("close", () => {
      dialog.remove();
      dialog = null;
      if (!saved && onCancel) onCancel();
    });
    dialog.showModal();
  }

  return { open: open };
})();
