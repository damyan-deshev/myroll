import "@testing-library/jest-dom/vitest";

// Node 25 can expose an unusable process-level localStorage in the jsdom realm.
// Keep the browser Storage contract available to UI tests on every supported Node.
if (typeof window.localStorage?.setItem !== "function") {
  const values = new Map<string, string>();
  const storage: Storage = {
    get length() { return values.size; },
    clear: () => values.clear(),
    getItem: key => values.get(String(key)) ?? null,
    key: index => [...values.keys()][index] ?? null,
    removeItem: key => { values.delete(String(key)); },
    setItem: (key, value) => { values.set(String(key), String(value)); }
  };
  Object.defineProperty(window, "localStorage", { configurable: true, value: storage });
}
