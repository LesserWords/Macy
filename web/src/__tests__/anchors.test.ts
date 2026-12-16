import { describe, expect, it } from "vitest";
import { documentText, findingAnchor, locateAnchor, resolveAnchor } from "../lib/anchors";
import { plainInline } from "../lib/mdparse";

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

describe("anchors on the text the reader sees (M18-06 S2 review)", () => {
  const DOC = "# Guide\n\nSales **doubled** last year, see [the report](https://x.example/r).\n\nStores keep more stock.\nStores keep more stock.";

  it("finds a quote that spans inline markup, written with or without the markup", () => {
    const text = documentText(DOC);
    for (const quote of ["Sales doubled last year, see the report.", "Sales **doubled** last year, see [the report](https://x.example/r)."]) {
      const hit = locateAnchor(DOC, { kind: "quote", text: quote });
      expect(hit && text.slice(hit.start, hit.end)).toBe("Sales doubled last year, see the report.");
    }
  });

  it("finds a quote across two blocks, and the n-th repeat with occurrence", () => {
    const text = documentText(DOC);
    const cross = locateAnchor(DOC, { kind: "quote", text: "the report. Stores keep" });
    expect(cross && text.slice(cross.start, cross.end)).toMatch(/^the report\.\s+Stores keep$/);
    const first = locateAnchor(DOC, { kind: "quote", text: "Stores keep more stock." });
    const second = locateAnchor(DOC, { kind: "quote", text: "Stores keep more stock.", occurrence: 1 });
    expect(second && first && second.start).toBeGreaterThan(first?.end ?? 0);
  });

  it("folds curly quotes, dashes and Unicode forms on both sides", () => {
    const body = "Ele disse “ótimo” — e saiu.";
    expect(resolveAnchor(body, { kind: "quote", text: 'Ele disse "o\u0301timo" - e saiu.' })).toEqual({ start: 0, end: body.length });
  });
});

describe("reader text keeps unmatched Markdown characters (M18-06 S2 re-review)", () => {
  it("styles only matched emphasis, code and links", () => {
    for (const line of ["_private fields are hidden.", "`npm i", "*Note to self", "use my_var_name here", "snake_case_name"]) {
      expect(documentText(line)).toBe(line);
    }
    expect(plainInline("**bold")).toBe("**bold");
    expect(plainInline("a _real_ word and **strong** text")).toBe("a real word and strong text");
  });

  it("reads backslash escapes as the literal character", () => {
    expect(documentText(String.raw`5 \* 3 and \_x\_ stay`)).toBe("5 * 3 and _x_ stay");
  });

  it("keeps quote offsets when stripped markup leaves a combining mark", () => {
    const body = "cafe**\u0301** au lait. Fim da frase.";
    const hit = locateAnchor(body, { kind: "quote", text: "Fim da frase." });
    expect(hit && documentText(body).slice(hit.start, hit.end)).toBe("Fim da frase.");
  });

  it("returns marker ranges in the raw body", () => {
    const body = "Cafe\u0301 com leite.\n\n<!-- macy:image hero-1 -->";
    const hit = locateAnchor(body, { kind: "marker", id: "hero-1" });
    expect(hit && body.slice(hit.start, hit.end)).toBe("<!-- macy:image hero-1 -->");
  });
});
