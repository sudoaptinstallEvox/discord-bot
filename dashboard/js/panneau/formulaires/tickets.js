// By j6hf - tickets.js
// Pas de betises avec mon bot

import { categoryChoices, channelChoices, field, section, toggle } from "../champs/base.js";
import {
  customEmojiNode,
  emojiField,
  emojiNode,
  parseDiscordEmoji,
  unicodeEmojiNode,
} from "../champs/emojis.js";
import { renderForm } from "./index.js";
import { guildApi, sendGuildImage } from "../noyau/api.js";
import { dirty, saveChanges, setDraftValue, updateSaveBar } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, httpsMediaUrl, translate } from "../noyau/outils.js";
import { categoryContent, showToast } from "../noyau/page.js";

const TICKET_SYSTEM = "1";

function setTicketValue(path, value) {
  setDraftValue(["systems", TICKET_SYSTEM, ...path], value);
}

function rerenderTickets() {
  renderForm("tickets");
  updateSaveBar();
}

export function renderTicketsForm() {
  const data = state.draft;
  renderTicketSettings(data);
  const system = data.systems[TICKET_SYSTEM];
  const body = section(categoryContent, "Panneau de tickets", "Configure l’apparence du panneau et les motifs proposés aux membres.");
  body.closest(".section-card")?.classList.add("ticket-system-card");
  toggle(body, "Afficher ce panneau", "Désactive le panneau sans supprimer ses réglages.", system.actif !== false,
    (value) => setTicketValue(["actif"], value));
  const updatePreview = createTicketPreview(body, system);
  renderTicketAppearance(body, system, updatePreview);
  renderTicketOptions(body, system);
  renderTicketReasons(body, system, updatePreview);
  updatePreview();
}

function renderTicketSettings(data) {
  const general = section(categoryContent, "Paramètres des tickets", "Configure l’accès, les demandes et les journaux du système.");
  toggle(general, "Système de tickets actif", "Les membres peuvent ouvrir des tickets lorsque cette option est activée.", data.active,
    (value) => setDraftValue(["active"], value));
  toggle(general, "Demande d’approbation avant ouverture", "Chaque demande doit être acceptée par le staff avant la création du ticket.", data.approval_required,
    (value) => {
      setDraftValue(["approval_required"], value);
      renderForm("tickets");
    });
  if (data.approval_required) {
    field(general, "Salon des demandes", data.approval_channel_id, {
      items: channelChoices(),
      customKind: "text-channel",
      allowEmpty: true,
      clearLabel: "Choisir un salon…",
      help: "Les demandes d’ouverture seront publiées dans ce salon.",
      onChange: (value) => setDraftValue(["approval_channel_id"], value),
    });
  }
  const publishButton = createNode("button", {
    type: "button",
    className: "button button-primary ticket-publish-button",
    textContent: translate("Publier le panneau"),
    disabled: !data.panel_channel_id || state.publishingTicketPanel,
  });
  publishButton.addEventListener("click", () => publishTicketPanel(publishButton));
  const row = createNode("div", { className: "ticket-general-grid" });
  field(row, "Salon des journaux", data.logs_channel_id, {
    items: channelChoices(),
    customKind: "text-channel",
    allowEmpty: true,
    clearLabel: "Aucun salon",
    help: "Les événements et les transcriptions de tickets fermés sont envoyés ici.",
    onChange: (value) => setDraftValue(["logs_channel_id"], value),
  });
  field(row, "Salon du panneau", data.panel_channel_id || "", {
    items: channelChoices(),
    customKind: "text-channel",
    allowEmpty: true,
    clearLabel: "Aucun salon",
    help: "Le panneau publié par le bouton ci-dessous sera envoyé ici.",
    onChange: (value) => {
      setDraftValue(["panel_channel_id"], value);
      publishButton.disabled = !value;
    },
  });
  const publishHelp = createNode("p", {
    className: "field-help",
    textContent: translate("Enregistre d’abord tes changements : le panneau publié reprendra la configuration actuelle."),
  });
  general.append(row, createNode("div", { className: "ticket-publish-row" }, publishHelp, publishButton));
}

async function publishTicketPanel(button) {
  if (state.publishingTicketPanel) return;
  state.publishingTicketPanel = true;
  button.disabled = true;
  button.textContent = translate("Publication…");
  try {
    if (dirty() && !(await saveChanges())) return;
    const result = await guildApi("tickets/publish", { method: "POST", body: "{}" });
    if (result) showToast("Le panneau de tickets a été publié.");
  } catch (error) {
    showToast(error.message);
  } finally {
    state.publishingTicketPanel = false;
    const current = document.querySelector(".ticket-publish-button");
    if (current) {
      current.disabled = !state.draft?.panel_channel_id;
      current.textContent = translate("Publier le panneau");
    }
  }
}

function createTicketPreview(parent, system) {
  const preview = createNode("div", { className: "ticket-preview" });
  parent.append(preview);
  let bannerTimer = 0;
  return () => {
    const embedMode = system.mode_affichage !== "contenu";
    preview.className = `ticket-preview ${embedMode ? "embed" : "content"}`;
    const panel = createNode("div", { className: "ticket-preview-message" });
    panel.style.setProperty("--ticket-embed-accent", system.couleur || "#6C5CE7");
    if (embedMode) {
      panel.append(createNode("img", {
        src: "/assets/brand/logo.svg?v=3",
        alt: "",
        className: "ticket-preview-mark",
      }));
    }
    const authorImage = embedMode && httpsMediaUrl(system.auteur_image);
    if (authorImage) {
      panel.append(createNode("img", { className: "ticket-preview-author-image", src: authorImage, alt: "" }));
    }
    const copy = createNode("div", { className: "ticket-preview-copy" });
    if (embedMode && system.auteur) {
      copy.append(createNode("span", { className: "ticket-preview-author", textContent: system.auteur }));
    }
    const defaultTitle = translate("Support de {server.name}").replace("{server.name}", () => state.server.guild.name);
    copy.append(
      createNode("strong", { textContent: system.titre || defaultTitle }),
      createNode("p", {
        textContent: system.description || translate("Sélectionne une raison pour ouvrir un ticket."),
      }),
    );
    panel.append(copy);
    const thumbnail = embedMode && httpsMediaUrl(system.miniature);
    if (thumbnail) {
      panel.append(createNode("img", { className: "ticket-preview-thumbnail", src: thumbnail, alt: "" }));
    }
    panel.append(ticketReasonsPreview(system));
    if (embedMode && system.pied_de_page) {
      panel.append(createNode("span", { className: "ticket-preview-footer", textContent: system.pied_de_page }));
    }
    const banner = createNode("img", {
      className: "ticket-preview-banner",
      alt: translate("Aperçu de la bannière du ticket"),
    });
    const bannerUrl = state.server.categories.tickets.systems[TICKET_SYSTEM].custom_image_url
      || httpsMediaUrl(system.image_url);
    window.clearTimeout(bannerTimer);
    if (bannerUrl) {
      banner.src = bannerUrl;
    } else {
      const query = new URLSearchParams({ title: system.titre || defaultTitle });
      const source = `/api/guilds/${encodeURIComponent(state.activeGuild)}/ticket-preview?${query}`;
      bannerTimer = window.setTimeout(() => {
        if (banner.isConnected) banner.src = source;
      }, 400);
    }
    panel.append(banner);
    preview.replaceChildren(
      createNode("span", { className: "ticket-preview-label", textContent: translate("Aperçu du panneau") }),
      panel,
    );
  };
}

function ticketReasonsPreview(system) {
  const reasons = createNode("div", { className: "ticket-preview-reasons" });
  const active = system.raisons.filter((item) => item.actif);
  if ((system.mode_choix || "menu") === "menu") {
    reasons.append(
      createNode("div", { className: "ticket-preview-select" },
        createNode("span", { textContent: translate("Sélectionner un motif") }),
        createNode("span", { className: "select-chevron", "aria-hidden": "true" })),
      createNode("small", {
        className: "ticket-preview-reason-count",
        textContent: translate("{count} choix disponibles").replace("{count}", String(active.length)),
      }),
    );
    if (active.length) {
      reasons.append(createNode("div", { className: "ticket-preview-select-options" },
        ...active.slice(0, 3).map((reason) => createNode("span", { className: "ticket-preview-select-option" },
          ticketPreviewEmoji(reason.emoji),
          createNode("span", { textContent: reason.nom || translate("Nouvelle raison") })))));
    }
  } else {
    reasons.append(createNode("span", { className: "ticket-preview-choice-button" },
      ticketPreviewEmoji("🎫"),
      createNode("span", { textContent: translate("Ouvrir un ticket") })));
  }
  if (!active.length) {
    reasons.append(createNode("span", {
      className: "ticket-preview-empty",
      textContent: translate("Aucune raison active"),
    }));
  }
  return reasons;
}

function renderTicketAppearance(body, system, updatePreview) {
  const update = (key) => (value) => {
    setTicketValue([key], value);
    updatePreview();
  };
  const premium = Boolean(state.server.categories.premium.editor);
  field(body, "Format du panneau", system.mode_affichage, {
    choices: [
      { value: "embed", label: "Encart Discord" },
      { value: "contenu", label: "Contenu du message" },
    ],
    includeEmpty: false,
    onChange: update("mode_affichage"),
  });
  field(body, "Auteur", system.auteur || "", { maxLength: 256, onChange: update("auteur") });
  field(body, "Image de l’auteur (URL)", system.auteur_image || "", {
    maxLength: 500,
    onChange: update("auteur_image"),
  });
  field(body, "Titre", system.titre, { maxLength: 100, onChange: update("titre") });
  field(body, "Miniature (URL)", system.miniature || "", { maxLength: 500, onChange: update("miniature") });
  field(body, "Description", system.description, {
    multiline: true,
    maxLength: 1000,
    onChange: update("description"),
  });
  field(body, "Image principale (Premium)", system.image_url || "", {
    maxLength: 500,
    help: premium
      ? "Lien direct de l’image affichée en bas du panneau. Laisse vide pour la bannière générée."
      : "Image personnalisée réservée au compte Premium lié à ce serveur.",
    onChange: update("image_url"),
  });
  renderTicketImageActions(body, premium);
  field(body, "Pied de page", system.pied_de_page || "", {
    maxLength: 2048,
    onChange: update("pied_de_page"),
  });
  field(body, "Couleur de l’embed", system.couleur || "#6C5CE7", {
    type: "color",
    onChange: update("couleur"),
  });
}

function renderTicketImageActions(body, premium) {
  const hasImage = Boolean(state.server.categories.tickets.systems[TICKET_SYSTEM].custom_image_url);
  const input = createNode("input", {
    type: "file",
    accept: "image/png,image/jpeg,image/webp,image/gif",
    hidden: true,
  });
  input.addEventListener("change", () => {
    uploadTicketImage(TICKET_SYSTEM, input.files?.[0]);
    input.value = "";
  });
  const choose = createNode("button", {
    type: "button",
    className: "button button-quiet",
    textContent: translate(hasImage ? "Remplacer l’image" : "Importer une image"),
    disabled: !premium,
    title: premium ? "" : translate("Import réservé au compte Premium lié à ce serveur."),
  });
  choose.addEventListener("click", () => input.click());
  const actions = createNode("div", { className: "arrival-image-actions" }, choose, input);
  if (hasImage && premium) {
    const remove = createNode("button", {
      type: "button",
      className: "button button-quiet",
      textContent: translate("Utiliser l’image par défaut"),
    });
    remove.addEventListener("click", () => removeTicketImage(TICKET_SYSTEM));
    actions.append(remove);
  }
  body.append(actions);
}

function applyTicketImage(guildId, system, url) {
  if (state.activeGuild !== guildId || !state.server) return;
  Object.assign(state.server.categories.tickets.systems[system], { custom_image_url: url, image_url: "" });
  if (state.category !== "tickets" || !state.draft) return;
  for (const source of [state.original, state.draft]) {
    Object.assign(source.systems[system], { custom_image_url: url, image_url: "" });
  }
  renderForm("tickets");
  updateSaveBar();
}

async function uploadTicketImage(system, file) {
  if (!file) return;
  const guildId = state.activeGuild;
  try {
    const result = await sendGuildImage(`ticket-image/${system}`, file);
    if (!result) return;
    applyTicketImage(guildId, system, `${result.image_url}?v=${Date.now()}`);
    showToast("Bannière du panneau mise à jour.");
  } catch (error) {
    showToast(error.message);
  }
}

async function removeTicketImage(system) {
  const guildId = state.activeGuild;
  try {
    const result = await guildApi(`ticket-image/${system}`, { method: "DELETE" });
    if (!result) return;
    applyTicketImage(guildId, system, "");
    showToast("Image personnalisée retirée. L’image par défaut sera utilisée.");
  } catch (error) {
    showToast(error.message);
  }
}

function ticketPreviewEmoji(value) {
  const parsed = parseDiscordEmoji(value);
  const wrapper = createNode("span", { className: "ticket-preview-emoji" });
  if (parsed && parsed.kind !== "short") {
    const serverMatch = (state.server?.options?.emojis || []).find((item) => item.value === value);
    const node = serverMatch?.url
      ? customEmojiNode(serverMatch.url, `:${serverMatch.name}:`)
      : emojiNode(value);
    if (node) {
      wrapper.append(node);
      return wrapper;
    }
  }
  wrapper.append(unicodeEmojiNode("🎫"));
  return wrapper;
}

function renderTicketOptions(body, system) {
  const details = createNode("details", { className: "ticket-extra-settings" },
    createNode("summary", { textContent: translate("Options complémentaires") }));
  field(details, "Moment du choix de priorité", system.priorite_mode, {
    choices: [
      { value: "aucun", label: "Sans priorité" },
      { value: "avant", label: "Avant l’ouverture" },
      { value: "apres", label: "Après l’ouverture" },
    ],
    includeEmpty: false,
    onChange: (value) => setTicketValue(["priorite_mode"], value),
  });
  field(details, "Message à l’ouverture", system.texte_ouverture, {
    multiline: true,
    maxLength: 1000,
    help: "Ajoute un contexte au premier message du ticket.",
    onChange: (value) => setTicketValue(["texte_ouverture"], value),
  });
  field(details, "Message à la fermeture", system.texte_fermeture, {
    multiline: true,
    maxLength: 1000,
    help: "Message affiché quand le ticket est fermé.",
    onChange: (value) => setTicketValue(["texte_fermeture"], value),
  });
  body.append(details);
}

function renderTicketReasons(body, system, updatePreview) {
  const menuMode = (system.mode_choix || "menu") === "menu";
  body.append(createNode("div", { className: "reason-heading", textContent: translate("Choix du motif") }));
  field(body, "Mode de sélection", system.mode_choix || "menu", {
    choices: [
      { value: "menu", label: "Menu déroulant" },
      { value: "boutons", label: "Bouton unique" },
    ],
    includeEmpty: false,
    onChange: (value) => {
      setTicketValue(["mode_choix"], value);
      renderForm("tickets");
    },
  });
  body.append(
    createNode("p", {
      className: "field-help",
      textContent: translate(menuMode
        ? "En menu déroulant, le motif est demandé seulement si le motif l’active."
        : "En bouton unique, le motif est toujours demandé dans un formulaire."),
    }),
    createNode("div", {
      className: "reason-heading",
      textContent: translate("Motifs d’ouverture ({count}/25)").replace("{count}", String(system.raisons.length)),
    }),
  );
  system.raisons.forEach((reason, index) => {
    body.append(ticketReasonCard(system, reason, index, menuMode, updatePreview));
  });
  const add = createNode("button", {
    type: "button",
    className: "button button-small button-add",
    textContent: translate("＋ Ajouter une raison"),
    disabled: system.raisons.length >= 25,
  });
  add.addEventListener("click", () => {
    system.raisons.push({
      id: "",
      nom: "",
      description: "",
      emoji: "",
      actif: true,
      motif_requis: false,
      role_ids: [],
      access_role_ids: [],
      category_id: "",
    });
    rerenderTickets();
  });
  body.append(add);
}

function ticketReasonCard(system, reason, index, menuMode, updatePreview) {
  const update = (key, value) => setTicketValue(["raisons", index, key], value);
  const reasonName = () => reason.nom
    || translate("Nouvelle raison {number}").replace("{number}", String(index + 1));
  const title = createNode("span", { textContent: reasonName() });
  const stateLabel = createNode("small", {
    className: `reason-state${reason.actif ? " active" : ""}`,
    textContent: translate(reason.actif ? "Active" : "Désactivée"),
  });
  const cardBody = createNode("div", {
    className: "reason-card-body",
    id: `ticket-reason-${index}`,
    hidden: system.raisons.length > 1 && (Boolean(reason.id) || index !== system.raisons.length - 1),
  });
  const expand = createNode("button", {
    type: "button",
    className: "reason-collapse-trigger",
    "aria-expanded": String(!cardBody.hidden),
    "aria-controls": cardBody.id,
  }, title, stateLabel, createNode("span", { className: "reason-caret", "aria-hidden": "true" }));
  const remove = createNode("button", {
    className: "button button-small button-danger",
    type: "button",
    textContent: translate("Supprimer"),
  });
  remove.addEventListener("click", () => {
    system.raisons.splice(index, 1);
    rerenderTickets();
  });
  const card = createNode("div", { className: "reason-card" },
    createNode("div", { className: "reason-heading" }, expand, remove),
    cardBody);
  expand.addEventListener("click", () => {
    cardBody.hidden = !cardBody.hidden;
    expand.setAttribute("aria-expanded", String(!cardBody.hidden));
    card.classList.toggle("expanded", !cardBody.hidden);
  });
  field(cardBody, "Nom", reason.nom, {
    maxLength: 100,
    onChange: (value) => {
      update("nom", value);
      title.textContent = reasonName();
      updatePreview();
    },
  });
  if (menuMode) {
    field(cardBody, "Bio", reason.description, {
      multiline: true,
      maxLength: 100,
      onChange: (value) => update("description", value),
    });
  }
  const row = createNode("div", { className: "field-row" });
  cardBody.append(row);
  emojiField(row, "Émoji du motif", reason.emoji || "", (value) => {
    update("emoji", value);
    updatePreview();
  });
  field(row, "Catégorie d’ouverture", reason.category_id, {
    choices: categoryChoices(),
    help: "Plusieurs motifs peuvent partager une catégorie. Limite Discord : 50 catégories par serveur.",
    onChange: (value) => update("category_id", value),
  });
  const roleItems = state.server.options.roles.map((role) => ({
    value: role.id,
    label: role.name,
    color: role.color,
  }));
  const roleRow = createNode("div", { className: "field-row ticket-role-grid" });
  field(roleRow, "Rôles staff à mentionner", reason.role_ids || [], {
    items: roleItems,
    customKind: "role",
    multiple: true,
    help: "Tous les rôles sélectionnés sont mentionnés lors de l’ouverture.",
    onChange: (value) => update("role_ids", value),
  });
  field(roleRow, "Rôles supplémentaires sans ping", reason.access_role_ids || [], {
    items: roleItems,
    customKind: "role",
    multiple: true,
    help: "Ces rôles accèdent au ticket sans être mentionnés.",
    onChange: (value) => update("access_role_ids", value),
  });
  cardBody.append(roleRow);
  if (menuMode) {
    toggle(cardBody, "Demander le motif à l’ouverture", "Un formulaire demande le motif quand ce choix est sélectionné.",
      Boolean(reason.motif_requis), (value) => update("motif_requis", value));
  }
  toggle(cardBody, "Raison active", "Affiche cette raison dans le panneau de tickets.", reason.actif,
    (value) => {
      update("actif", value);
      stateLabel.textContent = translate(value ? "Active" : "Désactivée");
      stateLabel.classList.toggle("active", value);
      updatePreview();
    });
  return card;
}
