// By j6hf - notifications.js
// Pas de betises avec mon bot

import { channelChoices, field, section, toggle } from "../champs/base.js";
import { renderForm } from "./index.js";
import { setDraftValue, updateSaveBar } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent } from "../noyau/page.js";

export function renderNotificationsForm() {
  const data = state.draft;
  const limit = state.server.notification_limits?.max_sources || 1;
  const body = section(
    categoryContent,
    "Notifications sociales",
    "Reçois une annonce dans Discord lorsqu’une chaîne YouTube publie ou qu’un streamer Twitch passe en direct.",
  );
  toggle(
    body,
    "Activer les notifications",
    "Les annonces sont envoyées dans les salons choisis ci-dessous.",
    data.active,
    (value) => setDraftValue(["active"], value),
  );
  const quota = createNode("p", {
    className: "field-help",
    textContent: translate("Sources configurées : {count}/{limit}")
    .replace("{count}", String(data.sources.length))
    .replace("{limit}", String(limit)),
  });
  body.append(quota);
  data.sources.forEach((source, index) => {
    const card = section(
      categoryContent,
      translate("Source {number}").replace("{number}", String(index + 1)),
      source.platform === "twitch"
        ? "Annonce le début d’un live Twitch."
        : "Annonce les nouvelles vidéos d’une chaîne YouTube.",
    );
    const row = createNode("div", { className: "field-row" });
    card.append(row);
    field(row, "Plateforme", source.platform, {
      includeEmpty: false,
      choices: [
        { value: "youtube", label: "YouTube" },
        { value: "twitch", label: "Twitch" },
      ],
      onChange: (value) => {
        setDraftValue(["sources", index, "platform"], value);
        renderForm("notifications");
      },
    });
    field(row, source.platform === "twitch" ? "Chaîne Twitch" : "Chaîne YouTube", source.source, {
      maxLength: 300,
      onChange: (value) => setDraftValue(["sources", index, "source"], value),
    });
    field(card, "Salon de destination", source.channel_id, {
      choices: channelChoices(),
      onChange: (value) => setDraftValue(["sources", index, "channel_id"], value),
    });
    field(card, "Message d’annonce", source.message, {
      multiline: true,
      maxLength: 2000,
      help: source.platform === "twitch"
        ? "{stream.author}, {stream.title}, {stream.url}"
        : "{video.author}, {video.title}, {video.url}",
      onChange: (value) => setDraftValue(["sources", index, "message"], value),
    });
    toggle(
      card,
      "Utiliser un embed",
      "Affiche l’annonce dans un encart Discord.",
      source.use_embed,
      (value) => setDraftValue(["sources", index, "use_embed"], value),
    );
    toggle(
      card,
      "Activer cette source",
      "Suspend uniquement cette chaîne sans supprimer ses réglages.",
      source.active,
      (value) => setDraftValue(["sources", index, "active"], value),
    );
    const remove = createNode("button", {
      type: "button",
      className: "button button-danger",
      textContent: translate("Supprimer cette source"),
    });
    remove.addEventListener("click", () => {
      data.sources.splice(index, 1);
      renderForm("notifications");
      updateSaveBar();
    });
    card.append(remove);
  });
  const add = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Ajouter une source"),
    disabled: data.sources.length >= limit,
  });
  add.addEventListener("click", () => {
    data.sources.push({
      id: crypto.randomUUID().replaceAll("-", "").slice(0, 12),
      platform: "youtube",
      source: "",
      channel_id: "",
      message: "Nouvelle vidéo de {video.author} : {video.title}\n{video.url}",
      active: true,
      use_embed: false,
    });
    renderForm("notifications");
    updateSaveBar();
  });
  body.append(add);
}
