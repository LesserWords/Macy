import { describe, expect, it } from "vitest";
import { findingAnchor, resolveAnchor } from "../lib/anchors";

const BODY = "# Guide\n\nOur customers love it.\nPrices rose 8%.\n\n<!-- macy:image chart-1 -->\n\nOur customers love it.";

describe("passage anchors (M18-06 S2, ADR-048)", () => {
  it("resolves a quote to its first occurrence, or the one it names", () => {
    const first = resolveAnchor(BODY, { kind: "quote", text: "Our customers love it." });
    expect(first).toEqual({ start: 9, end: 31 });
    const second = resolveAnchor(BODY, { kind: "quote", text: "Our customers love it.", occurrence: 1 });
    expect(second && BODY.slice(second.start, second.end)).toBe("Our customers love it.");
    expect(second?.start).toBeGreaterThan(first?.start ?? 0);
  });

  it("matches a quote across a line break, as the reader sees one paragraph", () => {
    const hit = resolveAnchor(BODY, { kind: "quote", text: "love it. Prices rose" });
    expect(hit && BODY.slice(hit.start, hit.end)).toBe("love it.\nPrices rose");
  });

  it("resolves an image marker by its id", () => {
    const hit = resolveAnchor(BODY, { kind: "marker", id: "chart-1" });
    expect(hit && BODY.slice(hit.start, hit.end)).toBe("<!-- macy:image chart-1 -->");
    expect(resolveAnchor(BODY, { kind: "marker", id: "chart" })).toBeNull();
  });

  it("resolves a document anchor to the whole text", () => {
    expect(resolveAnchor(BODY, { kind: "document" })).toEqual({ start: 0, end: BODY.length });
  });

  it("returns null when the passage is gone", () => {
    expect(resolveAnchor(BODY, { kind: "quote", text: "Nobody reads this." })).toBeNull();
    expect(resolveAnchor(BODY, { kind: "quote", text: "Our customers love it.", occurrence: 2 })).toBeNull();
    expect(resolveAnchor(BODY, { kind: "quote", text: "  " })).toBeNull();
  });

  it("takes a finding's quote, else the leading quote of its detail, else the whole document", () => {
    expect(findingAnchor({ quote: "Prices rose 8%.", detail: "No source." })).toEqual({ kind: "quote", text: "Prices rose 8%." });
    expect(findingAnchor({ detail: '"Our customers love it." — no evidence backs this' })).toEqual({
      kind: "quote",
      text: "Our customers love it.",
    });
    expect(findingAnchor({ quote: null, detail: "“Prices rose 8%.” has no source" })).toEqual({ kind: "quote", text: "Prices rose 8%." });
    expect(findingAnchor({ quote: "", detail: "The draft is too short." })).toEqual({ kind: "document" });
  });
});
