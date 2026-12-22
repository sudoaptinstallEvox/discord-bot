// By j6hf - brouillon.js
// Pas de betises avec mon bot

import { normalizeEmbedData } from "../formulaires/embeds.js";
import { renderForm } from "../formulaires/index.js";
import { guildApi } from "./api.js";
import { clone, state } from "./etat.js";
import { translate } from "./outils.js";
import { categoryContent, discardButton, modal, modalCard, saveBar, saveButton, showToast } from "./page.js";

export function dirty() {
  return Boolean(
    state.draft &&
    state.original &&
    JSON.stringify(state.draft) !== JSON.stringify(state.original),
  );
}

export function updateSaveBar() {
  const hasChanges = dirty();
  saveBar.classList.toggle("hidden", !hasChanges);
  if (!hasChanges) clearSaveAttention();
}

export function showSaveAttention() {
  for (const element of [saveBar, modalCard]) {
    element.classList.remove("attention");
    void element.offsetWidth;
    element.classList.add("attention");
  }
}

export function clearSaveAttention() {
  saveBar.classList.remove("attention");
  modalCard.classList.remove("attention");
}

export function setDraftValue(path, value) {
  let cursor = state.draft;
  for (const part of path.slice(0, -1)) cursor = cursor[part];
  cursor[path[path.length - 1]] = value;
  updateSaveBar();
}

export function loadDraft(categoryId) {
  const config = state.server.categories[categoryId];
  state.original = clone(config);
  if (categoryId === "embeds") {
    for (const entry of state.original.items || []) {
      entry.embed = normalizeEmbedData(entry.embed);
      if (!Array.isArray(entry.buttons)) entry.buttons = [];
    }
  }
  state.draft = clone(state.original);
}

export async function saveChanges() {
  if (!dirty() || state.saving) return false;
  state.saving = true;
  categoryContent.inert = true;
  categoryContent.setAttribute("aria-busy", "true");
  saveButton.disabled = true;
  discardButton.disabled = true;
  modal.querySelectorAll("button").forEach((button) => { button.disabled = true; });
  saveButton.textContent = translate("Enregistrement…");
  try {
    const category = state.category;
    const config = clone(state.draft);
    if (category === "tickets") {
      for (const system of Object.values(config.systems || {})) delete system.custom_image_url;
    }
    if (category === "embeds") delete config.limit;
    const result = await guildApi(`settings/${encodeURIComponent(category)}`, {
      method: "PATCH",
      body: JSON.stringify({ config }),
    });
    if (!result) return false;
    if (category === "arrival") {
      for (const event of ["arrivee", "depart"]) {
        if (!result.config[event].image && state.server.arrival_images?.[event]) {
          state.server.arrival_images[event].custom = false;
        }
      }
    }
    state.server.categories[category] = result.config;
    loadDraft(category);
    renderForm(category);
    updateSaveBar();
    showToast("Modifications sauvegardées.");
    return true;
  } catch (error) {
    showToast(error.message);
    return false;
  } finally {
    state.saving = false;
    categoryContent.inert = false;
    categoryContent.removeAttribute("aria-busy");
    saveButton.disabled = false;
    discardButton.disabled = false;
    modal.querySelectorAll("button").forEach((button) => { button.disabled = false; });
    saveButton.textContent = translate("Sauvegarder les modifications");
  }
}

export function discardChanges() {
  if (!state.original || state.saving) return;
  state.draft = clone(state.original);
  state.customCommandSlot = "";
  updateSaveBar();
  if (state.category !== "overview") renderForm(state.category);
}
