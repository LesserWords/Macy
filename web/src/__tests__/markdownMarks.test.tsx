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

describe("Markdown passage marks inside links", () => {
  it("puts the label after a link the passage ends in, never inside it", () => {
    const { container } = render(
      <Markdown
        source={"Read [the full report](https://x.example/r) today."}
        marks={[{ id: "passage-1", anchor: { kind: "quote", text: "Read the full report" }, className: "cite", label: <a href="#finding-1">A</a> }]}
      />,
    );
    expect(container.querySelector("a a")).toBeNull();
    expect(screen.getByRole("link", { name: "the full report" })).toHaveAttribute("href", "https://x.example/r");
    expect(screen.getByRole("link", { name: "A" }).closest("a[href^='https']")).toBeNull();
  });
});

describe("Markdown reading view keeps every character", () => {
  it("renders an unmatched underscore, backtick or star as text", () => {
    render(<Markdown source={"_private fields are hidden.\n\n`npm i\n\n*Note to self"} />);
    for (const text of ["_private fields are hidden.", "`npm i", "*Note to self"]) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
  });
});
