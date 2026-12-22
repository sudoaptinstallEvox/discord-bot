// By j6hf - arrivees.js
// Pas de betises avec mon bot

import { channelChoices, field, section, toggle } from "../champs/base.js";
import { attachPlaceholderAutocomplete } from "../champs/variables.js";
import { renderForm } from "./index.js";
import { guildApi, sendGuildImage } from "../noyau/api.js";
import { setDraftValue, updateSaveBar } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent, showToast } from "../noyau/page.js";

function messagePreview(message) {
  const serverName = state.server?.guild?.name || "Mon serveur";
  const count = state.guilds.find((guild) => guild.id === state.activeGuild)?.member_count ?? 128;
  const values = {
    "{user.mention}": "@Nouveau membre",
    "{user.username}": "NouveauMembre",
    "{user.name}": "Nouveau membre",
    "{user}": "@Nouveau membre",
    "{member}": "Nouveau membre",
    "{server.name}": serverName,
    "{server}": serverName,
    "{member.count}": String(count),
    "{member_count}": String(count),
    "{members}": String(count),
    "{membre}": "@Nouveau membre",
    "{pseudo}": "Nouveau membre",
    "{utilisateur}": "Nouveau membre",
    "{serveur}": serverName,
    "{nombre_membres}": String(count),
  };
  return Object.entries(values).reduce(
    (result, [placeholder, value]) => result.replaceAll(placeholder, value),
    message || "",
  );
}

function arrivalAccent(color) {
  const accents = {
    argent: "#b7bec8",
    violet: "#963cff",
    vert: "#2ecc71",
    rouge: "#e74c3c",
    orange: "#f39c12",
    bleu: "#203044",
    gris: "#747f8d",
  };
  return accents[color] || accents.argent;
}

function createArrivalPreview(parent, event) {
  const wrapper = createNode("div", { className: "arrival-preview" });
  const heading = createNode("div", { className: "arrival-preview-heading" });
  const headingText = createNode("span", { textContent: translate("Aperçu en direct") });
  heading.append(headingText);
  const card = createNode("div", { className: "discord-preview" });
  const header = createNode("div", { className: "discord-preview-header", textContent: "MonBot" });
  const embed = createNode("div", { className: "discord-preview-embed" });
  const title = createNode("strong");
  const description = createNode("p");
  const avatar = createNode("img", {
    className: "preview-avatar",
    src: "/assets/brand/avatar.png",
    alt: "MonBot",
  });
  const image = createNode("img", {
    className: "arrival-preview-image hidden",
    alt: translate("Image personnalisée d’arrivée"),
  });
  const generatedImage = createNode("div", {
    className: "arrival-preview-generated hidden",
    role: "img",
    "aria-label": translate("Bannière générée par MonBot"),
  });
  const generatedImageElement = createNode("img", {
    className: "arrival-preview-image",
    alt: translate("Aperçu de la bannière générée par MonBot"),
  });
  generatedImage.append(generatedImageElement);
  embed.append(title, description, image, generatedImage);
  card.append(header, avatar, embed);
  wrapper.append(heading, card);
  parent.append(wrapper);
  let generatedImageUrl = "";

  return (data) => {
    title.textContent = translate(event === "arrivee" ? "Un nouveau membre est arrivé" : "Un membre est parti");
    description.textContent = messagePreview(data.message);
    embed.style.setProperty("--preview-accent", arrivalAccent(data.couleur));
    const imageInfo = state.server.arrival_images?.[event];
    image.classList.toggle("hidden", !(data.image && imageInfo?.custom));
    generatedImage.classList.toggle("hidden", !(data.image && !imageInfo?.custom));
    if (data.image && imageInfo?.custom) {
      image.src = imageInfo.url;
    } else {
      image.removeAttribute("src");
    }
    if (data.image && !imageInfo?.custom) {
      const nextImageUrl = `/api/guilds/${encodeURIComponent(state.activeGuild)}/arrival-preview/${event}?color=${encodeURIComponent(data.couleur || "gris")}`;
      if (nextImageUrl !== generatedImageUrl) {
        generatedImageUrl = nextImageUrl;
        generatedImageElement.src = nextImageUrl;
      }
    } else {
      generatedImageElement.removeAttribute("src");
    }
    avatar.classList.toggle("hidden", Boolean(data.image && imageInfo?.custom));
  };
}

function applyArrivalImage(guildId, event, image, enabled) {
  if (state.activeGuild !== guildId || !state.server) return;
  state.server.arrival_images[event] = { ...image, url: `${image.url}?v=${Date.now()}` };
  if (enabled) state.server.categories.arrival[event].image = true;
  if (state.category !== "arrival" || !state.draft) return;
  if (enabled) {
    state.original[event].image = true;
    state.draft[event].image = true;
  }
  renderForm("arrival");
  updateSaveBar();
}

async function uploadArrivalImage(event, file) {
  if (!file) return;
  const guildId = state.activeGuild;
  try {
    const result = await sendGuildImage(`arrival-image/${event}`, file);
    if (!result) return;
    applyArrivalImage(guildId, event, result.image, true);
    showToast("Image ajoutée et optimisée (1 Mo maximum sur le disque).");
  } catch (error) {
    showToast(error.message);
  }
}

async function removeArrivalImage(event) {
  const guildId = state.activeGuild;
  try {
    const result = await guildApi(`arrival-image/${event}`, { method: "DELETE" });
    if (!result) return;
    applyArrivalImage(guildId, event, result.image, false);
    showToast("Image personnalisée supprimée.");
  } catch (error) {
    showToast(error.message);
  }
}

function addArrivalImageDropzone(parent, event, canEditImage) {
  if (!canEditImage) {
    const note = createNode("p", {
      className: "premium-lock-note",
      textContent: translate("L’image personnalisée est réservée au compte Premium lié à ce serveur."),
    });
    parent.append(note);
    return;
  }

  const imageInfo = state.server.arrival_images?.[event];
  const zone = createNode("label", { className: `image-dropzone${imageInfo?.custom ? " has-image" : ""}` });
  const input = createNode("input", {
    className: "image-dropzone-input",
    type: "file",
    accept: "image/png,image/jpeg,image/webp,image/gif",
    "aria-label": translate("Choisir une image"),
  });
  input.addEventListener("change", () => {
    uploadArrivalImage(event, input.files?.[0]);
    input.value = "";
  });
  zone.addEventListener("dragover", (dragEvent) => {
    dragEvent.preventDefault();
    zone.classList.add("drag-over");
  });
  zone.addEventListener("dragleave", (dragEvent) => {
    if (!zone.contains(dragEvent.relatedTarget)) zone.classList.remove("drag-over");
  });
  zone.addEventListener("drop", (dropEvent) => {
    dropEvent.preventDefault();
    zone.classList.remove("drag-over");
    uploadArrivalImage(event, dropEvent.dataTransfer?.files?.[0]);
  });
  const copy = createNode("span", { className: "image-dropzone-copy" });
  const title = createNode("strong", {
    textContent: translate(imageInfo?.custom ? "Remplacer l’image personnalisée" : "Dépose une image ici"),
  });
  const detail = createNode("span", {
    textContent: translate("ou clique pour parcourir · PNG, JPG, WebP ou GIF · 10 Mo max"),
  });
  copy.append(title, detail);
  zone.append(input, copy);
  parent.append(zone);

  if (imageInfo?.custom) {
    const remove = createNode("button", {
      type: "button",
      className: "button button-quiet",
      textContent: translate("Utiliser la bannière par défaut"),
    });
    remove.addEventListener("click", () => removeArrivalImage(event));
    parent.append(remove);
  }
}

export function renderArrivalForm() {
  for (const [key, title] of [["arrivee", "Arrivée"], ["depart", "Départ"]]) {
    const data = state.draft[key];
    const body = section(categoryContent, title);
    body.classList.add("arrival-section-body");
    const options = createNode("div", { className: "arrival-options" });
    const optionsContent = createNode("div", { className: "arrival-options-inner" });
    options.append(optionsContent);
    const setOptionsEnabled = (enabled) => {
      options.classList.toggle("is-collapsed", !enabled);
      options.inert = !enabled;
      options.setAttribute("aria-hidden", String(!enabled));
    };
    setOptionsEnabled(Boolean(data.actif));
    toggle(body, "Activer le message", "Envoie un message lorsque cet événement se produit.", data.actif,
      (value) => {
        setDraftValue([key, "actif"], value);
        setOptionsEnabled(value);
      });
    body.append(options);
    field(optionsContent, "Salon", data.salon_id, {
      items: channelChoices(),
      customKind: "text-channel",
      allowEmpty: true,
      clearLabel: "Aucun salon",
      onChange: (value) => setDraftValue([key, "salon_id"], value),
    });
    const messageInput = field(optionsContent, "Message", data.message, {
      multiline: true,
      maxLength: 2000,
      characterCount: true,
      help: "Tape { pour parcourir les variables. Utilise ↑/↓ puis Tab ou Entrée pour insérer.",
      onChange: (value) => {
        setDraftValue([key, "message"], value);
        setDraftValue([key, "message_personnalise"], true);
        updatePreview(data);
      },
    });
    const row = createNode("div", { className: "field-row" });
    optionsContent.append(row);
    toggle(optionsContent, "Ne pas mettre d’image", "Le message est envoyé sans bannière.", !Boolean(data.image),
      (value) => {
        setDraftValue([key, "image"], !value);
        updatePreview(data);
      });
    const canEditImage = Boolean(state.server.categories.premium.editor);
    const colorChoices = [
      { value: "gris", label: "Gris" },
      { value: "vert", label: "Vert" },
      { value: "rouge", label: "Rouge" },
      { value: "argent", label: "Argent", premium: true },
      { value: "violet", label: "Violet", premium: true },
      { value: "orange", label: "Orange", premium: true },
      { value: "bleu", label: "Bleu", premium: true },
    ].filter((choice) => canEditImage || !choice.premium || choice.value === data.couleur);
    field(row, "Couleur de la bannière", data.couleur || "gris", {
      choices: colorChoices,
      includeEmpty: false,
      onChange: (value) => {
        setDraftValue([key, "couleur"], value);
        updatePreview(data);
      },
    });
    const imageHelp = createNode("p", {
      className: "field-help",
      textContent: translate(canEditImage
      ? "Bannière générée automatiquement (avatar + nom du serveur). Couleurs supplémentaires réservées au Premium."
      : "Bannière générée automatiquement avec l’avatar du membre. Couleurs : gris, vert, rouge."),
    });
    optionsContent.append(imageHelp);
    addArrivalImageDropzone(optionsContent, key, canEditImage);
    const updatePreview = createArrivalPreview(optionsContent, key);
    attachPlaceholderAutocomplete(messageInput, () => updatePreview(data));
    updatePreview(data);
  }
}
