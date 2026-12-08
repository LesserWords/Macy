import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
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
};

describe("Connected Apps", () => {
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

  it("keeps a saved secret hidden and sends only a new one", () => {
    const onSave = vi.fn();
    render(<ConnectedApps {...base} onSave={onSave} />);
    const key = screen.getByLabelText("Api Key");
    expect(key).toHaveValue("");
    expect(key).toHaveAttribute("placeholder", "Saved (leave empty to keep)");
    expect(screen.getByLabelText("Default Model")).toHaveValue("m-1");
    fireEvent.change(key, { target: { value: "sk-new" } });
    fireEvent.click(screen.getByRole("button", { name: "Save app" }));
    expect(onSave).toHaveBeenCalledWith("llm", "openrouter", { default_model: "m-1" }, { api_key: "sk-new" });
  });
});
