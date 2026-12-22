// By j6hf - selecteur.js
// Pas de betises avec mon bot

import { getChoiceMessages } from "./base.js";
import { createNode, iconSvg, translate } from "../noyau/outils.js";

let customSelectId = 0;
const openChoiceMenus = new Set();

export function closeChoiceMenus(except) {
  for (const menu of openChoiceMenus) {
    if (menu !== except) menu.close();
  }
}

function addSelectIcon(container, kind, color = "") {
  if (kind === "role") {
    const dot = createNode("span", { className: "role-color-dot" });
    dot.style.backgroundColor = /^#[\da-f]{6}$/i.test(color) ? color : "#737b86";
    container.append(dot);
    return;
  }
  container.append(iconSvg([kind === "voice-channel"
    ? "M4 9v6h4l5 4V5L8 9H4zm13-1a6 6 0 0 1 0 8m2-11a10 10 0 0 1 0 14"
    : "M10 4H4v16h16V8l-4-4h-3M8 10h8M8 14h8M8 18h5"]));
}

export function customChoiceField(parent, labelText, value, options) {
  const choiceMessages = getChoiceMessages(labelText, options);
  const wrapper = createNode("div", { className: "field" });
  const label = createNode("label", { className: "field-label", textContent: translate(labelText) });
  const container = createNode("div", { className: "select-wrap" });
  const trigger = createNode("button", {
    type: "button",
    id: `custom-select-${++customSelectId}`,
    className: "select-trigger",
    role: "combobox",
    "aria-haspopup": "listbox",
    "aria-expanded": "false",
    "aria-label": translate(labelText),
  });
  trigger.setAttribute("aria-controls", `${trigger.id}-options`);
  label.htmlFor = trigger.id;
  const menu = createNode("div", {
    className: "select-menu select-menu-floating hidden",
    id: `${trigger.id}-options`,
    role: "listbox",
    "aria-multiselectable": String(Boolean(options.multiple)),
  });
  const items = [...(options.items || [])];
  const selected = new Set(
    (options.multiple ? value || [] : [value || ""])
      .map(String)
      .filter(Boolean),
  );
  for (const key of selected) {
    if (!items.some((item) => String(item.value) === key)) {
      items.push({
        value: key,
        label: translate(choiceMessages.unavailable).replace("{id}", key),
        color: "#727b88",
        assignable: false,
        unavailable: true,
      });
    }
  }
  const itemByValue = new Map(items.map((item) => [String(item.value), item]));
  const tags = createNode("div", { className: "select-tags", hidden: !options.multiple });

  const handle = { close: () => closeMenu() };
  const closeMenu = () => {
    container.classList.remove("open");
    menu.classList.add("hidden");
    menu.remove();
    openChoiceMenus.delete(handle);
    trigger.setAttribute("aria-expanded", "false");
    window.removeEventListener("scroll", positionMenu, true);
    window.removeEventListener("resize", positionMenu);
  };
  function positionMenu() {
    if (!trigger.isConnected) {
      closeMenu();
      return;
    }
    const rect = trigger.getBoundingClientRect();
    const gap = 6;
    const margin = 12;
    const width = Math.round(Math.min(Math.max(rect.width, 232), window.innerWidth - margin * 2));
    const spaceBelow = window.innerHeight - rect.bottom - gap - margin;
    const spaceAbove = rect.top - gap - margin;
    menu.style.width = `${width}px`;
    menu.style.maxHeight = `${Math.max(180, Math.min(340, Math.max(spaceBelow, spaceAbove)))}px`;
    const height = menu.offsetHeight;
    const opensUp = spaceBelow < height && spaceAbove > spaceBelow;
    if (opensUp) menu.style.maxHeight = `${Math.max(180, Math.min(340, spaceAbove))}px`;
    const left = Math.round(Math.max(margin, Math.min(rect.left, window.innerWidth - width - margin)));
    const top = opensUp
      ? Math.round(Math.max(margin, rect.top - gap - Math.min(menu.offsetHeight, spaceAbove)))
      : Math.round(Math.min(rect.bottom + gap, window.innerHeight - margin - menu.offsetHeight));
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
  }
  const updateTrigger = () => {
    trigger.replaceChildren();
    const chosen = Array.from(selected, (key) => itemByValue.get(key)).filter(Boolean);
    trigger.classList.toggle("select-trigger-unavailable", chosen.some((item) => item.unavailable));
    if (chosen.length) {
      if (options.multiple) {
        const summary = createNode("span", {
          className: "select-summary",
          textContent: translate("{count} sélection(s)").replace("{count}", String(chosen.length)),
        });
        trigger.append(summary);
        tags.replaceChildren();
        for (const item of chosen) {
          const chip = createNode("span", { className: "select-tag" });
          if (options.customKind === "role") addSelectIcon(chip, "role", item.color);
          const text = createNode("span", {
            className: "select-tag-label",
            textContent: item.label,
          });
          const remove = createNode("button", {
            type: "button",
            className: "select-tag-remove",
            textContent: "×",
            "aria-label": translate("Retirer {name}").replace("{name}", item.label),
          });
          remove.addEventListener("click", () => {
            selected.delete(String(item.value));
            drawOptions();
            updateTrigger();
            options.onChange?.(Array.from(selected));
          });
          chip.append(text, remove);
          tags.append(chip);
        }
      } else {
        addSelectIcon(trigger, options.customKind, chosen[0].color);
        const text = createNode("span", {
          className: "select-trigger-label",
          textContent: chosen[0].label,
        });
        trigger.append(text);
      }
    } else {
      const empty = createNode("span", {
        className: "select-placeholder",
        textContent: translate(choiceMessages.placeholder),
      });
      trigger.append(empty);
      if (options.multiple) tags.replaceChildren();
    }
    const chevron = createNode("span", { className: "select-chevron", "aria-hidden": "true" });
    trigger.append(chevron);
  };

  const list = createNode("div", { className: "select-options" });
  const drawOptions = (query = "") => {
    list.replaceChildren();
    let visibleCount = 0;
    for (const item of items) {
      if (!item.label.toLocaleLowerCase("fr").includes(query)) continue;
      visibleCount += 1;
      const key = String(item.value);
      const isSelected = selected.has(key);
      const unavailable = item.assignable === false && !isSelected;
      const option = createNode("button", {
        type: "button",
        className: "select-option",
        role: "option",
        "aria-selected": String(isSelected),
        disabled: unavailable,
      });
      if (unavailable) option.title = translate("Le rôle est plus haut que celui du bot ou géré par une intégration.");
      addSelectIcon(option, options.customKind, item.color);
      const text = createNode("span", {
        className: "select-option-label",
        textContent: item.label,
      });
      option.append(text);
      if (item.assignable === false) {
        const warning = createNode("span", { className: "role-warning", textContent: "!" });
        const warningLabel = item.unavailable
          ? translate(choiceMessages.unavailable).replace("{id}", key)
          : translate("Le bot ne peut pas attribuer ce rôle");
        warning.setAttribute("aria-label", warningLabel);
        warning.title = item.unavailable
          ? warningLabel
          : translate("Le rôle est plus haut que celui du bot ou géré par une intégration.");
        option.append(warning);
      } else if (isSelected) {
        const check = createNode("span", { className: "select-check", textContent: "✓" });
        option.append(check);
      }
      option.addEventListener("click", () => {
        if (options.multiple) {
          if (isSelected) selected.delete(key);
          else selected.add(key);
          drawOptions(query);
          updateTrigger();
          options.onChange?.(Array.from(selected));
        } else {
          selected.clear();
          selected.add(key);
          updateTrigger();
          options.onChange?.(key);
          closeMenu();
        }
      });
      list.append(option);
    }
    if (!visibleCount) {
      const empty = createNode("span", {
        className: "select-empty",
        textContent: translate("Aucun résultat"),
      });
      list.append(empty);
    }
  };

  if (items.length > 8) {
    const search = createNode("input", {
      type: "search",
      className: "select-filter",
      placeholder: translate("Rechercher…"),
      "aria-label": `${translate("Rechercher dans")} ${translate(labelText)}`,
    });
    search.addEventListener("input", () =>
      drawOptions(search.value.trim().toLocaleLowerCase("fr")),
    );
    menu.append(search);
  }
  if (options.allowEmpty && !options.multiple) {
    const clear = createNode("button", {
      type: "button",
      className: "select-clear",
      textContent: translate(options.clearLabel || "Aucun"),
    });
    clear.addEventListener("click", () => {
      selected.clear();
      updateTrigger();
      options.onChange?.("");
      closeMenu();
    });
    menu.append(clear);
  }
  drawOptions();
  menu.append(list);
  const openMenu = () => {
    closeChoiceMenus(handle);
    container.classList.add("open");
    menu.classList.remove("hidden");
    document.body.append(menu);
    openChoiceMenus.add(handle);
    positionMenu();
    window.addEventListener("scroll", positionMenu, true);
    window.addEventListener("resize", positionMenu);
    trigger.setAttribute("aria-expanded", "true");
    const filter = menu.querySelector(".select-filter");
    if (filter) {
      filter.focus();
    } else {
      const selectedOption = menu.querySelector('.select-option[aria-selected="true"]:not(:disabled)');
      (selectedOption || menu.querySelector(".select-option:not(:disabled)"))?.focus();
    }
  };
  trigger.addEventListener("click", () => {
    if (trigger.getAttribute("aria-expanded") === "true") {
      closeMenu();
    } else {
      openMenu();
    }
  });
  trigger.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      openMenu();
    } else if (event.key === "Escape" && container.classList.contains("open")) {
      closeMenu();
    }
  });
  menu.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeMenu();
      trigger.focus();
      return;
    }
    if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      const availableOptions = Array.from(menu.querySelectorAll(".select-option:not(:disabled)"));
      if (!availableOptions.length) return;
      const index = availableOptions.indexOf(document.activeElement);
      const next = event.key === "Home" ? 0
        : event.key === "End" ? availableOptions.length - 1
          : index < 0
            ? (event.key === "ArrowDown" ? 0 : availableOptions.length - 1)
            : (index + (event.key === "ArrowDown" ? 1 : -1) + availableOptions.length) % availableOptions.length;
      event.preventDefault();
      availableOptions[next].focus();
    }
  });
  updateTrigger();
  container.append(trigger);
  wrapper.append(label, container);
  if (options.multiple) wrapper.append(tags);
  if (options.help) {
    const help = createNode("span", { className: "field-help", textContent: translate(options.help) });
    wrapper.append(help);
  }
  parent.append(wrapper);
  return trigger;
}
