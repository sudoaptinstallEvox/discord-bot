// By j6hf - couleur.js
// Pas de betises avec mon bot

import { createNode, translate } from "../noyau/outils.js";

const COLOR_PRESETS = [
  "#B7BEC8", "#6C5CE7", "#5865F2", "#3B82F6", "#06B6D4", "#14B8A6",
  "#22C55E", "#84CC16", "#EAB308", "#F97316", "#EF4444", "#EC4899",
  "#A855F7", "#8B5CF6", "#64748B", "#1F2937", "#FFFFFF", "#000000",
];

function normalizeHexColor(value) {
  let text = String(value ?? "").trim();
  if (!text) return null;
  if (!text.startsWith("#")) text = `#${text}`;
  if (/^#[0-9a-fA-F]{3}$/.test(text)) {
    text = `#${text.slice(1).split("").map((c) => c + c).join("")}`;
  }
  return /^#[0-9a-fA-F]{6}$/.test(text) ? text.toUpperCase() : null;
}

export function closeColorPalettes() {
  for (const row of document.querySelectorAll(".color-field.palette-open")) {
    row.classList.remove("palette-open");
    row.querySelector(".color-palette").hidden = true;
    row.querySelector(".color-palette-toggle").setAttribute("aria-expanded", "false");
  }
}

export function colorField(parent, labelText, value, options = {}) {
  const wrapper = createNode("div", { className: "field" });
  const label = createNode("span", { className: "field-label", textContent: translate(labelText) });
  const row = createNode("div", { className: "color-field" });
  let current = normalizeHexColor(value) || "#6C5CE7";

  const swatch = createNode("span", { className: "color-swatch" });
  const dot = createNode("span", { className: "color-swatch-dot" });
  const native = createNode("input", {
    type: "color",
    className: "color-native",
    value: current,
    "aria-label": translate("Couleur personnalisée"),
  });
  swatch.append(dot, native);

  const hex = createNode("input", {
    type: "text",
    className: "field-control color-hex",
    maxLength: 7,
    value: current,
    spellcheck: false,
    autocomplete: "off",
    "aria-label": translate("Code couleur hexadécimal"),
  });

  const toggle = createNode("button", {
    type: "button",
    className: "color-palette-toggle",
    textContent: translate("Palette"),
    "aria-expanded": "false",
    "aria-label": translate("Ouvrir la palette de couleurs"),
  });

  const palette = createNode("div", { className: "color-palette", role: "listbox", hidden: true });

  const apply = (color, notify = true) => {
    const normalized = normalizeHexColor(color);
    if (!normalized) return false;
    current = normalized;
    dot.style.background = normalized;
    native.value = normalized;
    if (hex.value.toUpperCase() !== normalized) hex.value = normalized;
    for (const item of palette.children) {
      item.classList.toggle("active", item.dataset.color === normalized);
    }
    if (notify) options.onChange?.(normalized);
    return true;
  };

  for (const preset of COLOR_PRESETS) {
    const item = createNode("button", { type: "button", className: "color-preset" });
    item.dataset.color = preset;
    item.style.background = preset;
    item.title = preset;
    item.setAttribute("aria-label", preset);
    item.setAttribute("role", "option");
    item.addEventListener("click", () => {
      apply(preset);
      closeColorPalettes();
    });
    palette.append(item);
  }

  toggle.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = palette.hidden;
    closeColorPalettes();
    palette.hidden = !open;
    row.classList.toggle("palette-open", open);
    toggle.setAttribute("aria-expanded", String(open));
  });

  native.addEventListener("input", () => apply(native.value));
  hex.addEventListener("input", () => {
    const normalized = normalizeHexColor(hex.value);
    if (normalized) apply(normalized);
  });
  hex.addEventListener("blur", () => {
    hex.value = current;
  });

  apply(current, false);
  row.append(swatch, hex, toggle, palette);
  wrapper.append(label, row);
  if (options.help) {
    const help = createNode("span", { className: "field-help", textContent: translate(options.help) });
    wrapper.append(help);
  }
  parent.append(wrapper);
  return hex;
}
