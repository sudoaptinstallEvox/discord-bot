// By j6hf - embeds.js
// Pas de betises avec mon bot

import { channelChoices, field, section } from "../champs/base.js";
import { colorField } from "../champs/couleur.js";
import { customEmojiNode, emojiInsertButton, emojiNode, insertEmojiAtCaret } from "../champs/emojis.js";
import { openEmojiPicker } from "../champs/selecteur_emojis.js";
import {
  messageButtonEmojiNode,
  messageButtonSummary,
  normalizeMessageButton,
  openMessageButtonDialog,
} from "./boutons.js";
import { renderForm } from "./index.js";
import { guildApi } from "../noyau/api.js";
import { dirty, saveChanges, setDraftValue, updateSaveBar } from "../noyau/brouillon.js";
import { clone, state } from "../noyau/etat.js";
import { createNode, growTextarea, httpsMediaUrl, iconSvg, translate } from "../noyau/outils.js";
import { categoryContent, showToast } from "../noyau/page.js";

export function renderEmbedsForm() {
  const data = state.draft;
  const limit = Number(data.limit || 5);
  const items = data.items || (data.items = []);
  const intro = section(
    categoryContent,
    "Embed",
    "Enregistre des messages et des embeds à réutiliser dans les commandes personnalisées.",
  );
  const count = createNode("p", {
    className: "field-help",
    textContent: translate("Messages enregistrés : {count}/{limit}")
    .replace("{count}", String(items.length))
    .replace("{limit}", String(limit)),
  });
  intro.append(count);
  const legend = createNode("div", { className: "embed-token-legend" });
  const legendUser = createNode("span", {
    className: "embed-token-legend-label",
    textContent: translate("Infos utilisateur :"),
  });
  legend.append(legendUser);
  for (const token of ["{user}", "{user.mention}", "{user.name}"]) {
    const chip = createNode("code", { className: "embed-token user", textContent: token });
    legend.append(chip);
  }
  const legendBot = createNode("span", {
    className: "embed-token-legend-label",
    textContent: translate("Infos du bot :"),
  });
  legend.append(legendBot);
  for (const token of ["{server}", "{member_count}", "{bot}"]) {
    const chip = createNode("code", { className: "embed-token bot", textContent: token });
    legend.append(chip);
  }
  intro.append(legend);
  const addPanel = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Ajouter un message enregistré"),
    disabled: items.length >= limit,
  });
  addPanel.addEventListener("click", () => {
    items.push({ id: crypto.randomUUID().replaceAll("-", "").slice(0, 12), channel_id: "", mode: "embed", content: "", embed: defaultEmbedData(), buttons: [], published_message_ids: [] });
    renderForm("embeds");
    updateSaveBar();
  });
  intro.append(addPanel);
  if (!items.length) {
    const empty = createNode("p", {
      className: "field-help",
      textContent: translate("Aucun message enregistré."),
    });
    intro.append(empty);
  }
  items.forEach((item, index) => {
    renderSavedEmbedBuilder(categoryContent, item, index, "embeds", items, limit);
  });
}

function defaultEmbedData() {
  return { title: "", description: "", color: "#54BFAE", footer: "", image: "", thumbnail: "" };
}

export function normalizeEmbedData(embed) {
  const data = embed && typeof embed === "object" ? embed : {};
  const color = String(data.color || "");
  return {
    title: String(data.title || ""),
    description: String(data.description || ""),
    color: /^#[0-9a-fA-F]{6}$/.test(color) ? color.toUpperCase() : "#54BFAE",
    footer: String(data.footer || ""),
    image: String(data.image || ""),
    thumbnail: String(data.thumbnail || ""),
  };
}

function renderSavedEmbedBuilder(parent, item, index, categoryId, items, limit) {
  const embed = item.embed = normalizeEmbedData(item.embed);
  if (!Array.isArray(item.buttons)) item.buttons = [];
  const update = (path, value) => setDraftValue(["items", index, ...path], value);
  const nowLabel = () => {
    const now = new Date();
    const hours = String(now.getHours()).padStart(2, "0");
    const minutes = String(now.getMinutes()).padStart(2, "0");
    return translate("Aujourd’hui à {time}").replace("{time}", `${hours}:${minutes}`);
  };

  const card = createNode("section", { className: "section-card embed-card embed-builder-card" });

  const head = createNode("header", { className: "embed-builder-head" });
  const ident = createNode("div", { className: "embed-builder-ident" });
  const kicker = createNode("span", {
    className: "embed-builder-kicker",
    textContent: translate("Message enregistré {number}").replace("{number}", String(index + 1)),
  });
  const idBadge = createNode("code", {
    className: "embed-id-badge",
    textContent: `#${item.id}`,
    title: translate("Identifiant à utiliser dans une commande personnalisée"),
  });
  ident.append(kicker, idBadge);
  const headActions = createNode("div", { className: "embed-builder-head-actions" });
  const duplicateButton = createNode("button", {
    type: "button",
    className: "embed-icon-button",
    title: translate("Dupliquer"),
    "aria-label": translate("Dupliquer"),
  }, iconSvg(["M9 9h10v10H9z", "M5 15V5h10"]));
  duplicateButton.disabled = items.length >= limit;
  duplicateButton.addEventListener("click", () => {
    if (items.length >= limit) return;
    const copy = clone(item);
    copy.id = crypto.randomUUID().replaceAll("-", "").slice(0, 12);
    copy.published_message_ids = [];
    items.splice(index + 1, 0, copy);
    renderForm(categoryId);
    updateSaveBar();
  });
  const removeButton = createNode("button", {
    type: "button",
    className: "embed-icon-button embed-icon-danger",
    title: translate("Supprimer"),
    "aria-label": translate("Supprimer"),
  }, iconSvg([
    "M4 7h16",
    "M9 7V4h6v3",
    "M6 7l1 13h10l1-13",
    "M10 11v6",
    "M14 11v6",
  ]));
  removeButton.addEventListener("click", () => {
    items.splice(index, 1);
    if (state.embedTabs) delete state.embedTabs[item.id];
    renderForm(categoryId);
    updateSaveBar();
  });
  headActions.append(duplicateButton, removeButton);
  head.append(ident, headActions);
  card.append(head);

  const body = createNode("div", { className: "embed-builder-body" });
  const rail = createNode("div", { className: "embed-builder-rail" });
  const stage = createNode("div", { className: "embed-builder-stage" });

  const message = createNode("article", { className: "discord-message-preview" });
  message.style.setProperty("--embed-accent", embed.color);
  const avatar = createNode("img", {
    className: "discord-preview-avatar",
    src: "/assets/brand/avatar.png",
    alt: "",
  });
  const messageBody = createNode("div", { className: "discord-preview-body" });

  const messageHead = createNode("div", { className: "discord-preview-head" });
  const botName = createNode("strong", { textContent: "MonBot" });
  const appTag = createNode("span", { className: "discord-app-tag", textContent: translate("APP") });
  const timeLabel = createNode("span", { className: "discord-preview-time", textContent: nowLabel() });
  messageHead.append(botName, appTag, timeLabel);
  messageBody.append(messageHead);

  const contentLine = createNode("button", {
    type: "button",
    className: "discord-preview-content",
    title: translate("Modifier le texte du message"),
  });
  const syncContentLine = () => {
    const text = String(item.content || "").trim();
    contentLine.replaceChildren();
    contentLine.classList.toggle("is-placeholder", !text);
    if (!text) {
      contentLine.textContent = translate("Texte du message (optionnel)");
      return;
    }
    const pattern = /<(a?):([A-Za-z0-9_]{2,32}):(\d{17,20})>/g;
    let last = 0;
    let match;
    while ((match = pattern.exec(text))) {
      if (match.index > last) contentLine.append(document.createTextNode(text.slice(last, match.index)));
      const token = match[0];
      const server = (state.server?.options?.emojis || []).find((entry) => entry.value === token);
      const node = server?.url ? customEmojiNode(server.url, `:${match[2]}:`) : emojiNode(token);
      contentLine.append(node || document.createTextNode(token));
      last = pattern.lastIndex;
    }
    if (last < text.length) contentLine.append(document.createTextNode(text.slice(last)));
  };
  syncContentLine();
  contentLine.addEventListener("click", () => setTab("content", true));
  messageBody.append(contentLine);

  const embedNode = createNode("div", { className: "discord-embed-preview", hidden: item.mode !== "embed" });

  const topRow = createNode("div", { className: "discord-embed-top" });
  const titleWrap = createNode("div", {
    className: "discord-embed-title-wrap",
  }, iconSvg(["M4 6h16", "M4 12h11", "M4 18h8"]));
  const titleInput = createNode("input", {
    type: "text",
    className: "discord-inline-input discord-inline-title",
    placeholder: translate("Titre"),
    maxLength: 256,
    value: embed.title,
    "aria-label": translate("Titre de l’embed"),
  });
  titleInput.addEventListener("input", () => update(["embed", "title"], titleInput.value));
  titleWrap.append(titleInput);

  const thumbButton = createNode("button", {
    type: "button",
    className: "discord-embed-thumb",
    title: translate("Miniature de l’embed"),
    "aria-label": translate("Miniature de l’embed"),
  });
  const thumbImage = createNode("img", { alt: "", hidden: true });
  const thumbPlaceholder = iconSvg(["M4 5h16v14H4z", "m4 16 5-5 4 4 2-2 5 5", "M8.5 9.5h.01"]);
  thumbButton.append(thumbImage, thumbPlaceholder);
  thumbButton.addEventListener("click", () => setTab("image", true));
  topRow.append(titleWrap, thumbButton);
  embedNode.append(topRow);

  const descriptionWrap = createNode("div", { className: "discord-embed-description" });
  const descriptionInput = createNode("textarea", {
    className: "discord-inline-input discord-inline-textarea",
    rows: 2,
    placeholder: translate("Description"),
    maxLength: 4000,
    value: embed.description,
    "aria-label": translate("Description de l’embed"),
  });
  descriptionInput.addEventListener("input", () => {
    update(["embed", "description"], descriptionInput.value);
    growTextarea(descriptionInput);
  });
  descriptionWrap.append(descriptionInput, emojiInsertButton(descriptionInput, "input", "discord-inline-emoji"));
  embedNode.append(descriptionWrap);

  const imageZone = createNode("button", {
    type: "button",
    className: "discord-embed-image-zone",
    title: translate("Image de l’embed"),
    "aria-label": translate("Image de l’embed"),
  });
  const zoneImage = createNode("img", { alt: "", hidden: true });
  const zonePlaceholder = createNode("span", {
    className: "discord-embed-image-placeholder",
  }, iconSvg(["M4 5h16v14H4z", "m4 16 5-5 4 4 2-2 5 5", "M8.5 9.5h.01"]));
  imageZone.append(zoneImage, zonePlaceholder);
  imageZone.addEventListener("click", () => setTab("image", true));
  embedNode.append(imageZone);

  const footerRow = createNode("div", { className: "discord-embed-footer" });
  const footerWrap = createNode("label", {
    className: "discord-embed-footer-field",
  }, iconSvg(["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M4 20a8 8 0 0 1 16 0"]));
  const footerInput = createNode("input", {
    type: "text",
    className: "discord-inline-input",
    placeholder: translate("Pied de page"),
    maxLength: 2048,
    value: embed.footer,
    "aria-label": translate("Pied de page"),
  });
  footerInput.addEventListener("input", () => update(["embed", "footer"], footerInput.value));
  footerWrap.append(footerInput);
  const stamp = createNode("span", {
    className: "discord-embed-timestamp",
  }, iconSvg(["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2"]));
  const stampText = createNode("span", { textContent: nowLabel() });
  stamp.append(stampText);
  footerRow.append(footerWrap, stamp);
  embedNode.append(footerRow);
  messageBody.append(embedNode);

  const buttonPreview = createNode("div", { className: "discord-message-buttons" });
  const drawPreviewButtons = () => {
    buttonPreview.replaceChildren();
    buttonPreview.hidden = !item.buttons.length;
    item.buttons.forEach((buttonConfig, buttonIndex) => {
      const normalized = normalizeMessageButton(buttonConfig);
      const button = createNode("button", {
        type: "button",
        className: `discord-preview-button style-${normalized.style || "primary"}`,
        title: translate("Configurer le bouton"),
      });
      if (normalized.emoji) button.append(messageButtonEmojiNode(normalized.emoji));
      const label = createNode("span", {
        textContent: normalized.label.trim() || translate("Bouton sans texte"),
      });
      button.append(label);
      button.addEventListener("click", () => openMessageButtonDialog(item, buttonIndex));
      buttonPreview.append(button);
    });
  };
  drawPreviewButtons();
  messageBody.append(buttonPreview);
  message.append(avatar, messageBody);
  stage.append(message);

  const syncMedia = () => {
    const imageUrl = httpsMediaUrl(embed.image);
    zoneImage.hidden = !imageUrl;
    imageZone.classList.toggle("has-image", Boolean(imageUrl));
    if (imageUrl) zoneImage.src = imageUrl;
    else zoneImage.removeAttribute("src");
    const thumbUrl = httpsMediaUrl(embed.thumbnail);
    thumbImage.hidden = !thumbUrl;
    thumbButton.classList.toggle("has-image", Boolean(thumbUrl));
    if (thumbUrl) thumbImage.src = thumbUrl;
    else thumbImage.removeAttribute("src");
  };
  syncMedia();

  const railSwatch = createNode("span", { className: "embed-rail-swatch" });
  railSwatch.style.background = embed.color;
  const colorRail = createNode("button", { type: "button", className: "embed-rail-button" });
  colorRail.dataset.tool = "color";
  colorRail.title = translate("Couleur de l’embed");
  colorRail.setAttribute("aria-label", translate("Couleur de l’embed"));
  colorRail.append(railSwatch);
  colorRail.addEventListener("click", () => setTab("embed", true));

  const eyeRail = createNode("button", { type: "button", className: "embed-rail-button" });
  eyeRail.dataset.tool = "preview";
  eyeRail.title = translate("Aperçu");
  eyeRail.setAttribute("aria-label", translate("Aperçu"));
  eyeRail.setAttribute("aria-pressed", "false");
  eyeRail.append(iconSvg(["M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"]));
  eyeRail.addEventListener("click", () => {
    const active = card.classList.toggle("preview-only");
    eyeRail.classList.toggle("active", active);
    eyeRail.setAttribute("aria-pressed", String(active));
  });

  const resetRail = createNode("button", { type: "button", className: "embed-rail-button" });
  resetRail.dataset.tool = "reset";
  resetRail.title = translate("Réinitialiser l’embed");
  resetRail.setAttribute("aria-label", translate("Réinitialiser l’embed"));
  resetRail.append(iconSvg(["M4 4v6h6", "M20 12a8 8 0 1 1-2.3-5.7L20 10"]));
  resetRail.addEventListener("click", () => {
    const fresh = defaultEmbedData();
    titleInput.value = "";
    descriptionInput.value = "";
    footerInput.value = "";
    imageInput.value = "";
    thumbnailInput.value = "";
    titleInput.dispatchEvent(new Event("input", { bubbles: true }));
    descriptionInput.dispatchEvent(new Event("input", { bubbles: true }));
    footerInput.dispatchEvent(new Event("input", { bubbles: true }));
    imageInput.dispatchEvent(new Event("input", { bubbles: true }));
    thumbnailInput.dispatchEvent(new Event("input", { bubbles: true }));
    colorControl.value = fresh.color;
    colorControl.dispatchEvent(new Event("input", { bubbles: true }));
    growTextarea(descriptionInput);
    syncMedia();
    updateSaveBar();
  });

  const emojiRail = createNode("button", { type: "button", className: "embed-rail-button" });
  emojiRail.dataset.tool = "emoji";
  emojiRail.title = translate("Insérer un émoji");
  emojiRail.setAttribute("aria-label", translate("Insérer un émoji"));
  emojiRail.append(iconSvg(["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M8.5 14.2c.8 1.4 2 2.1 3.5 2.1s2.7-.7 3.5-2.1", "M9 9.6h.01", "M15 9.6h.01"]));
  emojiRail.addEventListener("click", () => {
    openEmojiPicker("", (emoji) => {
      if (!emoji) return;
      insertEmojiAtCaret(descriptionInput, emoji, descriptionInput.value.length, descriptionInput.value.length, "input");
      window.setTimeout(() => descriptionInput.focus({ preventScroll: true }), 0);
    });
  });

  const tabsBar = createNode("div", { className: "embed-builder-tabs" });
  const drawer = createNode("div", { className: "embed-builder-drawer" });
  const tabButtons = new Map();
  const panels = new Map();
  let activeTab = (state.embedTabs && state.embedTabs[item.id]) || "";
  const setTab = (id, force = false) => {
    const next = force ? id : (activeTab === id ? "" : id);
    activeTab = next;
    if (state.embedTabs) state.embedTabs[item.id] = next;
    for (const [tabId, button] of tabButtons) {
      const active = tabId === next;
      button.classList.toggle("active", active);
      button.setAttribute("aria-expanded", String(active));
    }
    for (const [tabId, panel] of panels) panel.hidden = tabId !== next;
    colorRail.classList.toggle("active", next === "embed");
    drawer.classList.toggle("open", Boolean(next));
  };
  for (const [id, label] of [
    ["content", "Contenu"],
    ["image", "Image"],
    ["embed", "Embed"],
    ["buttons", "Bouton"],
    ["send", "Envoi"],
  ]) {
    const button = createNode("button", {
      type: "button",
      className: "embed-tab-button",
      textContent: translate(label),
      "aria-expanded": "false",
    });
    button.addEventListener("click", () => setTab(id));
    tabButtons.set(id, button);
    tabsBar.append(button);
    const panel = createNode("div", { className: "embed-builder-panel" });
    panel.dataset.panel = id;
    panel.hidden = true;
    panels.set(id, panel);
    drawer.append(panel);
  }

  const contentRow = createNode("div", { className: "embed-builder-row" });
  panels.get("content").append(contentRow);
  field(contentRow, "Format", item.mode, {
    includeEmpty: false,
    choices: [
      { value: "embed", label: "Embed" },
      { value: "plain", label: "Message brut" },
    ],
    onChange: (value) => {
      update(["mode"], value);
      embedNode.hidden = value !== "embed";
    },
  });
  field(contentRow, "Salon de destination", item.channel_id, {
    choices: channelChoices(),
    onChange: (value) => update(["channel_id"], value),
  });
  field(panels.get("content"), "Texte du message", item.content, {
    multiline: true,
    maxLength: 2000,
    placeholder: "Texte du message (optionnel)",
    onChange: (value) => {
      update(["content"], value);
      syncContentLine();
    },
  });

  const imageInput = field(panels.get("image"), "Image de l’embed", embed.image, {
    type: "url",
    maxLength: 2048,
    placeholder: "https://…",
    help: "Colle une URL d’image HTTPS. L’aperçu se met à jour automatiquement.",
    onChange: (value) => {
      embed.image = value.trim();
      update(["embed", "image"], embed.image);
      syncMedia();
    },
  });
  const thumbnailInput = field(panels.get("image"), "Miniature de l’embed", embed.thumbnail, {
    type: "url",
    maxLength: 2048,
    placeholder: "https://…",
    help: "La miniature s’affiche en haut à droite de l’embed.",
    onChange: (value) => {
      embed.thumbnail = value.trim();
      update(["embed", "thumbnail"], embed.thumbnail);
      syncMedia();
    },
  });

  const colorControl = colorField(panels.get("embed"), "Couleur de l’embed", embed.color, {
    onChange: (value) => {
      embed.color = value;
      update(["embed", "color"], value);
      message.style.setProperty("--embed-accent", value);
      railSwatch.style.background = value;
    },
  });
  const embedHint = createNode("p", {
    className: "field-help",
    textContent: translate("Le titre, la description et le pied de page se modifient directement dans l’aperçu."),
  });
  panels.get("embed").append(embedHint);

  const buttonSection = createNode("div", { className: "panel-buttons-section embed-builder-buttons" });
  const buttonHead = createNode("div", { className: "panel-buttons-head" });
  const buttonTitle = createNode("strong", { textContent: translate("Boutons du message") });
  const buttonHint = createNode("span", {
    className: "field-help",
    textContent: translate("Clique sur un bouton pour configurer ses actions."),
  });
  buttonHead.append(buttonTitle, buttonHint);
  buttonSection.append(buttonHead);
  if (!item.buttons.length) {
    const emptyButtons = createNode("p", {
      className: "field-help",
      textContent: translate("Aucun bouton configuré."),
    });
    buttonSection.append(emptyButtons);
  } else {
    const buttonList = createNode("div", { className: "panel-button-list" });
    item.buttons.forEach((buttonConfig, buttonIndex) => {
      const normalized = normalizeMessageButton(buttonConfig);
      const buttonRow = createNode("button", { type: "button", className: "panel-button-row" });
      buttonRow.addEventListener("click", () => openMessageButtonDialog(item, buttonIndex));
      const styleDot = createNode("span", { className: "panel-button-style" });
      styleDot.dataset.style = normalized.style || "primary";
      styleDot.setAttribute("aria-hidden", "true");
      const emojiPreview = messageButtonEmojiNode(normalized.emoji);
      const copy = createNode("span", { className: "panel-button-copy" });
      const label = createNode("strong", {
        textContent: normalized.label.trim() || translate("Bouton sans texte"),
      });
      const summary = createNode("span", {
        className: "panel-button-summary",
        textContent: messageButtonSummary(normalized),
      });
      copy.append(label, summary);
      const chevron = createNode("span", {
        className: "panel-button-chevron",
        "aria-hidden": "true",
        textContent: ">",
      });
      buttonRow.append(styleDot, emojiPreview, copy, chevron);
      buttonList.append(buttonRow);
    });
    buttonSection.append(buttonList);
  }
  const addButton = createNode("button", {
    type: "button",
    className: "button button-quiet",
    textContent: translate("Ajouter un bouton"),
    disabled: item.buttons.length >= 5,
  });
  addButton.addEventListener("click", () => {
    item.buttons.push({ label: "", emoji: "", style: "primary", actions: [{ type: "add_role", role_id: "" }] });
    renderForm(categoryId);
    updateSaveBar();
  });
  buttonSection.append(addButton);
  panels.get("buttons").append(buttonSection);

  const publish = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Publier dans le salon"),
  });
  publish.addEventListener("click", () => publishMessage(item.id));
  const publishHelp = createNode("p", {
    className: "field-help",
    textContent: translate("Enregistre d’abord tes changements : le message publié reprendra la configuration actuelle."),
  });
  panels.get("send").append(publish, publishHelp);

  rail.append(colorRail, eyeRail, resetRail, emojiRail);
  body.append(rail, stage);
  card.append(body, tabsBar, drawer);
  parent.append(card);
  growTextarea(descriptionInput);
  setTab(activeTab, true);
}

async function publishMessage(panelId) {
  if (dirty()) {
    const saved = await saveChanges();
    if (!saved) return;
  }
  try {
    const result = await guildApi(`messages/${encodeURIComponent(panelId)}/publish`, {
      method: "POST",
      body: "{}",
    });
    if (!result) return;
    showToast("Message publié dans le salon.");
  } catch (error) {
    showToast(error.message);
  }
}
