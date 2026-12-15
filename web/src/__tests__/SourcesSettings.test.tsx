import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { SourcesSettings } from "../pages/settings/SourcesSettings";

const sources = [
  {
    id: "s-1",
    name: "Example News",
    domain: "news.example.com",
    url: "https://news.example.com/",
    fetch_mode: "feed",
    feed_url: null,
    tier: 1,
    role: "news",
    locales: ["en-US"],
    topics: [],
    enabled: true,
  },
];

describe("Required source fields (M18-04 Y6)", () => {
  it("marks name and address as required and shows errors next to them", () => {
    const onSave = vi.fn();
    render(<SourcesSettings sources={[]} onSave={onSave} onToggle={vi.fn()} />);
    const name = screen.getByLabelText("Source name");
    const url = screen.getByLabelText("Address");
    expect(name).toBeRequired();
    expect(url).toBeRequired();
    fireEvent.change(url, { target: { value: "not a link" } });
    fireEvent.click(screen.getByRole("button", { name: "Save source" }));
    expect(onSave).not.toHaveBeenCalled();
    expect(name).toHaveAttribute("aria-invalid", "true");
    expect(name).toHaveAccessibleDescription("Enter a name.");
    expect(url).toHaveAccessibleDescription("Enter an address that starts with http:// or https://.");
  });
});

describe("Trusted Sources settings", () => {
  it("lists sources and toggles one off", () => {
    const onToggle = vi.fn();
    render(<SourcesSettings sources={sources} onSave={vi.fn()} onToggle={onToggle} />);
    const list = screen.getByRole("list", { name: "Trusted sources" });
    expect(list).toHaveTextContent("news.example.com");
    fireEvent.click(within(list).getByRole("checkbox", { name: "Use Example News" }));
    expect(onToggle).toHaveBeenCalledWith("s-1", false);
  });

  it("adds a source with the domain taken from the address", () => {
    const onSave = vi.fn();
    render(<SourcesSettings sources={[]} onSave={onSave} onToggle={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Source name"), { target: { value: "Data Hub" } });
    fireEvent.change(screen.getByLabelText("Address"), { target: { value: "https://data.example.org/stats" } });
    fireEvent.change(screen.getByLabelText("Source role"), { target: { value: "data" } });
    fireEvent.click(screen.getByRole("button", { name: "Save source" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Data Hub",
        url: "https://data.example.org/stats",
        domain: "data.example.org",
        fetch_mode: "feed",
        role: "data",
        tier: 1,
        locales: ["en-US"],
      }),
    );
  });

  it("edits an existing source", () => {
    const onSave = vi.fn();
    render(<SourcesSettings sources={sources} onSave={onSave} onToggle={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit Example News" }));
    expect(screen.getByLabelText("Source name")).toHaveValue("Example News");
    fireEvent.change(screen.getByLabelText("Source name"), { target: { value: "Example Daily" } });
    fireEvent.click(screen.getByRole("button", { name: "Save source" }));
    expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ source_id: "s-1", name: "Example Daily" }));
  });
});
