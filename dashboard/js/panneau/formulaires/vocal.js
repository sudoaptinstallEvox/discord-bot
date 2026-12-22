// By j6hf - vocal.js
// Pas de betises avec mon bot

import {
  channelChoices,
  field,
  numericField,
  roleChoices,
  section,
  toggle,
  voiceChannelChoices,
} from "../champs/base.js";
import { setDraftValue } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent } from "../noyau/page.js";

export function renderVocalForm() {
  const data = state.draft;
  const support = section(categoryContent, "Support vocal", "Le bot annonce l’arrivée dans le salon d’attente puis se déconnecte.");
  toggle(support, "Activer le support vocal", "Le bot prend en charge les membres qui rejoignent le salon choisi.", data.support.active,
    (value) => setDraftValue(["support", "active"], value));
  field(support, "Salon d’attente", data.support.channel_id, { choices: voiceChannelChoices(), onChange: (value) => setDraftValue(["support", "channel_id"], value) });
  const voiceRow = createNode("div", { className: "field-row voice-preview-row" });
  support.append(voiceRow);
  field(voiceRow, "Voix", data.support.voice, {
    includeEmpty: false,
    choices: [
      { value: "femme", label: "Voix féminine" },
      { value: "homme", label: "Voix masculine" },
      { value: "eloise", label: "Voix féminine douce" },
    ],
    onChange: (value) => setDraftValue(["support", "voice"], value),
  });
  const previewButton = createNode("button", {
    type: "button",
    className: "button button-quiet voice-preview-button",
    textContent: translate("Écouter un aperçu"),
  });
  voiceRow.append(previewButton);
  let previewAudio = null;
  let previewUrl = "";
  const resetPreview = (text = "Écouter un aperçu") => {
    previewButton.disabled = false;
    previewButton.textContent = translate(text);
  };
  previewButton.addEventListener("click", async () => {
    previewButton.disabled = true;
    previewButton.textContent = translate("Génération…");
    try {
      const query = new URLSearchParams({ voice: state.draft.support.voice || "femme" });
      const response = await fetch(
        `/api/guilds/${encodeURIComponent(state.activeGuild)}/voice-preview?${query}`,
        { credentials: "same-origin" },
      );
      if (!response.ok) throw new Error("preview");
      const blob = await response.blob();
      if (previewAudio) previewAudio.pause();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = URL.createObjectURL(blob);
      previewAudio = new Audio(previewUrl);
      previewAudio.addEventListener("ended", () => resetPreview());
      if (!previewButton.isConnected) {
        URL.revokeObjectURL(previewUrl);
        return;
      }
      await previewAudio.play();
      resetPreview();
    } catch {
      resetPreview("Aperçu indisponible");
      window.setTimeout(() => resetPreview(), 2500);
    }
  });
  const phrase = field(support, "Phrase prononcée", data.support.phrase, { multiline: true, maxLength: 240, onChange: (value) => setDraftValue(["support", "phrase"], value) });
  phrase.disabled = !state.server.categories.premium.editor;
  if (!state.server.categories.premium.editor) {
    const premiumNote = createNode("p", {
      className: "field-help",
      textContent: translate("La phrase personnalisée est réservée au compte Premium lié à ce serveur."),
    });
    support.append(premiumNote);
  }
  const delayRow = createNode("div", { className: "field-row" });
  support.append(delayRow);
  numericField(delayRow, "Délai avant de parler (secondes)", data.support.delai_entree, 1, 10, (value) => setDraftValue(["support", "delai_entree"], value));
  numericField(delayRow, "Délai avant de quitter (secondes)", data.support.delai_sortie, 1, 15, (value) => setDraftValue(["support", "delai_sortie"], value));
  numericField(support, "Délai anti-spam (secondes)", data.support.anti_spam, 10, 120, (value) => setDraftValue(["support", "anti_spam"], value));
  const ping = data.ping;
  const pingSection = section(
    categoryContent,
    "Ping vocal",
    "Un seul ping vocal par serveur. Il fonctionne même quand le support vocal est désactivé.",
  );
  toggle(pingSection, "Activer le ping vocal", "Le bot prévient le rôle choisi quand un membre rejoint le salon vocal.", ping.active,
    (value) => setDraftValue(["ping", "active"], value));
  const pingFields = createNode("div", { className: "field-row" });
  field(pingFields, "Salon vocal à surveiller", ping.voice_channel_id, {
    choices: voiceChannelChoices(),
    includeEmpty: true,
    emptyLabel: "Choisir un salon vocal…",
    onChange: (value) => setDraftValue(["ping", "voice_channel_id"], value),
  });
  field(pingFields, "Rôle à prévenir", ping.role_id, {
    choices: roleChoices(),
    includeEmpty: true,
    emptyLabel: "Choisir un rôle…",
    onChange: (value) => setDraftValue(["ping", "role_id"], value),
  });
  pingSection.append(pingFields);
  field(pingSection, "Salon de l’alerte", ping.text_channel_id, {
    choices: channelChoices(),
    includeEmpty: true,
    emptyLabel: "Choisir un salon…",
    onChange: (value) => setDraftValue(["ping", "text_channel_id"], value),
  });
}
