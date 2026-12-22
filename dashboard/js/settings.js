// By j6hf - settings.js
// Pas de betises avec mon bot

(() => {
  const i18n = window.SiteI18n;
  const translate = (key) => i18n?.translate(key) || key;
  const language = i18n?.language || "fr";
  const homePath = `/${language}/`;
  const prefs = window.sitePrefs;
  const main = document.querySelector("#settings-main");
  const toast = document.querySelector("#toast");
  const backupsList = document.querySelector("#backups-list");
  const backupsUsage = document.querySelector("#backups-usage");
  const backupsLimit = document.querySelector("#backups-limit");
  const backupDeleteModal = document.querySelector("#backup-delete-modal");
  const backupDeleteId = document.querySelector("#backup-delete-id");
  const backupDeleteConfirm = document.querySelector("#backup-delete-confirm");
  const backupDeleteCancel = document.querySelector("#backup-delete-cancel");
  let csrf = "";
  let toastTimer;
  let pendingBackupDelete = null;
  let backupDeleteReturnFocus = null;

  document.title = `${translate("settings.title")} — MonBot`;

  function showToast(message) {
    toast.textContent = translate(message);
    toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.add("hidden"), 3600);
  }

  function syncControls() {
    for (const group of document.querySelectorAll(".segmented[data-pref]")) {
      for (const input of group.querySelectorAll("input")) {
        input.checked = input.value === prefs.get(group.dataset.pref);
      }
    }
    for (const toggle of document.querySelectorAll(".switch[data-pref]")) {
      toggle.setAttribute("aria-checked", String(prefs.get(toggle.dataset.pref) === toggle.dataset.on));
    }
  }

  for (const group of document.querySelectorAll(".segmented[data-pref]")) {
    group.addEventListener("change", (event) => prefs.set(group.dataset.pref, event.target.value));
  }
  for (const toggle of document.querySelectorAll(".switch[data-pref]")) {
    toggle.addEventListener("click", () => {
      const enabled = toggle.getAttribute("aria-checked") === "true";
      prefs.set(toggle.dataset.pref, enabled ? toggle.dataset.off : toggle.dataset.on);
      syncControls();
    });
  }
  syncControls();

  const languageSelect = document.querySelector("#settings-language");
  languageSelect.value = language;
  languageSelect.addEventListener("change", () => location.assign(`/${languageSelect.value}/settings`));

  document.querySelector("#reset-prefs").addEventListener("click", () => {
    prefs.reset();
    prefs.storage?.removeItem("cookie-notice-seen");
    syncControls();
    showToast("settings.reset.done");
  });

  document.querySelector("#logout-button").addEventListener("click", async () => {
    try {
      await fetch("/api/logout", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRF-Token": csrf },
      });
    } finally {
      location.assign(homePath);
    }
  });

  const deleteStart = document.querySelector("#delete-data-start");
  const deleteConfirm = document.querySelector("#delete-data-confirm");
  const deleteSubmit = document.querySelector("#delete-data-submit");
  const toggleConfirm = (open) => {
    deleteStart.classList.toggle("hidden", open);
    deleteConfirm.classList.toggle("hidden", !open);
  };
  deleteStart.addEventListener("click", () => toggleConfirm(true));
  document.querySelector("#delete-data-cancel").addEventListener("click", () => toggleConfirm(false));
  deleteSubmit.addEventListener("click", async () => {
    deleteSubmit.disabled = true;
    try {
      const response = await fetch("/api/account/data", {
        method: "DELETE",
        credentials: "same-origin",
        headers: { Accept: "application/json", "X-CSRF-Token": csrf },
      });
      const body = await response.json().catch(() => ({}));
      showToast(response.ok ? "settings.delete.done" : body.error || "Une erreur est survenue.");
    } catch {
      showToast("Une erreur est survenue.");
    } finally {
      deleteSubmit.disabled = false;
      toggleConfirm(false);
    }
  });

  function parisDate(timestamp) {
    const date = new Date(Number(timestamp) * 1000);
    try {
      return new Intl.DateTimeFormat(language === "en" ? "en-GB" : "fr-FR", {
        timeZone: "Europe/Paris",
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }).format(date);
    } catch {
      return date.toLocaleString();
    }
  }

  function svgIcon(paths) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    for (const pathData of paths) {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", pathData);
      svg.append(path);
    }
    return svg;
  }

  async function copyText(text) {
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch {}
    }
    const area = document.createElement("textarea");
    area.value = text;
    area.className = "clipboard-helper";
    area.setAttribute("readonly", "");
    document.body.append(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {}
    area.remove();
    return ok;
  }

  function openBackupDeleteModal(backup) {
    pendingBackupDelete = backup;
    backupDeleteId.textContent = backup.id;
    backupDeleteReturnFocus = document.activeElement;
    backupDeleteModal.classList.remove("hidden");
    backupDeleteCancel.focus();
  }

  function closeBackupDeleteModal() {
    pendingBackupDelete = null;
    backupDeleteModal.classList.add("hidden");
    if (backupDeleteReturnFocus?.isConnected) backupDeleteReturnFocus.focus();
    backupDeleteReturnFocus = null;
  }

  function createBackupCard(backup) {
    const server = backup.server || {};
    const card = document.createElement("article");
    card.className = "backup-card";
    const mark = document.createElement("span");
    mark.className = "backup-server-icon";
    mark.setAttribute("aria-hidden", "true");
    mark.title = server.name || "";
    if (server.icon_url) {
      const image = document.createElement("img");
      image.src = server.icon_url;
      image.alt = "";
      mark.append(image);
    } else {
      mark.textContent = (server.name || "S").slice(0, 1).toUpperCase();
    }
    const copy = document.createElement("div");
    copy.className = "backup-copy";
    const idRow = document.createElement("div");
    idRow.className = "backup-id-row";
    const code = document.createElement("code");
    code.className = "backup-id";
    code.textContent = backup.id;
    const copyButton = document.createElement("button");
    copyButton.type = "button";
    copyButton.className = "backup-icon-button";
    copyButton.title = translate("backups.copy");
    copyButton.setAttribute("aria-label", translate("backups.copy"));
    copyButton.append(svgIcon([
      "M9 9h10v10H9z",
      "M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1",
    ]));
    copyButton.addEventListener("click", async () => {
      const done = await copyText(backup.id);
      showToast(done ? "backups.copied" : "backups.copy_failed");
    });
    idRow.append(code, copyButton);
    const date = document.createElement("span");
    date.className = "backup-date";
    date.textContent = parisDate(backup.created_at);
    copy.append(idRow, date);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "backup-icon-button backup-delete";
    remove.title = translate("backups.delete");
    remove.setAttribute("aria-label", translate("backups.delete"));
    remove.append(svgIcon([
      "M4 7h16",
      "M9 7V4h6v3",
      "M6 7l1 13h10l1-13",
      "M10 11v5",
      "M14 11v5",
    ]));
    remove.addEventListener("click", () => openBackupDeleteModal(backup));
    card.append(mark, copy, remove);
    return card;
  }

  async function loadBackups() {
    try {
      const response = await fetch("/api/backup/v1/user", {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      if (response.status === 401) {
        location.replace(homePath);
        return;
      }
      if (!response.ok) throw new Error();
      const data = await response.json();
      csrf = data.csrf || csrf;
      const backups = Array.isArray(data.backups) ? data.backups : [];
      const max = Number(data.limite) || 3;
      const used = Number.isFinite(Number(data.utilisees)) ? Number(data.utilisees) : backups.length;
      backupsUsage.textContent = translate("backups.usage")
        .replace("{used}", String(used))
        .replace("{max}", String(max));
      const reached = used >= max;
      backupsLimit.textContent = reached
        ? translate("backups.limit_reached").replace("{max}", String(max))
        : "";
      backupsLimit.classList.toggle("hidden", !reached);
      backupsList.replaceChildren();
      if (!backups.length) {
        const empty = document.createElement("p");
        empty.className = "field-help";
        empty.textContent = translate("backups.empty");
        backupsList.append(empty);
        return;
      }
      for (const backup of backups) backupsList.append(createBackupCard(backup));
    } catch {
      backupsList.replaceChildren();
      const error = document.createElement("p");
      error.className = "field-help";
      error.textContent = translate("Une erreur est survenue.");
      backupsList.append(error);
    }
  }

  async function confirmBackupDelete() {
    if (!pendingBackupDelete) return;
    const backup = pendingBackupDelete;
    backupDeleteConfirm.disabled = true;
    try {
      const response = await fetch(`/api/backup/v1/user/${encodeURIComponent(backup.id)}`, {
        method: "DELETE",
        credentials: "same-origin",
        headers: { Accept: "application/json", "X-CSRF-Token": csrf },
      });
      if (response.status === 401) {
        location.replace(homePath);
        return;
      }
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.error || "Une erreur est survenue.");
      csrf = body.csrf || csrf;
      closeBackupDeleteModal();
      showToast("backups.deleted");
      await loadBackups();
    } catch (error) {
      showToast(error.message);
    } finally {
      backupDeleteConfirm.disabled = false;
    }
  }

  backupDeleteCancel.addEventListener("click", closeBackupDeleteModal);
  backupDeleteConfirm.addEventListener("click", confirmBackupDelete);
  backupDeleteModal.addEventListener("click", (event) => {
    if (event.target === backupDeleteModal) closeBackupDeleteModal();
  });
  backupDeleteModal.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeBackupDeleteModal();
    }
  });

  const premiumList = document.querySelector("#premium-servers");
  const premiumUsage = document.querySelector("#premium-usage");
  const premiumModal = document.querySelector("#premium-remove-modal");
  const premiumName = document.querySelector("#premium-remove-name");
  const premiumConfirm = document.querySelector("#premium-remove-confirm");
  const premiumCancel = document.querySelector("#premium-remove-cancel");
  let premiumPending = null;
  let premiumReturnFocus = null;

  function textNode(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text;
    return node;
  }

  function shortDate(timestamp, withTime) {
    return new Date(timestamp * 1000).toLocaleString(language === "en" ? "en-GB" : "fr-FR", {
      day: "numeric",
      month: "long",
      ...(withTime ? { hour: "2-digit", minute: "2-digit" } : { year: "numeric" }),
    });
  }

  function slotRow(mark, title, detail) {
    const row = document.createElement("article");
    row.className = "slot";
    const copy = document.createElement("div");
    copy.className = "slot-copy";
    copy.append(textNode("strong", "", title), textNode("span", "", detail));
    row.append(mark, copy);
    return row;
  }

  function serverSlot(server, now) {
    const mark = textNode("span", "slot-mark", "");
    mark.setAttribute("aria-hidden", "true");
    if (server.icon_url) {
      const image = document.createElement("img");
      image.src = server.icon_url;
      image.alt = "";
      mark.append(image);
    } else {
      mark.textContent = server.name.slice(0, 1).toUpperCase();
    }
    const locked = server.removable_at > now;
    const detail = locked
      ? translate("premium_servers.wait").replace("{date}", shortDate(server.removable_at, true))
      : translate("premium_servers.since").replace("{date}", shortDate(server.activated_at, false));
    const row = slotRow(mark, server.name, detail);
    const remove = textNode("button", "button button-danger button-small", translate("premium_servers.remove"));
    remove.type = "button";
    remove.disabled = locked;
    remove.setAttribute("aria-label", translate("premium_servers.remove_label").replace("{name}", server.name));
    remove.addEventListener("click", () => openPremiumModal(server));
    row.append(remove);
    return row;
  }

  function freeSlot() {
    const mark = textNode("span", "slot-mark", "");
    mark.setAttribute("aria-hidden", "true");
    mark.append(svgIcon(["M12 5v14", "M5 12h14"]));
    const row = slotRow(mark, translate("premium_servers.free"), translate("premium_servers.free_detail"));
    row.classList.add("is-free");
    return row;
  }

  function renderPremium(data) {
    premiumUsage.classList.toggle("hidden", !data.active);
    if (!data.active) {
      const link = textNode("a", "button button-primary", translate("premium_servers.discover"));
      link.href = `/${language}/premium`;
      premiumList.replaceChildren(textNode("p", "field-help", translate("premium_servers.none")), link);
      return;
    }
    premiumUsage.textContent = `${data.servers.length} / ${data.max}`;
    premiumUsage.setAttribute("aria-label", translate("premium_servers.usage")
      .replace("{used}", data.servers.length).replace("{max}", data.max));
    const free = Array.from({ length: Math.max(0, data.max - data.servers.length) }, freeSlot);
    premiumList.replaceChildren(...data.servers.map((server) => serverSlot(server, data.now)), ...free);
  }

  async function premiumRequest(path, options = {}) {
    const response = await fetch(`/api/account/premium${path}`, {
      credentials: "same-origin",
      ...options,
      headers: { Accept: "application/json", ...options.headers },
    });
    if (response.status === 401) {
      location.replace(homePath);
      return null;
    }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || "Une erreur est survenue.");
    csrf = body.csrf || csrf;
    return body;
  }

  async function loadPremium() {
    try {
      const data = await premiumRequest("");
      if (data) renderPremium(data);
    } catch (error) {
      premiumList.replaceChildren(textNode("p", "field-help", translate(error.message)));
    }
  }

  function openPremiumModal(server) {
    premiumPending = server;
    premiumName.textContent = server.name;
    premiumReturnFocus = document.activeElement;
    premiumModal.classList.remove("hidden");
    premiumCancel.focus();
  }

  function closePremiumModal() {
    premiumPending = null;
    premiumModal.classList.add("hidden");
    if (premiumReturnFocus?.isConnected) premiumReturnFocus.focus();
    premiumReturnFocus = null;
  }

  premiumCancel.addEventListener("click", closePremiumModal);
  premiumConfirm.addEventListener("click", async () => {
    if (!premiumPending) return;
    premiumConfirm.disabled = true;
    try {
      const done = await premiumRequest(`/${encodeURIComponent(premiumPending.id)}`, {
        method: "DELETE",
        headers: { "X-CSRF-Token": csrf },
      });
      if (!done) return;
      closePremiumModal();
      showToast("premium_servers.removed");
      await loadPremium();
    } catch (error) {
      showToast(error.message);
    } finally {
      premiumConfirm.disabled = false;
    }
  });
  premiumModal.addEventListener("click", (event) => {
    if (event.target === premiumModal) closePremiumModal();
  });
  premiumModal.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closePremiumModal();
    }
  });

  function fillAccount(data) {
    const user = data.user || {};
    const guilds = data.guilds || [];
    const avatar = data.user_avatar_url || "";
    const name = user.global_name || user.username || "";
    document.querySelector("#account-name").textContent = name;
    document.querySelector("#account-handle").textContent = user.username ? `@${user.username}` : "";
    document.querySelector("#account-id").textContent = user.id || "—";
    document.querySelector("#account-managed").textContent = guilds.length.toLocaleString(language);
    document.querySelector("#account-installed").textContent = guilds.filter((guild) => guild.bot_present).length.toLocaleString(language);
    for (const image of [document.querySelector("#account-avatar"), document.querySelector("#user-avatar")]) {
      if (avatar) image.src = avatar;
      else image.removeAttribute("src");
    }
    document.querySelector("#user-name").textContent = name;
    document.querySelector("#user-profile").classList.remove("hidden");
  }

  async function load() {
    try {
      const response = await fetch("/api/session", {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      if (response.status === 401) {
        location.replace(homePath);
        return;
      }
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (!data.authenticated) {
        location.replace(homePath);
        return;
      }
      csrf = data.csrf || "";
      fillAccount(data);
      main.hidden = false;
      loadBackups();
      loadPremium();
      return;
    } catch {
      showToast("Une erreur est survenue.");
    }
    main.hidden = false;
    loadBackups();
    loadPremium();
  }

  load();
})();
