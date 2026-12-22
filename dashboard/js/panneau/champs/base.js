// By j6hf - base.js
// Pas de betises avec mon bot

import { colorField } from "./couleur.js";
import { emojiInsertButton } from "./emojis.js";
import { customChoiceField } from "./selecteur.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";

export function section(parent, title, description = "") {
  const card = createNode("section", { className: "section-card" });
  const heading = createNode("header", { className: "section-heading" });
  const copy = createNode("div");
  const headingTitle = createNode("h2", { textContent: translate(title) });
  copy.append(headingTitle);
  if (description) {
    const detail = createNode("p", { textContent: translate(description) });
    copy.append(detail);
  }
  heading.append(copy);
  const body = createNode("div", { className: "section-body" });
  card.append(heading, body);
  parent.append(card);
  return body;
}

const choiceLabel = (choice) => (choice.raw ? choice.label : translate(choice.label));

export function field(parent, labelText, value, options = {}) {
  if (options.customKind) {
    return customChoiceField(parent, labelText, value, options);
  }
  if (options.type === "color") {
    return colorField(parent, labelText, value, options);
  }
  if (options.type === "file") {
    return fileField(parent, labelText, options);
  }
  const choiceMessages = getChoiceMessages(labelText, options);
  const wrapper = createNode("label", { className: "field" });
  if (options.characterCount) wrapper.classList.add("field-character-count");
  const label = createNode("span", { className: "field-label", textContent: translate(labelText) });
  const control = options.multiline
    ? document.createElement("textarea")
    : document.createElement(options.choices ? "select" : "input");
  control.className = "field-control";
  if (options.placeholder) control.placeholder = translate(options.placeholder);
  if (options.multiline) control.maxLength = options.maxLength || 1000;
  else if (!options.choices) {
    control.type = options.type || "text";
    if (options.type === "number") {
      control.min = String(options.min ?? 0);
      control.max = String(options.max ?? 100);
      control.step = "1";
    }
    if (options.type !== "file") control.maxLength = options.maxLength || 100;
  }
  if (options.choices) {
    if (options.multiple) control.multiple = true;
    if (!options.multiple && options.includeEmpty !== false) {
      const empty = createNode("option", {
        value: "",
        textContent: translate(
        choiceMessages.entity
          ? choiceMessages.placeholder
          : options.emptyLabel || choiceMessages.placeholder,
      ),
      });
      control.append(empty);
    }
    for (const choice of options.choices) {
      if (choice.groupLabel) {
        const group = createNode("optgroup", { label: translate(choice.groupLabel) });
        for (const option of choice.options) {
          const element = createNode("option", {
            value: String(option.value),
            textContent: choiceLabel(option),
          });
          group.append(element);
        }
        control.append(group);
      } else {
        const element = createNode("option", {
          value: String(choice.value),
          textContent: choiceLabel(choice),
        });
        control.append(element);
      }
    }
    const selectedValues = options.multiple
      ? value || []
      : value == null || value === "" ? [] : [value];
    for (const selectedValue of selectedValues) {
      const key = String(selectedValue);
      if (Array.from(control.options).some((option) => option.value === key)) continue;
      const unavailable = createNode("option", {
        value: key,
        textContent: translate(choiceMessages.unavailable).replace("{id}", key),
        disabled: true,
      });
      unavailable.dataset.unavailable = "true";
      control.append(unavailable);
    }
  }
  if (options.multiple) {
    const selected = new Set((value || []).map(String));
    for (const option of control.options) option.selected = selected.has(option.value);
  } else {
    control.value = value ?? "";
  }
  const updateUnavailableState = () => {
    if (!options.choices) return;
    control.classList.toggle(
      "field-control-unavailable",
      Array.from(control.selectedOptions).some((option) => option.dataset.unavailable === "true"),
    );
  };
  updateUnavailableState();
  const listener = options.choices ? "change" : "input";
  control.addEventListener(listener, () => {
    let updated = control.value;
    if (options.type === "number" && updated !== "") updated = Number(updated);
    if (options.multiple) {
      updated = Array.from(control.selectedOptions, (option) => option.value);
    }
    updateUnavailableState();
    options.onChange?.(updated);
  });
  const fieldLabelText = String(labelText || "");
  const textLike = !options.choices && (options.multiline || (!options.type || options.type === "text"));
  const excludedLabel = /(url|lien|identifiant|couleur|webhook|email|mot de passe)/i.test(fieldLabelText);
  const withEmoji = textLike && options.emoji !== false && !excludedLabel;
  const withCounter = Boolean(options.characterCount && options.multiline);
  if (withCounter || withEmoji) {
    const controlWrap = createNode("span", { className: "field-control-wrap" });
    if (withEmoji) controlWrap.classList.add("has-emoji-button");
    if (options.multiline) controlWrap.classList.add("is-multiline");
    controlWrap.append(control);
    if (withCounter) {
      const counter = createNode("span", { className: "field-character-count-value", "aria-hidden": "true" });
      const updateCounter = () => {
        counter.textContent = `${control.value.length}/${control.maxLength}`;
      };
      control.addEventListener("input", updateCounter);
      updateCounter();
      controlWrap.append(counter);
    }
    if (withEmoji) {
      const syncValueState = () => controlWrap.classList.toggle("has-value", Boolean(control.value));
      control.addEventListener("input", syncValueState);
      syncValueState();
      controlWrap.append(emojiInsertButton(control, listener));
    }
    wrapper.append(label, controlWrap);
  } else {
    wrapper.append(label, control);
  }
  if (options.help) {
    const help = createNode("span", { className: "field-help", textContent: translate(options.help) });
    wrapper.append(help);
  }
  parent.append(wrapper);
  return control;
}

function fileField(parent, labelText, options = {}) {
  const wrapper = createNode("div", { className: "field" });
  const label = createNode("span", { className: "field-label", textContent: translate(labelText) });
  const upload = createNode("span", { className: "image-upload" });
  const button = createNode("span", {
    className: "image-upload-button",
    textContent: translate(options.buttonLabel || "Choisir une image"),
  });
  const filename = createNode("span", {
    className: "image-upload-name",
    textContent: translate("Aucun fichier sélectionné"),
  });
  upload.append(button, filename);
  const control = createNode("input", { type: "file", className: "image-upload-native" });
  const refresh = () => {
    const file = control.files?.[0];
    filename.textContent = file ? file.name : translate("Aucun fichier sélectionné");
    upload.classList.toggle("has-file", Boolean(file));
  };
  control.addEventListener("change", refresh);
  upload.addEventListener("click", () => control.click());
  upload.addEventListener("dragover", (event) => {
    event.preventDefault();
    upload.classList.add("drag-over");
  });
  upload.addEventListener("dragleave", () => upload.classList.remove("drag-over"));
  upload.addEventListener("drop", (event) => {
    event.preventDefault();
    upload.classList.remove("drag-over");
    const file = event.dataTransfer?.files?.[0];
    if (!file) return;
    try {
      const transfer = new DataTransfer();
      transfer.items.add(file);
      control.files = transfer.files;
      control.dispatchEvent(new Event("change", { bubbles: true }));
      refresh();
    } catch {}
  });
  wrapper.append(label, upload, control);
  if (options.help) {
    const help = createNode("span", { className: "field-help", textContent: translate(options.help) });
    wrapper.append(help);
  }
  parent.append(wrapper);
  return control;
}

export function numericField(parent, label, value, minimum, maximum, onChange) {
  field(parent, label, value, {
    type: "number",
    min: minimum,
    max: maximum,
    onChange,
  });
}

export function toggle(parent, labelText, description, value, onChange) {
  const row = createNode("div", { className: "toggle-row" });
  const copy = createNode("div", { className: "toggle-copy" });
  const title = createNode("strong", { textContent: translate(labelText) });
  const detail = createNode("span", { textContent: translate(description) });
  copy.append(title, detail);
  const button = createNode("button", {
    type: "button",
    className: "switch",
    role: "switch",
    "aria-checked": String(Boolean(value)),
    "aria-label": translate(labelText),
  });
  const slider = createNode("span", { className: "slider round", "aria-hidden": "true" });
  button.append(slider);
  button.addEventListener("click", () => {
    const next = button.getAttribute("aria-checked") !== "true";
    button.setAttribute("aria-checked", String(next));
    onChange(next);
  });
  row.append(copy, button);
  parent.append(row);
}

export function choices(items, label = (item) => item.name) {
  return (items || []).map((item) => ({
    value: item.id,
    label: label(item),
    raw: true,
  }));
}

export function channelChoices() {
  return (state.server.options.channels || []).map((item) => ({
    value: item.id,
    label: item.name,
    raw: true,
  }));
}

export function voiceChannelChoices() {
  return (state.server.voice_options || []).map((item) => ({
    value: item.id,
    label: item.name,
    raw: true,
  }));
}

export function categoryChoices() {
  return choices(state.server.options.categories, (item) => `▰ ${item.name}`);
}

export function roleChoices(assignableOnly = false) {
  return state.server.options.roles
    .filter((role) => !assignableOnly || role.assignable)
    .map((role) => ({
      value: role.id,
      label: role.name,
      raw: true,
      assignable: role.assignable,
      color: role.color,
    }));
}

export function getChoiceMessages(labelText, options = {}) {
  const source = `${options.choiceType || options.customKind || ""} ${labelText}`.toLocaleLowerCase("fr");
  if (source.includes("channel") || source.includes("salon")) {
    return {
      entity: "channel",
      placeholder: options.multiple ? "Choisir des salons…" : "Choisir un salon…",
      unavailable: "Salon introuvable · {id}",
    };
  }
  if (source.includes("role") || source.includes("rôle")) {
    return {
      entity: "role",
      placeholder: options.multiple ? "Choisir des rôles…" : "Choisir un rôle…",
      unavailable: "Rôle introuvable · {id}",
    };
  }
  if (source.includes("category") || source.includes("catégorie") || source.includes("categorie")) {
    return {
      entity: "category",
      placeholder: "Choisir une catégorie…",
      unavailable: "Catégorie introuvable · {id}",
    };
  }
  return {
    entity: "",
    placeholder: options.multiple ? "Choisir des éléments…" : "Choisir…",
    unavailable: "Élément introuvable · {id}",
  };
}
