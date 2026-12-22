// By j6hf - vitrine.js
// Pas de betises avec mon bot

import { createNode, translate } from "../noyau/outils.js";

function setOpen(fold, open) {
  fold.classList.toggle("open", open);
  fold.querySelector("button").setAttribute("aria-expanded", String(open));
}

function connectFolds(container, { keepOne = false, onOpen } = {}) {
  const folds = [...container.querySelectorAll(".fold")];
  for (const fold of folds) {
    fold.querySelector("button").addEventListener("click", () => {
      const open = !fold.classList.contains("open");
      if (!open && keepOne) return;
      for (const other of folds) setOpen(other, other === fold && open);
      if (open) onOpen?.(fold);
    });
  }
}

function showPreview(name) {
  const text = (part) => translate(`home.preview.${name}.${part}`);
  const labels = text("buttons").split("|").filter((label) => label !== "-");
  document.querySelector("#preview-channel").textContent = text("channel");
  document.querySelector("#preview-title").textContent = text("title");
  document.querySelector("#preview-text").textContent = text("text");
  document.querySelector("#preview-buttons").replaceChildren(
    ...labels.map((label) => createNode("span", { textContent: label })),
  );
  const message = document.querySelector("#preview-message");
  message.classList.remove("entering");
  void message.offsetWidth;
  message.classList.add("entering");
}

export function initShowcase() {
  const modules = document.querySelector("#module-folds");
  connectFolds(modules, { keepOne: true, onOpen: (fold) => showPreview(fold.dataset.preview) });
  connectFolds(document.querySelector("#faq-folds"));
  showPreview(modules.querySelector(".fold.open").dataset.preview);
}
