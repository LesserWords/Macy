import { App } from "../App";
import i18n from "../i18n";
import { down, json, stubApp, studioDraft } from "../test/appStub";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { ImportDraft } from "../components/ImportDraft";

const open = () => fireEvent.click(screen.getByRole("button", { name: "Import draft" }));

describe("Import draft (M18-06 S14)", () => {
  it("imports Markdown with the chosen format, checks only, no AI by default", () => {
    const onImport = vi.fn();
    render(<ImportDraft canImport onImport={onImport} />);
    open();
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# Title\n\nBody" } });
    fireEvent.change(screen.getByLabelText("Format"), { target: { value: "blog-short" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(onImport).toHaveBeenCalledWith({
      body_md: "# Title\n\nBody",
      format: "blog-short",
      adapt: false,
      deterministic_only: true,
    });
  });

  it("warns that adapting uses the AI and its spend", () => {
    const onImport = vi.fn();
    render(<ImportDraft canImport onImport={onImport} />);
    open();
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# T" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Adapt to this workspace's brand" }));
    expect(screen.getByText(/uses your AI app and counts toward the monthly limit/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(onImport).toHaveBeenCalledWith(expect.objectContaining({ adapt: true }));
  });

  it("blocks a second submit while the import runs", async () => {
    let finish: () => void = () => {};
    const onImport = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)));
    render(<ImportDraft canImport onImport={onImport} />);
    open();
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# T" } });
    const submit = screen.getByRole("button", { name: "Import" });
    fireEvent.click(submit);
    expect(submit).toBeDisabled();
    fireEvent.click(submit);
    expect(onImport).toHaveBeenCalledTimes(1);
    finish();
    await waitFor(() => expect(submit).toBeEnabled());
  });

  it("is disabled with a reason for viewers", () => {
    render(<ImportDraft canImport={false} onImport={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Import draft" })).toBeDisabled();
    expect(screen.getByText("Viewers cannot import drafts.")).toBeInTheDocument();
  });
});

describe("An import that worked is not reported as failed when the list reload fails (#339)", () => {
  it("opens the imported draft and reports the reload on its own", async () => {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/rascunhos");
    let imported = false;
    stubApp({
      on: (path) => {
        if (path === "/api/v1/drafts/import") {
          imported = true;
          return json({ draft_id: "d-1" });
        }
        if (imported && path.startsWith("/api/v1/drafts?")) return down();
        if (path.startsWith("/api/v1/drafts/d-1?")) return json(studioDraft());
        return undefined;
      },
    });
    render(<App />);
    await screen.findByText(/No drafts are waiting/);
    open();
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# T" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Shade trees" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Some of Acme did not load.");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
