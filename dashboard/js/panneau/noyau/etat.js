// By j6hf - etat.js
// Pas de betises avec mon bot

export const state = {
  csrf: "",
  guilds: [],
  activeGuild: "",
  guildLoadSequence: 0,
  loadingGuild: false,
  category: "overview",
  server: null,
  original: null,
  draft: null,
  pendingNavigation: null,
  saving: false,
  authenticated: false,
  view: "dashboard",
  modalReturnFocus: null,
  emojiCatalog: null,
  emojiCatalogMap: null,
  emojiEntries: null,
  emojiGroups: null,
  embedTabs: {},
  publishingTicketPanel: false,
  customCommandSlot: "",
};

export function clone(value) {
  return JSON.parse(JSON.stringify(value));
}
