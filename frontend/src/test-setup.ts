import "@testing-library/jest-dom/vitest";

// jsdom ne fournit pas ResizeObserver (requis par ResponsiveContainer de Recharts)
class ResizeObserverFactice {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverFactice;
