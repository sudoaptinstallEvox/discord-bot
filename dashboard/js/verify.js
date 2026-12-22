// By j6hf - verify.js
// Pas de betises avec mon bot

(() => {
  const translate = window.SiteI18n.translate;
  const params = new URLSearchParams(location.search);
  const ids = { t: params.get("t"), u: params.get("u"), k: params.get("k") };
  const form = document.querySelector("#captcha-form");
  const canvas = document.querySelector("#captcha-canvas");
  const answer = document.querySelector("#captcha-answer");
  const consent = document.querySelector("#captcha-consent");
  const refresh = document.querySelector("#captcha-refresh");
  const refreshStatus = document.querySelector("#captcha-refresh-status");
  const submit = document.querySelector("#captcha-submit");
  const status = document.querySelector("#captcha-status");
  let blocked = false;
  let challengeAvailable = false;
  let cooldownTimer;

  function showStatus(message, kind = "") {
    status.textContent = message;
    status.dataset.kind = kind;
  }

  async function responseData(response) {
    if ((response.headers.get("content-type") || "").includes("application/json")) {
      return response.json();
    }
    return { error: (await response.text()).trim() };
  }

  function setRefreshCooldown(seconds) {
    clearInterval(cooldownTimer);
    const expiresAt = Date.now() + Math.max(0, Number(seconds)) * 1000;
    let displayedMinutes = -1;
    refresh.disabled = true;
    const update = () => {
      const remaining = Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000));
      if (!remaining) {
        clearInterval(cooldownTimer);
        refresh.disabled = false;
        refreshStatus.textContent = translate("verify.cooldown_over");
        return;
      }
      const minutes = Math.ceil(remaining / 60);
      if (minutes !== displayedMinutes) {
        displayedMinutes = minutes;
        refreshStatus.textContent = minutes === 1
          ? translate("verify.cooldown_minute")
          : translate("verify.cooldown_minutes").replace("{count}", minutes);
      }
    };
    update();
    cooldownTimer = setInterval(update, 1000);
  }

  function updateRefresh(data) {
    const retryAfter = Number(data.retry_after || 0);
    if (retryAfter > 0) {
      setRefreshCooldown(retryAfter);
      return;
    }
    clearInterval(cooldownTimer);
    refresh.disabled = false;
    const remaining = Number(data.refreshes_remaining);
    refreshStatus.textContent = remaining === 1
      ? translate("verify.remaining_one")
      : remaining > 1
        ? translate("verify.remaining").replace("{count}", remaining)
        : "";
  }

  async function drawChallenge(source) {
    if (typeof source !== "string" || !source.startsWith("data:image/png;base64,")) {
      throw new Error(translate("verify.image_invalid"));
    }
    const image = new Image();
    await new Promise((resolve, reject) => {
      image.onload = resolve;
      image.onerror = () => reject(new Error(translate("verify.image_failed")));
      image.src = source;
    });
    const context = canvas.getContext("2d");
    if (!context) throw new Error(translate("verify.canvas_failed"));
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    context.drawImage(image, 0, 0);
  }

  async function loadChallenge(regenerate = false) {
    if (blocked) return;
    submit.disabled = true;
    refresh.disabled = true;
    try {
      const query = new URLSearchParams(ids);
      if (regenerate) query.set("refresh", "1");
      const response = await fetch(`/api/verify/challenge?${query}`, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
        cache: "no-store",
      });
      const data = await responseData(response);
      if (!response.ok) {
        const retryAfter = Number(data.retry_after || 0);
        if (response.status === 429 && retryAfter > 0) {
          setRefreshCooldown(retryAfter);
          showStatus((data.error && translate(data.error)) || translate("verify.later"), "error");
          submit.disabled = !challengeAvailable;
          return;
        }
        throw new Error((data.error && translate(data.error)) || translate("verify.link_invalid"));
      }
      if (data.verified) {
        challengeAvailable = false;
        form.classList.add("hidden");
        showStatus(translate("verify.already"), "success");
        return;
      }
      await drawChallenge(data.image);
      challengeAvailable = true;
      answer.value = "";
      submit.disabled = false;
      showStatus("");
      updateRefresh(data);
    } catch (error) {
      if (!regenerate) form.classList.add("hidden");
      showStatus(error.message, "error");
      refresh.disabled = false;
      submit.disabled = !challengeAvailable;
    }
  }

  refresh.addEventListener("click", () => loadChallenge(true));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (blocked || !challengeAvailable || !form.reportValidity()) return;
    submit.disabled = true;
    showStatus(translate("verify.pending"));
    try {
      const response = await fetch("/api/verify/complete", {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({
          ...ids,
          answer: answer.value,
          consent: consent.checked,
        }),
      });
      const data = await responseData(response);
      if (!response.ok) {
        if (response.status === 409 || response.status === 429) {
          blocked = true;
          challengeAvailable = false;
          form.classList.add("hidden");
          showStatus((data.error && translate(data.error)) || translate("verify.manual"), "error");
          return;
        }
        if (response.status === 410) {
          challengeAvailable = false;
          await loadChallenge();
          return;
        }
        if (response.status === 400) {
          answer.value = "";
          answer.focus();
          showStatus((data.error && translate(data.error)) || translate("verify.mismatch"), "error");
          return;
        }
        throw new Error((data.error && translate(data.error)) || translate("verify.failed"));
      }
      challengeAvailable = false;
      form.classList.add("hidden");
      showStatus(translate("verify.success"), "success");
    } catch (error) {
      showStatus(error.message, "error");
    } finally {
      if (!blocked && challengeAvailable) submit.disabled = false;
    }
  });

  loadChallenge();
})();
