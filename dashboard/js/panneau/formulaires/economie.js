// By j6hf - economie.js
// Pas de betises avec mon bot

import { field, numericField, roleChoices, section, toggle } from "../champs/base.js";
import { emojiField } from "../champs/emojis.js";
import { renderForm } from "./index.js";
import { setDraftValue, updateSaveBar } from "../noyau/brouillon.js";
import { state } from "../noyau/etat.js";
import { createNode, translate } from "../noyau/outils.js";
import { categoryContent } from "../noyau/page.js";

export function renderEconomyForm() {
  const data = state.draft;
  const body = section(
    categoryContent,
    "Économie du serveur",
    "Règle les gains et les délais tout en gardant les soldes et inventaires existants.",
  );
  toggle(body, "Activer l’économie", "Rend les commandes économiques accessibles aux membres.", data.active,
    (value) => setDraftValue(["active"], value));
  const daily = createNode("div", { className: "field-row" });
  numericField(daily, "Gain quotidien minimum", data.daily_min, 1, 1000000,
    (value) => setDraftValue(["daily_min"], value));
  numericField(daily, "Gain quotidien maximum", data.daily_max, 1, 1000000,
    (value) => setDraftValue(["daily_max"], value));
  body.append(daily);
  const work = createNode("div", { className: "field-row" });
  numericField(work, "Gain du travail minimum", data.work_min, 1, 1000000,
    (value) => setDraftValue(["work_min"], value));
  numericField(work, "Gain du travail maximum", data.work_max, 1, 1000000,
    (value) => setDraftValue(["work_max"], value));
  body.append(work);
  const cooldowns = createNode("div", { className: "field-row" });
  numericField(cooldowns, "Délai quotidien (heures)", data.daily_cooldown_hours, 1, 168,
    (value) => setDraftValue(["daily_cooldown_hours"], value));
  numericField(cooldowns, "Délai de travail (minutes)", data.work_cooldown_minutes, 5, 1440,
    (value) => setDraftValue(["work_cooldown_minutes"], value));
  body.append(cooldowns);
  const commands = createNode("p", {
    className: "feature-summary",
    textContent: "/economie solde · quotidien · travail · transferer · boutique · acheter · equiper · classement",
  });
  body.append(commands);
  const note = createNode("p", {
    className: "field-help",
    textContent: translate("Désactiver le système bloque ses commandes, mais conserve les soldes et les inventaires."),
  });
  body.append(note);
  renderShopEditor(categoryContent, "economy");
}

function renderShopEditor(parent, categoryId) {
  const data = state.draft;
  const body = section(
    parent,
    "Magasin du serveur",
    "Configure les articles, leurs prix, leur stock et la récompense donnée à l’achat avec /magasin.",
  );
  const articles = data.articles || (data.articles = []);
  const count = createNode("p", {
    className: "field-help",
    textContent: translate("Articles configurés : {count}/25")
    .replace("{count}", String(articles.length)),
  });
  body.append(count);
  for (let index = 0; index < articles.length; index += 1) {
    const article = articles[index];
    const card = createNode("div", { className: "reason-card" });
    const head = createNode("div", { className: "reason-heading" });
    const heading = createNode("div", { className: "shop-item-heading" });
    const title = createNode("span");
    const stateLabel = createNode("small", {
      className: `reason-state${article.stock_infini || article.stock > 0 ? " active" : ""}`,
    });
    const refreshHeading = () => {
      const emoji = article.emoji ? `${article.emoji} ` : "";
      const nom = article.nom || translate("Nouvel article {number}")
        .replace("{number}", String(index + 1));
      title.textContent = `${emoji}${nom}`;
      stateLabel.textContent = translate("{count} pièces").replace("{count}", String(article.prix ?? 0));
    };
    refreshHeading();
    heading.append(title, stateLabel);
    const remove = createNode("button", {
      type: "button",
      className: "button button-small button-danger",
      textContent: translate("Supprimer"),
    });
    remove.addEventListener("click", () => {
      articles.splice(index, 1);
      renderForm(categoryId);
      updateSaveBar();
    });
    head.append(heading, remove);
    const cardBody = createNode("div", { className: "reason-card-body" });
    const identityRow = createNode("div", { className: "field-row" });
    emojiField(identityRow, "Émoji de l’article", article.emoji || "", (value) => {
      setDraftValue(["articles", index, "emoji"], value);
      article.emoji = value;
      refreshHeading();
    });
    field(identityRow, "Nom de l’article", article.nom || "", {
      maxLength: 80,
      onChange: (value) => {
        setDraftValue(["articles", index, "nom"], value);
        article.nom = value;
        refreshHeading();
      },
    });
    cardBody.append(identityRow);
    field(cardBody, "Description", article.description || "", {
      multiline: true,
      maxLength: 250,
      onChange: (value) => setDraftValue(["articles", index, "description"], value),
    });
    const priceRow = createNode("div", { className: "field-row" });
    cardBody.append(priceRow);
    numericField(priceRow, "Prix (pièces)", article.prix ?? 100, 1, 1000000000, (value) => {
      setDraftValue(["articles", index, "prix"], value);
      article.prix = value;
      refreshHeading();
    });
    if (!article.stock_infini) {
      numericField(priceRow, "Stock (1 à 99)", article.stock ?? 10, 1, 99, (value) => {
        setDraftValue(["articles", index, "stock"], value);
        article.stock = value;
      });
    }
    toggle(cardBody, "Stock infini", "L’article peut être acheté sans limite.", Boolean(article.stock_infini),
      (value) => {
        setDraftValue(["articles", index, "stock_infini"], value);
        article.stock_infini = value;
        if (!value && (!article.stock || article.stock < 1)) {
          setDraftValue(["articles", index, "stock"], 1);
          article.stock = 1;
        }
        renderForm(categoryId);
      });
    const rewardRow = createNode("div", { className: "field-row" });
    cardBody.append(rewardRow);
    field(rewardRow, "Type de récompense", article.recompense || "xp", {
      choices: [
        { value: "xp", label: "XP" },
        { value: "pieces", label: "Pièces" },
        { value: "role", label: "Rôle" },
      ],
      includeEmpty: false,
      onChange: (value) => {
        setDraftValue(["articles", index, "recompense"], value);
        article.recompense = value;
        if (value === "role") {
          setDraftValue(["articles", index, "valeur"], 0);
          article.valeur = 0;
        } else if (!article.valeur) {
          setDraftValue(["articles", index, "valeur"], 100);
          article.valeur = 100;
        }
        renderForm(categoryId);
      },
    });
    if (article.recompense === "role") {
      field(rewardRow, "Rôle à donner", article.role_id || "", {
        choices: roleChoices(true),
        includeEmpty: true,
        emptyLabel: "Choisir un rôle…",
        onChange: (value) => setDraftValue(["articles", index, "role_id"], value),
      });
    } else {
      numericField(
        rewardRow,
        article.recompense === "pieces" ? "Pièces données" : "XP donnés",
        article.valeur || 100,
        1,
        1000000000,
        (value) => {
          setDraftValue(["articles", index, "valeur"], value);
          article.valeur = value;
        },
      );
    }
    const help = createNode("p", {
      className: "field-help",
      textContent: translate("Un achat donne la récompense une seule fois."),
    });
    cardBody.append(help);
    card.append(head, cardBody);
    body.append(card);
  }
  const add = createNode("button", {
    type: "button",
    className: "button button-small button-add",
    textContent: `＋ ${translate("Ajouter un article")}`,
    disabled: articles.length >= 25,
  });
  add.addEventListener("click", () => {
    articles.push({
      id: "",
      nom: "",
      description: "",
      emoji: "",
      prix: 100,
      stock: 10,
      stock_infini: false,
      recompense: "xp",
      valeur: 100,
      role_id: "",
    });
    renderForm(categoryId);
    updateSaveBar();
  });
  body.append(add);
}
