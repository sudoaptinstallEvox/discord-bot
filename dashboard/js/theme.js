// By j6hf - theme.js
// Pas de betises avec mon bot

(() => {
  const defaults = { theme: "system", motion: "full", density: "comfortable", size: "normal" };
  const media = matchMedia("(prefers-color-scheme: dark)");
  let storageOK = window.__siteStorage !== false;
  let probed = window.__siteStorage !== undefined;
  const cache = new Map();
  const disableStorage = () => {
    storageOK = false;
    window.__siteStorage = false;
  };
  const probe = () => {
    if (probed) return storageOK;
    probed = true;
    if (window.self !== window.top) {
      disableStorage();
      return false;
    }
    try {
      localStorage.getItem("monbot-theme");
      storageOK = true;
      window.__siteStorage = true;
    } catch {
      disableStorage();
    }
    return storageOK;
  };
  const read = (name) => {
    const key = `monbot-${name}`;
    if (cache.has(key)) return cache.get(key) || defaults[name];
    if (!storageOK || !probe()) return defaults[name];
    let value = null;
    try {
      value = localStorage.getItem(key);
    } catch {
      disableStorage();
    }
    if (value != null) cache.set(key, value);
    return value || defaults[name];
  };
  const apply = () => {
    const root = document.documentElement;
    const theme = read("theme");
    root.dataset.theme = theme === "system" ? (media.matches ? "dark" : "light") : theme;
    root.dataset.motion = read("motion");
    root.dataset.density = read("density");
    root.dataset.size = read("size");
  };
  window.sitePrefs = {
    get: read,
    set(name, value) {
      const key = `monbot-${name}`;
      cache.set(key, value);
      if (storageOK) {
        try {
          localStorage.setItem(key, value);
        } catch {
          disableStorage();
        }
      }
      apply();
    },
    reset() {
      for (const name of Object.keys(defaults)) {
        const key = `monbot-${name}`;
        cache.delete(key);
        if (!storageOK) continue;
        try {
          localStorage.removeItem(key);
        } catch {
          disableStorage();
        }
      }
      apply();
    },
    storage: {
      getItem(key) {
        if (!storageOK) return null;
        try {
          return localStorage.getItem(key);
        } catch {
          disableStorage();
          return null;
        }
      },
      setItem(key, value) {
        if (!storageOK) return;
        try {
          localStorage.setItem(key, value);
        } catch {
          disableStorage();
        }
      },
      removeItem(key) {
        if (!storageOK) return;
        try {
          localStorage.removeItem(key);
        } catch {
          disableStorage();
        }
      },
    },
  };
  media.addEventListener("change", apply);
  apply();
})();
