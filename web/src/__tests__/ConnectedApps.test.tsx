import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { ConnectedApps, type ConnectedAppsProps } from "../pages/settings/ConnectedApps";

const base: ConnectedAppsProps = {
  items: [
    { port: "llm", plugin: "openrouter", settings: { default_model: "m-1" }, secret_set: { api_key: true }, last_test_ok: true },
    { port: "publisher", plugin: "markdown_export", settings: {}, secret_set: {}, last_test_ok: true },
    { port: "extractor", plugin: "trafilatura", settings: {}, secret_set: {}, last_test_ok: null },
  ],
  ports: {
    llm: [
      {
        plugin: "openrouter",
        fields: [
          { name: "api_key", title: "Api Key", widget: "password", is_secret: true, default: null, options: null },
          { name: "default_model", title: "Default Model", widget: "text", is_secret: false, default: "m-0", options: null },
        ],
      },
    ],
    publisher: [{ plugin: "markdown_export", fields: [] }],
    extractor: [{ plugin: "trafilatura", fields: [] }],
  },
  presets: [
    { name: "pocket_free", label: "Pocket Free (Zero-Key)", description: "Zero-key stack.", ports: {} },
    { name: "local_ollama", label: "Local Ollama + Free Stack", description: "Local model.", ports: {} },
  ],
  results: { publisher: { ok: false, message: "Folder is not writable." } },
  onApplyPreset: vi.fn(),
  onSave: vi.fn(),
  onTest: vi.fn(),
  parents: [],
  onInherit: vi.fn(),
  onStopInheriting: vi.fn(),
};

describe("Connected Apps", () => {
  it("edits a list setting as a list of items and saves a real list", () => {
    const onSave = vi.fn();
    const chain = {
      port: "keyword_provider",
      plugin: "chain",
      settings: { providers: ["gsc", "autocomplete"] },
      secret_set: {},
      last_test_ok: null,
    };
    const ports = {
      keyword_provider: [
        {
          plugin: "chain",
          fields: [
            { name: "providers", title: "Providers", widget: "list", is_secret: false, default: ["gsc"], options: null },
          ],
        },
      ],
    };
    render(<ConnectedApps {...base} items={[chain]} ports={ports} onSave={onSave} />);
    fireEvent.change(screen.getByLabelText("Providers 2"), { target: { value: "dataforseo" } });
    fireEvent.click(screen.getByRole("button", { name: "Remove Providers 1" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Providers" }));
    fireEvent.change(screen.getByLabelText("Providers 2"), { target: { value: " autocomplete " } });
    fireEvent.click(screen.getByRole("button", { name: "Add Providers" }));
    fireEvent.click(screen.getByRole("button", { name: "Save app" }));
    expect(onSave).toHaveBeenCalledWith("keyword_provider", "chain", { providers: ["dataforseo", "autocomplete"] }, {});
  });

  it("labels the chain settings in pt-BR", async () => {
    const chain = { port: "keyword_provider", plugin: "chain", settings: { providers: ["gsc"] }, secret_set: {}, last_test_ok: null };
    const ports = {
      keyword_provider: [
        {
          plugin: "chain",
          fields: [
            { name: "providers", title: "Providers", widget: "list", is_secret: false, default: ["gsc"], options: null },
            { name: "dataforseo_login", title: "Dataforseo Login", widget: "text", is_secret: false, default: "", options: null },
            { name: "dataforseo_password", title: "Dataforseo Password", widget: "password", is_secret: true, default: null, options: null },
          ],
        },
      ],
    };
    await i18n.changeLanguage("pt-BR");
    try {
      render(<ConnectedApps {...base} items={[chain]} ports={ports} />);
      expect(screen.getByLabelText("Provedores 1")).toBeInTheDocument();
      expect(screen.getByLabelText("Login do DataForSEO")).toBeInTheDocument();
      expect(screen.getByLabelText("Senha do DataForSEO")).toBeInTheDocument();
    } finally {
      await i18n.changeLanguage("en-US");
    }
  });

  it("shows an inherited app and stops inheriting it (M18-05)", () => {
    const onStopInheriting = vi.fn();
    const parent = { workspace_id: "ws-parent", slug: "acme-group", name: "Acme Group" };
    const items = base.items.map((i) => (i.port === "llm" ? { ...i, inherited_from: parent } : i));
    render(<ConnectedApps {...base} items={items} onStopInheriting={onStopInheriting} />);
    const llm = within(screen.getByRole("list", { name: "Connected apps" })).getByText("AI writing model").closest("li")!;
    expect(llm).toHaveTextContent("Inherited from Acme Group");
    fireEvent.click(within(llm).getByRole("button", { name: "Stop inheriting AI writing model" }));
    expect(onStopInheriting).toHaveBeenCalledWith("llm");
  });

  it("uses apps from another workspace the member administers (M18-05)", () => {
    const onInherit = vi.fn();
    const { rerender } = render(<ConnectedApps {...base} />);
    expect(screen.queryByLabelText("Use apps from")).not.toBeInTheDocument();
    rerender(<ConnectedApps {...base} parents={[{ workspace_id: "ws-parent", name: "Acme Group" }]} onInherit={onInherit} />);
    expect(screen.getByLabelText("Use apps from")).toHaveValue("ws-parent");
    fireEvent.click(screen.getByLabelText("Replace this workspace's own keys"));
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    fireEvent.click(screen.getByRole("button", { name: "Use these apps" }));
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("AI writing model, Article reader"));
    expect(onInherit).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Use these apps" }));
    expect(onInherit).toHaveBeenCalledWith("ws-parent", true);
    confirm.mockRestore();
  });

  it("applies a preset", () => {
    const onApplyPreset = vi.fn();
    render(<ConnectedApps {...base} onApplyPreset={onApplyPreset} />);
    fireEvent.change(screen.getByLabelText("Quick setup"), { target: { value: "local_ollama" } });
    expect(screen.getByText(/An Ollama model on your machine/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Apply preset" }));
    expect(onApplyPreset).toHaveBeenCalledWith("local_ollama");
  });

  it("shows plain status badges and tests a connection", () => {
    const onTest = vi.fn();
    render(<ConnectedApps {...base} onTest={onTest} />);
    const list = within(screen.getByRole("list", { name: "Connected apps" }));
    expect(list.getByText("AI writing model").closest("li")).toHaveTextContent("Connected");
    const publisher = list.getByText("Publishing").closest("li");
    expect(publisher).toHaveTextContent("Could not connect");
    expect(publisher).toHaveTextContent("Folder is not writable.");
    expect(list.getByText("Article reader").closest("li")).toHaveTextContent("Not tested");
    fireEvent.click(list.getByRole("button", { name: "Test AI writing model" }));
    expect(onTest).toHaveBeenCalledWith("llm");
  });

  it("counts verified apps and shows each state with colour, icon, and last test time (M18-03 R3)", () => {
    const onTest = vi.fn();
    const items = base.items.map((i) => (i.port === "llm" ? { ...i, last_tested_at: "2026-12-15T09:30:00Z" } : i));
    render(<ConnectedApps {...base} items={items} onTest={onTest} />);
    expect(screen.getByText("1 of 3 verified")).toBeInTheDocument();
    const list = within(screen.getByRole("list", { name: "Connected apps" }));
    const llm = list.getByText("AI writing model").closest("li")!;
    expect(within(llm).getByText("Connected")).toHaveClass("text-sourced");
    expect(within(llm).getByText("Connected").querySelector("svg")).not.toBeNull();
    expect(llm).toHaveTextContent(/Last test/);
    expect(within(list.getByText("Publishing").closest("li")!).getByText("Could not connect")).toHaveClass("text-strike");
    expect(within(list.getByText("Article reader").closest("li")!).getByText("Not tested")).toHaveClass("text-query");
    fireEvent.click(screen.getByRole("button", { name: "Test all" }));
    expect(onTest.mock.calls.map((c) => c[0])).toEqual(["llm", "publisher", "extractor"]);
  });

  it("fills the app form when ports load after the panel opens", () => {
    const { rerender } = render(<ConnectedApps {...base} items={[]} ports={{}} />);
    rerender(<ConnectedApps {...base} />);
    expect(screen.getByLabelText("App")).toHaveValue("openrouter");
  });

  it("keeps a saved secret hidden and sends only a new one", () => {
    const onSave = vi.fn();
    render(<ConnectedApps {...base} onSave={onSave} />);
    const key = screen.getByLabelText("API key");
    expect(key).toHaveValue("");
    expect(key).toHaveAttribute("placeholder", "Saved (leave empty to keep)");
    expect(screen.getByLabelText("Default model")).toHaveValue("m-1");
    fireEvent.change(key, { target: { value: "sk-new" } });
    fireEvent.click(screen.getByRole("button", { name: "Save app" }));
    expect(onSave).toHaveBeenCalledWith("llm", "openrouter", { default_model: "m-1" }, { api_key: "sk-new" });
  });
});

describe("Connected Apps form and the reload after Save app (#331)", () => {
  const fields = [
    { name: "default_model", title: "Default Model", widget: "text", is_secret: false, default: "m-0", options: null },
    { name: "providers", title: "Providers", widget: "json", is_secret: false, default: {}, options: null },
  ];
  const props = (settings: Record<string, unknown>): ConnectedAppsProps => ({
    ...base,
    items: [{ port: "llm", plugin: "openrouter", settings, secret_set: {}, last_test_ok: null }],
    ports: { llm: [{ plugin: "openrouter", fields }] },
  });
  const model = () => screen.getByLabelText("Default model");

  it("keeps text typed between Save app and the end of its reload", () => {
    const view = render(<ConnectedApps {...props({ default_model: "m-1", providers: {} })} />);
    fireEvent.change(model(), { target: { value: "m-2" } });
    fireEvent.click(screen.getByRole("button", { name: "Save app" }));
    fireEvent.change(model(), { target: { value: "m-3" } });
    view.rerender(<ConnectedApps {...props({ default_model: "m-2", providers: {} })} />);
    expect(model()).toHaveValue("m-3");
  });

  it("keeps typed text when the server answers with its own number form and key order", () => {
    const numbered = [
      fields[0],
      { name: "unit_cost_usd", title: "Unit cost", widget: "number", is_secret: false, default: 0, options: null },
      fields[1],
    ];
    const view = (settings: Record<string, unknown>) => (
      <ConnectedApps {...props(settings)} ports={{ llm: [{ plugin: "openrouter", fields: numbered }] }} />
    );
    const { rerender } = render(view({ default_model: "m-1", unit_cost_usd: 0.01, providers: { bb: 1, a: 2 } }));
    fireEvent.click(screen.getByRole("button", { name: "Save app" }));
    fireEvent.change(model(), { target: { value: "typed" } });
    rerender(view({ default_model: "m-1", unit_cost_usd: "0.01", providers: { a: 2, bb: 1 } }));
    expect(model()).toHaveValue("typed");
  });

  it.each([
    ["a preset", null],
    ["an inherit", { workspace_id: "ws-2", slug: "parent", name: "Parent" }],
  ])("the JSON field follows the app saved by %s", (_name, inherited_from) => {
    const view = render(<ConnectedApps {...props({ default_model: "m-1", providers: { a: 1 } })} />);
    const next = props({ default_model: "m-9", providers: { b: 2 } });
    view.rerender(<ConnectedApps {...next} items={[{ ...next.items[0], inherited_from }]} />);
    expect(screen.getByLabelText("Providers")).toHaveValue('{"b":2}');
  });

  it("follows a preset after a save that changed no setting", () => {
    const view = render(<ConnectedApps {...props({ default_model: "m-1", providers: {} })} />);
    fireEvent.click(screen.getByRole("button", { name: "Save app" }));
    fireEvent.change(model(), { target: { value: "typed" } });
    view.rerender(<ConnectedApps {...props({ default_model: "m-9", providers: {} })} />);
    expect(model()).toHaveValue("m-9");
  });
});
