import "@testing-library/jest-dom/vitest";
import { afterEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";

// jsdom ne implementira reprodukciju zvuka
Object.defineProperty(window.HTMLMediaElement.prototype, "play", {
  configurable: true,
  value: vi.fn(() => Promise.resolve()),
});
Object.defineProperty(window.HTMLMediaElement.prototype, "pause", { configurable: true, value: vi.fn() });
Object.defineProperty(window.HTMLMediaElement.prototype, "load", { configurable: true, value: vi.fn() });

afterEach(() => {
  cleanup();
  localStorage.clear();
});
