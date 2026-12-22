// By j6hf - webhooks.js
// Pas de betises avec mon bot

import { channelChoices, field, section } from "../champs/base.js";
import { guildApi } from "../noyau/api.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent, showToast } from "../noyau/page.js";

export function renderMessagesForm() {
  const sender = section(
    categoryContent,
    "Webhook Manager",
    "Envoie un message, un embed et une image dans un salon du serveur avec un webhook.",
  );
  sender.classList.add("webhook-sender");
  const webhookMode = field(sender, "Destination", "channel", {
    includeEmpty: false,
    choices: [
      { value: "channel", label: "Webhook géré par MonBot" },
      { value: "url", label: "URL de webhook Discord" },
    ],
  });
  const channelTarget = createNode("div");
  const urlTarget = createNode("div", { className: "hidden" });
  const webhookChannel = field(channelTarget, "Salon de destination", "", {
    choices: channelChoices(),
  });
  const webhookUrl = field(urlTarget, "URL de webhook", "", {
    type: "password",
    maxLength: 300,
    help: "Utilisée uniquement pour cet envoi et jamais enregistrée.",
  });
  sender.append(channelTarget, urlTarget);
  webhookMode.addEventListener("change", () => {
    channelTarget.classList.toggle("hidden", webhookMode.value !== "channel");
    urlTarget.classList.toggle("hidden", webhookMode.value !== "url");
  });
  const webhookContent = field(sender, "Texte du message", "", {
    multiline: true,
    maxLength: 2000,
  });
  const webhookEmbed = section(sender, "Embed", "Les champs sont facultatifs.");
  const embedRow = createNode("div", { className: "field-row" });
  const webhookTitle = field(embedRow, "Titre", "", { maxLength: 256 });
  const webhookColor = field(embedRow, "Couleur", "#6C5CE7", { type: "color" });
  webhookEmbed.append(embedRow);
  const webhookDescription = field(webhookEmbed, "Description", "", {
    multiline: true,
    maxLength: 4000,
  });
  const webhookFooter = field(webhookEmbed, "Pied de page", "", {
    maxLength: 2048,
  });
  const webhookImage = field(sender, "Image à joindre", "", { type: "file" });
  webhookImage.accept = "image/png,image/jpeg,image/webp,image/gif";
  const imagePreview = createNode("img", {
    className: "webhook-image-preview hidden",
    alt: translate("Aperçu de l’image à joindre"),
  });
  imagePreview.addEventListener("load", () => URL.revokeObjectURL(imagePreview.src));
  sender.append(imagePreview);
  webhookImage.addEventListener("change", () => {
    const file = webhookImage.files[0];
    imagePreview.classList.toggle("hidden", !file);
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      webhookImage.value = "";
      imagePreview.classList.add("hidden");
      showToast("Fichier trop volumineux : 10 Mo maximum.");
      return;
    }
    imagePreview.src = URL.createObjectURL(file);
  });
  const sendWebhook = createNode("button", {
    type: "button",
    className: "button button-primary",
    textContent: translate("Envoyer le webhook"),
  });
  sendWebhook.addEventListener("click", () => sendWebhookMessage({
    button: sendWebhook,
    destination: webhookMode.value,
    channelId: webhookChannel.value,
    webhookUrl: webhookUrl.value,
    content: webhookContent.value,
    title: webhookTitle.value,
    description: webhookDescription.value,
    color: webhookColor.value,
    footer: webhookFooter.value,
    image: webhookImage.files[0],
  }));
  sender.append(sendWebhook);

}

async function sendWebhookMessage(message) {
  if (message.destination === "channel" && !message.channelId) {
    showToast("Choisis un salon de destination.");
    return;
  }
  if (message.destination === "url" && !message.webhookUrl.trim()) {
    showToast("Saisis une URL de webhook Discord.");
    return;
  }
  const form = new FormData();
  form.append("payload", JSON.stringify({
    destination: message.destination,
    channel_id: message.channelId,
    webhook_url: message.webhookUrl,
    content: message.content,
    embed: {
      title: message.title,
      description: message.description,
      color: message.color,
      footer: message.footer,
    },
  }));
  if (message.image) form.append("image", message.image);
  message.button.disabled = true;
  try {
    const result = await guildApi("webhook/send", { method: "POST", body: form });
    if (!result) return;
    showToast("Message envoyé par webhook.");
  } catch (error) {
    showToast(error.message);
  } finally {
    message.button.disabled = false;
  }
}
