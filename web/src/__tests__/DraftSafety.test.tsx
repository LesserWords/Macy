import { waitFor, act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { DraftStudio, type StudioDraft } from "../pages/DraftStudio";
import i18n from "../i18n";

const WORKSPACES = [
  { workspace_id: "ws-1", slug: "acme", name: "Acme", role: "admin", color: null },
  { workspace_id: "ws-2", slug: "beta-shop", name: "Beta Shop", role: "admin", color: null },
];
const CAPS = ["editorial-pipeline"];
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const flush = () => new Promise((resolve) => setTimeout(resolve, 20));

const TITLE = "Retail growth guide";
const BODY = "# Retail growth guide\n\nThe market grew 8% in Q3.";
const TYPED = "A changed title";
const LEAVE = "This draft has unsaved changes. Leave and lose them?";
const UNSAVED = "Save or discard your changes first.";
const PUBLISHED_AT = "2026-12-20T10:00:00Z";

type Json = Record<string, unknown>;

const state = {
  drafts: [] as Json[],
  studio: {} as Json,
  proposals: [] as Json[],
  publications: [] as Json[],
  holds: [] as Array<{ method: string; includes: string; promise: Promise<void> }>,
  calls: [] as string[],
  studioTitles: {} as Record<string, string>,
  /** Requests of this method answer 503. */
  fail: "",
};

/** Hold every matching request until the returned function is called. */
function hold(method: string, includes: string): () => void {
  let release: () => void = () => undefined;
  const promise = new Promise<void>((resolve) => {
    release = resolve;
  });
  state.holds.push({ method, includes, promise });
  return release;
}

const listItem = (id: string, title: string, status: string, extra: Json = {}): Json => ({ id, status, payload: { title }, ...extra });

function studioData(status: string, extra: Json = {}): Json {
  return {
    draft: {
      id: "d-1",
      revision: 0,
      status,
      title: TITLE,
      meta_description: "How stores grow margin.",
      slug: "retail-growth-guide",
      body_md: BODY,
      image_slots: [],
    },
    claims: [],
    checklist: { verdict: "pass", score: 91.5, checks: {}, findings: [] },
    review: null,
    publication: null,
    publications: [],
    has_publisher: true,
    brief: { id: "b-1", opportunity_id: "o-1" },
    ...extra,
  };
}

function stub() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      state.calls.push(`${method} ${path}`);
      const held = state.holds.find((h) => h.method === method && path.includes(h.includes));
      if (held) await held.promise;
      if (method === state.fail) return json({ code: "UNAVAILABLE" }, 503);
      if (path.startsWith("/api/v1/auth/me")) return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces: WORKSPACES });
      if (path.startsWith("/api/v1/home")) {
        const id = new URL(path, "http://local").searchParams.get("workspace_id");
        const workspace = WORKSPACES.find((w) => w.workspace_id === id) ?? WORKSPACES[0];
        return json({ workspace, status: {}, enabled_capabilities: CAPS });
      }
      if (path.startsWith("/api/v1/capabilities")) return json({ available_capabilities: [], enabled_capabilities: CAPS });
      if (path.startsWith("/api/v1/auth/providers")) return json({ google: false });
      if (path.startsWith("/api/v1/mcp/connect")) return json({ mcp_url: null });
      if (path === "/api/v1/drafts/import") return json({ draft_id: "d-9" });
      if (path.startsWith("/api/v1/drafts/")) {
        if (path.includes("/ai-proposals")) {
          return json({ proposals: state.proposals.filter((p) => (p as Json).id !== "p-2" || path.includes("/drafts/d-2/")) });
        }
        const id = path.split("?")[0].split("/")[4];
        const title = state.studioTitles[id] ?? (state.studio.draft as Json).title;
        return json({ ...state.studio, draft: { ...(state.studio.draft as Json), id, title } });
      }
      if (path.startsWith("/api/v1/drafts")) {
        const limit = Number(new URL(path, "http://local").searchParams.get("limit") ?? 50);
        return json({ items: state.drafts.slice(0, limit), total: state.drafts.length });
      }
      if (path.endsWith("/write")) {
        if (String(init?.body).includes("preview")) {
          return json({ estimate: { status: "estimated", cost_usd: "0.01", calls: 1 }, budget: { monthly_remaining_usd: "9" } });
        }
        return json({ draft: { id: "d-1" } });
      }
      if (path.startsWith("/api/v1/ideas/")) {
        return json({
          brief: { id: "b-1", version: 1, payload: { topic: "Retail" }, keywords: [] },
          versions: [{ id: "b-1", version: 1 }],
          draft_id: "d-1",
        });
      }
      if (path.startsWith("/api/v1/campaign")) return json({ campaign: null });
      if (path.startsWith("/api/v1/brand")) return json({ brand: null });
      if (path.startsWith("/api/v1/integrations")) return json({ items: [], ports: {}, presets: [] });
      if (path.startsWith("/api/v1/publications")) return json({ items: state.publications, total: state.publications.length });
      return json({ items: [] });
    }),
  );
}

const mainNav = () => within(screen.getByRole("navigation", { name: "Main navigation" }));
const workspaceNav = () => within(screen.getByRole("navigation", { name: "Workspace" }));
const button = (name: string | RegExp) => screen.getByRole("button", { name });

/** Release a held request, wait for the request that follows it, then for its answer to render. */
async function releaseAndSettle(release: () => void) {
  let sent = state.calls.length;
  release();
  await waitFor(() => expect(state.calls.length).toBeGreaterThan(sent));
  // The follow-up is a chain of requests: wait until no new one starts.
  while (sent !== state.calls.length) {
    sent = state.calls.length;
    await act(flush);
  }
}

async function start() {
  stub();
  render(<App />);
  await screen.findByRole("navigation", { name: "Workspace" });
  await flush();
}

async function openDrafts() {
  await start();
  fireEvent.click(mainNav().getByRole("button", { name: "Drafts" }));
  await flush();
}

async function openStudio(status: string, extra: Json = {}, items: Json[] = [listItem("d-1", TITLE, status)]) {
  state.drafts = items;
  state.studio = studioData(status, extra);
  await openDrafts();
  fireEvent.click(await screen.findByRole("button", { name: new RegExp(TITLE) }));
  await screen.findByRole("heading", { level: 1, name: TITLE });
}

function makeUnsaved() {
  const edit = screen.queryByRole("button", { name: "Edit text" });
  if (edit) fireEvent.click(edit);
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });
}

const titleField = () => screen.getByLabelText("Title") as HTMLInputElement;
const reason = () => screen.getByText(UNSAVED).closest("[role='status']") as HTMLElement | null;
const lane = (name: RegExp) => within(screen.getByRole("region", { name }));

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
  sessionStorage.clear();
  state.drafts = [];
  state.studio = {};
  state.proposals = [];
  state.publications = [];
  state.holds = [];
  state.calls = [];
  state.studioTitles = {};
  state.fail = "";
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("Leaving a draft with unsaved text asks first", () => {
  const LEAVES: Array<[string, () => void]> = [
    ["a main tab", () => fireEvent.click(mainNav().getByRole("button", { name: "Home" }))],
    ["a workspace switch", () => fireEvent.click(workspaceNav().getByRole("button", { name: "Beta Shop" }))],
    ["the back to drafts button", () => fireEvent.click(button("Back to drafts"))],
    [
      "browser history",
      () =>
        act(() => {
          window.history.replaceState(null, "", "/");
          window.dispatchEvent(new PopStateEvent("popstate"));
        }),
    ],
  ];

  it.each(LEAVES)("keeps the draft and the text on Cancel and leaves on OK (%s)", async (_name, leave) => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await openStudio("pass");
    makeUnsaved();

    leave();
    await flush();
    expect(confirm).toHaveBeenCalledWith(LEAVE);
    expect(titleField().value).toBe(TYPED);

    confirm.mockReturnValue(true);
    leave();
    await flush();
    expect(screen.queryByLabelText("Title")).toBeNull();
  });

  it("marks the page to ask before it closes, only while text is unsaved", async () => {
    await openStudio("pass");
    const clean = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(clean);
    expect(clean.defaultPrevented).toBe(false);

    makeUnsaved();
    const dirty = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(dirty);
    expect(dirty.defaultPrevented).toBe(true);
  });
});

describe("Actions that change the status or replace the text wait for a save or a discard", () => {
  const PROPOSAL = { id: "p-1", body_md: "# Retail growth guide\n\nA proposed line.", title: null, meta_description: null, note: "Try this", stale: false, kind: "draft_edit" };
  const SLOT = { id: "social-1", purpose: "social", prompt: "A shop window", alt_text: "Shop window", aspect_ratio: "1:1", asset_url: null };
  const SECOND = listItem("d-2", "Second draft", "pass");

  type Case = {
    name: string;
    status: string;
    extra?: Json;
    items?: Json[];
    proposals?: Json[];
    before?: () => Promise<void> | void;
    /** `before` typed text into the control's own field. */
    typedBefore?: boolean;
    find: () => HTMLElement;
  };

  const CASES: Case[] = [
    { name: "Approve", status: "pass", find: () => button("Approve") },
    {
      name: "Approve & next",
      status: "pass",
      items: [listItem("d-1", TITLE, "pass"), SECOND],
      find: () => button(/^Approve & next/),
    },
    { name: "Decline", status: "pass", find: () => button("Decline") },
    { name: "Quick check", status: "draft", find: () => button(/^Quick check/) },
    { name: "Full check", status: "draft", find: () => button("Full check") },
    { name: "proposal accept", status: "pass", proposals: [PROPOSAL], find: () => button("Accept") },
    {
      name: "image slot save",
      status: "pass",
      extra: { draft: { ...(studioData("pass").draft as Json), image_slots: [SLOT] } },
      before: () => {
        fireEvent.click(screen.getByRole("tab", { name: "Images" }));
        fireEvent.change(screen.getByLabelText("Asset delivered (https address)"), { target: { value: "https://img.example.test/a.png" } });
      },
      find: () => button("Save asset"),
      // Its own typed address is unsaved text (#325), and it stays the way to save it.
      typedBefore: true,
    },
    {
      name: "Brief Run",
      status: "pass",
      before: async () => {
        fireEvent.click(screen.getByRole("tab", { name: "Brief" }));
        await screen.findByRole("button", { name: "Regenerate" });
      },
      find: () => button("Regenerate"),
    },
    {
      name: "Brief Write",
      status: "pass",
      before: async () => {
        fireEvent.click(screen.getByRole("tab", { name: "Brief" }));
        await screen.findByRole("button", { name: "Write draft" });
      },
      find: () => button("Write draft"),
    },
    {
      name: "accept in Send to AI",
      status: "pass",
      before: () => {
        fireEvent.click(button("Send to AI"));
        const dialog = screen.getByRole("dialog", { name: "Send to AI" });
        fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# Retail growth guide\n\nAnother line." } });
        fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
      },
      find: () => button("Accept changes"),
    },
  ];

  it.each(CASES)("disables $name while text is unsaved and enables it without unsaved text", async (c) => {
    state.proposals = c.proposals ?? [];
    await openStudio(c.status, c.extra, c.items);
    await c.before?.();

    expect(c.find()).toBeEnabled();
    if (!c.typedBefore) expect(screen.queryByText(UNSAVED)).toBeNull();

    makeUnsaved();

    const control = c.find();
    const region = reason();
    expect(region).not.toBeNull();
    expect(region?.id).toBeTruthy();
    expect(control).toBeDisabled();
    expect((control.getAttribute("aria-describedby") ?? "").split(/\s+/)).toContain(region?.id);
  });

  it("restores the saved text, enables the buttons and focuses the edit toggle on Discard changes", async () => {
    await openStudio("pass");
    makeUnsaved();
    expect(button("Approve")).toBeDisabled();

    fireEvent.click(button("Discard changes"));
    await flush();

    expect(titleField().value).toBe(TITLE);
    expect(button("Approve")).toBeEnabled();
    expect(screen.queryByText(UNSAVED)).toBeNull();
    expect(document.activeElement).toBe(button(/^(Edit text|Back to reading)$/));
  });
});

describe("A post sent in draft mode is not called published", () => {
  const SENT = "Sent post";

  it.each([
    ["Drafts", "en-US", "Sent as draft"],
    ["Drafts", "pt-BR", "Enviado como rascunho"],
  ])("shows %s with the chip in %s", async (_page, locale, chip) => {
    state.drafts = [listItem("d-9", SENT, "published", { publication_mode: "draft", publication_destination: "markdown_export" })];
    await openDrafts();
    await act(() => i18n.changeLanguage(locale));

    expect(await screen.findByText(chip)).toBeInTheDocument();
    expect(screen.queryByText("Published")).toBeNull();
    expect(screen.queryByText("Publicado")).toBeNull();
  });

  it("puts it in the Ready lane on Home, never in Published, in both languages", async () => {
    state.drafts = [listItem("d-9", SENT, "published", { publication_mode: "draft", publication_destination: "markdown_export" })];
    await start();

    await waitFor(() => expect(lane(/^Ready/).getByText(SENT)).toBeInTheDocument());
    expect(lane(/^Ready/).getByText("Sent as draft")).toBeInTheDocument();
    expect(lane(/^Ready/).queryByText("Published")).toBeNull();
    expect(lane(/^Published/).queryByText(SENT)).toBeNull();

    await act(() => i18n.changeLanguage("pt-BR"));
    expect(screen.getByText("Enviado como rascunho")).toBeInTheDocument();
  });

  it.each([["live"], [null]])("keeps Published for publication mode %s", async (mode) => {
    state.drafts = [listItem("d-9", SENT, "published", { publication_mode: mode, publication_destination: "markdown_export" })];
    await openDrafts();
    expect(await screen.findByText("Published")).toBeInTheDocument();
    expect(screen.queryByText("Sent as draft")).toBeNull();

    fireEvent.click(mainNav().getByRole("button", { name: "Home" }));
    await flush();
    await waitFor(() => expect(lane(/^Published/).getByText(SENT)).toBeInTheDocument());
    expect(screen.queryByText("Sent as draft")).toBeNull();
  });

  it("shows the chip and the destination line for a draft-mode publication in the draft detail", async () => {
    const date = new Date(PUBLISHED_AT).toLocaleDateString("en-US");
    await openStudio(
      "published",
      { publications: [{ mode: "draft", status: "published", destination: "markdown_export", published_at: PUBLISHED_AT, url: "https://example.test/post" }] },
      [listItem("d-1", TITLE, "published", { publication_mode: "draft", publication_destination: "markdown_export" })],
    );

    expect(screen.getByText("Sent as draft")).toBeInTheDocument();
    expect(screen.getByText(`Sent as draft to Markdown file on ${date}`)).toBeInTheDocument();
    expect(screen.queryByText("Published")).toBeNull();
  });

  it("shows Published (live) with the date for a live publication in the draft detail", async () => {
    const date = new Date(PUBLISHED_AT).toLocaleDateString("en-US");
    await openStudio(
      "published",
      { publications: [{ mode: "live", status: "published", destination: "markdown_export", published_at: PUBLISHED_AT, url: "https://example.test/post" }] },
      [listItem("d-1", TITLE, "published", { publication_mode: "live", publication_destination: "markdown_export" })],
    );

    expect(screen.getByText(`Published (live) on ${date}`)).toBeInTheDocument();
    expect(screen.queryByText("Sent as draft")).toBeNull();
  });

  it("marks a Published posts row sent in draft mode, and no other row", async () => {
    const post = (id: string, title: string, mode: string | null): Json => ({
      id,
      draft_id: null,
      destination: "markdown_export",
      status: "published",
      url: `https://example.test/${id}`,
      title,
      published_at: PUBLISHED_AT,
      mode,
    });
    state.publications = [post("p-1", "Draft mode post", "draft"), post("p-2", "Live post", "live"), post("p-3", "Imported post", null)];
    await start();
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: /^Published posts/ }));
    await flush();

    await screen.findByText("Draft mode post");
    const row = (title: string) => within(screen.getByText(title).closest("li") as HTMLElement);
    expect(row("Draft mode post").getByText("Sent as draft")).toBeInTheDocument();
    expect(row("Live post").queryByText("Sent as draft")).toBeNull();
    expect(row("Imported post").queryByText("Sent as draft")).toBeNull();
  });
});

const WORKING = "Working… wait before you edit.";
const editFields = () => Array.from(document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("article input, article textarea"));
const stickyBar = () => within(document.querySelector("[class~='sticky']:not(header)") as HTMLElement);
const markOf = (el: HTMLElement) => el.className.split(/\s+/).find((c) => c.startsWith("mark-"));
const ensureEditing = () => {
  if (!screen.queryByLabelText("Title")) fireEvent.click(button("Edit text"));
};

describe("Edit fields are read-only while a request on the draft is pending", () => {
  const expectLocked = () => {
    expect(editFields()).toHaveLength(3);
    for (const f of editFields()) expect(f).toHaveAttribute("readonly");
    expect(screen.getByText(WORKING).closest("[role='status']")).not.toBeNull();
  };
  const expectOpen = () => {
    ensureEditing();
    expect(editFields()).toHaveLength(3);
    for (const f of editFields()) expect(f).not.toHaveAttribute("readonly");
    expect(screen.queryByText(WORKING)).toBeNull();
  };

  it("locks the fields during Full check", async () => {
    const release = hold("POST", "/api/v1/drafts/d-1/check");
    await openStudio("draft");
    fireEvent.click(button("Edit text"));
    expect(editFields()[0]).not.toHaveAttribute("readonly");
    fireEvent.click(button("Full check"));
    await flush();
    expectLocked();
    release();
    // The answer lands outside act: wait for the render, not for a fixed time.
    await waitFor(expectOpen);
  });

  it("frees the fields after a workspace switch while a check was running", async () => {
    const release = hold("POST", "/api/v1/drafts/d-1/check");
    await openStudio("draft");
    fireEvent.click(button("Full check"));
    await flush();
    fireEvent.click(workspaceNav().getByRole("button", { name: /Beta/ }));
    await flush();
    release();
    await flush();
    fireEvent.click(workspaceNav().getByRole("button", { name: /Acme/ }));
    await flush();
    fireEvent.click(mainNav().getByRole("button", { name: /^Drafts/ }));
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(TITLE) }));
    await screen.findByRole("heading", { level: 1, name: TITLE });
    await waitFor(expectOpen);
  });

  it("does not pull the person back to Drafts when the request ends", async () => {
    const release = hold("POST", "/api/v1/drafts/d-1/check");
    await openStudio("draft");
    fireEvent.click(button("Full check"));
    await flush();
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    await releaseAndSettle(release);
    expect(mainNav().getByRole("button", { name: "Settings" }).getAttribute("aria-current")).toBeTruthy();
  });

  it("keeps the unsaved draft on screen when an earlier import finishes", async () => {
    const release = hold("POST", "/api/v1/drafts/import");
    state.drafts = [listItem("d-1", TITLE, "draft")];
    state.studio = studioData("draft");
    await openDrafts();
    fireEvent.click(await screen.findByRole("button", { name: "Import draft" }));
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# Other" } });
    fireEvent.submit(screen.getByRole("form", { name: "Import draft" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: new RegExp(TITLE) }));
    await screen.findByRole("heading", { level: 1, name: TITLE });
    fireEvent.click(button("Edit text"));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });

    await releaseAndSettle(release);
    expect(screen.queryByLabelText("Title")).toHaveValue(TYPED);
  });

  it("keeps text typed while Approve & next opens the next draft", async () => {
    const release = hold("GET", "/api/v1/drafts/d-2");
    await openStudio("pass", {}, [listItem("d-1", TITLE, "pass"), listItem("d-2", "Other draft", "pass")]);
    // Only the next draft has a proposal: it must not show on the draft that stays.
    state.proposals = [{ id: "p-2", body_md: "A proposed line.", title: null, meta_description: null, note: "For the other draft", stale: false, kind: "draft_edit" }];
    fireEvent.click(button(/^Approve & next/));
    await flush();
    await flush();
    ensureEditing();
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });

    await releaseAndSettle(release);
    expect(screen.queryByLabelText("Title")).toHaveValue(TYPED);
    expect(screen.queryByText("For the other draft")).toBeNull();
  });

  it("locks the fields during Save", async () => {
    const release = hold("PATCH", "/api/v1/drafts/d-1");
    await openStudio("draft");
    fireEvent.click(button("Edit text"));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });
    fireEvent.click(button("Save changes"));
    await flush();
    expectLocked();
    release();
    // The answer lands outside act: wait for the render, not for a fixed time.
    await waitFor(expectOpen);
  });

  it("locks the fields while the Brief tab Write request is pending", async () => {
    await openStudio("pass");
    fireEvent.click(button("Edit text"));
    fireEvent.click(screen.getByRole("tab", { name: "Brief" }));
    // Write draft only previews the cost; Write now sends the request that opens a new draft.
    fireEvent.click(await screen.findByRole("button", { name: "Write draft" }));
    const release = hold("POST", "/write");
    fireEvent.click(await screen.findByRole("button", { name: "Write now" }));
    await flush();
    expectLocked();
    release();
    // The answer lands outside act: wait for the render, not for a fixed time.
    await waitFor(expectOpen);
  });

  it("keeps draft B on screen when draft A's requests finish after leaving A", async () => {
    state.studioTitles = { "d-2": "Other draft" };
    const release = hold("POST", "/api/v1/drafts/d-1/check");
    await openStudio("draft", {}, [listItem("d-1", TITLE, "draft"), listItem("d-2", "Other draft", "draft")]);
    fireEvent.click(button("Full check"));
    await flush();
    fireEvent.click(button("Back to drafts"));
    await flush();
    fireEvent.click(await screen.findByRole("button", { name: /Other draft/ }));
    await screen.findByRole("heading", { level: 1, name: "Other draft" });

    await releaseAndSettle(release);
    expect(screen.getByRole("heading", { level: 1, name: "Other draft" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1, name: TITLE })).toBeNull();
  });
});

describe("The sticky bar holds Save and Discard changes", () => {
  it("has one Save and one Discard changes there, disabled until the text changes", async () => {
    await openStudio("pass");
    fireEvent.click(button("Edit text"));

    expect(screen.getAllByRole("button", { name: "Save changes" })).toHaveLength(1);
    expect(stickyBar().getAllByRole("button", { name: "Save changes" })).toHaveLength(1);
    expect(stickyBar().getAllByRole("button", { name: "Discard changes" })).toHaveLength(1);
    expect(stickyBar().getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(stickyBar().getByRole("button", { name: "Discard changes" })).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });
    expect(stickyBar().getByRole("button", { name: "Save changes" })).toBeEnabled();
    expect(stickyBar().getByRole("button", { name: "Discard changes" })).toBeEnabled();
  });

  it("keeps a working Save after Back to reading with unsaved text", async () => {
    await openStudio("pass");
    fireEvent.click(button("Edit text"));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });
    fireEvent.click(button("Back to reading"));

    const save = stickyBar().getByRole("button", { name: "Save changes" });
    expect(save).toBeEnabled();
    fireEvent.click(save);
    await flush();
    expect(state.calls.some((c) => c.startsWith("PATCH /api/v1/drafts/d-1"))).toBe(true);
  });
});

describe("The notes drawer on a narrow screen says why actions wait", () => {
  it("shows the unsaved reason inside the dialog", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: false,
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
      onchange: null,
    }));
    await openStudio("pass");
    makeUnsaved();
    fireEvent.click(screen.getByRole("button", { name: /notes/i }));

    const dialog = await screen.findByRole("dialog", { name: /notes/i });
    expect(within(dialog).getByText(UNSAVED)).toBeInTheDocument();
  });
});

describe("Discarding a proposal", () => {
  it("reloads only the proposals, not the draft, and keeps the edit state", async () => {
    state.proposals = [{ id: "p-1", body_md: "# Retail growth guide\n\nA proposed line.", title: null, meta_description: null, note: "Try this", stale: false, kind: "draft_edit" }];
    await openStudio("pass");
    fireEvent.click(button("Edit text"));
    state.calls = [];

    const accept = button("Accept");
    const scope = within((accept.closest("li") ?? accept.parentElement) as HTMLElement);
    fireEvent.click(scope.getByRole("button", { name: /^Discard/ }));
    await flush();

    await waitFor(() => expect(state.calls.some((c) => c.startsWith("GET /api/v1/drafts/d-1/ai-proposals"))).toBe(true));
    await act(flush);
    expect(state.calls.some((c) => c.startsWith("POST /api/v1/drafts/d-1/ai-proposals/p-1/discard"))).toBe(true);
    expect(state.calls.filter((c) => c.startsWith("GET /api/v1/drafts/d-1?"))).toEqual([]);
    expect(state.calls.some((c) => c.startsWith("GET /api/v1/drafts/d-1/ai-proposals"))).toBe(true);
    expect(titleField().value).toBe(TITLE);
  });
});

describe("An image slot's text save waits for unsaved text", () => {
  it("disables Save text while the draft text is unsaved", async () => {
    const SLOT = { id: "social-1", purpose: "social", prompt: "A shop window", alt_text: "Shop window", aspect_ratio: "1:1", asset_url: null };
    await openStudio("pass", { draft: { ...(studioData("pass").draft as Json), image_slots: [SLOT] } });
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    const card = screen.getByLabelText("Asset delivered (https address)").closest("section") as HTMLElement;
    fireEvent.click(within(card).getByRole("button", { name: /^Edit/ }));
    fireEvent.change(card.querySelector("textarea") as HTMLTextAreaElement, { target: { value: "A new prompt" } });
    expect(within(card).getByRole("button", { name: "Save text" })).toBeEnabled();

    fireEvent.click(button("Edit text"));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });

    const save = within(card).getByRole("button", { name: "Save text" });
    const region = reason();
    expect(region).not.toBeNull();
    expect(save).toBeDisabled();
    expect((save.getAttribute("aria-describedby") ?? "").split(/\s+/)).toContain(region?.id);
  });
});

describe("The Drafts tab shows a page of cards, drafts needing action first", () => {
  const ACTION = ["draft", "evaluating", "revision", "reject", "pass"];
  const cards = () => screen.getAllByRole("button", { name: /Item \d+|Act \w+/ });

  it("shows 50 cards and Show more, then all 60", async () => {
    const others = Array.from({ length: 55 }, (_, n) => listItem(`d-${n + 100}`, `Item ${n + 1}`, "approved"));
    const needing = ACTION.map((status) => listItem(`d-${status}`, `Act ${status}`, status));
    state.drafts = [...needing, ...others];
    await openDrafts();

    await waitFor(() => expect(cards()).toHaveLength(50));
    const first = cards().slice(0, 5).map((c) => c.textContent ?? "");
    for (const status of ACTION) expect(first.some((text) => text.includes(`Act ${status}`))).toBe(true);

    fireEvent.click(button("Show more"));
    await flush();
    await waitFor(() => expect(cards()).toHaveLength(60));
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });
});

describe("The sent as draft chip looks the same on cards and in Published posts", () => {
  it("uses the card's mark class in Published posts", async () => {
    state.drafts = [listItem("d-9", "Sent post", "published", { publication_mode: "draft", publication_destination: "markdown_export" })];
    state.publications = [{ id: "p-1", draft_id: null, destination: "markdown_export", status: "published", url: "https://example.test/p-1", title: "Draft mode post", published_at: PUBLISHED_AT, mode: "draft" }];
    await openDrafts();
    const cardMark = markOf(await screen.findByText("Sent as draft"));
    expect(cardMark).toBe("mark-sourced");

    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: /^Published posts/ }));
    await flush();
    const row = within((await screen.findByText("Draft mode post")).closest("li") as HTMLElement);
    expect(markOf(row.getByText("Sent as draft"))).toBe(cardMark);
  });
});

describe("A live publication with a non-web address", () => {
  it("shows Published (live) as plain text, not a link", async () => {
    const date = new Date(PUBLISHED_AT).toLocaleDateString("en-US");
    await openStudio(
      "published",
      { publications: [{ mode: "live", status: "published", destination: "markdown_export", published_at: PUBLISHED_AT, url: "file:///x" }] },
      [listItem("d-1", TITLE, "published", { publication_mode: "live", publication_destination: "markdown_export" })],
    );

    const text = await screen.findByText(`Published (live) on ${date}`);
    expect(text.closest("a")).toBeNull();
  });
});

describe("A draft that did not pass is still on the board", () => {
  it("shows a rejected draft on Home in the Writing lane with Did not pass", async () => {
    state.drafts = [listItem("d-7", "Rejected post", "reject")];
    await start();

    await waitFor(() => expect(lane(/^Writing/).getByText("Rejected post")).toBeInTheDocument());
    expect(lane(/^Writing/).getByText("Did not pass")).toBeInTheDocument();
  });
});

describe("Only the newest open reaches the screen", () => {
  const TWO = [listItem("d-1", TITLE, "draft"), listItem("d-2", "Other draft", "draft")];
  const expectTypedOnOther = () => {
    // Still editing draft d-2: a replaced screen would remount out of edit mode.
    expect(screen.queryByLabelText("Title")).toHaveValue(TYPED);
    expect(window.location.pathname).toContain("d-2");
  };

  it("drops a slow first open after a second card was opened and edited", async () => {
    state.studioTitles = { "d-2": "Other draft" };
    state.drafts = TWO;
    state.studio = studioData("draft");
    await openDrafts();
    const release = hold("GET", "/api/v1/drafts/d-1");
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(TITLE) }));
    fireEvent.click(screen.getByRole("button", { name: /Other draft/ }));
    await screen.findByRole("heading", { level: 1, name: "Other draft" });
    makeUnsaved();

    await releaseAndSettle(release);
    expectTypedOnOther();
  });

  it("drops the draft an import opens after another draft was opened and edited", async () => {
    state.studioTitles = { "d-2": "Other draft", "d-9": "Imported draft" };
    state.drafts = TWO;
    state.studio = studioData("draft");
    await openDrafts();
    const release = hold("GET", "/api/v1/drafts/d-9");
    fireEvent.click(await screen.findByRole("button", { name: "Import draft" }));
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# Other" } });
    fireEvent.submit(screen.getByRole("form", { name: "Import draft" }));
    await waitFor(() => expect(state.calls.some((c) => c.includes("/drafts/d-9"))).toBe(true));
    fireEvent.click(screen.getByRole("button", { name: /Other draft/ }));
    await screen.findByRole("heading", { level: 1, name: "Other draft" });
    makeUnsaved();

    await releaseAndSettle(release);
    expectTypedOnOther();
  });
});

describe("While a request runs the actions wait", () => {
  it("disables Full check with the working line as its reason and sends one request", async () => {
    const release = hold("POST", "/api/v1/drafts/d-1/check");
    await openStudio("draft");
    fireEvent.click(button("Full check"));
    await flush();
    const region = screen.getByText(WORKING).closest("[role='status']") as HTMLElement;
    expect(button("Full check")).toBeDisabled();
    expect(button(/^Quick check/)).toBeDisabled();
    expect(region.id).toBeTruthy();
    expect((button("Full check").getAttribute("aria-describedby") ?? "").split(/\s+/)).toContain(region.id);
    fireEvent.click(button("Full check"));
    release();
    await waitFor(() => expect(screen.queryByText(WORKING)).toBeNull());
    expect(state.calls.filter((c) => c.startsWith("POST /api/v1/drafts/d-1/check"))).toHaveLength(1);
  });

  it("keeps the fields read-only until the view transition applied the new draft", async () => {
    await openStudio("draft");
    fireEvent.click(button("Edit text"));
    const queued: Array<() => void> = [];
    Object.assign(document, {
      startViewTransition: (update: () => void) => {
        let done: () => void = () => undefined;
        const updateCallbackDone = new Promise<void>((resolve) => {
          done = resolve;
        });
        queued.push(() => {
          act(update);
          done();
        });
        return { updateCallbackDone };
      },
    });
    try {
      fireEvent.click(button("Full check"));
      await waitFor(() => expect(queued.length).toBeGreaterThan(0));
      await flush();
      expect(titleField()).toHaveAttribute("readonly");
      queued.splice(0).forEach((run) => run());
      await waitFor(() => expect(screen.queryByText(WORKING)).toBeNull());
    } finally {
      delete (document as { startViewTransition?: unknown }).startViewTransition;
    }
  });
});

describe("Editing and focus", () => {
  it.each([["approved"], ["published"]])("disables Edit text with a reason for a %s draft", async (status) => {
    await openStudio(status);
    const edit = button("Edit text");
    expect(edit).toBeDisabled();
    expect(edit.getAttribute("title") || edit.getAttribute("aria-describedby")).toBeTruthy();
  });

  it("keeps keyboard focus on the edit toggle after Save remounts the studio", async () => {
    await openStudio("pass");
    fireEvent.click(button("Edit text"));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });
    button("Save changes").focus();
    state.studio = studioData("draft");
    fireEvent.click(button("Save changes"));
    await waitFor(() => expect(document.activeElement).toBe(button(/^(Edit text|Back to reading)$/)));
  });

  it("publishes the header height for the sticky bar", async () => {
    await openStudio("pass");
    expect(document.documentElement.style.getPropertyValue("--header-h")).toMatch(/px$/);
  });
});

describe("Leaving cancels an open that has not answered", () => {
  const openSlowly = async () => {
    state.drafts = [listItem("d-1", TITLE, "draft")];
    state.studio = studioData("draft");
    await openDrafts();
    const release = hold("GET", "/api/v1/drafts/d-1");
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(TITLE) }));
    await act(flush);
    return release;
  };
  const expectNoStudio = () => expect(screen.queryByRole("heading", { level: 1, name: TITLE })).toBeNull();

  it("stays on the tab the person went to", async () => {
    const release = await openSlowly();
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await act(flush);

    await releaseAndSettle(release);
    expect(mainNav().getByRole("button", { name: "Settings" })).toHaveAttribute("aria-current");
    expectNoStudio();
  });

  it("stays on the workspace and tab after a switch away and back", async () => {
    const release = await openSlowly();
    fireEvent.click(workspaceNav().getByRole("button", { name: /Beta/ }));
    await act(flush);
    fireEvent.click(workspaceNav().getByRole("button", { name: /Acme/ }));
    await act(flush);

    await releaseAndSettle(release);
    expect(mainNav().getByRole("button", { name: "Home" })).toHaveAttribute("aria-current");
    expectNoStudio();
  });

  it("stays on the page the browser Back button showed", async () => {
    const release = await openSlowly();
    window.history.pushState(null, "", "/");
    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await act(flush);

    await releaseAndSettle(release);
    expect(mainNav().getByRole("button", { name: "Home" })).toHaveAttribute("aria-current");
    expectNoStudio();
  });
});

describe("Publish, Approve and Decline wait for a running request", () => {
  const expectWaits = (name: string) => {
    const region = screen.getByText(WORKING).closest("[role='status']") as HTMLElement;
    expect(button(name)).toBeDisabled();
    expect((button(name).getAttribute("aria-describedby") ?? "").split(/\s+/)).toContain(region.id);
  };

  it("blocks Publish while the publish request runs, so it is sent once", async () => {
    const release = hold("POST", "/publish");
    await openStudio("approved");
    fireEvent.click(button("Publish"));
    const dialog = screen.getByRole("dialog", { hidden: true, name: /Publish/ });
    fireEvent.click(within(dialog).getByRole("button", { hidden: true, name: "Yes, publish" }));
    await act(flush);
    expectWaits("Publish");
    release();
    await waitFor(() => expect(screen.queryByText(WORKING)).toBeNull());
  });

  it("blocks Approve and Decline while the decision request runs", async () => {
    const release = hold("POST", "/decide");
    await openStudio("pass");
    fireEvent.click(button("Approve"));
    await act(flush);
    expectWaits("Approve");
    expectWaits("Decline");
    release();
    await waitFor(() => expect(screen.queryByText(WORKING)).toBeNull());
  });
});

describe("A failed save does not leave focus waiting", () => {
  it("does not move focus when the same draft opens again", async () => {
    await openStudio("draft");
    fireEvent.click(button("Edit text"));
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: TYPED } });
    state.fail = "PATCH";
    fireEvent.click(button("Save changes"));
    await waitFor(() => expect(state.calls.some((c) => c.startsWith("PATCH"))).toBe(true));
    await waitFor(() => expect(screen.queryByText(WORKING)).toBeNull());

    vi.spyOn(window, "confirm").mockReturnValue(true);
    fireEvent.click(button("Back to drafts"));
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(TITLE) }));
    await screen.findByRole("heading", { level: 1, name: TITLE });
    await act(flush);
    expect(document.activeElement).not.toBe(button("Edit text"));
  });
});

describe("Saved is said only after the server confirmed the save (#309)", () => {
  const NEEDS_CHECK = "Your edit needs a new quality check before approval.";

  it("waits for the answer", async () => {
    await openStudio("pass");
    makeUnsaved();
    const release = hold("PATCH", "/api/v1/drafts/d-1");
    fireEvent.click(button("Save changes"));
    await act(flush);
    expect(screen.queryByText(NEEDS_CHECK)).toBeNull();
    await releaseAndSettle(release);
    expect(screen.getByText(NEEDS_CHECK)).toBeInTheDocument();
  });

  it("shows one message when the save fails", async () => {
    await openStudio("pass");
    makeUnsaved();
    state.fail = "PATCH";
    fireEvent.click(button("Save changes"));
    await screen.findByRole("alert");
    await act(flush);
    expect(screen.queryByText(NEEDS_CHECK)).toBeNull();
    expect(screen.getAllByRole("alert")).toHaveLength(1);
  });
});

describe("A second broken paste is announced again (#331)", () => {
  it("renders a new alert on each press", async () => {
    render(
      <DraftStudio
        data={studioData("pass") as unknown as StudioDraft}
        error={null}
        onSave={vi.fn()}
        onCheck={vi.fn()}
        onApprove={vi.fn()}
        onPublish={vi.fn()}
        onAiPreview={vi.fn().mockResolvedValue({ prompt_text: "p", base_body_sha256: "", estimate: { status: "unknown", cost_usd: null, calls: 0 }, budget: { monthly_cap_usd: "1", monthly_spend_usd: "0", monthly_remaining_usd: "1" } })}
        onAiAccept={vi.fn()}
      />,
    );
    fireEvent.click(button("Send to AI"));
    fireEvent.click(await screen.findByRole("button", { name: "Preview prompt" }));
    fireEvent.change(await screen.findByLabelText("Paste the AI's answer"), { target: { value: '{"body_md": ' } });
    fireEvent.click(button("Show changes"));
    const first = document.getElementById("ai-paste-broken");
    expect(first).not.toBeNull();
    fireEvent.click(button("Show changes"));
    expect(document.getElementById("ai-paste-broken")).not.toBe(first);
  });
});
