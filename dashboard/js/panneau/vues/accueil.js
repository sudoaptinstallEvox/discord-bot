// By j6hf - accueil.js
// Pas de betises avec mon bot

import { warmEmojiCatalog } from "../champs/emojis.js";
import { state } from "../noyau/etat.js";
import { loadGuild, renderNavigation, renderServerRail } from "../noyau/navigation.js";
import {
  createNode,
  currentLanguage,
  isDashboardPage,
  pageName,
  translate,
  viewPath,
} from "../noyau/outils.js";
import { dashboard, emptyState, loginLink, logoutButton, welcome, workspaceEmpty } from "../noyau/page.js";
import { renderPublicPremium } from "./premium.js";

export function unauthenticated() {
  state.authenticated = false;
  state.guilds = [];
  state.server = null;
  state.original = null;
  state.draft = null;
  state.customCommandSlot = "";
  const isPremiumPage = pageName() === "premium";
  if (isDashboardPage()) {
    location.replace(viewPath("home"));
    return;
  }
  welcome.classList.toggle("hidden", isPremiumPage);
  dashboard.classList.add("hidden");
  emptyState.classList.add("hidden");
  loginLink.classList.remove("hidden");
  document.querySelector("#top-dashboard-link").classList.add("hidden");
  document.querySelector("#user-profile").classList.add("hidden");
  logoutButton.classList.add("hidden");
  for (const cta of document.querySelectorAll("[data-home-cta]")) {
    cta.href = `/${currentLanguage()}/login`;
    cta.querySelector("[data-i18n]").textContent = translate("home.login");
  }
  if (isPremiumPage) showPremiumPage();
}

export async function loadPublicStats() {
  try {
    const response = await fetch("/api/public/stats", {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    });
    if (!response.ok) return;
    const stats = await response.json();
    const locale = window.SiteI18n?.language === "en" ? "en" : "fr";
    document.querySelector("#public-command-count").textContent =
      Number(stats.totalcmd || 0).toLocaleString(locale);
    document.querySelector("#public-server-count").textContent =
      Number(stats.totalserveurs || 0).toLocaleString(locale);
    document.querySelector("#public-uptime").textContent = formatUptime(Number(stats.uptime || 0), locale);
    document.querySelector("#public-version").textContent =
      stats.version || translate("home.stats.version_value");
    document.querySelector("#home-stats").classList.remove("hidden");
  } catch {}
}

function formatUptime(seconds, locale) {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days) return `${days} ${locale === "en" ? "d" : "j"} ${hours} h`;
  if (hours) return `${hours} h ${minutes} min`;
  return `${minutes} min`;
}

function userAvatarUrl(data) {
  return data.user_avatar_url || "";
}

export function renderProfile(data) {
  const profile = document.querySelector("#user-profile");
  const avatar = document.querySelector("#user-avatar");
  const name = document.querySelector("#user-name");
  const url = userAvatarUrl(data);
  if (url) avatar.src = url;
  else avatar.removeAttribute("src");
  name.textContent = data.user.username;
  state.authenticated = true;
  profile.classList.remove("hidden");
  logoutButton.classList.remove("hidden");
  document.querySelector("#top-dashboard-link").classList.remove("hidden");

  const railLogo = document.querySelector("#rail-logo");
  railLogo.replaceChildren();
  if (url) {
    const image = createNode("img", { src: url, alt: "" });
    railLogo.append(image);
  } else {
    railLogo.textContent = (data.user.username || "U").slice(0, 1).toUpperCase();
  }
}

export function renderLoggedHomeAction() {
  for (const cta of document.querySelectorAll("[data-home-cta]")) {
    cta.href = viewPath("dashboard");
    cta.querySelector("[data-i18n]").textContent = translate("home.open_panel");
  }
}

export function showPremiumPage() {
  state.view = "premium";
  welcome.classList.add("hidden");
  dashboard.classList.add("hidden");
  emptyState.classList.add("hidden");
  document.querySelector("#premium-public").classList.remove("hidden");
  renderPublicPremium();
  if (state.authenticated) {
    loginLink.classList.add("hidden");
    document.querySelector("#top-dashboard-link").classList.remove("hidden");
  }
}

export function showLoggedHome() {
  state.view = "home";
  welcome.classList.remove("hidden");
  dashboard.classList.add("hidden");
  emptyState.classList.add("hidden");
  document.querySelector("#premium-public").classList.add("hidden");
  loginLink.classList.add("hidden");
  document.querySelector("#top-dashboard-link").classList.remove("hidden");
  renderLoggedHomeAction();
}

export function showLoggedDashboard() {
  state.view = "dashboard";
  warmEmojiCatalog();
  welcome.classList.add("hidden");
  document.querySelector("#premium-public").classList.add("hidden");
  loginLink.classList.add("hidden");
  document.querySelector("#top-dashboard-link").classList.add("hidden");
  if (!state.guilds.length) {
    dashboard.classList.add("hidden");
    emptyState.classList.remove("hidden");
    return;
  }
  emptyState.classList.add("hidden");
  dashboard.classList.remove("hidden");
  renderServerRail();
  renderNavigation();
  if (!state.activeGuild) {
    const firstBotGuild = state.guilds.find((guild) => guild.bot_present);
    if (firstBotGuild) loadGuild(firstBotGuild.id);
    else workspaceEmpty.classList.remove("hidden");
  }
}
