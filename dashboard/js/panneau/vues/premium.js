// By j6hf - premium.js
// Pas de betises avec mon bot

import { setPageHeading } from "../noyau/categories.js";
import { state } from "../noyau/etat.js";
import { createNode, currentLanguage, translate } from "../noyau/outils.js";
import { categoryContent, workspaceContent, workspaceEmpty } from "../noyau/page.js";

const premiumFeatures = [
  "feature.server_settings",
  "feature.tickets",
  "feature.custom_commands",
  "feature.statistics",
  "feature.images",
  "feature.backups",
];

const featureItem = (key) => createNode("li", { textContent: translate(key) });

export function renderPremium() {
  const premium = state.server?.categories?.premium;
  if (!premium) return;
  categoryContent.replaceChildren();
  workspaceEmpty.classList.add("hidden");
  workspaceContent.classList.remove("hidden");
  setPageHeading("premium");

  const page = createNode("div", { className: "premium-page" });
  categoryContent.append(page);

  const account = premium.user_active && premium.user_expires_at
    ? translate("premium.expires").replace(
      "{date}",
      new Date(premium.user_expires_at * 1000).toLocaleDateString(currentLanguage() === "en" ? "en-GB" : "fr-FR"),
    )
    : translate("premium.granted");
  const accountState = translate(premium.user_active ? "premium.active" : "premium.no_access");
  page.append(createNode(
    "dl",
    { className: "premium-status" },
    statusRow(translate("premium.account"), accountState, account, premium.user_active),
    statusRow(
      translate("premium.server"),
      translate(serverStateKey(premium)),
      translate(premium.editor ? "premium.editor_detail" : "premium.server_detail"),
      premium.server_active,
    ),
    statusRow(
      translate("premium.slots"),
      `${premium.servers_used} / ${premium.servers_max}`,
      translate("premium.slots_detail"),
      premium.servers_used > 0,
    ),
  ));

  const offer = createNode(
    "section",
    { className: "premium-offer" },
    createNode(
      "p",
      { className: "premium-price" },
      createNode("strong", { textContent: "4,99 €" }),
      createNode("span", { textContent: translate("premium.per_month") }),
    ),
    createNode("p", {
      textContent: translate(premium.user_active ? "premium.existing_detail" : "premium.contact_detail"),
    }),
  );
  offer.append(premium.user_active
    ? createNode("a", {
      className: "button button-primary",
      href: `/${currentLanguage()}/settings#premium`,
      textContent: translate("premium.manage"),
    })
    : contactLink("button button-primary"));
  offer.append(createNode("p", { className: "premium-note", textContent: translate("premium.web_later") }));

  const list = createNode("ul", { className: "premium-list" }, ...(premium.features || []).map(featureItem));
  page.append(createNode(
    "div",
    { className: "premium-columns" },
    offer,
    createNode("section", {}, createNode("h2", { textContent: translate("premium.benefits") }), list),
  ));
}

function serverStateKey(premium) {
  if (premium.editor) return "premium.linked";
  if (premium.server_active) return "premium.other_editor";
  return premium.user_active ? "premium.link_server" : "premium.no_server";
}

function statusRow(name, status, detail, active) {
  return createNode(
    "div",
    {},
    createNode("dt", { textContent: name }),
    createNode(
      "dd",
      {},
      createNode("strong", { className: active ? "is-active" : "", textContent: status }),
      createNode("span", { textContent: detail }),
    ),
  );
}

function contactLink(className) {
  return createNode("a", {
    className,
    href: "https://discord.gg/ton-serveur",
    target: "_blank",
    rel: "noopener noreferrer",
    textContent: translate("premium.contact"),
  });
}

export function renderPublicPremium() {
  document.querySelector("#premium-public-description").textContent = translate("page.premium");
  document.querySelector("#premium-public-actions").replaceChildren(
    contactLink("button button-primary button-large"),
  );
  document.querySelector("#premium-public-benefits").replaceChildren(
    ...premiumFeatures.map(featureItem),
  );
}
