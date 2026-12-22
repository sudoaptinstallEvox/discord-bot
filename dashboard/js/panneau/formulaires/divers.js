// By j6hf - divers.js
// Pas de betises avec mon bot

import { choices, field, section } from "../champs/base.js";
import { renderSystemField } from "../champs/schema.js";
import { setDraftValue } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { categoryContent } from "../noyau/page.js";

export function renderSystemsForm() {
  const data = state.draft;
  for (const module of state.server.systems_schema || []) {
    const body = section(categoryContent, module.label, module.description);
    for (const spec of module.fields) {
      renderSystemField(body, module.id, spec, data[module.id] || {});
    }
  }
}

export function renderManagementForm() {
  const data = state.draft;
  const body = section(categoryContent, "Langue du serveur", "La langue sera appliquée aux réponses de MonBot.");
  field(body, "Langue", data.language, {
    choices: choices(state.server.options.languages, (item) => item.name),
    includeEmpty: false,
    onChange: (value) => setDraftValue(["language"], value),
  });
}
