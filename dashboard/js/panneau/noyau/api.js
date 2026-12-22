// By j6hf - api.js
// Pas de betises avec mon bot

import { state } from "./etat.js";
import { unauthenticated } from "../vues/accueil.js";

export async function api(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.body && !(options.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(options.headers || {}),
    },
  });
  if (response.status === 401) {
    unauthenticated();
    return null;
  }
  const body = await response.text();
  let result = {};
  try {
    result = body ? JSON.parse(body) : {};
  } catch {
    result = { error: body };
  }
  if (!response.ok) throw new Error(result.error || "Une erreur est survenue.");
  return result;
}

export async function guildApi(path, options = {}) {
  const method = options.method || "GET";
  const result = await api(`/api/guilds/${encodeURIComponent(state.activeGuild)}/${path}`, {
    ...options,
    method,
    headers: method === "GET" ? {} : { "X-CSRF-Token": state.csrf },
  });
  if (result?.csrf) state.csrf = result.csrf;
  return result;
}

export function iconUrl(guild) {
  if (!guild.icon) return "";
  const extension = guild.icon.startsWith("a_") ? "gif" : "png";
  return `https://cdn.discordapp.com/icons/${encodeURIComponent(guild.id)}/${encodeURIComponent(guild.icon)}.${extension}?size=96`;
}

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

export async function sendGuildImage(path, file) {
  if (file.size > MAX_IMAGE_BYTES) throw new Error("Fichier trop volumineux : 10 Mo maximum.");
  const body = new FormData();
  body.append("image", file);
  return guildApi(path, { method: "POST", body });
}
