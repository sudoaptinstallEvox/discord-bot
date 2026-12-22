// By j6hf - commandes.js
// Pas de betises avec mon bot

import { channelChoices, field, roleChoices, section, toggle } from "../champs/base.js";
import { renderSchemaField } from "../champs/schema.js";
import { renderForm } from "./index.js";
import { setDraftValue, updateSaveBar } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent } from "../noyau/page.js";

function defaultCommandContent(type) {
  if (type === "annonce") {
    return {
      titre: "", description: "", couleur: "#B7BEC8", footer: "",
      image: "", miniature: "", mention_role_id: "",
    };
  }
  if (type === "boutons") {
    return { titre: "", description: "", boutons: [{ label: "", url: "" }] };
  }
  if (type === "mention") {
    return { texte: "", mention_role_id: "" };
  }
  if (type === "embed") {
    return { message_id: "" };
  }
  if (type === "role_add" || type === "role_remove") {
    return { role_id: "" };
  }
  return { texte: "", titre: "", couleur: "#B7BEC8", embed: true };
}

function defaultCommandSlot() {
  return {
    nom: "",
    prefix: "+",
    description: "",
    actif: true,
    type: "info",
    salon_id: "",
    roles: [],
    users: [],
    salons_autorises: [],
    salons_interdits: [],
    supprimer_message: false,
    contenu: defaultCommandContent("info"),
  };
}

function triggerField(parent, slot, key, onChange) {
  const wrapper = createNode("div", { className: "field" });
  const label = createNode("span", { className: "field-label", textContent: translate("Déclencheur") });
  const row = createNode("div", { className: "trigger-control" });
  const picker = createNode("div", { className: "prefix-picker" });
  const toggleButton = createNode("button", {
    type: "button",
    className: "prefix-toggle",
    "aria-haspopup": "listbox",
    "aria-expanded": "false",
    "aria-label": translate("Choisir le préfixe"),
  });
  const prefixValue = createNode("span", { className: "prefix-value", textContent: slot.prefix || "+" });
  const arrow = createNode("span", { className: "prefix-arrow", "aria-hidden": "true", textContent: ">" });
  toggleButton.append(prefixValue, arrow);
  const menu = createNode("div", { className: "prefix-menu", role: "listbox" });
  const options = [];
  for (const prefix of ["&", "+", "=", ":", "!", "?"]) {
    const option = createNode("button", {
      type: "button",
      className: `prefix-option${prefix === (slot.prefix || "+") ? " active" : ""}`,
      textContent: prefix,
      role: "option",
    });
    option.addEventListener("click", () => {
      setDraftValue(["slots", key, "prefix"], prefix);
      slot.prefix = prefix;
      prefixValue.textContent = prefix;
      for (const entry of options) entry.classList.toggle("active", entry === option);
      picker.classList.remove("open");
      toggleButton.setAttribute("aria-expanded", "false");
      onChange?.();
    });
    options.push(option);
    menu.append(option);
  }
  picker.append(toggleButton, menu);
  toggleButton.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = !picker.classList.contains("open");
    picker.classList.toggle("open", open);
    toggleButton.setAttribute("aria-expanded", String(open));
  });
  const input = createNode("input", {
    className: "field-control",
    type: "text",
    maxLength: 32,
    placeholder: translate("commandes"),
    value: slot.nom || "",
  });
  input.addEventListener("input", () => {
    setDraftValue(["slots", key, "nom"], input.value);
    onChange?.();
  });
  row.append(picker, input);
  const help = createNode("span", {
    className: "field-help",
    textContent: translate("Minuscules, chiffres, tiret ou souligné, sans espace."),
  });
  wrapper.append(label, row, help);
  parent.append(wrapper);
}

export function renderCustomCommandsForm() {
  const data = state.draft;
  const types = state.server.options.custom_command_types || [];
  const contents = new Map(
    (state.server.custom_commands_schema || []).map((item) => [item.id, item]),
  );
  const maximum = Number(data.max || 3);
  const configured = Object.values(data.slots || {}).filter((slot) => slot.nom?.trim()).length;
  const overview = section(
    categoryContent,
    "Commandes personnalisées",
    translate("{count} / {limit} commandes utilisées sur ce serveur.")
      .replace("{count}", String(configured))
      .replace("{limit}", String(maximum)),
  );
  const toolbar = createNode("div", { className: "custom-command-toolbar" });
  const note = createNode("p", {
    className: "field-help",
    textContent: translate("Chaque commande est indépendante et ne fonctionne que sur ce serveur."),
  });
  const createButton = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Créer une commande"),
  });
  const refreshCreateButton = () => {
    const currentConfigured = Object.values(data.slots || {})
      .filter((slot) => slot.nom?.trim()).length;
    createButton.disabled = currentConfigured >= maximum
      || Boolean(state.customCommandSlot && !data.slots[state.customCommandSlot]?.nom?.trim());
  };
  refreshCreateButton();
  createButton.addEventListener("click", () => {
    const emptyKey = Array.from({ length: maximum }, (_, index) => String(index + 1))
      .find((key) => !data.slots[key]?.nom?.trim());
    if (!emptyKey) return;
    data.slots[emptyKey] = defaultCommandSlot();
    state.customCommandSlot = emptyKey;
    updateSaveBar();
    renderForm("custom_commands");
  });
  toolbar.append(note, createButton);
  overview.append(toolbar);

  for (let number = 1; number <= maximum; number += 1) {
    const key = String(number);
    const slot = data.slots?.[key];
    if (!slot?.nom?.trim() && state.customCommandSlot !== key) continue;
    const body = section(
      categoryContent,
      slot.nom?.trim() ? `${slot.prefix || "+"}${slot.nom}` : "Nouvelle commande",
      "Cette commande est enregistrée pour le serveur sélectionné.",
    );
    body.parentElement.classList.add("custom-command-card");
    const commandTitle = body.parentElement.querySelector(".section-heading h2");
    const refreshCommandTitle = () => {
      commandTitle.textContent = slot.nom?.trim()
        ? `${slot.prefix || "+"}${slot.nom}`
        : "Nouvelle commande";
    };
    const cardActions = createNode("div", { className: "custom-command-actions" });
    const deleteButton = createNode("button", {
      type: "button",
      className: "button button-quiet",
      textContent: translate("Supprimer"),
    });
    deleteButton.addEventListener("click", () => {
      data.slots[key] = { ...defaultCommandSlot(), actif: false };
      if (state.customCommandSlot === key) state.customCommandSlot = "";
      updateSaveBar();
      renderForm("custom_commands");
    });
    cardActions.append(deleteButton);
    body.append(cardActions);

    triggerField(body, slot, key, () => {
      refreshCommandTitle();
      refreshCreateButton();
    });

    field(body, "Description", slot.description, {
      maxLength: 100,
      onChange: (value) => setDraftValue(["slots", key, "description"], value),
    });
    toggle(body, "Commande active", "Une commande désactivée ne répond pas.", slot.actif,
      (value) => setDraftValue(["slots", key, "actif"], value));
    toggle(body, "Supprimer le message de la commande", "Le message qui déclenche la commande est supprimé après son utilisation.", Boolean(slot.supprimer_message),
      (value) => setDraftValue(["slots", key, "supprimer_message"], value));
    const setup = createNode("div", { className: "field-row" });
    field(setup, "Action", slot.type, {
      choices: types.map((item) => ({ value: item.id, label: item.name })),
      includeEmpty: false,
      onChange: (value) => {
        setDraftValue(["slots", key, "type"], value);
        setDraftValue(["slots", key, "contenu"], defaultCommandContent(value));
        renderForm("custom_commands");
      },
    });
    if (!["role_add", "role_remove", "embed"].includes(slot.type)) {
      field(setup, "Salon de destination", slot.salon_id, {
        choices: channelChoices(),
        includeEmpty: true,
        emptyLabel: "Réponse dans le salon actuel",
        onChange: (value) => setDraftValue(["slots", key, "salon_id"], value),
      });
    }
    body.append(setup);
    field(body, "Rôles autorisés", slot.roles, {
      choices: roleChoices(),
      multiple: true,
      help: "Vide = tout le monde. Si des rôles ou utilisateurs sont choisis, seuls eux peuvent lancer la commande.",
      onChange: (value) => setDraftValue(["slots", key, "roles"], value),
    });
    field(body, "Utilisateurs autorisés (IDs)", (slot.users || []).join("\n"), {
      multiline: true,
      maxLength: 1000,
      help: "Un identifiant Discord par ligne. Vide = tout le monde.",
      onChange: (value) => setDraftValue(
        ["slots", key, "users"],
        value.split(/[\s,;]+/).map((item) => item.trim()).filter((item) => /^\d{1,20}$/.test(item)),
      ),
    });
    field(body, "Salons autorisés", slot.salons_autorises || [], {
      choices: channelChoices(),
      multiple: true,
      includeEmpty: true,
      help: "Vide = tous les salons.",
      onChange: (value) => setDraftValue(["slots", key, "salons_autorises"], value),
    });
    field(body, "Salons interdits", slot.salons_interdits || [], {
      choices: channelChoices(),
      multiple: true,
      includeEmpty: true,
      help: "La commande ne répond pas dans ces salons.",
      onChange: (value) => setDraftValue(["slots", key, "salons_interdits"], value),
    });
    const content = contents.get(slot.type);
    if (content?.fields?.length) {
      const contentPanel = createNode("div", { className: "custom-command-content" });
      const contentTitle = createNode("h3", {
        textContent: translate(slot.type === "annonce"
        ? "Contenu de l’embed"
        : "Configuration de l’action"),
      });
      contentPanel.append(contentTitle);
      if (slot.type === "role_add" || slot.type === "role_remove") {
        const roleHelp = createNode("p", {
          className: "field-help",
          textContent: translate(slot.type === "role_add"
          ? "Le rôle est attribué au membre qui lance la commande. Les rôles avec permissions de gestion sont refusés."
          : "Le rôle est retiré au membre qui lance la commande."),
        });
        contentPanel.append(roleHelp);
      }
      if (slot.type === "embed") {
        const saved = state.server.categories.embeds?.items || [];
        if (!saved.length) {
          const embedHelp = createNode("p", {
            className: "field-help",
            textContent: translate("Aucun message enregistré. Ajoute-en dans la catégorie Embed."),
          });
          contentPanel.append(embedHelp);
        }
      }
      for (const spec of content.fields) {
        renderSchemaField(
          contentPanel,
          spec,
          slot.contenu?.[spec.key],
          (value) => setDraftValue(["slots", key, "contenu", spec.key], value),
        );
      }
      body.append(contentPanel);
    }
  }
}
