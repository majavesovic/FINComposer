import { formatBytes, formatDate, formatDuration } from "./format.js";

describe("format", () => {
  it("formatira trajanje", () => {
    expect(formatDuration(65)).toBe("1:05");
    expect(formatDuration(3725)).toBe("1:02:05");
    expect(formatDuration(null)).toBe("--:--");
    expect(formatDuration("abc")).toBe("--:--");
    expect(formatDuration(-3)).toBe("0:00");
  });
  it("formatira velicinu", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(5 * 1024 ** 3)).toBe("5.0 GB");
  });
  it("formatira datum", () => {
    expect(formatDate(null)).toBe("");
    expect(formatDate("nije datum")).toBe("");
    expect(formatDate("2026-01-01T10:00:00Z")).not.toBe("");
  });
});
