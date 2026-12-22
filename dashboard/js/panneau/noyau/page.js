// By j6hf - page.js
// Pas de betises avec mon bot

import { translate } from "./outils.js";

export const welcome = document.querySelector("#welcome");
export const dashboard = document.querySelector("#dashboard");
export const emptyState = document.querySelector("#empty-state");
export const loginLink = document.querySelector("#login-link");
export const logoutButton = document.querySelector("#logout-button");
export const categoryNav = document.querySelector("#category-nav");
export const serverRail = document.querySelector("#server-rail-list");
export const categoryContent = document.querySelector("#category-content");
export const workspaceEmpty = document.querySelector("#workspace-empty");
export const workspaceContent = document.querySelector("#workspace-content");
export const saveBar = document.querySelector("#save-bar");
export const saveButton = document.querySelector("#save-button");
export const discardButton = document.querySelector("#discard-button");
export const modal = document.querySelector("#unsaved-modal");
export const modalCard = modal.querySelector(".modal-card");
const toast = document.querySelector("#toast");
let toastTimer;

export function showToast(message) {
  toast.textContent = translate(message);
  toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.add("hidden"), 3600);
}
