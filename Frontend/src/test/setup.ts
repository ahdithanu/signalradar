import "@testing-library/jest-dom";

// ── localStorage ──────────────────────────────────────────────────────────────
// Node 25+ ships its own `localStorage` global, which is undefined unless Node
// is started with --localstorage-file and which shadows the one jsdom provides.
// Point the global back at jsdom's implementation so tests behave the same on
// every Node version.
if (typeof globalThis.localStorage?.clear !== "function") {
  const jsdomWindow = (globalThis as { jsdom?: { window: Window } }).jsdom?.window;
  if (jsdomWindow) {
    Object.defineProperty(globalThis, "localStorage", {
      value: jsdomWindow.localStorage,
      configurable: true,
      writable: true,
    });
  }
}

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => {},
  }),
});

// ── Suppress console.warn/error in tests unless DEBUG_TESTS is set ───────────
if (!process.env.DEBUG_TESTS) {
  const noop = () => {};
  vi.spyOn(console, "warn").mockImplementation(noop);
  vi.spyOn(console, "error").mockImplementation(noop);
}
