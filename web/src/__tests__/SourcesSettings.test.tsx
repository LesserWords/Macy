import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { SourcesSettings } from "../pages/settings/SourcesSettings";

const sources = [
  {
    id: "s-1",
    workspace_id: "w-1",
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

describe("Shared sources", () => {
  const shared = { ...sources[0], id: "s-9", workspace_id: null, name: "Pack News" };
  const reasons = {
    "en-US": "Shared sources come with your industry pack. You can switch them on or off for this workspace, but you cannot edit them.",
    "pt-BR": "Fontes compartilhadas vêm com o pacote do seu setor. Você pode ligá-las ou desligá-las neste espaço de trabalho, mas não pode editá-las.",
  };
  const names = { "en-US": "Use Pack News", "pt-BR": "Usar Pack News" };

  afterEach(() => i18n.changeLanguage("en-US"));

  it.each(["en-US", "pt-BR"] as const)("can be switched but not edited, and says why (%s)", async (lang) => {
    await i18n.changeLanguage(lang);
    const onToggle = vi.fn();
    render(<SourcesSettings sources={[...sources, shared]} onSave={vi.fn()} onToggle={onToggle} />);
    const [own, pack] = within(screen.getAllByRole("list")[0]).getAllByRole("listitem");
    expect(within(own).queryAllByRole("button")).toHaveLength(1);
    expect(within(pack).queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryAllByText(reasons[lang])).toHaveLength(1);
    const box = within(pack).getByRole("checkbox", { name: names[lang] });
    expect(box).toHaveAccessibleDescription(reasons[lang]);
    fireEvent.click(box);
    expect(onToggle).toHaveBeenCalledWith("s-9", false);
  });

  it("shows no reason when the workspace has only its own sources", () => {
    render(<SourcesSettings sources={sources} onSave={vi.fn()} onToggle={vi.fn()} />);
    expect(screen.queryByText(reasons["en-US"])).toBeNull();
  });
});

describe("Check all sources (M18-06 S16)", () => {
  it("checks every source and shows a result per source", async () => {
    const onVerify = vi.fn().mockResolvedValue([
      { source_id: "s-1", name: "Example News", status: "ok", dated_records_count: 3, error: null },
      { source_id: "s-2", name: "Old Blog", status: "no_records", dated_records_count: 0, error: null },
      { source_id: "s-3", name: "Paused", status: "disabled", dated_records_count: 0, error: null },
      { source_id: "s-4", name: "Search Only", status: "error", dated_records_count: 0, error: "No news search app is connected" },
    ]);
    render(<SourcesSettings sources={sources} onSave={vi.fn()} onToggle={vi.fn()} onVerify={onVerify} />);
    fireEvent.click(screen.getByRole("button", { name: "Check all" }));
    expect(onVerify).toHaveBeenCalledTimes(1);
    const results = await screen.findByRole("list", { name: "Check results" });
    expect(within(results).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Example News: 3 dated items found",
      "Old Blog: nothing recent found",
      "Paused: switched off, not checked",
      "Search Only: failed: No news search app is connected",
    ]);
  });
});
