// By j6hf - securite.js
// Pas de betises avec mon bot

import { categoryChoices, channelChoices, field, numericField, section, toggle } from "../champs/base.js";
import { renderForm } from "./index.js";
import { setDraftValue } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent } from "../noyau/page.js";

export function renderAutomodForm() {
  const data = state.draft;
  let body = section(
    categoryContent,
    "Auto-modération",
    "Les contrôles disponibles sont présentés ici sans ajouter de sanctions non configurées.",
  );
  toggle(body, "Protection générale", "Active ou désactive les filtres de messages.", data.active,
    (value) => setDraftValue(["active"], value));
  body = section(
    categoryContent,
    "Détection d’infractions",
    "Ouvre les réglages de chaque protection pour ajuster ses seuils.",
  );
  const grid = createNode("div", { className: "automod-grid" });
  body.append(grid);

  const addProtectionCard = (title, description, active, onToggle, configure) => {
    const card = createNode("article", { className: "automod-card" });
    const header = createNode("header", { className: "automod-card-header" });
    const copy = createNode("div", { className: "automod-card-copy" });
    const heading = createNode("strong", { textContent: translate(title) });
    const detail = createNode("span", { textContent: translate(description) });
    copy.append(heading, detail);

    const actions = createNode("div", { className: "automod-card-actions" });
    const settings = createNode("button", {
      type: "button",
      className: "automod-settings",
      textContent: "⚙",
      "aria-label": `${translate("Réglages")} : ${translate(title)}`,
      "aria-expanded": "false",
    });
    const switchButton = createNode("button", {
      type: "button",
      className: "switch",
      role: "switch",
      "aria-label": `${translate("Activer")} ${translate(title)}`,
    });
    const updateSwitch = (value) => {
      switchButton.setAttribute("aria-checked", String(value));
      switchButton.replaceChildren();
      const slider = createNode("span", { className: "slider" });
      switchButton.append(slider);
    };
    updateSwitch(active);
    switchButton.addEventListener("click", () => {
      active = !active;
      updateSwitch(active);
      onToggle(active);
    });
    settings.addEventListener("click", () => {
      const expanded = settings.getAttribute("aria-expanded") !== "true";
      settings.setAttribute("aria-expanded", String(expanded));
      details.classList.toggle("hidden", !expanded);
    });
    actions.append(settings, switchButton);
    header.append(copy, actions);

    const details = createNode("div", { className: "automod-card-details hidden" });
    configure(details);
    card.append(header, details);
    grid.append(card);
  };

  addProtectionCard(
    "Anti-spam",
    "Détecte les rafales et les messages répétés.",
    data.anti_spam.active,
    (value) => setDraftValue(["anti_spam", "active"], value),
    (details) => {
      const flood = createNode("div", { className: "field-row" });
      numericField(flood, "Messages dans la fenêtre", data.anti_spam.flood_messages, 3, 100,
        (value) => setDraftValue(["anti_spam", "flood_messages"], value));
      numericField(flood, "Durée de la fenêtre (s)", data.anti_spam.flood_fenetres, 1, 3600,
        (value) => setDraftValue(["anti_spam", "flood_fenetres"], value));
      details.append(flood);
      const duplicates = createNode("div", { className: "field-row" });
      numericField(duplicates, "Messages identiques", data.anti_spam.dup_messages, 2, 50,
        (value) => setDraftValue(["anti_spam", "dup_messages"], value));
      numericField(duplicates, "Fenêtre des doublons (s)", data.anti_spam.dup_fenetres, 1, 3600,
        (value) => setDraftValue(["anti_spam", "dup_fenetres"], value));
      details.append(duplicates);
    },
  );
  addProtectionCard(
    "Liens et invitations",
    "Contrôle les invitations Discord et les liens externes.",
    data.anti_lien.active,
    (value) => setDraftValue(["anti_lien", "active"], value),
    (details) => {
      field(details, "Invitations Discord", data.anti_lien.mode_invitation, {
        choices: [
          { value: "propre", label: "Autoriser uniquement les invitations du serveur" },
          { value: "autoriser", label: "Autoriser toutes les invitations" },
          { value: "bloquer", label: "Bloquer toutes les invitations" },
        ],
        onChange: (value) => setDraftValue(["anti_lien", "mode_invitation"], value),
      });
      field(details, "Liens externes", data.anti_lien.mode_lien, {
        choices: [
          { value: "autoriser", label: "Autoriser" },
          { value: "bloquer_tous", label: "Bloquer tous les liens" },
          { value: "liste_blanche", label: "Liste blanche uniquement" },
        ],
        onChange: (value) => setDraftValue(["anti_lien", "mode_lien"], value),
      });
    },
  );
  addProtectionCard(
    "Mentions abusives",
    "Limite les mentions massives dans les messages.",
    data.anti_mention.active,
    (value) => setDraftValue(["anti_mention", "active"], value),
    (details) => {
      const limits = createNode("div", { className: "field-row" });
      numericField(limits, "Maximum de membres mentionnés", data.anti_mention.max_utilisateurs, 1, 50,
        (value) => setDraftValue(["anti_mention", "max_utilisateurs"], value));
      numericField(limits, "Maximum de rôles mentionnés", data.anti_mention.max_roles, 1, 25,
        (value) => setDraftValue(["anti_mention", "max_roles"], value));
      details.append(limits);
    },
  );

  body = section(
    categoryContent,
    "Réponse aux infractions",
    "Les protections conservent leurs actions de sécurité existantes. Aucun filtre ni sanction personnalisée n’est ajouté ici.",
  );
  const note = createNode("p", {
    className: "automod-policy",
    textContent: translate("Les protections disponibles sont le spam, les liens et invitations, et les mentions abusives."),
  });
  body.append(note);
}

export function renderAntiRaidForm() {
  const data = state.draft;
  let body = section(categoryContent, "Protection générale", "Interrupteur général du système de sécurité.");
  toggle(body, "Sécurité active", "Active les protections configurées ci-dessous.", data.active,
    (value) => setDraftValue(["active"], value));
  body = section(categoryContent, "Anti-raid", "Détecte les arrivées massives sans publier d’alerte de raid.");
  toggle(body, "Activer l’anti-raid", "Surveille les vagues d’arrivées.", data.anti_raid.active,
    (value) => setDraftValue(["anti_raid", "active"], value));
  numericField(body, "Membres dans une vague", data.anti_raid.vague_membres, 3, 100,
    (value) => setDraftValue(["anti_raid", "vague_membres"], value));
  numericField(body, "Fenêtre de détection (secondes)", data.anti_raid.vague_fenetre, 5, 3600,
    (value) => setDraftValue(["anti_raid", "vague_fenetre"], value));
  numericField(body, "Âge maximal des comptes récents (jours)", data.anti_raid.comptes_recents_jours, 0, 365,
    (value) => setDraftValue(["anti_raid", "comptes_recents_jours"], value));
  toggle(body, "Expulser les comptes récents suspects", "Désactivé par défaut. Au niveau maximal, expulse les comptes récents identifiés dans une vague.",
    data.anti_raid.expulser_arrivants,
    (value) => setDraftValue(["anti_raid", "expulser_arrivants"], value));
  body = section(categoryContent, "Anti-nuke et webhooks", "Protège la structure du serveur contre les actions destructrices.");
  toggle(body, "Activer l’anti-nuke", "Détecte les séries de suppressions et modifications.", data.anti_nuke.active,
    (value) => setDraftValue(["anti_nuke", "active"], value));
  toggle(body, "Détection des séries d’actions", "Renforce la détection combinée.", data.anti_nuke.combo_actif,
    (value) => setDraftValue(["anti_nuke", "combo_actif"], value));
  toggle(body, "Protection des webhooks", "Surveille la création et suppression suspectes.", data.anti_webhook.active,
    (value) => setDraftValue(["anti_webhook", "active"], value));
  const antiBotBody = section(
    categoryContent,
    "Protection anti-bot",
    "Quand un bot est ajouté, MonBot vérifie la personne qui l’a ajouté.",
  );
  toggle(
    antiBotBody,
    "Activer l’anti-bot",
    "Un bot ajouté par une personne hors de la liste bypass est expulsé automatiquement.",
    Boolean(data.anti_bot?.active),
    (value) => setDraftValue(["anti_bot", "active"], value),
  );
  field(antiBotBody, "Utilisateurs bypass", (data.anti_bot?.bypass_users || []).join("\n"), {
    multiline: true,
    maxLength: 4000,
    help: "IDs Discord des personnes autorisées à ajouter des bots, séparés par des virgules ou des retours à la ligne.",
    onChange: (value) => {
      const ids = Array.from(new Set(
        String(value)
          .split(/[\s,;]+/)
          .map((item) => item.trim())
          .filter((item) => /^\d{1,20}$/.test(item)),
      ));
      setDraftValue(["anti_bot", "bypass_users"], ids);
    },
  });
  const antiBotNote = createNode("p", {
    className: "field-help",
    textContent: translate("Si la personne qui ajoute le bot n’est pas dans cette liste, le bot est expulsé."),
  });
  antiBotBody.append(antiBotNote);
}

export function renderLogsForm() {
  const data = state.draft;
  const body = section(categoryContent, "Journaux du serveur", "Choisis les événements suivis et leur salon de destination.");
  body.closest(".section-card")?.classList.add("logs-settings-card");
  toggle(body, "Activer les journaux", "MonBot publiera les événements sélectionnés.", data.active,
    (value) => setDraftValue(["active"], value));
  const destinations = createNode("div", { className: "field-row logs-defaults" });
  field(destinations, "Catégorie Discord", data.category_id, {
    choices: categoryChoices(),
    onChange: (value) => setDraftValue(["category_id"], value),
  });
  body.append(destinations);
  const groups = state.server.options.log_groups;
  const eventsByGroup = new Map();
  for (const event of state.server.options.events) {
    if (!eventsByGroup.has(event.group)) eventsByGroup.set(event.group, []);
    eventsByGroup.get(event.group).push(event);
  }
  const grid = createNode("div", { className: "logs-grid" });
  for (const group of groups) {
    const events = eventsByGroup.get(group.id) || [];
    const card = createNode("article", { className: "logs-module-card" });
    const header = createNode("header", { className: "logs-module-header" });
    const mark = createNode("span", { className: "logs-module-mark" });
    const markImage = createNode("img", { src: "/assets/brand/logo.svg?v=3", alt: "" });
    mark.append(markImage);
    const titleWrap = createNode("div");
    const title = createNode("strong", { textContent: translate(group.label || group.id) });
    const count = createNode("span", {
      className: "logs-module-count",
      textContent: translate("{count} événements").replace("{count}", String(events.length)),
    });
    titleWrap.append(title, count);
    const groupToggle = createNode("input", {
      type: "checkbox",
      className: "logs-group-toggle",
      "aria-label": `${translate("Activer tous les événements")} — ${title.textContent}`,
      checked: events.length > 0 && events.every((event) => data.events.includes(event.id)),
    });
    groupToggle.indeterminate = !groupToggle.checked && events.some((event) => data.events.includes(event.id));
    groupToggle.addEventListener("change", () => {
      const selected = new Set(state.draft.events);
      for (const event of events) {
        if (groupToggle.checked) selected.add(event.id);
        else selected.delete(event.id);
      }
      setDraftValue(["events"], Array.from(selected));
      renderForm("logs");
    });
    header.append(mark, titleWrap, groupToggle);
    const channelField = createNode("div", { className: "logs-channel-field" });
    field(channelField, "Salon de destination", data.channels[group.id], {
      items: channelChoices(),
      customKind: "text-channel",
      allowEmpty: true,
      clearLabel: "Aucun salon",
      onChange: (value) => setDraftValue(["channels", group.id], value),
    });
    const details = createNode("details", { className: "logs-events-details" });
    const summary = createNode("summary");
    const activeCount = events.filter((event) => data.events.includes(event.id)).length;
    summary.textContent = translate("Paramètres des événements ({active}/{total})")
      .replace("{active}", String(activeCount)).replace("{total}", String(events.length));
    details.append(summary);
    const list = createNode("div", { className: "logs-event-list" });
    for (const event of events) {
      const label = createNode("label", { className: "logs-event-row" });
      const checkbox = createNode("input", { type: "checkbox", checked: data.events.includes(event.id) });
      checkbox.addEventListener("change", () => {
        const selected = new Set(state.draft.events);
        if (checkbox.checked) selected.add(event.id);
        else selected.delete(event.id);
        setDraftValue(["events"], Array.from(selected));
      });
      const text = createNode("span", { textContent: translate(event.name) });
      label.append(checkbox, text);
      list.append(label);
    }
    details.append(list);
    card.append(header, channelField, details);
    grid.append(card);
  }
  body.append(grid);
}
