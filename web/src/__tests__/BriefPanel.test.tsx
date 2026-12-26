import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import { BriefPanel, BriefTab, type BriefPanelProps, type BriefPreview, type BriefTabApi } from "../components/BriefPanel";

const ESTIMATED: BriefPreview = {
  estimate: { status: "estimated", cost_usd: "0.040000", calls: 3 },
  budget: { monthly_cap_usd: "20.00", monthly_spend_usd: "8.00", monthly_remaining_usd: "12.00" },
};
const UNKNOWN: BriefPreview = { ...ESTIMATED, estimate: { status: "unknown", cost_usd: null, calls: 0 } };
const DATA = {
  brief: {
    id: "b2",
    version: 2,
    payload: {
      topic: "Stock control for optical shops",
      angle: "ABC curve in practice",
      target_audience: "Shop managers",
      primary_keyword: "optical stock control",
      cta_goal: "Download the checklist",
      outline: ["Overview", "ABC curve", "Weekly routine"],
      research_depth: "deep",
    },
  },
  versions: [
    { id: "b2", version: 2 },
    { id: "b1", version: 1 },
  ],
  draft_id: null,
};

function renderPanel(extra: Partial<BriefPanelProps> = {}, preview: BriefPreview = ESTIMATED) {
  const props: BriefPanelProps = {
    data: DATA,
    onPreview: vi.fn().mockResolvedValue(preview),
    onRun: vi.fn().mockResolvedValue(undefined),
    onWritePreview: vi.fn().mockResolvedValue(preview),
    onWrite: vi.fn().mockResolvedValue(undefined),
    ...extra,
  };
  render(<BriefPanel {...props} />);
  return props;
}

afterEach(cleanup);

describe("BriefPanel", () => {
  it("shows the brief, its version and the outline", () => {
    renderPanel();
    expect(screen.getByRole("heading", { name: "Brief" })).toBeTruthy();
    expect(screen.getByText("Version 2 of 2")).toBeTruthy();
    expect(screen.getByText("Stock control for optical shops")).toBeTruthy();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Overview", "ABC curve", "Weekly routine"]);
  });

  it("lists each keyword with its source and an honest label for the number", () => {
    const keywords = [
      { keyword: "lentes", search_volume: 12400, is_estimate: false, source: "gsc" },
      { keyword: "oculos", search_volume: 150, is_estimate: true, source: "autocomplete" },
      { keyword: "armacao", search_volume: 500, is_estimate: false, source: "dataforseo" },
    ];
    renderPanel({ data: { ...DATA, brief: { ...DATA.brief, keywords } } });
    const table = screen.getByRole("table", { name: "Keywords" });
    const rows = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));
    expect(rows).toEqual([
      ["lentes", "Search Console", "12,400 impressions (28 days)"],
      ["oculos", "Autocomplete", "150 estimate"],
      ["armacao", "DataForSEO", "500 search volume"],
    ]);
    cleanup();
    renderPanel();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("regenerate previews the cost at the chosen depth, then runs it", async () => {
    const props = renderPanel();
    fireEvent.change(screen.getByLabelText("Research depth"), { target: { value: "deep" } });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    expect(await screen.findByText(/about \$0\.04 \(from 3 earlier calls\)/)).toBeTruthy();
    expect(screen.getByText("Search costs are not included in this estimate.")).toBeTruthy();
    expect(props.onPreview).toHaveBeenCalledWith({ kind: "regenerate_brief", research_depth: "deep" });
    expect(props.onRun).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Create new version" }));
    await waitFor(() =>
      expect(props.onRun).toHaveBeenCalledWith({ kind: "regenerate_brief", research_depth: "deep", confirm_unknown_cost: false }),
    );
  });

  it("revise needs notes and sends them", async () => {
    const props = renderPanel();
    const revise = screen.getByRole("button", { name: "Revise" });
    expect((revise as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Write the notes first.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Notes for the revision"), { target: { value: " Cut the history. " } });
    expect((revise as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(revise);
    await screen.findByRole("button", { name: "Create new version" });
    expect(props.onPreview).toHaveBeenCalledWith({ kind: "revise_brief", instructions: "Cut the history." });
    fireEvent.click(screen.getByRole("button", { name: "Create new version" }));
    await waitFor(() =>
      expect(props.onRun).toHaveBeenCalledWith({ kind: "revise_brief", instructions: "Cut the history.", confirm_unknown_cost: false }),
    );
  });

  it("an unknown cost needs the confirm box before it runs", async () => {
    const props = renderPanel({}, UNKNOWN);
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    expect(await screen.findByText(/no earlier calls to estimate from/)).toBeTruthy();
    const run = screen.getByRole("button", { name: "Create new version" }) as HTMLButtonElement;
    expect(run.disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Send without an estimate" }));
    expect(run.disabled).toBe(false);
    fireEvent.click(run);
    await waitFor(() =>
      expect(props.onRun).toHaveBeenCalledWith({ kind: "regenerate_brief", confirm_unknown_cost: true }),
    );
  });

  it("write draft shows the cost first and then writes", async () => {
    const props = renderPanel();
    fireEvent.click(screen.getByRole("button", { name: "Write draft" }));
    expect(await screen.findByText(/about \$0\.04/)).toBeTruthy();
    expect(props.onWrite).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Write now" }));
    await waitFor(() => expect(props.onWrite).toHaveBeenCalledWith(false));
  });

  it("a failed run keeps the preview open and shows the reason", async () => {
    renderPanel({ onRun: vi.fn().mockRejectedValue(new Error("The monthly cap is reached.")) });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    fireEvent.click(await screen.findByRole("button", { name: "Create new version" }));
    expect((await screen.findByRole("alert")).textContent).toContain("The monthly cap is reached.");
    expect(screen.getByRole("button", { name: "Create new version" })).toBeTruthy();
  });

  it("a viewer can read but every control is disabled with its reason on screen", () => {
    renderPanel({ readOnlyReason: "Viewers cannot change the brief." });
    const reason = screen.getByText("Viewers cannot change the brief.");
    for (const name of ["Regenerate", "Revise", "Write draft"]) {
      const button = screen.getByRole("button", { name }) as HTMLButtonElement;
      expect(button.disabled).toBe(true);
      expect(button.getAttribute("aria-describedby")).toContain(reason.id);
    }
    for (const control of [screen.getByLabelText(/depth/i), screen.getByLabelText(/notes/i)]) {
      expect((control as HTMLInputElement).disabled).toBe(true);
    }
    expect(within(screen.getByRole("heading", { name: "Brief" }).parentElement as HTMLElement).getByText("Version 2 of 2")).toBeTruthy();
  });

  it("pt-BR has every brief key en-US has", async () => {
    const en = (await import("../locales/en-US.json")).default as Record<string, Record<string, unknown>>;
    const pt = (await import("../locales/pt-BR.json")).default as Record<string, Record<string, unknown>>;
    const flat = (o: unknown, prefix = ""): string[] =>
      Object.entries(o as Record<string, unknown>).flatMap(([k, v]) =>
        v !== null && typeof v === "object" ? flat(v, `${prefix}${k}.`) : [`${prefix}${k}`],
      );
    expect(flat(en.brief).length).toBeGreaterThan(10);
    expect(flat(pt.brief).sort()).toEqual(flat(en.brief).sort());
  });
});

describe("BriefTab", () => {
  const api = (extra: Partial<BriefTabApi> = {}): BriefTabApi => ({
    load: vi.fn().mockResolvedValue(DATA),
    preview: vi.fn().mockResolvedValue(ESTIMATED),
    run: vi.fn().mockResolvedValue(undefined),
    writePreview: vi.fn().mockResolvedValue(ESTIMATED),
    write: vi.fn().mockResolvedValue(undefined),
    ...extra,
  });

  it("loads the latest brief, runs on its id and loads again for the new version", async () => {
    const calls = api();
    render(<BriefTab api={calls} readOnlyReason={undefined} />);
    expect(screen.getByText("Loading the brief…")).toBeTruthy();
    expect(await screen.findByText("Version 2 of 2")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    fireEvent.click(await screen.findByRole("button", { name: "Create new version" }));
    await waitFor(() => expect(calls.load).toHaveBeenCalledTimes(2));
    expect(calls.run).toHaveBeenCalledWith("b2", { kind: "regenerate_brief", confirm_unknown_cost: false });
    fireEvent.click(screen.getByRole("button", { name: "Write draft" }));
    fireEvent.click(await screen.findByRole("button", { name: "Write now" }));
    await waitFor(() => expect(calls.write).toHaveBeenCalledWith("b2", false));
    expect(calls.writePreview).toHaveBeenCalledWith("b2");
  });

  it("says so when the brief cannot be loaded", async () => {
    render(<BriefTab api={api({ load: vi.fn().mockRejectedValue(new Error("x")) })} />);
    expect((await screen.findByRole("alert")).textContent).toContain("could not be loaded");
  });

  it("shows a preview failure in the panel", async () => {
    render(<BriefTab api={api({ preview: vi.fn().mockRejectedValue("boom") })} />);
    fireEvent.click(await screen.findByRole("button", { name: "Regenerate" }));
    expect((await screen.findByRole("alert")).textContent).toBe("boom");
  });

  const UNKNOWN_FORMAT = {
    ...DATA,
    brief: { ...DATA.brief, payload: { ...DATA.brief.payload, format: "blogg" } },
    format_choices: ["blog", "blog-long", "blog-short"],
  };
  const FORMAT_REASON = "The format “blogg” of this brief is not installed. Choose a format and regenerate the brief.";

  it("offers the installed formats only when the stored one is unknown", () => {
    renderPanel();
    expect(screen.queryByLabelText("Format")).toBeNull();
    cleanup();
    renderPanel({ data: UNKNOWN_FORMAT });
    const select = screen.getByLabelText("Format") as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.textContent)).toEqual(["Choose a format", "Post", "Long post", "Short post"]);
    expect(screen.getByText(FORMAT_REASON)).toBeTruthy();
  });

  it("keeps the actions off until a format is chosen, then regenerates with it", async () => {
    const props = renderPanel({ data: UNKNOWN_FORMAT });
    const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
    fireEvent.change(screen.getByLabelText("Notes for the revision"), { target: { value: "shorter" } });
    for (const name of ["Regenerate", "Revise", "Write draft"]) {
      expect(button(name).disabled).toBe(true);
      const described = button(name).getAttribute("aria-describedby") ?? "";
      expect(document.getElementById(described)?.textContent).toBe(FORMAT_REASON);
    }
    fireEvent.change(screen.getByLabelText("Format"), { target: { value: "blog-short" } });
    expect(button("Write draft").disabled).toBe(true);
    fireEvent.click(button("Regenerate"));
    fireEvent.click(await screen.findByRole("button", { name: "Create new version" }));
    await waitFor(() =>
      expect(props.onRun).toHaveBeenCalledWith({ kind: "regenerate_brief", format_slug: "blog-short", confirm_unknown_cost: false }),
    );
    expect(props.onPreview).toHaveBeenCalledWith({ kind: "regenerate_brief", format_slug: "blog-short" });
  });

  it("drops the cost preview when the format changes", async () => {
    const props = renderPanel({ data: UNKNOWN_FORMAT });
    const format = screen.getByLabelText("Format");
    fireEvent.change(format, { target: { value: "blog-short" } });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    await screen.findByRole("button", { name: "Create new version" });
    fireEvent.change(format, { target: { value: "blog-long" } });
    expect(screen.queryByRole("button", { name: "Create new version" })).toBeNull();
    expect(props.onRun).not.toHaveBeenCalled();
  });

  it("keeps the format and the depth fixed while the preview is loading", async () => {
    let answer: (preview: BriefPreview) => void = () => undefined;
    const onPreview = vi.fn(() => new Promise<BriefPreview>((resolve) => (answer = resolve)));
    renderPanel({ data: UNKNOWN_FORMAT, onPreview });
    const select = (name: string) => screen.getByLabelText(name) as HTMLSelectElement;
    fireEvent.change(select("Format"), { target: { value: "blog-short" } });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    expect([select("Format").disabled, select("Research depth").disabled]).toEqual([true, true]);
    answer(ESTIMATED);
    await screen.findByRole("button", { name: "Create new version" });
    expect([select("Format").disabled, select("Research depth").disabled]).toEqual([false, false]);
  });

  it("drops the cost preview when the research depth changes", async () => {
    const props = renderPanel();
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    await screen.findByRole("button", { name: "Create new version" });
    fireEvent.change(screen.getByLabelText("Research depth"), { target: { value: "deep" } });
    expect(screen.queryByRole("button", { name: "Create new version" })).toBeNull();
    expect(props.onRun).not.toHaveBeenCalled();
  });
});
