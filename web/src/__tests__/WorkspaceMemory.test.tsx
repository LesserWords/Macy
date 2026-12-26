import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";
import { LAST_WORKSPACE_KEY } from "../lib/workspaceColor";

const WORKSPACES = [
  { workspace_id: "ws-1", slug: "acme", name: "Acme", role: "admin", color: "#a8204a" },
  { workspace_id: "ws-2", slug: "beta-shop", name: "Beta Shop", role: "admin", color: null },
];

function reply(path: string): unknown {
  if (path.startsWith("/api/v1/auth/me")) {
    return { user: { user_id: "u-1", email: "admin@example.test" }, workspaces: WORKSPACES };
  }
  if (path.startsWith("/api/v1/home")) {
    const id = new URL(path, "http://local").searchParams.get("workspace_id");
    const ws = WORKSPACES.find((w) => w.workspace_id === id) ?? WORKSPACES[0];
    return { workspace: ws, status: {}, enabled_capabilities: ["core-compliance", "editorial-pipeline"] };
  }
  if (path.startsWith("/api/v1/auth/providers")) return { google: false };
  if (path.startsWith("/api/v1/mcp/connect")) return { mcp_url: null };
  if (path.startsWith("/api/v1/campaign")) return { campaign: null };
  if (path.startsWith("/api/v1/brand")) return { brand: null };
  if (path.startsWith("/api/v1/integrations")) return { items: [], ports: [], presets: [] };
  if (path.startsWith("/api/v1/publications")) return { items: [], total: 0 };
  return { items: [] };
}

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Workspace memory and switch isolation", () => {
  it("opens the remembered workspace and skips requesting /home for the first one", async () => {
    localStorage.setItem(LAST_WORKSPACE_KEY, "ws-2");
    const paths: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        paths.push(path);
        return new Response(JSON.stringify(reply(path)), { status: 200 });
      }),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    const beta = within(nav).getByRole("button", { name: "Beta Shop" });
    await waitFor(() => expect(beta.getAttribute("aria-current")).toBe("true"));
    expect(paths.some((p) => p.includes("/api/v1/home?workspace_id=ws-2"))).toBe(true);
    expect(paths.some((p) => p.includes("/api/v1/home?workspace_id=ws-1"))).toBe(false);
  });

  it("falls back to the first workspace when the remembered id is no longer accessible", async () => {
    localStorage.setItem(LAST_WORKSPACE_KEY, "ws-gone");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => new Response(JSON.stringify(reply(path)), { status: 200 })),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    const acme = within(nav).getByRole("button", { name: "Acme" });
    await waitFor(() => expect(acme.getAttribute("aria-current")).toBe("true"));
    expect(screen.getByTestId("workspace-bar").style.getPropertyValue("--ws").trim().toLowerCase()).toBe("#a8204a");
  });

  it("stores the chosen workspace id when switching", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => new Response(JSON.stringify(reply(path)), { status: 200 })),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    fireEvent.click(within(nav).getByRole("button", { name: "Beta Shop" }));
    await waitFor(() => expect(localStorage.getItem(LAST_WORKSPACE_KEY)).toBe("ws-2"));
  });

  it("drops a late drafts response from the previous workspace", async () => {
    let resolveWs1Drafts: ((res: Response) => void) | null = null;
    vi.stubGlobal(
      "fetch",
      vi.fn((path: string) => {
        if (path === "/api/v1/drafts?workspace_id=ws-1") {
          return new Promise<Response>((resolve) => {
            resolveWs1Drafts = resolve;
          });
        }
        return Promise.resolve(new Response(JSON.stringify(reply(path)), { status: 200 }));
      }),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    await waitFor(() => expect(resolveWs1Drafts).not.toBeNull());

    fireEvent.click(within(nav).getByRole("button", { name: "Beta Shop" }));
    const beta = within(nav).getByRole("button", { name: "Beta Shop" });
    await waitFor(() => expect(beta.getAttribute("aria-current")).toBe("true"));

    resolveWs1Drafts!(
      new Response(
        JSON.stringify({
          items: [{ id: "d-1", status: "pass", payload: { title: "Acme draft" } }],
        }),
        { status: 200 },
      ),
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.queryByText("Acme draft")).toBeNull();
  });
});

type Override = (path: string, init?: RequestInit) => Promise<Response> | Response | undefined;

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

function stubApi(override: Override) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => override(path, init) ?? json(reply(path))),
  );
}

function deferred() {
  let resolve!: (res: Response) => void;
  let reject!: (err: Error) => void;
  const promise = new Promise<Response>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 20));

async function switchToBeta() {
  const nav = screen.getByRole("navigation", { name: "Workspace" });
  fireEvent.click(within(nav).getByRole("button", { name: "Beta Shop" }));
  await flush();
}

describe("Nothing of the workspace left behind reaches the next one", () => {
  it("drops a draft whose proposals request fails after the switch", async () => {
    const proposals = deferred();
    const draft = { id: "d-1", revision: 0, status: "pass", slug: "a", title: "Acme draft", meta_description: "", body_md: "Text." };
    const empty = { verdict: null, score: null, checks: {}, findings: [] };
    stubApi((path) => {
      if (path.includes("/ai-proposals")) return proposals.promise;
      if (path.startsWith("/api/v1/drafts/d-1"))
        return json({ draft, claims: [], checklist: empty, review: null, publication: null, has_publisher: false });
      if (path === "/api/v1/drafts?workspace_id=ws-1")
        return json({ items: [{ id: "d-1", status: "pass", payload: { title: "Acme draft" } }] });
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /Acme draft/ }));
    await flush();
    await switchToBeta();
    proposals.reject(new Error("network"));
    await flush();

    const main = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(main).getByRole("button", { name: "Drafts" }).getAttribute("aria-current")).toBeNull();
    expect(window.location.pathname).not.toContain("d-1");
  });

  it("clears the error of a failed idea decision on switch", async () => {
    stubApi((path) => {
      if (path === "/api/v1/ideas?workspace_id=ws-1")
        return json({ items: [{ id: "i-1", title: "Acme idea", total: 80 }] });
      if (path.includes("/decide")) return json({ code: "CONFLICT", user_message: "Acme decision failed" }, 409);
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
    await screen.findByText("Acme decision failed");
    await switchToBeta();

    expect(screen.queryByText("Acme decision failed")).toBeNull();
  });

  it("keeps the screen tabs and drops the old counts while the next workspace loads", async () => {
    const home = deferred();
    stubApi((path) => {
      if (path === "/api/v1/home?workspace_id=ws-2") return home.promise;
      if (path === "/api/v1/home?workspace_id=ws-1")
        return json({ workspace: WORKSPACES[0], status: { gate1_awaiting_count: 7 }, enabled_capabilities: ["editorial-pipeline"] });
      return undefined;
    });

    render(<App />);
    await screen.findAllByText("7");
    await switchToBeta();

    const main = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(main).getByRole("button", { name: "Ideas" })).toBeTruthy();
    expect(screen.queryByText("7")).toBeNull();
  });

  it("ignores an app test that answers after the switch", async () => {
    const test = deferred();
    const item = { port: "llm_writing", plugin: "openrouter", settings: {}, secrets: {}, last_test_status: null };
    stubApi((path) => {
      if (path.startsWith("/api/v1/integrations")) return json({ items: [item], ports: {}, presets: [] });
      if (path.includes("/integrations/llm_writing/test")) return test.promise;
      if (path.startsWith("/api/v1/capabilities"))
        return json({ available_capabilities: [], enabled_capabilities: ["editorial-pipeline"] });
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Settings" }));
    fireEvent.click(await screen.findByRole("button", { name: /^Connected Apps/ }));
    fireEvent.click(await screen.findByRole("button", { name: /^Test$|^Test (?!all)/ }));
    await switchToBeta();
    test.resolve(json({ ok: true }));
    await flush();

    expect(await screen.findByText("0 of 1 verified")).toBeTruthy();
  });
});

describe("A workspace that is still opening or failed to open", () => {
  it("says it is opening instead of showing an empty desk", async () => {
    stubApi((path) => (path === "/api/v1/home?workspace_id=ws-2" ? deferred().promise : undefined));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await switchToBeta();

    expect(screen.queryByText("Opening Beta Shop…")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /run now/i })).toBeNull();
  });

  it("says the workspace could not open and tries again", async () => {
    let failing = true;
    stubApi((path) =>
      failing && path === "/api/v1/home?workspace_id=ws-2" ? json({ code: "UNAVAILABLE" }, 503) : undefined,
    );

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await switchToBeta();
    expect(screen.queryByRole("alert")?.textContent).toContain("Could not open Beta Shop.");

    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });

  it("keeps the desk and says so when only a later request fails", async () => {
    stubApi((path) => (path === "/api/v1/drafts?workspace_id=ws-2" ? json({ code: "UNAVAILABLE" }, 503) : undefined));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await switchToBeta();

    expect(screen.queryByRole("alert")?.textContent).toContain("Some of Beta Shop did not load.");
    expect(screen.queryByRole("heading", { name: "Your desk" })).toBeTruthy();
  });

  it("puts focus on the workspace tab when trying again", async () => {
    stubApi((path) => (path === "/api/v1/home?workspace_id=ws-2" ? json({ code: "UNAVAILABLE" }, 503) : undefined));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await switchToBeta();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    const nav = screen.getByRole("navigation", { name: "Workspace" });
    expect(document.activeElement).toBe(within(nav).getByRole("button", { name: "Beta Shop" }));
  });
});

describe("Trying again and coming back", () => {
  it("loads the open screen again on Try again", async () => {
    window.history.replaceState(null, "", "/execucoes");
    let failing = true;
    let runsRequests = 0;
    stubApi((path) => {
      if (path.startsWith("/api/v1/runs")) runsRequests += 1;
      return failing && path === "/api/v1/home?workspace_id=ws-1" ? json({ code: "UNAVAILABLE" }, 503) : undefined;
    });

    render(<App />);
    await screen.findByRole("button", { name: "Try again" });
    await flush();
    const before = runsRequests;
    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await flush();

    expect(runsRequests).toBeGreaterThan(before);
  });

  it("keeps Run now busy when coming back while the run request is pending", async () => {
    window.history.replaceState(null, "", "/execucoes");
    const posted = deferred();
    stubApi((path, init) => (path === "/api/v1/runs" && init?.method === "POST" ? posted.promise : undefined));

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Run now" }));
    await switchToBeta();
    const nav = screen.getByRole("navigation", { name: "Workspace" });
    fireEvent.click(within(nav).getByRole("button", { name: "Acme" }));
    await flush();
    const main = screen.getByRole("navigation", { name: "Main navigation" });
    fireEvent.click(within(main).getByRole("button", { name: "Runs" }));

    const run = await screen.findByRole("button", { name: /Starting|Run now/ });
    expect((run as HTMLButtonElement).disabled).toBe(true);
  });

  it("frees Run now when the run request ends while another workspace is open", async () => {
    window.history.replaceState(null, "", "/execucoes");
    const posted = deferred();
    stubApi((path, init) => (path === "/api/v1/runs" && init?.method === "POST" ? posted.promise : undefined));

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Run now" }));
    await switchToBeta();
    posted.resolve(json({ run_id: "r-1" }));
    await flush();
    const nav = screen.getByRole("navigation", { name: "Workspace" });
    fireEvent.click(within(nav).getByRole("button", { name: "Acme" }));
    await flush();
    const main = screen.getByRole("navigation", { name: "Main navigation" });
    fireEvent.click(within(main).getByRole("button", { name: "Runs" }));

    const run = await screen.findByRole("button", { name: /Starting|Run now/ });
    expect((run as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("Retrying a partly loaded workspace", () => {
  const draft = { id: "d-1", revision: 0, status: "pass", slug: "a", title: "Acme draft", meta_description: "", body_md: "Text." };
  const empty = { verdict: null, score: null, checks: {}, findings: [] };
  let failing = true;
  const partly = (path: string) => {
    if (failing && path === "/api/v1/ideas?workspace_id=ws-1") return json({ code: "UNAVAILABLE" }, 503);
    if (path.includes("/ai-proposals")) return json({ items: [] });
    if (path.startsWith("/api/v1/drafts/d-1"))
      return json({ draft, claims: [], checklist: empty, review: null, publication: null, has_publisher: false });
    if (path === "/api/v1/drafts?workspace_id=ws-1")
      return json({ items: [{ id: "d-1", status: "pass", payload: { title: "Acme draft" } }] });
    return undefined;
  };

  beforeEach(() => {
    failing = true;
  });

  it("keeps the open draft and its unsaved text", async () => {
    stubApi(partly);

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /Acme draft/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Edit text" }));
    fireEvent.change(screen.getByDisplayValue("Text."), { target: { value: "Unsaved words" } });
    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await flush();

    expect(screen.queryByDisplayValue("Unsaved words")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("opens a draft clicked in the moment the list appears (#343)", async () => {
    // Bodies that are ready at once: the workspace and its lists then arrive in one render.
    failing = false;
    const body = async (path: string) => partly(path)?.json() ?? reply(path);
    const bodies = new Map<string, unknown>();
    for (const path of ["/api/v1/drafts?workspace_id=ws-1", "/api/v1/drafts/d-1", "/api/v1/drafts/d-1/ai-proposals"])
      bodies.set(path, await body(path));
    vi.stubGlobal("fetch", async (path: string) => {
      const ready = bodies.get(path) ?? bodies.get(path.split("?")[0]) ?? reply(path);
      return { ok: true, status: 200, json: async () => ready, text: async () => JSON.stringify(ready) };
    });
    // Clicks before the browser gets to paint, so before any effect that waits for the paint.
    const click = new MutationObserver(() => {
      const card = screen.queryByRole("button", { name: /Acme draft/ });
      if (!card) return;
      click.disconnect();
      card.click();
    });
    click.observe(document.body, { childList: true, subtree: true });

    render(<App />);

    expect(await screen.findByRole("button", { name: "Edit text" })).toBeTruthy();
  });

  it("leaves focus where the user moved it while the retry ran", async () => {
    const second = deferred();
    let calls = 0;
    stubApi((path) => {
      if (path === "/api/v1/ideas?workspace_id=ws-1") return ++calls === 1 ? json({ code: "UNAVAILABLE" }, 503) : second.promise;
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    await flush();
    const language = screen.getByRole("combobox", { name: "Language" });
    language.focus();
    second.resolve(json({ items: [] }));
    await flush();

    expect(screen.queryByRole("alert")).toBeNull();
    expect(document.activeElement).toBe(language);
  });

  it("shows the retry is running and says again when it fails", async () => {
    const second = deferred();
    let calls = 0;
    stubApi((path) => {
      if (path === "/api/v1/ideas?workspace_id=ws-1") return ++calls === 1 ? json({ code: "UNAVAILABLE" }, 503) : second.promise;
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    await flush();
    expect(screen.queryByRole("alert")?.textContent).toContain("Opening Acme…");

    second.resolve(json({ code: "UNAVAILABLE" }, 503));
    await flush();
    expect(screen.queryByRole("alert")?.textContent).toContain("Some of Acme did not load.");
  });
});

describe("What was in flight when the workspace changed", () => {
  const draft = { id: "d-1", revision: 0, status: "pass", slug: "a", title: "Acme draft", meta_description: "", body_md: "Text." };
  const empty = { verdict: null, score: null, checks: {}, findings: [] };
  const studioDraft = { draft, claims: [], checklist: empty, review: null, publication: null, has_publisher: false };

  afterEach(() => {
    delete (document as { startViewTransition?: unknown }).startViewTransition;
  });

  it("does not show a draft whose view transition runs after the switch", async () => {
    const queued: Array<() => void> = [];
    Object.assign(document, { startViewTransition: (update: () => void) => queued.push(update) });
    stubApi((path) => {
      if (path.includes("/ai-proposals")) return json({ items: [] });
      if (path.startsWith("/api/v1/drafts/d-1")) return json(studioDraft);
      if (path === "/api/v1/drafts?workspace_id=ws-1")
        return json({ items: [{ id: "d-1", status: "pass", payload: { title: "Acme draft" } }] });
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /Acme draft/ }));
    await flush();
    expect(queued.length).toBeGreaterThan(0);
    await switchToBeta();
    act(() => queued.forEach((update) => update()));

    const main = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(main).getByRole("button", { name: "Drafts" }).getAttribute("aria-current")).toBeNull();
    expect(screen.queryByText("Acme draft")).toBeNull();
  });

  it("does not ask the next workspace for a deep-linked draft of the one left", async () => {
    window.history.replaceState(null, "", "/rascunhos/d-1");
    const paths: string[] = [];
    stubApi((path) => {
      paths.push(path);
      return path === "/api/v1/drafts/d-1?workspace_id=ws-1" ? deferred().promise : undefined;
    });

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await switchToBeta();

    expect(paths).toContain("/api/v1/drafts/d-1?workspace_id=ws-1");
    expect(paths.filter((p) => p.startsWith("/api/v1/drafts/d-1") && p.includes("ws-2"))).toEqual([]);
  });

  it("keeps Run now busy until the run list has loaded again", async () => {
    window.history.replaceState(null, "", "/execucoes");
    let posted = false;
    stubApi((path, init) => {
      if (path === "/api/v1/runs" && init?.method === "POST") {
        posted = true;
        return json({});
      }
      if (posted && path.startsWith("/api/v1/runs?")) return deferred().promise;
      return undefined;
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Run now" }));
    await flush();

    const run = screen.getByRole("button", { name: /Starting|Run now/ }) as HTMLButtonElement;
    expect(run.disabled).toBe(true);
  });
});

describe("One-time values and the workspace that made them", () => {
  const secret = "whsec_acme_once";

  function stubSettings(post: (path: string) => Promise<Response> | Response) {
    const caps = ["editorial-pipeline", "team-collab"];
    stubApi((path, init) => {
      if (init?.method === "POST") return post(path);
      if (path.startsWith("/api/v1/home")) {
        const id = new URL(path, "http://local").searchParams.get("workspace_id");
        return json({ workspace: WORKSPACES.find((w) => w.workspace_id === id), status: {}, enabled_capabilities: caps });
      }
      if (path.startsWith("/api/v1/capabilities")) return json({ available_capabilities: [], enabled_capabilities: caps });
      return undefined;
    });
  }

  async function openPanel(card: RegExp, field: string) {
    const main = screen.getByRole("navigation", { name: "Main navigation" });
    fireEvent.click(within(main).getByRole("button", { name: "Settings" }));
    await flush();
    if (!screen.queryByLabelText(field)) fireEvent.click(screen.getByRole("button", { name: card }));
    await screen.findByLabelText(field);
  }
  const openHooks = () => openPanel(/^Webhooks/, "Address that receives events");

  async function addHook() {
    fireEvent.change(screen.getByLabelText("Address that receives events"), { target: { value: "https://hooks.example.test/a" } });
    fireEvent.click(screen.getByRole("button", { name: "Add webhook" }));
  }

  async function switchTo(name: string) {
    const nav = screen.getByRole("navigation", { name: "Workspace" });
    fireEvent.click(within(nav).getByRole("button", { name }));
    await flush();
  }

  it("keeps a secret that arrives after the switch for its own workspace", async () => {
    const created = deferred();
    stubSettings(() => created.promise);

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openHooks();
    await addHook();
    await switchTo("Beta Shop");
    created.resolve(json({ secret }));
    await flush();

    await openHooks();
    expect(screen.queryByText(secret)).toBeNull();

    await switchTo("Acme");
    await openHooks();
    expect(screen.queryByText(secret)).toBeTruthy();

    // Leaving Settings with its panel open clears it.
    fireEvent.click(within(screen.getByRole("navigation", { name: "Main navigation" })).getByRole("button", { name: "Home" }));
    await openHooks();
    expect(screen.queryByText(secret)).toBeNull();
  });

  it("forgets a secret that was on screen when the workspace changes", async () => {
    stubSettings(() => json({ secret }));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openHooks();
    await addHook();
    expect(await screen.findByText(secret)).toBeTruthy();

    await switchTo("Beta Shop");
    await openHooks();
    expect(screen.queryByText(secret)).toBeNull();
    await switchTo("Acme");
    await openHooks();
    expect(screen.queryByText(secret)).toBeNull();
  });

  it("forgets an invite link that was on screen when the workspace changes", async () => {
    stubSettings(() => json({ invite: { token: "invite-once" } }));
    const openTeam = () => openPanel(/^Features and team/, "Email to invite");

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openTeam();
    fireEvent.change(screen.getByLabelText("Email to invite"), { target: { value: "new@example.test" } });
    fireEvent.click(screen.getByRole("button", { name: "Send invite" }));
    expect(await screen.findByText(/invite=invite-once/)).toBeTruthy();

    await switchTo("Beta Shop");
    await openTeam();
    expect(screen.queryByText(/invite=invite-once/)).toBeNull();
    await switchTo("Acme");
    await openTeam();
    expect(screen.queryByText(/invite=invite-once/)).toBeNull();
  });

  it("keeps a secret whose panel was not open when the admin leaves Settings", async () => {
    stubSettings(() => json({ secret }));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openHooks();
    await addHook();
    expect(await screen.findByText(secret)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^Features and team/ }));
    await flush();
    const main = screen.getByRole("navigation", { name: "Main navigation" });
    fireEvent.click(within(main).getByRole("button", { name: "Home" }));
    await openHooks();

    expect(screen.queryByText(secret)).toBeTruthy();
  });

  it("forgets a secret on screen when the browser goes back", async () => {
    stubSettings(() => json({ secret }));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openHooks();
    await addHook();
    expect(await screen.findByText(secret)).toBeTruthy();
    window.history.replaceState(null, "", "/");
    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await flush();
    await openHooks();

    expect(screen.queryByText(secret)).toBeNull();
  });
});

describe("An unsaved campaign form stays with its workspace", () => {
  const caps = ["editorial-pipeline"];

  function stubCampaign(campaign: (path: string) => Promise<Response> | Response) {
    stubApi((path) => {
      if (path.startsWith("/api/v1/home")) {
        const id = new URL(path, "http://local").searchParams.get("workspace_id");
        return json({ workspace: WORKSPACES.find((w) => w.workspace_id === id), status: {}, enabled_capabilities: caps });
      }
      if (path.startsWith("/api/v1/capabilities")) return json({ available_capabilities: [], enabled_capabilities: caps });
      if (path.startsWith("/api/v1/campaign?")) return campaign(path);
      return undefined;
    });
  }

  async function openCampaign() {
    const main = screen.getByRole("navigation", { name: "Main navigation" });
    fireEvent.click(within(main).getByRole("button", { name: "Settings" }));
    await flush();
    if (!screen.queryByRole("button", { name: "Save campaign" }))
      fireEvent.click(screen.getByRole("button", { name: /^Campaign/ }));
    await flush();
  }

  async function switchTo(name: string) {
    const nav = screen.getByRole("navigation", { name: "Workspace" });
    fireEvent.click(within(nav).getByRole("button", { name }));
    await flush();
  }

  const monday = () => screen.getByRole("checkbox", { name: "Monday" }) as HTMLInputElement;

  beforeEach(() => sessionStorage.clear());

  it("shows the next workspace its own defaults and keeps the draft for the first", async () => {
    stubCampaign(() => json({ campaign: null }));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openCampaign();
    fireEvent.click(monday());

    await switchTo("Beta Shop");
    await openCampaign();
    expect(monday().checked).toBe(false);

    await switchTo("Acme");
    await openCampaign();
    expect(monday().checked).toBe(true);
  });

  it("does not show the form before the workspace campaign has loaded", async () => {
    const pending = deferred();
    stubCampaign((path) => (path.endsWith("ws-2") ? pending.promise : json({ campaign: null })));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openCampaign();
    await switchTo("Beta Shop");
    await openCampaign();

    expect(screen.queryByRole("button", { name: "Save campaign" })).toBeNull();
  });

  it("says the campaign did not load and tries again", async () => {
    let failing = true;
    stubCampaign(() => (failing ? json({ code: "UNAVAILABLE" }, 503) : json({ campaign: null })));

    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    await openCampaign();
    expect(screen.queryByText("Opening Acme…")).toBeNull();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeTruthy();

    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await flush();
    expect(screen.queryByRole("button", { name: "Save campaign" })).toBeTruthy();
  });
});

describe("A one-time value whose panel is not on screen yet", () => {
  it("stays when Settings is left while the workspace is still opening", async () => {
    const secret = "whsec_acme_once";
    const created = deferred();
    const reopened = deferred();
    let holdHome = false;
    const caps = ["editorial-pipeline"];
    const home = () => json({ workspace: WORKSPACES[0], status: {}, enabled_capabilities: caps });
    stubApi((path, init) => {
      if (init?.method === "POST") return created.promise;
      if (path === "/api/v1/home?workspace_id=ws-1") return holdHome ? reopened.promise : home();
      if (path.startsWith("/api/v1/capabilities")) return json({ available_capabilities: [], enabled_capabilities: caps });
      return undefined;
    });
    window.history.replaceState(null, "", "/configuracoes/webhooks");

    render(<App />);
    const field = "Address that receives events";
    fireEvent.change(await screen.findByLabelText(field), { target: { value: "https://hooks.example.test/a" } });
    fireEvent.click(screen.getByRole("button", { name: "Add webhook" }));
    const workspaces = () => within(screen.getByRole("navigation", { name: "Workspace" }));
    const screens = () => within(screen.getByRole("navigation", { name: "Main navigation" }));
    fireEvent.click(workspaces().getByRole("button", { name: "Beta Shop" }));
    await flush();
    created.resolve(json({ secret }));
    await flush();

    holdHome = true;
    fireEvent.click(workspaces().getByRole("button", { name: "Acme" }));
    await flush();
    fireEvent.click(screens().getByRole("button", { name: "Settings" }));
    await flush();
    fireEvent.click(screens().getByRole("button", { name: "Home" }));
    reopened.resolve(home());
    await flush();
    fireEvent.click(screens().getByRole("button", { name: "Settings" }));

    expect(await screen.findByText(secret)).toBeTruthy();
  });
});
