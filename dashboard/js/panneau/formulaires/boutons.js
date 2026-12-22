// By j6hf - boutons.js
// Pas de betises avec mon bot

import { field, roleChoices } from "../champs/base.js";
import { emojiField, emojiNode, parseDiscordEmoji } from "../champs/emojis.js";
import { renderForm } from "./index.js";
import { updateSaveBar } from "../noyau/brouillon.js";
import { clone, state } from "../noyau/etat.js";
import { createNode, translate, urlHttpsValide } from "../noyau/outils.js";

export function normalizeMessageButton(button) {
  const raw = button || {};
  let actions = Array.isArray(raw.actions) ? clone(raw.actions) : [];
  if (!actions.length && raw.action) {
    if (raw.action === "link") actions = [{ type: "link", url: raw.url || "" }];
    else if (["add_role", "remove_role", "toggle_role"].includes(raw.action)) {
      actions = [{ type: raw.action, role_id: String(raw.role_id || "") }];
    } else if (raw.action === "reply") actions = [{ type: "reply", text: raw.text || "" }];
  }
  if (!actions.length) actions = [{ type: "add_role", role_id: "" }];
  const hasLink = actions.length === 1 && actions[0].type === "link";
  return {
    label: String(raw.label || ""),
    emoji: String(raw.emoji || ""),
    style: hasLink ? "link" : (raw.style && raw.style !== "link" ? raw.style : "primary"),
    actions,
  };
}

function messageActionLabel(type) {
  if (type === "add_role") return translate("Ajouter un rôle");
  if (type === "remove_role") return translate("Retirer un rôle");
  if (type === "toggle_role") return translate("Ajouter ou retirer un rôle");
  if (type === "reply") return translate("Envoyer un message privé");
  if (type === "link") return translate("Ouvrir un lien");
  return translate("Action inconnue");
}

export function messageButtonSummary(button) {
  const actions = button.actions || [];
  if (!actions.length) return translate("Aucune action");
  const labels = actions.map((action) => messageActionLabel(action.type));
  if (labels.length === 1) return labels[0];
  return translate("{count} actions : {list}")
    .replace("{count}", String(labels.length))
    .replace("{list}", labels.join(", "));
}

function messageActionChoices(includeLink, currentType = "") {
  const items = [
    { value: "add_role", label: translate("Ajouter un rôle") },
    { value: "remove_role", label: translate("Retirer un rôle") },
    { value: "toggle_role", label: translate("Ajouter ou retirer un rôle") },
    { value: "reply", label: translate("Envoyer un message privé") },
  ];
  if (includeLink || currentType === "link") {
    items.push({ value: "link", label: translate("Ouvrir un lien") });
  }
  return items;
}

export function messageButtonEmojiNode(value) {
  const wrapper = createNode("span", { className: "panel-button-emoji" });
  const parsed = parseDiscordEmoji(value);
  if (parsed?.kind === "short") {
    wrapper.textContent = parsed.value || "•";
    return wrapper;
  }
  const node = emojiNode(value);
  if (node) wrapper.append(node);
  else wrapper.textContent = "•";
  return wrapper;
}

export function openMessageButtonDialog(item, buttonIndex) {
  if (!Array.isArray(item.buttons)) item.buttons = [];
  const draft = normalizeMessageButton(item.buttons[buttonIndex]);
  const dialog = createNode("dialog", {
    className: "button-config-dialog",
    "aria-labelledby": "button-config-title",
  });
  const shell = createNode("div", { className: "button-config-panel" });
  const header = createNode("div", { className: "button-config-header" });
  const title = createNode("strong", {
    id: "button-config-title",
    textContent: translate("Configurer le bouton"),
  });
  const close = createNode("button", {
    type: "button",
    className: "button-config-close",
    textContent: "×",
    "aria-label": translate("Fermer"),
  });
  close.addEventListener("click", () => dialog.close());
  header.append(title, close);
  const body = createNode("div", { className: "button-config-body" });
  const error = createNode("p", { className: "button-config-error hidden" });
  const footer = createNode("div", { className: "button-config-footer" });
  const remove = createNode("button", {
    type: "button",
    className: "button button-small button-danger",
    textContent: translate("Supprimer le bouton"),
  });
  remove.addEventListener("click", () => {
    item.buttons.splice(buttonIndex, 1);
    dialog.close();
    updateSaveBar();
    renderForm(state.category);
  });
  const footerRight = createNode("div", { className: "button-config-footer-right" });
  const cancel = createNode("button", {
    type: "button",
    className: "button button-quiet",
    textContent: translate("Annuler"),
  });
  cancel.addEventListener("click", () => dialog.close());
  const save = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Enregistrer"),
  });
  footerRight.append(cancel, save);
  footer.append(remove, footerRight);
  const showError = (message) => {
    error.textContent = translate(message);
    error.classList.remove("hidden");
  };
  const hideError = () => {
    error.classList.add("hidden");
    error.textContent = "";
  };
  const draw = () => {
    hideError();
    body.replaceChildren(error);
    const identity = createNode("div", { className: "field-row" });
    field(identity, "Texte du bouton", draft.label, {
      maxLength: 80,
      onChange: (value) => { draft.label = value; },
    });
    emojiField(identity, "Emoji", draft.emoji, (value) => { draft.emoji = value; });
    body.append(identity);
    const hasLink = draft.actions.length === 1 && draft.actions[0].type === "link";
    if (hasLink) {
      const note = createNode("p", {
        className: "field-help",
        textContent: translate("Un bouton de lien ouvre directement l’adresse, sans autre action."),
      });
      body.append(note);
    } else {
      field(body, "Style du bouton", draft.style || "primary", {
        includeEmpty: false,
        choices: [
          { value: "primary", label: translate("Bleu") },
          { value: "success", label: translate("Vert") },
          { value: "secondary", label: translate("Gris") },
          { value: "danger", label: translate("Rouge") },
        ],
        onChange: (value) => { draft.style = value; },
      });
    }
    const actionsWrap = createNode("div", { className: "button-config-actions" });
    const actionsHead = createNode("div", { className: "button-config-actions-head" });
    const actionsTitle = createNode("h3", { textContent: translate("Actions au clic") });
    const actionsHelp = createNode("p", {
      className: "field-help",
      textContent: translate("Les actions s’exécutent dans l’ordre, une par une."),
    });
    actionsHead.append(actionsTitle, actionsHelp);
    actionsWrap.append(actionsHead);
    draft.actions.forEach((action, actionIndex) => {
      const card = createNode("div", { className: "button-action-card" });
      const actionHead = createNode("div", { className: "button-action-head" });
      const actionTitle = createNode("strong", {
        textContent: translate("Action {number}").replace("{number}", String(actionIndex + 1)),
      });
      actionHead.append(actionTitle);
      if (draft.actions.length > 1) {
        const removeAction = createNode("button", {
          type: "button",
          className: "button-action-remove",
          textContent: translate("Retirer l’action"),
        });
        removeAction.addEventListener("click", () => {
          draft.actions.splice(actionIndex, 1);
          draw();
        });
        actionHead.append(removeAction);
      }
      card.append(actionHead);
      const includeLink = draft.actions.length === 1 || action.type === "link";
      field(card, "Type d’action", action.type || "add_role", {
        includeEmpty: false,
        choices: messageActionChoices(includeLink, action.type),
        onChange: (value) => {
          const next = { type: value };
          if (["add_role", "remove_role", "toggle_role"].includes(value)) next.role_id = "";
          else if (value === "reply") next.text = "";
          else if (value === "link") next.url = "";
          draft.actions[actionIndex] = next;
          if (value === "link") {
            draft.style = "link";
            draft.actions = [next];
          } else if (draft.style === "link") {
            draft.style = "primary";
          }
          draw();
        },
      });
      if (["add_role", "remove_role", "toggle_role"].includes(action.type || "add_role")) {
        if (!action.type) action.type = "add_role";
        field(card, "Rôle", action.role_id || "", {
          choices: roleChoices(true),
          includeEmpty: true,
          onChange: (value) => { action.role_id = value; },
        });
      } else if (action.type === "link") {
        field(card, "Lien HTTPS", action.url || "", {
          maxLength: 500,
          onChange: (value) => { action.url = value; },
        });
      } else if (action.type === "reply") {
        field(card, "Message privé", action.text || "", {
          multiline: true,
          maxLength: 2000,
          onChange: (value) => { action.text = value; },
        });
      }
      actionsWrap.append(card);
    });
    const addAction = createNode("button", {
      type: "button",
      className: "button button-quiet button-small",
      textContent: translate("Ajouter une action"),
      disabled: hasLink || draft.actions.length >= 10,
    });
    addAction.addEventListener("click", () => {
      draft.actions.push({ type: "add_role", role_id: "" });
      draw();
    });
    actionsWrap.append(addAction);
    body.append(actionsWrap);
  };
  save.addEventListener("click", () => {
    hideError();
    const label = String(draft.label || "").trim();
    if (!label) return showError("Renseigne le texte du bouton.");
    if (!draft.actions.length) return showError("Ajoute au moins une action.");
    if (draft.actions.length > 10) return showError("Un bouton peut contenir au maximum dix actions.");
    const hasLink = draft.actions.some((action) => action.type === "link");
    if (hasLink && draft.actions.length > 1) {
      return showError("Un bouton de lien ne peut pas exécuter d’autres actions.");
    }
    const actions = [];
    for (const action of draft.actions) {
      if (["add_role", "remove_role", "toggle_role"].includes(action.type)) {
        if (!action.role_id) return showError("Choisis un rôle pour chaque action.");
        actions.push({ type: action.type, role_id: String(action.role_id) });
      } else if (action.type === "link") {
        const url = String(action.url || "").trim();
        if (!urlHttpsValide(url)) return showError("Le lien doit être une adresse HTTPS valide.");
        actions.push({ type: "link", url });
      } else if (action.type === "reply") {
        const text = String(action.text || "").trim();
        if (!text) return showError("Renseigne le message privé de l’action.");
        actions.push({ type: "reply", text });
      } else {
        return showError("Action de bouton invalide.");
      }
    }
    item.buttons[buttonIndex] = {
      label: label.slice(0, 80),
      emoji: String(draft.emoji || "").trim().slice(0, 40),
      style: hasLink ? "link" : (draft.style || "primary"),
      actions,
    };
    dialog.close();
    updateSaveBar();
    renderForm(state.category);
  });
  shell.append(header, body, footer);
  dialog.append(shell);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  draw();
  document.body.append(dialog);
  dialog.showModal();
  dialog.querySelector("input")?.focus();
}
