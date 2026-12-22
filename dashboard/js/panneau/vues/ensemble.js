// By j6hf - ensemble.js
// Pas de betises avec mon bot

import { iconUrl } from "../noyau/api.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent, categoryNav } from "../noyau/page.js";

const text = (key) => translate(`overview.${key}`);

function amount(key, count) {
  return text(`${key}.${count > 1 ? "many" : "one"}`).replace("{count}", count);
}

function channelName(channelId) {
  const channel = state.server.options.channels.find((item) => item.id === channelId);
  return channel ? `#${channel.name.replace(/^#/, "")}` : text("none");
}

function systemGroups(config) {
  const reasons = Object.values(config.tickets.systems)
    .flatMap((system) => system.raisons)
    .filter((reason) => reason.actif).length;
  const roles = config.autoroles.role_ids.length;
  const items = (config.economy.articles || []).length;
  const sources = config.notifications?.sources?.length || 0;
  return [
    ["group.members", [
      ["Arrivée", "arrival", config.arrival.arrivee.actif, "arrival", () => channelName(config.arrival.arrivee.salon_id)],
      ["Départ", "arrival", config.arrival.depart.actif, "leave", () => channelName(config.arrival.depart.salon_id)],
      ["Captcha", "captcha", config.captcha.active, "captcha"],
      ["Rôles automatiques", "autoroles", roles > 0, "autoroles", () => amount("role", roles)],
      ["Niveaux", "levels", config.levels.active, "levels", () => text("xp").replace("{count}", config.levels.xp_message)],
      ["Économie", "economy", config.economy.active, "economy"],
      ["Magasin", "economy", items > 0, "shop", () => amount("item", items)],
    ]],
    ["group.moderation", [
      ["AutoMod", "automod", config.automod.active, "automod"],
      ["Anti-raid", "anti_raid", config.anti_raid.active, "raid"],
      ["Anti-bot", "anti_raid", Boolean(config.anti_raid.anti_bot?.active), "bot"],
    ]],
    ["group.tools", [
      ["Tickets", "tickets", reasons > 0, "tickets", () => amount("reason", reasons)],
      ["Logs", "logs", config.logs.active, "logs", () => amount("event", config.logs.events.length)],
      ["Notifications", "notifications", Boolean(config.notifications?.active), "notifications", () => amount("source", sources)],
    ]],
  ];
}

function serverMark(guild) {
  const mark = createNode("span", { className: "overview-mark", "aria-hidden": "true" });
  if (guild.icon) mark.append(createNode("img", { src: iconUrl(guild), alt: "" }));
  else mark.textContent = guild.name.slice(0, 1).toUpperCase();
  return mark;
}

function statistic(label, value) {
  return createNode("li", { className: "stat-card" }, createNode("strong", { textContent: value }), ` ${text(label)}`);
}

function systemRow([name, categoryId, enabled, summary, detail]) {
  const row = createNode(
    "button",
    { type: "button", className: "system-summary" },
    createNode("strong", { textContent: translate(name) }),
    createNode("span", { className: "system-detail", textContent: enabled && detail ? detail() : text(summary) }),
    createNode("span", {
      className: `state-pill${enabled ? "" : " off"}`,
      textContent: translate(enabled ? "Activé" : "Désactivé"),
    }),
  );
  row.addEventListener("click", () => categoryNav.querySelector(`[data-category-id="${categoryId}"]`)?.click());
  return row;
}

export function renderOverview() {
  const guild = state.guilds.find((item) => item.id === state.activeGuild);
  if (!state.server || !guild) return;
  const groups = systemGroups(state.server.categories);
  const systems = groups.flatMap((group) => group[1]);
  const { channels, roles } = state.server.options;
  categoryContent.replaceChildren(createNode(
    "div",
    { className: "overview" },
    createNode(
      "header",
      { className: "overview-head" },
      serverMark(guild),
      createNode(
        "div",
        {},
        createNode("h2", { textContent: guild.name }),
        createNode(
          "ul",
          { className: "piped" },
          statistic("members", guild.member_count ?? "—"),
          statistic("channels", channels.length),
          statistic("roles", roles.length),
          statistic("systems", `${systems.filter((item) => item[2]).length}/${systems.length}`),
        ),
      ),
    ),
    ...groups.map(([title, rows]) => createNode(
      "section",
      { className: "system-group" },
      createNode("h3", { textContent: translate(title) }),
      createNode("div", {}, ...rows.map(systemRow)),
    )),
  ));
  document.querySelector("#page-title").textContent = translate("Vue d’ensemble");
  document.querySelector("#page-description").textContent = translate("Clique sur un système pour ouvrir ses réglages.");
}
