import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { WorkspaceColor } from "../pages/settings/WorkspaceColor";

const PALETTE_LABELS = ["Default", "Indigo", "Teal", "Forest", "Ochre", "Rust", "Crimson", "Violet", "Slate"];

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
});

describe("WorkspaceColor settings panel", () => {
  it("lists all palette radios and checks Default when no colour is saved", () => {
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={vi.fn(async () => true)} />);
    expect(screen.getByRole("heading", { name: "Workspace colour" })).toBeTruthy();
    for (const label of PALETTE_LABELS) {
      expect(screen.getByRole("radio", { name: label })).toBeTruthy();
    }
    expect((screen.getByRole("radio", { name: "Default" }) as HTMLInputElement).checked).toBe(true);
  });

  it("saves a chosen palette colour and announces Colour saved", async () => {
    const onSave = vi.fn(async () => true);
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={onSave} />);
    fireEvent.click(screen.getByRole("radio", { name: "Teal" }));
    fireEvent.click(screen.getByRole("button", { name: "Save colour" }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith("#0f766e"));
    expect((await screen.findByRole("status")).textContent).toContain("Colour saved");
  });

  it("normalizes and saves a valid custom hex colour", async () => {
    const onSave = vi.fn(async () => true);
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={onSave} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Custom colour (#rrggbb)" }), {
      target: { value: "#A8204A" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save colour" }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith("#a8204a"));
  });

  it("disables saving and links the validation message for an invalid colour", () => {
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={vi.fn(async () => true)} />);
    const input = screen.getByRole("textbox", { name: "Custom colour (#rrggbb)" });
    fireEvent.change(input, { target: { value: "red" } });
    expect((screen.getByRole("button", { name: "Save colour" }) as HTMLButtonElement).disabled).toBe(true);
    const err = screen.getByText("Use # and six hex digits, for example #0f766e.");
    expect(err.id).toBeTruthy();
    expect((input.getAttribute("aria-describedby") ?? "").split(/\s+/)).toContain(err.id);
  });

  it("saves null when choosing Default over an existing colour", async () => {
    const onSave = vi.fn(async () => true);
    render(<WorkspaceColor color="#0f766e" fallback="#3b4cb8" onSave={onSave} />);
    fireEvent.click(screen.getByRole("radio", { name: "Default" }));
    fireEvent.click(screen.getByRole("button", { name: "Save colour" }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(null));
  });

  it("does not announce Colour saved when onSave resolves false", async () => {
    const onSave = vi.fn(async () => false);
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={onSave} />);
    fireEvent.click(screen.getByRole("radio", { name: "Teal" }));
    fireEvent.click(screen.getByRole("button", { name: "Save colour" }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith("#0f766e"));
    expect(screen.queryByText("Colour saved")).toBeNull();
  });

  it("says next to the save button that saving failed", async () => {
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={vi.fn(async () => false)} />);
    fireEvent.click(screen.getByRole("radio", { name: "Teal" }));
    fireEvent.click(screen.getByRole("button", { name: "Save colour" }));
    await waitFor(() =>
      expect(screen.queryByRole("alert")?.textContent).toBe("Could not save the colour. Try again."),
    );
  });

  it("keeps the saved colour selected when the custom field is emptied", () => {
    render(<WorkspaceColor color="#0f766e" fallback="#3b4cb8" onSave={vi.fn(async () => true)} />);
    const input = screen.getByRole("textbox", { name: "Custom colour (#rrggbb)" });
    fireEvent.change(input, { target: { value: "#a" } });
    fireEvent.change(input, { target: { value: "" } });
    expect((screen.getByRole("radio", { name: "Teal" }) as HTMLInputElement).checked).toBe(true);
  });

  it("keeps the save button focusable while saving", () => {
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={vi.fn(() => new Promise<boolean>(() => {}))} />);
    const button = screen.getByRole("button", { name: "Save colour" }) as HTMLButtonElement;
    fireEvent.click(button);
    expect(button.disabled).toBe(false);
    expect(button.getAttribute("aria-disabled")).toBe("true");
  });
});

describe("WorkspaceColor while saving", () => {
  it("ignores another choice mid-request without taking focus off the radio", () => {
    render(<WorkspaceColor color={null} fallback="#3b4cb8" onSave={vi.fn(() => new Promise<boolean>(() => {}))} />);
    const teal = screen.getByRole("radio", { name: "Teal" }) as HTMLInputElement;
    fireEvent.click(teal);
    fireEvent.click(screen.getByRole("button", { name: "Save colour" }));
    fireEvent.click(screen.getByRole("radio", { name: "Rust" }));
    expect(teal.checked).toBe(true);
    // A disabled radio drops keyboard focus to the page body.
    expect(teal.matches(":disabled")).toBe(false);
    expect((screen.getByRole("textbox", { name: "Custom colour (#rrggbb)" }) as HTMLInputElement).readOnly).toBe(true);
  });
});
