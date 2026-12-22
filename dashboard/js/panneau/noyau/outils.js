// By j6hf - outils.js
// Pas de betises avec mon bot

export const translate = (key) => window.SiteI18n?.translate(key) || key;
export const currentLanguage = () => window.SiteI18n?.language || location.pathname.split("/").filter(Boolean)[0] || "fr";
export const pageName = () => location.pathname.replace(/\/+$/, "").split("/").pop() || "home";

export const viewPath = (view) => {
  const language = currentLanguage();
  if (view === "home") return `/${language}/`;
  if (view === "dashboard") return `/${language}/dash`;
  return `/${language}/${view}`;
};

export const isHomePage = () => {
  const path = location.pathname.replace(/\/+$/, "") || "/";
  return path === "/" || path === "/home" || /^\/(fr|en)(\/home)?$/.test(path);
};

export const isDashboardPage = () => {
  const name = pageName();
  return name === "dash" || name === "dashboard";
};

export function createNode(tag, properties = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(properties)) {
    if (key === "role" || key.includes("-")) node.setAttribute(key, value);
    else node[key] = value;
  }
  node.append(...children);
  return node;
}

export function iconSvg(paths, strokeWidth = "1.8") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", strokeWidth);
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  for (const definition of paths) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", definition);
    svg.append(path);
  }
  return svg;
}

export function httpsMediaUrl(value) {
  const text = String(value || "").trim();
  if (!/^https:\/\//i.test(text)) return "";
  try {
    const parsed = new URL(text);
    return parsed.protocol === "https:" && parsed.hostname ? text : "";
  } catch {
    return "";
  }
}

export function urlHttpsValide(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password;
  } catch {
    return false;
  }
}

export function growTextarea(element) {
  element.style.height = "auto";
  element.style.height = `${Math.max(element.scrollHeight, 44)}px`;
}
