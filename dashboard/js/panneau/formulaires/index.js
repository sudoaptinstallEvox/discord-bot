// By j6hf - index.js
// Pas de betises avec mon bot

import { warmEmojiCatalog } from "../champs/emojis.js";
import { closeChoiceMenus } from "../champs/selecteur.js";
import { renderArrivalForm } from "./arrivees.js";
import { renderCustomCommandsForm } from "./commandes.js";
import { renderManagementForm, renderSystemsForm } from "./divers.js";
import { renderEconomyForm } from "./economie.js";
import { renderEmbedsForm } from "./embeds.js";
import { renderAutorolesForm, renderCaptchaForm, renderLevelsForm, renderRulesForm } from "./membres.js";
import { renderNotificationsForm } from "./notifications.js";
import { renderAntiRaidForm, renderAutomodForm, renderLogsForm } from "./securite.js";
import { renderTicketsForm } from "./tickets.js";
import { renderVocalForm } from "./vocal.js";
import { renderMessagesForm } from "./webhooks.js";
import { setPageHeading } from "../noyau/categories.js";
import { categoryContent, workspaceContent, workspaceEmpty } from "../noyau/page.js";

const formRenderers = {
  arrival: renderArrivalForm,
  captcha: renderCaptchaForm,
  autoroles: renderAutorolesForm,
  tickets: renderTicketsForm,
  automod: renderAutomodForm,
  messages: renderMessagesForm,
  embeds: renderEmbedsForm,
  notifications: renderNotificationsForm,
  vocal: renderVocalForm,
  logs: renderLogsForm,
  anti_raid: renderAntiRaidForm,
  systems: renderSystemsForm,
  rules: renderRulesForm,
  custom_commands: renderCustomCommandsForm,
  management: renderManagementForm,
  economy: renderEconomyForm,
  levels: renderLevelsForm,
};

export function renderForm(categoryId) {
  warmEmojiCatalog();
  closeChoiceMenus();
  categoryContent.replaceChildren();
  workspaceEmpty.classList.add("hidden");
  workspaceContent.classList.remove("hidden");
  setPageHeading(categoryId);

  formRenderers[categoryId]?.();
}
