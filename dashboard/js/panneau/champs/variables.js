// By j6hf - variables.js
// Pas de betises avec mon bot

import { createNode, translate } from "../noyau/outils.js";

const messageTokens = [
  { value: "{user}", detail: "Mentionne le nouveau membre" },
  { value: "{user.name}", detail: "Nom d’utilisateur" },
  { value: "{user.username}", detail: "Nom d’utilisateur Discord" },
  { value: "{user.mention}", detail: "Mentionne le nouveau membre" },
  { value: "{member}", detail: "Nom affiché du membre" },
  { value: "{member.count}", detail: "Nombre actuel de membres" },
  { value: "{member_count}", detail: "Nombre actuel de membres" },
  { value: "{members}", detail: "Nombre actuel de membres" },
  { value: "{server}", detail: "Nom du serveur" },
  { value: "{server.name}", detail: "Nom du serveur" },
  { value: "{membre}", detail: "Mentionne le nouveau membre" },
  { value: "{pseudo}", detail: "Nom affiché du membre" },
  { value: "{utilisateur}", detail: "Nom Discord complet" },
  { value: "{serveur}", detail: "Nom du serveur" },
  { value: "{nombre_membres}", detail: "Nombre actuel de membres" },
];

export function attachPlaceholderAutocomplete(textarea, onInput) {
  const list = createNode("div", {
    className: "token-suggestions hidden",
    role: "listbox",
    id: `tokens-${Math.random().toString(36).slice(2)}`,
  });
  textarea.setAttribute("aria-autocomplete", "list");
  textarea.setAttribute("aria-controls", list.id);
  textarea.insertAdjacentElement("afterend", list);
  let matches = [];
  let activeIndex = -1;
  let tokenStart = -1;

  const hide = () => {
    list.classList.add("hidden");
    textarea.removeAttribute("aria-activedescendant");
    matches = [];
    activeIndex = -1;
    tokenStart = -1;
  };

  const choose = (token) => {
    if (tokenStart < 0) return;
    const cursor = textarea.selectionStart;
    const before = textarea.value.slice(0, tokenStart);
    const after = textarea.value.slice(cursor);
    const suffix = after.startsWith("}") ? after.slice(1) : after;
    textarea.value = `${before}${token.value}${suffix}`;
    const nextCursor = before.length + token.value.length;
    textarea.setSelectionRange(nextCursor, nextCursor);
    hide();
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
  };

  const draw = () => {
    const cursor = textarea.selectionStart;
    const prefix = textarea.value.slice(0, cursor);
    tokenStart = prefix.lastIndexOf("{");
    if (tokenStart < 0 || prefix.indexOf("}", tokenStart) >= 0) {
      hide();
      return;
    }
    const query = prefix.slice(tokenStart + 1).toLowerCase();
    matches = messageTokens.filter((token) =>
      token.value.slice(1, -1).toLowerCase().startsWith(query),
    ).slice(0, 8);
    if (!matches.length) {
      hide();
      return;
    }
    activeIndex = 0;
    list.replaceChildren();
    matches.forEach((token, index) => {
      const option = createNode("button", {
        type: "button",
        className: `token-option${index === activeIndex ? " active" : ""}`,
        id: `${list.id}-${index}`,
        role: "option",
        "aria-selected": String(index === activeIndex),
      });
      const name = createNode("strong", { textContent: token.value });
      const detail = createNode("span", { textContent: translate(token.detail) });
      option.append(name, detail);
      option.addEventListener("mousedown", (event) => event.preventDefault());
      option.addEventListener("click", () => choose(token));
      list.append(option);
    });
    list.classList.remove("hidden");
    textarea.setAttribute("aria-activedescendant", `${list.id}-${activeIndex}`);
  };

  textarea.addEventListener("input", () => {
    draw();
    onInput();
  });
  textarea.addEventListener("click", draw);
  textarea.addEventListener("keyup", (event) => {
    if (!["ArrowDown", "ArrowUp", "Enter", "Escape", "Tab"].includes(event.key)) {
      draw();
    }
  });
  textarea.addEventListener("keydown", (event) => {
    if (list.classList.contains("hidden")) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const direction = event.key === "ArrowDown" ? 1 : -1;
      activeIndex = (activeIndex + direction + matches.length) % matches.length;
      for (const [index, option] of Array.from(list.children).entries()) {
        option.classList.toggle("active", index === activeIndex);
        option.setAttribute("aria-selected", String(index === activeIndex));
      }
      textarea.setAttribute("aria-activedescendant", `${list.id}-${activeIndex}`);
    } else if (event.key === "Tab" || event.key === "Enter") {
      event.preventDefault();
      choose(matches[activeIndex]);
    } else if (event.key === "Escape") {
      hide();
    }
  });
  textarea.addEventListener("blur", () => setTimeout(hide, 120));
}
