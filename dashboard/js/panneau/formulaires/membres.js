// By j6hf - membres.js
// Pas de betises avec mon bot

import {
  categoryChoices,
  channelChoices,
  field,
  numericField,
  roleChoices,
  section,
  toggle,
  voiceChannelChoices,
} from "../champs/base.js";
import { guildApi } from "../noyau/api.js";
import { dirty, saveChanges, setDraftValue } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent, showToast } from "../noyau/page.js";

export function renderCaptchaForm() {
  const data = state.draft;
  const body = section(
    categoryContent,
    "Vérification captcha",
    "Crée un salon privé à l’arrivée et donne les rôles choisis après validation.",
  );
  toggle(
    body,
    "Activer le captcha",
    "Un salon privé captcha est créé pour chaque nouveau membre.",
    data.active,
    (value) => setDraftValue(["active"], value),
  );
  field(body, "Catégorie des salons captcha", data.category_id, {
    choices: categoryChoices(),
    includeEmpty: true,
    onChange: (value) => setDraftValue(["category_id"], value),
  });
  field(body, "Rôles après vérification", data.role_ids, {
    items: roleChoices(true),
    multiple: true,
    customKind: "role",
    emptyLabel: "Sélectionner les rôles à donner…",
    help: "Choisis au moins un rôle attribuable par le bot.",
    onChange: (value) => setDraftValue(["role_ids"], value),
  });
  field(body, "Rôles avant vérification", data.unverified_role_ids, {
    items: roleChoices(true),
    multiple: true,
    customKind: "role",
    emptyLabel: "Sélectionner les rôles à retirer ensuite…",
    help: "Ces rôles sont donnés à l’arrivée puis retirés après validation.",
    onChange: (value) => setDraftValue(["unverified_role_ids"], value),
  });
  toggle(
    body,
    "Anti double compte",
    "Compare une empreinte IP protégée aux vérifications récentes. Un doublon doit être revu par l’équipe; aucun bannissement automatique.",
    data.anti_double,
    (value) => setDraftValue(["anti_double"], value),
  );
  const privacy = createNode("p", {
    className: "field-help",
    textContent: translate("Si cette option est activée, l’adresse IP est transformée en empreinte HMAC (l’adresse brute n’est pas enregistrée). L’empreinte expire après 30 jours et est supprimée si l’option est désactivée."),
  });
  body.append(privacy);
}

export function renderAutorolesForm() {
  const body = section(categoryContent, "Rôles à l’arrivée", "Sélectionne les rôles ajoutés automatiquement quand un membre rejoint le serveur.");
  field(body, "Rôles automatiques", state.draft.role_ids, {
    items: roleChoices(),
    multiple: true,
    customKind: "role",
    emptyLabel: "Sélectionner des rôles…",
    help: "Maximum 25 rôles. Un point rouge « ! » signale un rôle que le bot ne peut pas attribuer.",
    onChange: (value) => setDraftValue(["role_ids"], value),
  });
  const voice = state.draft.voice;
  const voiceBody = section(
    categoryContent,
    "Rôles en vocal",
    "Configurez le rôle que vous souhaitez donner aux membres présents dans un salon vocal.",
  );
  field(voiceBody, "Rôle vocal", voice.role_id, {
    items: roleChoices(),
    customKind: "role",
    allowEmpty: true,
    clearLabel: "Aucun rôle vocal",
    emptyLabel: "Sélectionner un rôle…",
    help: "Un rôle non attribuable apparaît avec un avertissement et ne pourra pas être attribué.",
    onChange: (value) => setDraftValue(["voice", "role_id"], value),
  });
  const voiceChannelRow = createNode("div", { className: "field-row voice-channel-selectors" });
  field(voiceChannelRow, "Salons autorisés", voice.allowed_channel_ids, {
    items: voiceChannelChoices(),
    customKind: "voice-channel",
    multiple: true,
    emptyLabel: "Sélectionner les salons autorisés…",
    help: "Le rôle est attribué dans ces salons.",
    onChange: (value) => setDraftValue(["voice", "allowed_channel_ids"], value),
  });
  field(voiceChannelRow, "Salons non autorisés", voice.denied_channel_ids, {
    items: voiceChannelChoices(),
    customKind: "voice-channel",
    multiple: true,
    emptyLabel: "Sélectionner les salons exclus…",
    help: "Le rôle n’est pas attribué dans ces salons.",
    onChange: (value) => setDraftValue(["voice", "denied_channel_ids"], value),
  });
  voiceBody.append(voiceChannelRow);
  const note = createNode("p", {
    className: "field-help voice-role-note",
    textContent: translate("Le rôle est retiré après quelques secondes quand le membre quitte un salon autorisé ou rejoint un salon non configuré. Un déplacement entre deux salons autorisés conserve le rôle."),
  });
  voiceBody.append(note);
}

export function renderLevelsForm() {
  const data = state.draft;
  const body = section(
    categoryContent,
    "Système de niveaux",
    "Les membres gagnent de l’XP en discutant et en restant en vocal; les paliers peuvent être annoncés dans plusieurs salons.",
  );
  toggle(body, "Activer les niveaux", "Active les gains d’XP et les récompenses de palier.", data.active,
    (value) => setDraftValue(["active"], value));
  field(body, "Salons des annonces de niveau", data.channel_ids, {
    items: channelChoices(),
    customKind: "text-channel",
    multiple: true,
    emptyLabel: "Choisir des salons…",
    help: "Maximum 25 salons. L’XP et les récompenses continuent de fonctionner si la liste est vide.",
    onChange: (value) => setDraftValue(["channel_ids"], value),
  });
  const xpRow = createNode("div", { className: "field-row" });
  numericField(xpRow, "XP par message", data.xp_message, 0, 1000,
    (value) => setDraftValue(["xp_message"], value));
  numericField(xpRow, "XP par minute en vocal", data.xp_voice, 0, 1000,
    (value) => setDraftValue(["xp_voice"], value));
  body.append(xpRow);
  field(body, "Couleur de l’annonce", data.color, {
    type: "color",
    onChange: (value) => {
      setDraftValue(["color"], value.toUpperCase());
      updatePreview();
    },
  });
  const preview = createNode("div", {
    className: "levelup-preview",
    "aria-label": translate("Aperçu de l’annonce de niveau"),
  });
  const previewMark = createNode("span", { className: "levelup-preview-mark", textContent: "✦" });
  const previewCopy = createNode("div");
  const previewTitle = createNode("strong", { textContent: translate("Palier atteint") });
  const previewText = createNode("p", {
    textContent: translate("Nouveau membre vient d’atteindre le palier 1 000 XP."),
  });
  previewCopy.append(previewTitle, previewText);
  preview.append(previewMark, previewCopy);
  body.append(preview);
  const updatePreview = () => {
    preview.style.setProperty("--level-accent", data.color);
  };
  updatePreview();
}

export function renderRulesForm() {
  const data = state.draft;
  const body = section(
    categoryContent,
    "Règlement du serveur",
    "Le bouton d’acceptation ajoute et retire les rôles choisis.",
  );
  field(body, "Titre", data.titre, {
    maxLength: 256,
    onChange: (value) => setDraftValue(["titre"], value),
  });
  field(body, "Description", data.description, {
    multiline: true,
    maxLength: 4000,
    onChange: (value) => setDraftValue(["description"], value),
  });
  const row = createNode("div", { className: "field-row" });
  field(row, "Salon", data.salon_id, {
    choices: channelChoices(),
    includeEmpty: true,
    emptyLabel: "Aucun salon",
    onChange: (value) => setDraftValue(["salon_id"], value),
  });
  field(row, "Couleur du bouton", data.couleur, {
    choices: [
      { value: "primary", label: "Bleu" },
      { value: "secondary", label: "Gris" },
      { value: "success", label: "Vert" },
      { value: "danger", label: "Rouge" },
    ],
    includeEmpty: false,
    onChange: (value) => setDraftValue(["couleur"], value),
  });
  body.append(row);
  field(body, "Rôles ajoutés à l’acceptation", data.roles_ajout, {
    choices: roleChoices(true),
    multiple: true,
    help: "Maintiens Ctrl pour choisir plusieurs rôles.",
    onChange: (value) => setDraftValue(["roles_ajout"], value),
  });
  field(body, "Rôles retirés à l’acceptation", data.roles_retrait, {
    choices: roleChoices(true),
    multiple: true,
    help: "Maintiens Ctrl pour choisir plusieurs rôles.",
    onChange: (value) => setDraftValue(["roles_retrait"], value),
  });
  const counter = createNode("p", {
    className: "field-help",
    textContent: translate("{count} acceptations enregistrées.")
    .replace("{count}", String(data.acceptations || 0)),
  });
  body.append(counter);
  const publishRow = createNode("div", { className: "ticket-publish-row" });
  const publishHelp = createNode("p", {
    className: "field-help",
    textContent: translate("Enregistre d’abord tes changements : le message publié reprendra la configuration actuelle."),
  });
  const publishButton = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Publier le règlement"),
  });
  publishButton.addEventListener("click", async () => {
    if (state.saving) return;
    if (!state.draft.titre || !state.draft.description || !state.draft.salon_id) {
      showToast("Renseigne le titre, la description et le salon.");
      return;
    }
    publishButton.disabled = true;
    publishButton.textContent = translate("Publication…");
    try {
      if (dirty()) {
        const saved = await saveChanges();
        if (!saved) return;
      }
      const result = await guildApi("rules/publish", { method: "POST", body: "{}" });
      if (!result) return;
      showToast("Le règlement a été publié.");
    } catch (error) {
      showToast(error.message);
    } finally {
      const current = document.querySelector(".rules-publish-button");
      if (current) {
        current.disabled = false;
        current.textContent = translate("Publier le règlement");
      }
    }
  });
  publishButton.classList.add("rules-publish-button");
  publishRow.append(publishHelp, publishButton);
  body.append(publishRow);
}
