// By j6hf - app.js
// Pas de betises avec mon bot

import { closeColorPalettes } from "./panneau/champs/couleur.js";
import { closeChoiceMenus } from "./panneau/champs/selecteur.js";
import { api } from "./panneau/noyau/api.js";
import { dirty, discardChanges, saveChanges, showSaveAttention } from "./panneau/noyau/brouillon.js";
import { state } from "./panneau/noyau/etat.js";
import {
  applyLoggedView,
  cancelNavigation,
  closeModuleSearch,
  currentView,
  finishNavigation,
  loadGuild,
  navigateLoggedView,
  renderNavigation,
} from "./panneau/noyau/navigation.js";
import { isHomePage, pageName, viewPath } from "./panneau/noyau/outils.js";
import {
  categoryNav,
  discardButton,
  emptyState,
  logoutButton,
  modal,
  saveButton,
  showToast,
  welcome,
  workspaceEmpty,
} from "./panneau/noyau/page.js";
import {
  loadPublicStats,
  renderLoggedHomeAction,
  renderProfile,
  showLoggedDashboard,
  showLoggedHome,
  showPremiumPage,
  unauthenticated,
} from "./panneau/vues/accueil.js";
import { initShowcase } from "./panneau/vues/vitrine.js";

async function start() {
  try {
    const isPremiumPage = pageName() === "premium";
    const data = await api("/api/session");
    if (!data) return;
    if (!data.authenticated) {
      unauthenticated();
      return;
    }
    state.authenticated = true;
    state.csrf = data.csrf;
    state.guilds = data.guilds;
    renderProfile(data);
    renderLoggedHomeAction();
    if (isHomePage()) {
      showLoggedHome();
      return;
    }
    if (isPremiumPage) {
      showPremiumPage();
      return;
    }
    if (!state.guilds.length) {
      welcome.classList.add("hidden");
      emptyState.classList.remove("hidden");
      return;
    }
    const firstBotGuild = state.guilds.find((guild) => guild.bot_present);
    if (firstBotGuild) {
      state.activeGuild = firstBotGuild.id;
      showLoggedDashboard();
      loadGuild(firstBotGuild.id);
    } else {
      showLoggedDashboard();
      workspaceEmpty.classList.remove("hidden");
    }
  } catch (error) {
    showToast(error.message);
  }
}

saveButton.addEventListener("click", async () => {
  const saved = await saveChanges();
  if (saved && state.pendingNavigation) finishNavigation();
});
discardButton.addEventListener("click", discardChanges);
document.querySelector("#modal-stay").addEventListener("click", cancelNavigation);

document.querySelector("#modal-discard").addEventListener("click", () => {
  discardChanges();
  finishNavigation();
});

document.querySelector("#modal-save").addEventListener("click", async () => {
  const saved = await saveChanges();
  if (saved) finishNavigation();
});

logoutButton.addEventListener("click", async () => {
  try {
    await api("/api/logout", {
      method: "POST",
      headers: { "X-CSRF-Token": state.csrf },
    });
    location.reload();
  } catch (error) {
    showToast(error.message);
  }
});

document.querySelector("#home-link").addEventListener("click", (event) => {
  if (!state.authenticated) return;
  event.preventDefault();
  navigateLoggedView("home");
});

for (const cta of document.querySelectorAll("[data-home-cta]")) {
  cta.addEventListener("click", (event) => {
    if (!state.authenticated) return;
    event.preventDefault();
    navigateLoggedView("dashboard");
  });
}

document.querySelector("#top-dashboard-link").addEventListener("click", (event) => {
  event.preventDefault();
  navigateLoggedView("dashboard");
});

window.addEventListener("popstate", () => {
  if (!state.authenticated) return;
  const targetView = currentView();
  if (targetView === state.view) return;
  if (dirty()) {
    history.pushState({ panelView: state.view }, "", viewPath(state.view));
    state.pendingNavigation = () => {
      history.pushState({ panelView: targetView }, "", viewPath(targetView));
      applyLoggedView(targetView);
    };
    state.modalReturnFocus = document.activeElement;
    modal.classList.remove("hidden");
    showSaveAttention();
    document.querySelector("#modal-stay").focus();
    return;
  }
  applyLoggedView(targetView);
});

window.addEventListener("beforeunload", (event) => {
  if (!dirty()) return;
  event.preventDefault();
  event.returnValue = "";
});

modal.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.preventDefault();
    cancelNavigation();
    return;
  }
  if (event.key !== "Tab") return;
  const focusable = Array.from(modal.querySelectorAll("button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex='-1'])"));
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});
const moduleSearch = document.querySelector("#module-search");
const moduleSearchToggle = document.querySelector("#module-search-toggle");

moduleSearch.addEventListener("input", () => {
  renderNavigation();
  categoryNav.scrollTo({ left: 0 });
});

moduleSearch.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeModuleSearch();
});

moduleSearchToggle?.addEventListener("click", () => {
  const sidebar = moduleSearchToggle.closest(".category-sidebar");
  const open = !sidebar.classList.contains("search-open");
  sidebar.classList.toggle("search-open", open);
  moduleSearchToggle.setAttribute("aria-expanded", String(open));
  if (open) moduleSearch.focus();
  else closeModuleSearch();
});

document.addEventListener("pointerdown", (event) => {
  if (!event.target.closest(".color-palette, .color-palette-toggle")) closeColorPalettes();
  if (!event.target.closest(".prefix-picker")) {
    document.querySelectorAll(".prefix-picker.open").forEach((picker) => {
      picker.classList.remove("open");
      picker.querySelector(".prefix-toggle")?.setAttribute("aria-expanded", "false");
    });
  }
  if (event.target.closest(".select-wrap") || event.target.closest(".select-menu-floating")) return;
  closeChoiceMenus();
});
initShowcase();
loadPublicStats();
start();
