// Speicher-Schicht: kapselt chrome.storage.local (bewusst NICHT sync, damit
// Schlüssel nie zu Google wandern). Für Tests gibt es einen Speicher im
// Arbeitsspeicher mit derselben Schnittstelle {get(key), set(key, value)}.

export function createChromeStorage(chromeApi = globalThis.chrome) {
  const area = chromeApi?.storage?.local;
  if (!area) throw new Error("chrome.storage.local nicht verfügbar");
  return {
    async get(key) {
      const result = await area.get(key);
      return result?.[key];
    },
    async set(key, value) {
      await area.set({ [key]: value });
    },
  };
}

export function createMemoryStorage() {
  const data = new Map();
  return {
    async get(key) {
      return data.has(key) ? structuredClone(data.get(key)) : undefined;
    },
    async set(key, value) {
      data.set(key, structuredClone(value));
    },
  };
}
