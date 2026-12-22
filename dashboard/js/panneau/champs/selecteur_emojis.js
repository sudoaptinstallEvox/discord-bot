// By j6hf - selecteur_emojis.js
// Pas de betises avec mon bot

import {
  customEmojiNode,
  emojiCatalog,
  emojiNode,
  normalizeEmojiText,
  resolveServerEmojiList,
  unicodeEmojiNode,
} from "./emojis.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";

const EMOJI_GROUP_ORDER = [
  "Visages et émotions",
  "Personnes et corps",
  "Animaux et nature",
  "Nourriture et boissons",
  "Activités",
  "Voyages et lieux",
  "Objets",
  "Symboles",
  "Drapeaux",
];

const EMOJI_GROUP_ICONS = {
  "Visages et émotions": "😀",
  "Personnes et corps": "🧑",
  "Animaux et nature": "🐻",
  "Nourriture et boissons": "🍔",
  "Activités": "⚽",
  "Voyages et lieux": "✈️",
  "Objets": "💡",
  "Symboles": "❤️",
  "Drapeaux": "🏳️",
};

export function openEmojiPicker(currentValue, onSelect) {
  const dialog = createNode("dialog", {
    className: "emoji-picker-dialog",
    "aria-label": translate("Choisir un émoji"),
  });
  const loading = createNode("div", { className: "emoji-picker-loading" });
  const spinner = createNode("span", { className: "emoji-picker-spinner", "aria-hidden": "true" });
  const loadingText = createNode("span", { textContent: translate("Chargement des émojis…") });
  loading.append(spinner, loadingText);
  dialog.append(loading);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  document.body.append(dialog);
  dialog.showModal();
  emojiCatalog()
    .then((catalog) => {
      if (!dialog.isConnected) return;
      buildEmojiPicker(dialog, catalog, currentValue, onSelect);
    })
    .catch(() => dialog.close());
}

function buildEmojiPicker(dialog, catalog, currentValue, onSelect) {
  const language = window.SiteI18n?.language === "en" ? "en" : "fr";
  const serverEmojis = resolveServerEmojiList().map((entry) => ({
    ...entry,
    kind: "guild",
    hay: normalizeEmojiText(`${entry.n} ${entry.en || ""} ${entry.s || ""} ${entry.short || ""} ${entry.e}`),
  }));
  const unicodeEntries = state.emojiEntries || catalog.map((item) => ({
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
  const guildName = state.server?.guild?.name || translate("Émojis du serveur");
  const groupRank = (group) => {
    const index = EMOJI_GROUP_ORDER.indexOf(group);
    return index === -1 ? EMOJI_GROUP_ORDER.length : index;
  };
  const groups = [...(state.emojiGroups || [...new Set(unicodeEntries.map((entry) => entry.g))])]
    .sort((a, b) => groupRank(a) - groupRank(b));
  const sections = [];
  if (serverEmojis.length) {
    sections.push({ id: "guild", title: guildName, source: guildName, icon: serverEmojis[0], entries: serverEmojis });
  }
  for (const group of groups) {
    sections.push({
      id: group,
      title: translate(group),
      source: translate(group),
      icon: EMOJI_GROUP_ICONS[group] || unicodeEntries.find((entry) => entry.g === group)?.e || "😀",
      entries: unicodeEntries.filter((entry) => entry.g === group),
    });
  }
  const entryLabel = (entry) => language === "en" ? entry.en || entry.n || entry.e : entry.n || entry.en || entry.e;
  const sectionIconNode = (icon, className = "") => {
    if (typeof icon === "string") return unicodeEmojiNode(icon, className);
    return customEmojiNode(icon.u, `:${icon.n}:`, className);
  };
  const findEntry = (value) => {
    for (const section of sections) {
      const entry = section.entries.find((item) => item.e === value);
      if (entry) return { entry, section };
    }
    return null;
  };
  const shell = createNode("div", { className: "emoji-picker-shell" });
  const header = createNode("header", { className: "emoji-picker-header" });
  const searchBox = createNode("div", { className: "emoji-picker-search-box" });
  const searchIcon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  searchIcon.setAttribute("viewBox", "0 0 24 24");
  searchIcon.setAttribute("fill", "none");
  searchIcon.setAttribute("stroke", "currentColor");
  searchIcon.setAttribute("stroke-width", "2");
  searchIcon.setAttribute("stroke-linecap", "round");
  searchIcon.setAttribute("aria-hidden", "true");
  searchIcon.classList.add("emoji-picker-search-icon");
  const searchCircle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  searchCircle.setAttribute("cx", "11");
  searchCircle.setAttribute("cy", "11");
  searchCircle.setAttribute("r", "7");
  const searchLine = document.createElementNS("http://www.w3.org/2000/svg", "path");
  searchLine.setAttribute("d", "m20 20-3.5-3.5");
  searchIcon.append(searchCircle, searchLine);
  const search = createNode("input", {
    type: "search",
    className: "emoji-picker-search",
    placeholder: translate("Rechercher un émoji…"),
    autocomplete: "off",
    spellcheck: false,
    "aria-label": translate("Rechercher un émoji"),
  });
  searchBox.append(searchIcon, search);
  const selectedPreview = createNode("span", { className: "emoji-picker-selected" });
  const selectedNode = currentValue ? emojiNode(currentValue) : null;
  if (selectedNode) selectedPreview.append(selectedNode);
  else selectedPreview.classList.add("hidden");
  const close = createNode("button", {
    type: "button",
    className: "emoji-picker-close",
    textContent: "×",
    "aria-label": translate("Fermer"),
  });
  close.addEventListener("click", () => dialog.close());
  header.append(searchBox, selectedPreview, close);
  const main = createNode("div", { className: "emoji-picker-main" });
  const rail = createNode("nav", {
    className: "emoji-picker-rail",
    "aria-label": translate("Émojis disponibles"),
  });
  const scroll = createNode("div", { className: "emoji-picker-scroll" });
  const sectionsWrap = createNode("div", { className: "emoji-picker-sections" });
  const empty = createNode("p", {
    className: "emoji-picker-empty hidden",
    textContent: translate("Aucun émoji trouvé."),
  });
  scroll.append(sectionsWrap, empty);
  main.append(rail, scroll);
  const footer = createNode("footer", { className: "emoji-picker-footer" });
  const footerMedia = createNode("span", { className: "emoji-picker-footer-media" });
  const footerCopy = createNode("div", { className: "emoji-picker-footer-copy" });
  const footerShort = createNode("strong");
  const footerSource = createNode("span");
  footerCopy.append(footerShort, footerSource);
  const footerClear = createNode("button", {
    type: "button",
    className: "emoji-picker-clear",
    textContent: translate("Retirer l’émoji"),
    hidden: !currentValue,
  });
  footerClear.addEventListener("click", () => {
    onSelect("");
    dialog.close();
  });
  footer.append(footerMedia, footerCopy, footerClear);
  const showFooter = (found) => {
    footerMedia.replaceChildren();
    if (found) {
      const { entry, section } = found;
      const node = entry.u
        ? customEmojiNode(entry.u, `:${entry.n}:`)
        : emojiNode(entry.e);
      if (node) footerMedia.append(node);
      footerShort.textContent = entry.kind === "guild" ? `:${entry.n}:` : entryLabel(entry);
      footerSource.textContent = translate("de {source}").replace("{source}", section.source);
      return;
    }
    const fallback = emojiNode(currentValue) || emojiNode("😀");
    if (fallback) footerMedia.append(fallback);
    footerShort.textContent = currentValue || "";
    footerSource.textContent = translate("Choisir un émoji");
  };
  const currentFound = currentValue ? findEntry(currentValue) : null;
  const railButtons = new Map();
  let activeSection = "";
  const setActiveRail = (id) => {
    if (activeSection === id) return;
    activeSection = id;
    for (const [key, button] of railButtons) button.classList.toggle("active", key === id);
  };
  const CHUNK_SIZE = 80;
  let chunks = [];
  const blocks = new Map();
  let renderedStart = 0;
  let renderedEnd = -1;
  let totalMatches = 0;
  const buildChunks = () => {
    const query = normalizeEmojiText(search.value.trim());
    chunks = [];
    totalMatches = 0;
    for (const section of sections) {
      const matches = query
        ? section.entries.filter((entry) => (entry.hay || normalizeEmojiText(`${entry.n} ${entry.e}`)).includes(query))
        : section.entries;
      if (!matches.length) continue;
      totalMatches += matches.length;
      for (let index = 0; index < matches.length; index += CHUNK_SIZE) {
        chunks.push({
          section,
          entries: matches.slice(index, index + CHUNK_SIZE),
          first: index === 0,
        });
      }
    }
  };
  const makeChunkBlock = (chunkIndex) => {
    const chunk = chunks[chunkIndex];
    const block = createNode("section", { className: "emoji-picker-section" });
    if (chunk.first) block.dataset.section = chunk.section.id;
    else block.classList.add("emoji-picker-section-continued");
    if (chunk.first) {
      const title = createNode("h3", { className: "emoji-picker-section-title" });
      const titleIcon = createNode("span", {
        className: "emoji-picker-section-icon",
      }, sectionIconNode(chunk.section.icon));
      const titleText = createNode("span", { textContent: chunk.section.title });
      title.append(titleIcon, titleText);
      block.append(title);
    }
    const grid = createNode("div", { className: "emoji-picker-grid" });
    const fragment = document.createDocumentFragment();
    for (const entry of chunk.entries) {
      const label = entryLabel(entry);
      const button = createNode("button", {
        type: "button",
        className: `emoji-option${entry.e === currentValue ? " selected" : ""}`,
        role: "option",
        "aria-selected": String(entry.e === currentValue),
        title: entry.kind === "guild" ? `${label} (:${entry.n}:)` : label,
        "aria-label": entry.kind === "guild" ? `:${entry.n}:` : label,
      });
      if (entry.u) button.append(customEmojiNode(entry.u, `:${entry.n}:`, "emoji-option-image"));
      else button.append(unicodeEmojiNode(entry.e, "emoji-option-image"));
      button._emoji = { entry, section: chunk.section };
      fragment.append(button);
    }
    grid.append(fragment);
    block.append(grid);
    return block;
  };
  const appendChunk = (chunkIndex) => {
    const block = makeChunkBlock(chunkIndex);
    sectionsWrap.append(block);
    blocks.set(chunkIndex, block);
    renderedEnd = chunkIndex;
  };
  const fillDown = () => {
    let guard = 0;
    while (renderedEnd + 1 < chunks.length && guard < 6) {
      const last = blocks.get(renderedEnd);
      if (!last) break;
      const viewport = scroll.getBoundingClientRect();
      if (viewport.height && last.getBoundingClientRect().bottom > viewport.bottom + 500) break;
      appendChunk(renderedEnd + 1);
      guard += 1;
    }
  };
  const fillUp = () => {
    let guard = 0;
    while (renderedStart > 0 && guard < 6) {
      const first = blocks.get(renderedStart);
      if (!first) break;
      const viewport = scroll.getBoundingClientRect();
      if (viewport.height && first.getBoundingClientRect().top < viewport.top - 300) break;
      const before = scroll.scrollHeight;
      const block = makeChunkBlock(renderedStart - 1);
      sectionsWrap.prepend(block);
      blocks.set(renderedStart - 1, block);
      renderedStart -= 1;
      scroll.scrollTop += scroll.scrollHeight - before;
      guard += 1;
    }
  };
  const renderWindow = (startIndex) => {
    sectionsWrap.replaceChildren();
    blocks.clear();
    renderedStart = startIndex;
    renderedEnd = startIndex - 1;
    if (chunks[startIndex]) appendChunk(startIndex);
  };
  const renderFirstChunk = (sectionId) => {
    buildChunks();
    empty.classList.toggle("hidden", totalMatches > 0);
    let startIndex = 0;
    if (sectionId) {
      const found = chunks.findIndex((chunk) => chunk.first && chunk.section.id === sectionId);
      if (found !== -1) startIndex = found;
    }
    renderWindow(startIndex);
    scroll.scrollTop = 0;
    fillDown();
  };
  for (const section of sections) {
    const button = createNode("button", {
      type: "button",
      className: "emoji-rail-button",
      title: section.title,
      "aria-label": section.title,
    }, sectionIconNode(section.icon, "emoji-rail-image"));
    button.addEventListener("click", () => {
      if (search.value) {
        clearTimeout(searchTimer);
        search.value = "";
      }
      renderFirstChunk(section.id);
      setActiveRail(section.id);
    });
    railButtons.set(section.id, button);
    rail.append(button);
  }
  sectionsWrap.addEventListener("click", (event) => {
    const button = event.target.closest(".emoji-option");
    if (!button?._emoji) return;
    onSelect(button._emoji.entry.e);
    dialog.close();
  });
  sectionsWrap.addEventListener("pointerover", (event) => {
    const button = event.target.closest(".emoji-option");
    if (button?._emoji) showFooter(button._emoji);
  });
  sectionsWrap.addEventListener("focusin", (event) => {
    const button = event.target.closest(".emoji-option");
    if (button?._emoji) showFooter(button._emoji);
  });
  scroll.addEventListener("pointerleave", () => showFooter(currentFound));
  scroll.addEventListener("scroll", () => {
    if (scroll.scrollTop < 120) fillUp();
    fillDown();
    let current = "";
    for (let index = renderedStart; index <= renderedEnd; index += 1) {
      const block = blocks.get(index);
      if (!block || !chunks[index]?.first) continue;
      if (block.offsetTop <= scroll.scrollTop + 24) current = chunks[index].section.id;
    }
    if (current) setActiveRail(current);
  });
  let searchTimer;
  const applySearch = () => {
    clearTimeout(searchTimer);
    renderFirstChunk("");
    activeSection = "";
    const firstChunk = chunks[renderedStart];
    if (firstChunk) setActiveRail(firstChunk.section.id);
    else for (const button of railButtons.values()) button.classList.remove("active");
  };
  search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(applySearch, 120);
  });
  search.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    applySearch();
  });
  shell.append(header, main, footer);
  dialog.replaceChildren(shell);
  showFooter(currentFound);
  renderFirstChunk("");
  const firstChunk = chunks[0];
  if (firstChunk) setActiveRail(firstChunk.section.id);
  search.focus();
}
