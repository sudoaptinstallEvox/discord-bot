// By j6hf - identite.js
// Pas de betises avec mon bot

import { section } from "../champs/base.js";
import { guildApi, sendGuildImage } from "../noyau/api.js";
import { setPageHeading } from "../noyau/categories.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent, showToast, workspaceContent, workspaceEmpty } from "../noyau/page.js";

export function renderBotIdentity() {
  categoryContent.replaceChildren();
  workspaceEmpty.classList.add("hidden");
  workspaceContent.classList.remove("hidden");
  setPageHeading("bot");
  const body = section(
    categoryContent,
    translate("bot.images"),
    translate("bot.images_detail"),
  );
  const grid = createNode("div", { className: "bot-identity-grid" });
  body.append(grid);
  guildApi("bot-identity")
    .then((data) => {
      if (!data) return;
      botImageCard(grid, {
        kind: "avatar",
        title: translate("bot.avatar"),
        detail: translate("bot.avatar_detail"),
        url: data.avatar_url,
        custom: Boolean(data.has_guild_avatar),
      });
      botImageCard(grid, {
        kind: "banner",
        title: translate("bot.banner"),
        detail: translate("bot.banner_detail"),
        url: data.banner_url,
        custom: Boolean(data.has_guild_banner),
      });
    })
    .catch((error) => showToast(error.message));
  const note = createNode("p", { className: "field-help", textContent: translate("bot.note") });
  body.append(note);
}

function botImageCard(parent, { kind, title, detail, url, custom }) {
  const card = createNode("article", { className: `bot-identity-card bot-identity-${kind}` });
  const heading = createNode("h3", { textContent: title });
  const text = createNode("p", { textContent: detail });
  const preview = createNode("div", { className: "bot-identity-preview" });
  if (url) {
    const image = createNode("img", { src: url, alt: title });
    preview.append(image);
  } else {
    const empty = createNode("span", {
      className: "bot-identity-placeholder",
      textContent: translate("bot.empty"),
    });
    preview.append(empty);
  }
  const actions = createNode("div", { className: "bot-identity-actions" });
  const picker = createNode("label", {
    className: "button button-primary button-small",
    textContent: translate("bot.choose"),
  });
  const input = createNode("input", {
    type: "file",
    accept: "image/png,image/jpeg,image/webp",
    className: "hidden",
  });
  input.addEventListener("change", () => {
    uploadBotImage(kind, input.files?.[0]);
    input.value = "";
  });
  picker.append(input);
  actions.append(picker);
  if (custom) {
    const reset = createNode("button", {
      type: "button",
      className: "button button-quiet button-small",
      textContent: translate("bot.reset"),
    });
    reset.addEventListener("click", () => resetBotImage(kind));
    actions.append(reset);
  }
  card.append(heading, text, preview, actions);
  parent.append(card);
}

async function uploadBotImage(kind, file) {
  if (!file) return;
  try {
    const result = await sendGuildImage(`bot-identity/${kind}`, file);
    if (!result) return;
    showToast(kind === "avatar" ? "bot.avatar_saved" : "bot.banner_saved");
    if (state.category === "bot") renderBotIdentity();
  } catch (error) {
    showToast(error.message);
  }
}

async function resetBotImage(kind) {
  try {
    const result = await guildApi(`bot-identity/${kind}`, { method: "DELETE" });
    if (!result) return;
    showToast("bot.reset_done");
    if (state.category === "bot") renderBotIdentity();
  } catch (error) {
    showToast(error.message);
  }
}
