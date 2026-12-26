import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { App } from "../App";

const ws = { workspace_id: "ws-1", slug: "demo", name: "Demo" };
async function sha(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}
const PREVIEW_REST = {
  prompt_text: "Prompt text",
  estimate: { status: "unknown", cost_usd: null, calls: 0 },
  budget: { monthly_cap_usd: "20.00", monthly_spend_usd: "8.00", monthly_remaining_usd: "12.00" },
};

function setup(role: string, hasLocal = false) {
  const state = { fail: false, body: "# Guide\n\nFirst text. Other text.", patches: [] as unknown[], previews: [] as unknown[], runs: [] as unknown[] };
  const draft = () => ({
    draft: { id: "d-1", revision: 0, status: "draft", slug: "g", title: "Guide", meta_description: "Short.", body_md: state.body },
    claims: [
      { idx: 0, text: "First text.", document_title: "S", document_url: "https://e.test" },
      { idx: 1, text: "Other text.", document_title: null, document_url: null },
    ],
    checklist: {
      verdict: null,
      score: null,
      checks: {},
      findings: [
        { criterion: "tone", severity: "major", detail: "Too stiff" },
        { criterion: "length", severity: "minor", detail: "Too long" },
      ],
    },
    review: {
      verdict: "revise",
      human_input_notes: [],
      findings: [
        { criterion: "tone", severity: "major", detail: "Too stiff" },
        { criterion: "voice", severity: "minor", detail: "Unclear voice" },
      ],
    },
      publication: null,
    has_publisher: false,
    has_llm_local: hasLocal,
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) : null;
      if (path.includes("/ai-actions/preview")) {
        state.previews.push(body);
        return new Response(JSON.stringify({ ...PREVIEW_REST, base_body_sha256: await sha(state.body) }), { status: 200 });
      }
      if (path.includes("/ai-actions")) {
        state.runs.push(body);
        const proposal = { title: "Guide", meta_description: "Short.", body_md: "# Guide\n\nRun text." };
        return new Response(JSON.stringify({ kind: body.kind, target: body.target, proposal, base_body_sha256: await sha(state.body) }), { status: 200 });
      }
      if (init?.method === "PATCH" && state.fail)
        return new Response(JSON.stringify({ code: "CONFLICT", user_message: "Someone else edited this draft" }), { status: 409 });
      if (init?.method === "PATCH") {
        state.patches.push(body);
        state.body = body.body_md ?? state.body;
        return new Response("{}", { status: 200 });
      }
      let out: unknown = { items: [] };
      if (path.startsWith("/api/v1/auth/me")) out = { user: { user_id: "u-1", email: "a@example.test" }, workspaces: [{ ...ws, role }] };
      else if (path.startsWith("/api/v1/home")) out = { workspace: ws, status: {}, enabled_capabilities: ["editorial-pipeline"] };
      else if (path.startsWith("/api/v1/capabilities")) out = { available_capabilities: [], enabled_capabilities: ["editorial-pipeline"] };
      else if (path.startsWith("/api/v1/drafts/d-1")) out = draft();
      return new Response(JSON.stringify(out), { status: 200 });
    }),
  );
  return state;
}

async function openDialog() {
  await i18n.changeLanguage("en-US");
  window.history.pushState({}, "", "/rascunhos/d-1");
  render(<App />);
  await screen.findByRole("heading", { name: "Guide" });
  fireEvent.click(screen.getByRole("button", { name: "Send to AI" }));
  return screen.getByRole("dialog", { name: "Send to AI" });
}

async function acceptAnswer(dialog: HTMLElement, text: string) {
  fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
  await within(dialog).findByLabelText("Prompt");
  fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: text } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
  fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

describe("Send to AI in the Studio (App wiring, M18-06 S3b)", () => {
  it("posts the action with the workspace, and sends each distinct finding once", async () => {
    const state = setup("editor");
    const dialog = await openDialog();
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "apply_findings" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await within(dialog).findByLabelText("Prompt");
    expect(state.previews).toEqual([
      {
        workspace_id: "ws-1",
        kind: "apply_findings",
        findings: [
          { source: "quality", index: 0 },
          { source: "quality", index: 1 },
          { source: "review", index: 1 },
        ],
      },
    ]);
  });

  it("sends PATCH on Accept and a second Accept on a draft still in draft status keeps the first edit", async () => {
    const state = setup("editor");
    const dialog = await openDialog();
    await acceptAnswer(dialog, "# Guide\n\nSecond text.");
    const chat = { kind: "improve", target: "chat" };
    await waitFor(() =>
      expect(state.patches).toEqual([
        { workspace_id: "ws-1", body_md: "# Guide\n\nSecond text.", base_body_sha256: expect.any(String), ai_action: chat },
      ]),
    );
    await screen.findByText("Second text.");

    const again = await waitFor(() => screen.getByRole("dialog", { name: "Send to AI" }), { timeout: 100 }).catch(() => null);
    expect(again).toBeNull(); // closed after the save
    fireEvent.click(screen.getByRole("button", { name: "Send to AI" }));
    const dialog2 = screen.getByRole("dialog", { name: "Send to AI" });
    // The Studio holds the saved text, so nothing counts as an unsaved edit.
    expect(within(dialog2).queryByText(/unsaved edits/i)).toBeNull();
    expect(within(dialog2).getByRole("button", { name: "Preview prompt" })).toBeEnabled();
    await acceptAnswer(dialog2, "# Guide\n\nThird text.");
    await waitFor(() => expect(state.patches).toHaveLength(2));
    expect(state.patches[1]).toEqual({
      workspace_id: "ws-1",
      body_md: "# Guide\n\nThird text.",
      base_body_sha256: await sha("# Guide\n\nSecond text."),
      ai_action: chat,
    });
  });

  it("keeps a viewer from accepting", async () => {
    const state = setup("viewer");
    const dialog = await openDialog();
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await within(dialog).findByLabelText("Prompt");
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# Other" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    expect(within(dialog).getByRole("button", { name: "Accept changes" })).toBeDisabled();
    expect(state.patches).toEqual([]);
  });

  it("lists only sourced claims the answer removes", async () => {
    setup("editor");
    const dialog = await openDialog();
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# Guide" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    const removed = within(dialog).getByRole("list", { name: "Sourced claims the answer removes" });
    expect(within(removed).getByText("First text.")).toBeInTheDocument();
    expect(within(removed).queryByText("Other text.")).toBeNull();
  });

  it("shows a failed save inside the dialog", async () => {
    const state = setup("editor");
    const dialog = await openDialog();
    state.fail = true;
    await acceptAnswer(dialog, "# Guide\n\nNew.");
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone else edited this draft");
    expect(screen.getByRole("dialog", { name: "Send to AI" })).toBeInTheDocument();
  });

  it("runs the integrated target and saves the proposal with the hash the run read (M18-06 S4)", async () => {
    const state = setup("editor");
    const read = await sha(state.body);
    const dialog = await openDialog();
    fireEvent.click(within(dialog).getByRole("radio", { name: /Integrated/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await within(dialog).findByLabelText("Prompt");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: "Send without an estimate" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    fireEvent.click(await within(dialog).findByRole("button", { name: "Accept changes" }));
    await waitFor(() => expect(state.patches).toHaveLength(1));
    expect(state.runs).toEqual([
      { workspace_id: "ws-1", kind: "improve", findings: [], target: "integrated", confirm_unknown_cost: true },
    ]);
    expect(state.patches[0]).toEqual({
      workspace_id: "ws-1",
      body_md: "# Guide\n\nRun text.",
      base_body_sha256: read,
      ai_action: { kind: "improve", target: "integrated" },
    });
  });

  it("runs the local target when the bundle says it is set up (M18-06 S5)", async () => {
    const state = setup("editor", true);
    const dialog = await openDialog();
    fireEvent.click(within(dialog).getByRole("radio", { name: /Local/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await within(dialog).findByLabelText("Prompt");
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    fireEvent.click(await within(dialog).findByRole("button", { name: "Accept changes" }));
    await waitFor(() => expect(state.patches).toHaveLength(1));
    expect(state.runs).toEqual([
      { workspace_id: "ws-1", kind: "improve", findings: [], target: "local", confirm_unknown_cost: false },
    ]);
    expect(state.patches[0]).toMatchObject({ ai_action: { kind: "improve", target: "local" } });
  });
});
