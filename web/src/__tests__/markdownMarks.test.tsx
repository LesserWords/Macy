import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown } from "../lib/markdown";

describe("Markdown passage marks (M18-06 S2)", () => {
  it("marks the repeat an anchor names with occurrence", () => {
    render(
      <Markdown
        source={"First line.\n\nSame words.\n\nSame words."}
        marks={[{ id: "passage-9", anchor: { kind: "quote", text: "Same words.", occurrence: 1 }, className: "cite", label: "9" }]}
      />,
    );
    const paragraphs = screen.getAllByText(/Same words\./, { selector: "p, mark" });
    expect(document.getElementById("passage-9")?.closest("p")).toBe(screen.getAllByRole("paragraph").at(-1));
    expect(paragraphs.length).toBeGreaterThan(1);
  });
});
