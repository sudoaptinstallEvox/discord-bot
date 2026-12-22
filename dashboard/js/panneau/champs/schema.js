// By j6hf - schema.js
// Pas de betises avec mon bot

import { categoryChoices, channelChoices, field, roleChoices, toggle } from "./base.js";
import { setDraftValue } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";

function savedMessageChoices() {
  return (state.server.categories.embeds?.items || []).map((item, index) => {
    const summary = String(item.embed?.title || item.content || "").trim().slice(0, 60)
      || translate("Message enregistré {number}").replace("{number}", String(index + 1));
    return { value: item.id, raw: true, label: `${summary} · #${item.id}` };
  });
}

export function renderSchemaField(parent, spec, value, setValue) {
  if (spec.type === "bool") {
    toggle(parent, spec.label, spec.help || "", Boolean(value), setValue);
  } else if (spec.type === "channel") {
    field(parent, spec.label, value || "", {
      choices: channelChoices(),
      includeEmpty: true,
      emptyLabel: "Aucun salon",
      onChange: setValue,
    });
  } else if (spec.type === "category") {
    field(parent, spec.label, value || "", {
      choices: categoryChoices(),
      includeEmpty: true,
      emptyLabel: "Aucune catégorie",
      onChange: setValue,
    });
  } else if (spec.type === "role") {
    field(parent, spec.label, value || "", {
      choices: roleChoices(),
      includeEmpty: true,
      emptyLabel: "Aucun rôle",
      onChange: setValue,
    });
  } else if (spec.type === "roles") {
    field(parent, spec.label, value || [], {
      choices: roleChoices(),
      multiple: true,
      help: "Maintiens Ctrl pour choisir plusieurs rôles.",
      onChange: setValue,
    });
  } else if (spec.type === "choice") {
    field(parent, spec.label, value || "", {
      choices: (spec.options || []).map((option) => ({ value: option, label: option })),
      includeEmpty: false,
      onChange: setValue,
    });
  } else if (spec.type === "saved_message") {
    field(parent, spec.label, value || "", {
      choices: savedMessageChoices(),
      includeEmpty: true,
      emptyLabel: "Choisir un message enregistré…",
      onChange: setValue,
    });
  } else if (spec.type === "stats") {
    field(parent, spec.label, value || [], {
      choices: state.server.options.stats || [],
      multiple: true,
      help: "Maintiens Ctrl pour choisir plusieurs compteurs.",
      onChange: setValue,
    });
  } else if (spec.type === "links") {
    linksField(parent, spec.label, value || [], setValue);
  } else if (spec.type === "textarea") {
    field(parent, spec.label, value || "", {
      multiline: true,
      maxLength: spec.max || 2000,
      onChange: setValue,
    });
  } else {
    field(parent, spec.label, value || "", {
      maxLength: spec.max || 500,
      onChange: setValue,
    });
  }
}

export function renderSystemField(parent, moduleId, spec, values) {
  renderSchemaField(
    parent,
    spec,
    values[spec.key],
    (value) => setDraftValue([moduleId, spec.key], value),
  );
}

function linksField(parent, labelText, value, onChange) {
  const wrapper = createNode("div", { className: "field" });
  const label = createNode("span", { className: "field-label", textContent: translate(labelText) });
  const list = createNode("div", { className: "link-list" });
  const entries = Array.isArray(value) ? value.map((item) => ({ ...item })) : [];
  const commit = () => onChange(entries.map((item) => ({ ...item })));
  const draw = () => {
    list.replaceChildren();
    entries.forEach((entry, index) => {
      const row = createNode("div", { className: "link-row" });
      const text = createNode("input", {
        type: "text",
        className: "field-control",
        maxLength: 80,
        value: entry.label || "",
        placeholder: translate("Texte du bouton"),
      });
      text.addEventListener("input", () => {
        entry.label = text.value;
        commit();
      });
      const url = createNode("input", {
        type: "url",
        className: "field-control",
        maxLength: 500,
        value: entry.url || "",
        placeholder: translate("https://"),
      });
      url.addEventListener("input", () => {
        entry.url = url.value;
        commit();
      });
      const remove = createNode("button", {
        type: "button",
        className: "button button-quiet button-small",
        textContent: translate("Retirer"),
      });
      remove.addEventListener("click", () => {
        entries.splice(index, 1);
        commit();
        draw();
        add.disabled = entries.length >= 3;
      });
      row.append(text, url, remove);
      list.append(row);
    });
  };
  draw();
  const add = createNode("button", {
    type: "button",
    className: "button button-quiet button-small button-add",
    textContent: translate("Ajouter un bouton"),
    disabled: entries.length >= 3,
  });
  add.addEventListener("click", () => {
    entries.push({ label: "", url: "" });
    commit();
    draw();
    add.disabled = entries.length >= 3;
  });
  wrapper.append(label, list, add);
  parent.append(wrapper);
}
