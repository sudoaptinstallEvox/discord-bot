// By j6hf - emojis.js
// Pas de betises avec mon bot

import { openEmojiPicker } from "./selecteur_emojis.js";
import { state } from "../noyau/etat.js";
import { createNode, iconSvg, translate } from "../noyau/outils.js";

export const normalizeEmojiText = (value) => String(value || "").toLocaleLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
let emojiWarmStarted = false;

export function warmEmojiCatalog() {
  if (emojiWarmStarted) return;
  emojiWarmStarted = true;
  const run = () => { emojiCatalog(); };
  if ("requestIdleCallback" in window) window.requestIdleCallback(run, { timeout: 1500 });
  else window.setTimeout(run, 120);
}

export async function emojiCatalog() {
  if (!state.emojiCatalog) {
    state.emojiCatalog = fetch("/assets/data/emojis.json", { credentials: "same-origin" })
      .then((response) => response.ok ? response.json() : [])
      .then((items) => {
        const list = Array.isArray(items) ? items : [];
        state.emojiCatalogMap = new Map(list.map((item) => [item.e, item]));
        state.emojiEntries = list.map((item) => ({
          e: item.e,
          n: item.n,
          en: item.en || item.n,
          g: item.g || "Émojis",
          s: item.s || "",
          u: "",
          short: item.e,
          kind: "unicode",
          hay: normalizeEmojiText(`${item.n || ""} ${item.en || ""} ${item.s || ""} ${item.g || ""} ${item.e}`),
        }));
        state.emojiGroups = [...new Set(state.emojiEntries.map((entry) => entry.g))];
        return list;
      })
      .catch(() => []);
  }
  return state.emojiCatalog;
}

export function parseDiscordEmoji(value) {
  const text = String(value || "").trim();
  if (!text) return null;
  const custom = text.match(/^<(a?):([A-Za-z0-9_]{2,32}):(\d{17,20})>$/);
  if (custom) {
    return {
      kind: "custom",
      animated: custom[1] === "a",
      name: custom[2],
      id: custom[3],
      value: text,
      short: `:${custom[2]}:`,
      url: `https://cdn.discordapp.com/emojis/${custom[3]}.${custom[1] === "a" ? "gif" : "png"}?size=64&quality=lossless`,
    };
  }
  if (/^:([A-Za-z0-9_]{2,32}):$/.test(text)) {
    const name = text.slice(1, -1);
    const server = (state.server?.options?.emojis || []).find((item) => item.name === name);
    if (server) {
      const id = String(server.value).match(/:(\d{17,20})>$/)?.[1] || "";
      const animated = Boolean(server.animated);
      return {
        kind: "custom",
        animated,
        name: server.name,
        id,
        value: server.value,
        short: `:${server.name}:`,
        url: server.url || (id ? `https://cdn.discordapp.com/emojis/${id}.${animated ? "gif" : "png"}?size=64&quality=lossless` : ""),
      };
    }
    return { kind: "short", name, value: text, short: text };
  }
  return { kind: "unicode", value: text, short: text };
}

const TWEMOJI_BASE = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@17.0.3/assets/svg/";

function twemojiCode(value, keepVariation = false) {
  const text = keepVariation ? value : value.replace(/\ufe0f/g, "");
  return Array.from(text, (char) => char.codePointAt(0).toString(16)).join("-");
}

function twemojiUrl(value) {
  return `${TWEMOJI_BASE}${twemojiCode(value, value.includes("\u200d"))}.svg`;
}

function emojiGlyphNode(value, className = "") {
  const glyph = createNode("span", {
    className: `emoji-glyph${className ? ` ${className}` : ""}`,
    textContent: value || "",
  });
  return glyph;
}

export function customEmojiNode(url, fallback = "", className = "") {
  const image = createNode("img");
  if (className) image.className = className;
  image.alt = "";
  image.loading = "lazy";
  image.decoding = "async";
  image.draggable = false;
  image.referrerPolicy = "no-referrer";
  image.addEventListener("error", () => image.replaceWith(emojiGlyphNode(fallback, "emoji-fallback")), { once: true });
  image.src = url;
  return image;
}

export function unicodeEmojiNode(value, className = "") {
  const image = createNode("img");
  if (className) image.className = className;
  image.alt = value;
  image.loading = "lazy";
  image.decoding = "async";
  image.draggable = false;
  image.referrerPolicy = "no-referrer";
  const primary = twemojiUrl(value);
  const stripped = `${TWEMOJI_BASE}${twemojiCode(value)}.svg`;
  let stage = 0;
  image.addEventListener("error", () => {
    if (stage === 0 && stripped !== primary) {
      stage = 1;
      image.src = stripped;
      return;
    }
    image.replaceWith(emojiGlyphNode(value));
  });
  image.src = primary;
  return image;
}

export function emojiNode(value, className = "") {
  const parsed = parseDiscordEmoji(value);
  if (!parsed) return null;
  if (parsed.kind === "custom" && parsed.url) {
    return customEmojiNode(parsed.url, parsed.kind === "custom" ? `:${parsed.name}:` : "", className);
  }
  if (parsed.kind === "unicode" && parsed.value) {
    return unicodeEmojiNode(parsed.value, className);
  }
  return emojiGlyphNode(parsed.value || "", `emoji-text${className ? ` ${className}` : ""}`);
}

export function resolveServerEmojiList() {
  return (state.server?.options?.emojis || [])
    .filter((item) => item && item.value && item.name)
    .map((item) => {
      const match = String(item.value).match(/^<(a?):([A-Za-z0-9_]{2,32}):(\d{17,20})>$/);
      const name = match ? match[2] : String(item.name).replace(/[^A-Za-z0-9_]/g, "_").slice(0, 32);
      const animated = match ? match[1] === "a" : Boolean(item.animated);
      const id = match ? match[3] : "";
      const value = match ? item.value : (id ? `<${animated ? "a" : ""}:${name}:${id}>` : item.value);
      return {
        e: value,
        n: name,
        en: name,
        g: "Émojis du serveur",
        s: `${name} emoji server custom serveur`,
        u: item.url || (id ? `https://cdn.discordapp.com/emojis/${id}.${animated ? "gif" : "png"}?size=64&quality=lossless` : ""),
        short: `:${name}:`,
      };
    });
}

export function emojiField(parent, labelText, value, onChange) {
  let selectedValue = value || "";
  const wrapper = createNode("div", { className: "field emoji-field" });
  const label = createNode("span", { className: "field-label", textContent: translate(labelText) });
  const controls = createNode("div", { className: "emoji-field-controls" });
  const trigger = createNode("button", {
    type: "button",
    className: "emoji-field-trigger",
    "aria-label": translate("Ouvrir le sélecteur d’émojis"),
  });
  const preview = createNode("span", { className: "emoji-field-preview" });
  const text = createNode("span", { className: "emoji-field-label" });
  const updatePreview = (emoji) => {
    const parsed = parseDiscordEmoji(emoji);
    const serverMatch = (state.server?.options?.emojis || []).find((item) => item.value === emoji);
    preview.replaceChildren();
    if (parsed?.kind === "custom" || serverMatch) {
      preview.append(customEmojiNode(
        parsed?.url || serverMatch?.url || "",
        parsed?.short || (serverMatch ? `:${serverMatch.name}:` : ""),
      ));
      text.textContent = parsed?.short || (serverMatch ? `:${serverMatch.name}:` : emoji);
    } else if (parsed?.kind === "unicode" && parsed.value) {
      preview.append(unicodeEmojiNode(parsed.value));
      const entry = state.emojiCatalogMap?.get(parsed.value);
      const label = entry
        ? (window.SiteI18n?.language === "en" ? entry.en || entry.n : entry.n)
        : parsed.value;
      text.textContent = label || translate("Choisir un émoji");
    } else {
      preview.textContent = "☺";
      text.textContent = translate("Choisir un émoji");
    }
  };
  updatePreview(selectedValue);
  const clear = createNode("button", {
    type: "button",
    className: "emoji-field-clear",
    textContent: "×",
    disabled: !value,
    "aria-label": translate("Retirer l’émoji"),
  });
  clear.addEventListener("click", () => {
    selectedValue = "";
    updatePreview("");
    clear.disabled = true;
    onChange("");
  });
  trigger.append(preview, text);
  trigger.addEventListener("click", () => openEmojiPicker(selectedValue, (emoji) => {
    selectedValue = emoji;
    updatePreview(emoji);
    clear.disabled = !emoji;
    onChange(emoji);
  }));
  controls.append(trigger, clear);
  wrapper.append(label, controls);
  parent.append(wrapper);
}

export function insertEmojiAtCaret(control, emoji, start, end, eventName = "input") {
  const value = control.value;
  const from = Math.max(0, Math.min(start ?? value.length, value.length));
  const to = Math.max(from, Math.min(end ?? from, value.length));
  if (typeof control.setRangeText === "function") {
    control.setRangeText(emoji, from, to, "end");
  } else {
    control.value = `${value.slice(0, from)}${emoji}${value.slice(to)}`;
  }
  control.dispatchEvent(new Event(eventName, { bubbles: true }));
}

export function emojiInsertButton(control, eventName = "input", className = "field-emoji-button") {
  const button = createNode("button", {
    type: "button",
    className,
    tabIndex: -1,
    title: translate("Insérer un émoji"),
    "aria-label": translate("Insérer un émoji"),
  }, iconSvg([
    "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
    "M8.5 14.2c.8 1.4 2 2.1 3.5 2.1s2.7-.7 3.5-2.1",
    "M9 9.6h.01",
    "M15 9.6h.01",
  ]));
  button.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    const start = typeof control.selectionStart === "number" ? control.selectionStart : control.value.length;
    const end = typeof control.selectionEnd === "number" ? control.selectionEnd : start;
    openEmojiPicker("", (emoji) => {
      if (!emoji) return;
      insertEmojiAtCaret(control, emoji, start, end, eventName);
      window.setTimeout(() => control.focus({ preventScroll: true }), 0);
    });
  });
  return button;
}
