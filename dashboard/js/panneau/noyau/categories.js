// By j6hf - categories.js
// Pas de betises avec mon bot

import { translate } from "./outils.js";

export const categories = [
  { id: "overview", name: translate("category.overview"), group: translate("group.general") },
  { id: "bot", name: translate("category.bot"), group: translate("group.general") },
  { id: "arrival", name: translate("category.arrival"), group: translate("group.members") },
  { id: "captcha", name: "Captcha", group: translate("group.members") },
  { id: "autoroles", name: translate("category.autoroles"), group: translate("group.members") },
  { id: "levels", name: translate("category.levels"), group: translate("group.members") },
  { id: "economy", name: translate("category.economy"), group: translate("group.members") },
  { id: "rules", name: translate("category.rules"), group: translate("group.members") },
  { id: "automod", name: translate("category.automod"), group: translate("group.moderation") },
  { id: "anti_raid", name: translate("category.anti_raid"), group: translate("group.moderation") },
  { id: "vocal", name: translate("category.vocal"), group: translate("group.moderation") },
  { id: "tickets", name: translate("category.tickets"), group: translate("group.tools") },
  { id: "logs", name: translate("category.logs"), group: translate("group.tools") },
  { id: "management", name: translate("category.management"), group: translate("group.tools") },
  { id: "systems", name: translate("category.systems"), group: translate("group.tools") },
  { id: "custom_commands", name: translate("category.custom_commands"), group: translate("group.tools") },
  { id: "embeds", name: translate("category.embeds"), group: translate("group.tools") },
  { id: "messages", name: translate("category.messages"), group: translate("group.tools") },
  { id: "notifications", name: translate("category.notifications"), group: translate("group.tools") },
  { id: "premium", name: translate("category.premium"), group: translate("group.bot") },
];

export const categoryIconPaths = {
  overview: ["M4 4h6v6H4z", "M14 4h6v6h-6z", "M4 14h6v6H4z", "M14 14h6v6h-6z"],
  bot: ["M12 2v3", "M7 5h10a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z", "M9 10v2", "M15 10v2", "M9 16h6"],
  arrival: ["M14 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4", "M3 12h11", "m10 8 4 4-4 4"],
  autoroles: ["M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2", "M9.5 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8", "M19 7v6", "M16 10h6"],
  captcha: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8", "m16 12 2 2 4-4"],
  levels: ["M3 20h18", "M6 20v-5", "M11 20V8", "M16 20v-8", "M21 20V4"],
  economy: ["M12 2v20", "M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"],
  rules: ["M12 7v14", "M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"],
  automod: ["M12 3 4 6v5c0 5 3.4 8.5 8 10 4.6-1.5 8-5 8-10V6z", "m9 12 2 2 4-4"],
  anti_raid: ["m7.9 2h8.2l5.9 5.9v8.2l-5.9 5.9H7.9L2 16.1V7.9z", "M12 8v4", "M12 16h.01"],
  vocal: ["M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z", "M19 10v1a7 7 0 0 1-14 0v-1", "M12 18v4", "M8 22h8"],
  tickets: ["M2 9a3 3 0 0 0 0 6v3a1 1 0 0 0 1 1h18a1 1 0 0 0 1-1v-3a3 3 0 0 1 0-6V6a1 1 0 0 0-1-1H3a1 1 0 0 0-1 1z", "M13 5v2", "M13 11v2", "M13 17v2"],
  logs: ["M8 6h13", "M8 12h13", "M8 18h13", "M3 6h.01", "M3 12h.01", "M3 18h.01"],
  management: ["M4 21v-6", "M4 11V3", "M12 21v-9", "M12 8V3", "M20 21v-4", "M20 13V3", "M2 15h4", "M10 8h4", "M18 17h4"],
  systems: ["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"],
  custom_commands: ["M4 5h16v14H4z", "m8 10 2 2-2 2", "M13 15h4"],
  embeds: ["M4 4h16v16H4z", "M8 8h8", "M8 12h8", "M8 16h5"],
  messages: ["M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z", "M8 9h8", "M8 13h5"],
  notifications: ["M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9", "M10 21h4"],
  premium: ["m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"],
  voice_ping: ["M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z", "M8 21h8", "M18 4a4 4 0 0 1 0 8"],
};

export function setPageHeading(categoryId) {
  const item = categories.find((category) => category.id === categoryId);
  document.querySelector("#page-title").textContent = item?.name || translate("Configuration");
  const descriptions = {
    overview: "page.overview",
    bot: "page.bot",
    arrival: "page.arrival",
    autoroles: "page.autoroles",
    levels: "page.levels",
    economy: "page.economy",
    embeds: "page.embeds",
    tickets: "page.tickets",
    messages: "page.messages",
    notifications: "page.notifications",
    vocal: "page.vocal",
    automod: "page.automod",
    anti_raid: "page.anti_raid",
    captcha: "Configure le captcha privé des nouveaux membres et ses contrôles anti-doublon.",
    rules: "page.rules",
    custom_commands: "page.custom_commands",
    logs: "page.logs",
    management: "page.management",
    systems: "page.systems",
    premium: "page.premium",
  };
  document.querySelector("#page-description").textContent =
    translate(descriptions[categoryId] || "page.overview");
}
