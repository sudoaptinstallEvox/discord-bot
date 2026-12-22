// By j6hf - navigation.js
// Pas de betises avec mon bot

import { renderForm } from "../formulaires/index.js";
import { api, iconUrl } from "./api.js";
import { clearSaveAttention, dirty, loadDraft, showSaveAttention, updateSaveBar } from "./brouillon.js";
import { categories, categoryIconPaths } from "./categories.js";
import { state } from "./etat.js";
import { createNode, iconSvg, isHomePage, pageName, translate, viewPath } from "./outils.js";
import {
  categoryContent,
  categoryNav,
  modal,
  serverRail,
  showToast,
  welcome,
  workspaceContent,
  workspaceEmpty,
} from "./page.js";
import { showLoggedDashboard, showLoggedHome, showPremiumPage } from "../vues/accueil.js";
import { renderOverview } from "../vues/ensemble.js";
import { renderBotIdentity } from "../vues/identite.js";
import { renderPremium } from "../vues/premium.js";

function requestNavigation(action) {
  if (state.saving) return;
  if (dirty()) {
    state.pendingNavigation = action;
    state.modalReturnFocus = document.activeElement;
    modal.classList.remove("hidden");
    showSaveAttention();
    document.querySelector("#modal-stay").focus();
    return;
  }
  action();
}

export function finishNavigation() {
  if (state.saving) return;
  const action = state.pendingNavigation;
  state.pendingNavigation = null;
  modal.classList.add("hidden");
  clearSaveAttention();
  if (action) action();
  const target = state.view === "home"
    ? welcome.querySelector("h1")
    : document.querySelector("#page-title");
  target?.focus();
  state.modalReturnFocus = null;
}

export function cancelNavigation() {
  if (state.saving) return;
  state.pendingNavigation = null;
  modal.classList.add("hidden");
  clearSaveAttention();
  if (state.modalReturnFocus?.isConnected) state.modalReturnFocus.focus();
  state.modalReturnFocus = null;
}

export function navigateLoggedView(view) {
  requestNavigation(() => {
    history.pushState({ panelView: view }, "", viewPath(view));
    applyLoggedView(view);
  });
}

export function currentView() {
  if (isHomePage()) return "home";
  return pageName() === "premium" ? "premium" : "dashboard";
}

export function applyLoggedView(view) {
  if (view === "home") showLoggedHome();
  else if (view === "premium") showPremiumPage();
  else showLoggedDashboard();
}

function createServerButton(guild) {
  const button = createNode("button", {
    type: "button",
    className: `server-button${guild.bot_present ? "" : " missing"}${guild.id === state.activeGuild ? " active" : ""}`,
    title: guild.bot_present
    ? `${guild.name} — ${translate("ouvrir le panel")}`
    : `${guild.name} — ${translate("inviter MonBot")}`,
  });
  button.setAttribute("aria-label", button.title);
  if (guild.icon) {
    const image = createNode("img", { src: iconUrl(guild), alt: guild.name });
    button.append(image);
  } else {
    const letter = createNode("span", {
      className: "guild-letter",
      textContent: guild.name.slice(0, 1).toUpperCase(),
    });
    button.append(letter);
  }
  button.addEventListener("click", () => {
    requestNavigation(() => {
      if (!guild.bot_present) {
        window.location.assign(guild.invite_url);
        return;
      }
      loadGuild(guild.id);
    });
  });
  return button;
}

export function renderServerRail() {
  serverRail.replaceChildren();
  const present = state.guilds.filter((guild) => guild.bot_present);
  const missing = state.guilds.filter((guild) => !guild.bot_present);
  serverRail.append(...present.map(createServerButton));
  if (present.length && missing.length) {
    const divider = createNode("div", { className: "rail-divider" });
    serverRail.append(divider);
  }
  serverRail.append(...missing.map(createServerButton));
}

export function renderNavigation() {
  categoryNav.replaceChildren();
  const search = document.querySelector("#module-search").value.trim().toLocaleLowerCase("fr");
  let currentGroup = "";
  for (const item of categories.filter((entry) =>
    entry.name.toLocaleLowerCase("fr").includes(search) ||
    entry.group.toLocaleLowerCase("fr").includes(search),
  )) {
    if (item.group !== currentGroup) {
      currentGroup = item.group;
      const heading = createNode("span", { className: "nav-group-title", textContent: currentGroup });
      categoryNav.append(heading);
    }
    const button = createNode("button", {
      type: "button",
      className: `nav-item${state.category === item.id ? " active" : ""}`,
    });
    button.dataset.categoryId = item.id;
    button.disabled = !state.server || state.loadingGuild;
    const icon = createNode("span", {
      className: "nav-icon",
      "aria-hidden": "true",
    }, iconSvg(categoryIconPaths[item.id] || [], "1.7"));
    const label = createNode("span", { textContent: translate(item.name) });
    button.append(icon, label);
    button.addEventListener("click", () => {
      closeModuleSearch();
      requestNavigation(() => openCategory(item.id));
    });
    categoryNav.append(button);
  }
  const active = categoryNav.querySelector(".nav-item.active");
  if (active) active.scrollIntoView({ block: "nearest", inline: "center" });
}

export function closeModuleSearch() {
  const sidebar = document.querySelector(".category-sidebar");
  const toggle = document.querySelector("#module-search-toggle");
  if (!sidebar || !sidebar.classList.contains("search-open")) return;
  sidebar.classList.remove("search-open");
  toggle?.setAttribute("aria-expanded", "false");
  const field = document.querySelector("#module-search");
  if (field && field.value) {
    field.value = "";
    renderNavigation();
  }
}

function openCategory(categoryId) {
  state.category = categoryId;
  renderNavigation();
  window.scrollTo({ top: 0, behavior: "instant" });
  if (categoryId === "overview") {
    state.original = null;
    state.draft = null;
    renderOverview();
    updateSaveBar();
    return;
  }
  if (categoryId === "premium") {
    state.original = null;
    state.draft = null;
    renderPremium();
    updateSaveBar();
    return;
  }
  if (categoryId === "bot") {
    state.original = null;
    state.draft = null;
    updateSaveBar();
    renderBotIdentity();
    return;
  }
  const config = state.server?.categories?.[categoryId];
  if (!config) {
    showToast("Cette catégorie n’est pas disponible.");
    return;
  }
  loadDraft(categoryId);
  renderForm(categoryId);
  updateSaveBar();
}

export async function loadGuild(guildId, initialCategory = "overview") {
  const loadSequence = ++state.guildLoadSequence;
  state.activeGuild = guildId;
  state.loadingGuild = true;
  state.server = null;
  state.original = null;
  state.draft = null;
  state.customCommandSlot = "";
  state.category = "overview";
  renderServerRail();
  renderNavigation();
  document.querySelector("#sidebar-server-name").textContent =
    state.guilds.find((guild) => guild.id === guildId)?.name || translate("Serveur");
  const selectedGuild = state.guilds.find((guild) => guild.id === guildId);
  const serverMark = document.querySelector("#sidebar-server-mark");
  serverMark.replaceChildren();
  if (selectedGuild?.icon) {
    const image = createNode("img", { src: iconUrl(selectedGuild), alt: "" });
    serverMark.append(image);
  } else {
    serverMark.textContent = (selectedGuild?.name || "P").slice(0, 1).toUpperCase();
  }
  workspaceEmpty.classList.add("hidden");
  workspaceContent.classList.remove("hidden");
  document.querySelector("#page-title").textContent = translate("Chargement…");
  document.querySelector("#page-description").textContent = "";
  categoryContent.replaceChildren();
  updateSaveBar();
  try {
    const data = await api(`/api/guilds/${encodeURIComponent(guildId)}`);
    if (loadSequence !== state.guildLoadSequence) return;
    if (!data) return;
    state.csrf = data.csrf;
    state.server = data;
    openCategory(initialCategory);
  } catch (error) {
    if (loadSequence !== state.guildLoadSequence) return;
    showToast(error.message);
    workspaceContent.classList.add("hidden");
    workspaceEmpty.classList.remove("hidden");
  } finally {
    if (loadSequence === state.guildLoadSequence) {
      state.loadingGuild = false;
      renderNavigation();
    }
  }
}
