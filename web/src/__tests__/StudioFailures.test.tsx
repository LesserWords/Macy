import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const workspace = { workspace_id: "ws-1", slug: "acme", name: "Acme", role: "admin", color: null };
const CAPS = ["editorial-pipeline", "team-collab"];

const ctl = {
  failing: [] as string[],
  caps: CAPS,
  // Answers a request before the defaults, after the failing ones.
  on: undefined as undefined | ((path: string, init?: RequestInit) => Response | Promise<Response> | undefined),
};

function stub(failing: string[] = []) {
  ctl.failing = failing;
  ctl.caps = CAPS;
  ctl.on = undefined;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if ((init?.method ?? "GET") === "GET" && ctl.failing.some((p) => path.startsWith(p))) return json({ code: "UNAVAILABLE" }, 503);
      const own = ctl.on?.(path, init);
      if (own) return own;
      if (path.startsWith("/api/v1/auth/me")) return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces: [workspace] });
      if (path.startsWith("/api/v1/home")) return json({ workspace, status: {}, enabled_capabilities: ctl.caps });
      if (path.startsWith("/api/v1/capabilities"))
        return json({ available_capabilities: [{ slug: "team-collab", always_enabled: false }], enabled_capabilities: ctl.caps });
      if (path.startsWith("/api/v1/auth/providers")) return json({ google: false });
      if (path.startsWith("/api/v1/mcp/connect")) return json({ mcp_url: null });
      if (path.startsWith("/api/v1/campaign")) return json({ campaign: null });
      if (path.startsWith("/api/v1/brand")) return json({ brand: null });
      if (path.startsWith("/api/v1/integrations")) return json({ items: [], ports: {}, presets: [] });
      if (path.startsWith("/api/v1/publications")) return json({ items: [], total: 0 });
      return json({ items: [] });
    }),
  );
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const alertTexts = () => screen.queryAllByRole("alert").map((a) => a.textContent ?? "");
const hasAlert = (text: string) => alertTexts().some((t) => t.includes(text));
const findAlert = (text: string) => waitFor(() => expect(alertTexts().join(" | ")).toContain(text));
const alertOf = (text: string) => screen.getAllByRole("alert").find((a) => a.textContent?.includes(text)) as HTMLElement;
const mainNav = () => within(screen.getByRole("navigation", { name: "Main navigation" }));
const tile = (name: RegExp) => screen.getByRole("button", { name });

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
  sessionStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("A failed list load is an alert with a retry, never an empty state (#307)", () => {
  it.each([
    ["/execucoes", "/api/v1/runs", "The runs of Acme did not load.", "No runs yet."],
    ["/rascunhos", "/api/v1/drafts", "The drafts of Acme did not load.", "No drafts are waiting"],
    ["/ideias", "/api/v1/ideas", "The ideas of Acme did not load.", "No new ideas"],
  ])("%s with %s failing", async (path, prefix, message, empty) => {
    stub([prefix]);
    open(path);
    await findAlert(message);
    expect(screen.queryByText(empty, { exact: false })).toBeNull();

    ctl.failing = [];
    fireEvent.click(within(alertOf(message)).getByRole("button", { name: "Try again" }));

    expect(await screen.findByText(empty, { exact: false })).toBeTruthy();
    expect(hasAlert(message)).toBe(false);
  });

  it("says in the Home lanes what did not load", async () => {
    stub(["/api/v1/drafts"]);
    open("/");
    expect((await screen.findAllByText("The drafts of Acme did not load.")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Nothing being written.")).toBeNull();

    ctl.failing = [];
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Nothing being written.")).toBeTruthy();
    expect(screen.queryByText("The drafts of Acme did not load.")).toBeNull();
  });

  it("names what did not load in Portuguese", async () => {
    await i18n.changeLanguage("pt-BR");
    stub(["/api/v1/runs"]);
    open("/execucoes");
    await findAlert("As execuções de Acme não carregaram.");
  });

  it.each([
    [/^Published Posts/i, "/api/v1/publications", "The published posts of Acme did not load.", /0 published|No published posts/i],
    [/^Webhooks/, "/api/v1/webhooks", "The webhooks of Acme did not load.", /0 notification endpoints/i],
    [/^Features and team/, "/api/v1/members", "The features and team of Acme did not load.", /Team collaboration & roles/],
  ])("shows an alert in the %s panel", async (name, prefix, message, empty) => {
    stub([prefix]);
    open("/configuracoes");
    await waitFor(() => expect(tile(name)).toBeTruthy());
    fireEvent.click(tile(name));
    await findAlert(message);
    expect(screen.queryByText(empty)).toBeNull();

    ctl.failing = [];
    fireEvent.click(within(alertOf(message)).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(hasAlert(message)).toBe(false));
  });

  it("does not count a failed load as not done on the Home checklist", async () => {
    stub(["/api/v1/sources", "/api/v1/brand", "/api/v1/integrations", "/api/v1/publications"]);
    open("/");
    for (const what of ["trusted sources", "brand voice", "connected apps", "published posts"]) await findAlert(`The ${what} of Acme did not load.`);
    const list = within(screen.getByRole("list", { name: "Before your first run" }));
    expect(list.queryByText("Not done")).toBeNull();
    expect(list.queryByText(/0 of 0 verified/)).toBeNull();

    ctl.failing = [];
    fireEvent.click(list.getByRole("button", { name: "Try again" }));
    expect(await list.findByText("Add trusted sources")).toBeTruthy();
    expect(hasAlert("did not load")).toBe(false);
  });
});

describe("A failed action says so where the person clicked (#307)", () => {
  it.each([
    ["en-US", "Run now", "The run did not start: No campaign yet"],
    ["pt-BR", "Executar agora", "A execução não começou: No campaign yet"],
  ])("Run now on Home (%s)", async (lang, button, message) => {
    await i18n.changeLanguage(lang);
    stub();
    ctl.on = (path, init) =>
      path === "/api/v1/runs" && init?.method === "POST" ? json({ code: "INVALID", user_message: "No campaign yet" }, 400) : undefined;
    open("/");
    fireEvent.click(await screen.findByRole("button", { name: button }));
    await findAlert(message);
  });

  it("opening a draft from Home", async () => {
    stub();
    ctl.on = (path) => {
      if (path.startsWith("/api/v1/drafts/d-1")) return json({ code: "NOT_FOUND", user_message: "That draft is gone" }, 404);
      if (path.startsWith("/api/v1/drafts?")) return json({ items: [{ id: "d-1", status: "pass", payload: { title: "Shade trees" } }] });
      return undefined;
    };
    open("/");
    fireEvent.click(await screen.findByRole("button", { name: /Shade trees/ }));
    await findAlert("The draft did not open: That draft is gone");
  });

  const approved = (publication: object | null) => (path: string) =>
    path.startsWith("/api/v1/drafts/d-1?")
      ? json({
          draft: { id: "d-1", revision: 1, status: "approved", slug: "s", title: "Shade trees", meta_description: "", body_md: "Text." },
          claims: [],
          checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
          // The read route sends no publisher error (#322): only the publish answer has it.
          publication,
          has_publisher: true,
        })
      : undefined;

  it("says that the last publish failed when the draft opens", async () => {
    stub();
    ctl.on = approved({ status: "failed" });
    open("/rascunhos/d-1");
    await findAlert("Publishing failed.");
  });

  it("shows why a publish failed", async () => {
    stub();
    ctl.on = (path) =>
      path === "/api/v1/drafts/d-1/publish" ? json({ status: "failed", error: "Connection refused" }) : approved(null)(path);
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
    const dialog = screen.getByRole("dialog", { hidden: true, name: /Publish/ });
    fireEvent.click(within(dialog).getByRole("button", { hidden: true, name: "Yes, publish" }));
    await findAlert("Publishing failed: Connection refused");
  });

  it.each(["Approve", "Approve & next (1)"])("shows why the publish of %s failed (#366)", async (button) => {
    stub();
    let decided = false;
    let openedNext = false;
    ctl.on = (path) => {
      openedNext ||= path.startsWith("/api/v1/drafts/d-2");
      if (path === "/api/v1/drafts/d-1/decide") {
        decided = true;
        return json({ status: "approved", publication: { status: "failed", error: "Cancel the schedule there" } });
      }
      if (path.startsWith("/api/v1/drafts?")) return json({ items: [{ id: "d-2", status: "pass", payload: { title: "Oak" } }] });
      if (!path.startsWith("/api/v1/drafts/")) return undefined;
      const id = path.includes("/d-2") ? "d-2" : "d-1";
      return json({
        draft: { id, revision: 1, status: id === "d-1" && decided ? "approved" : "pass", slug: "s", title: "Shade trees", meta_description: "", body_md: "Text." },
        claims: [],
        checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
        publication: id === "d-1" && decided ? { status: "failed" } : null,
        has_publisher: true,
      });
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("button", { name: button }));
    await findAlert("Publishing failed: Cancel the schedule there");
    // The list reload that comes before "next" has settled: the person is still on this draft.
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(openedNext).toBe(false);
    await findAlert("Publishing failed: Cancel the schedule there");
  });

  it("shows why a run was blocked or failed", async () => {
    stub();
    const run = { trigger: "manual", stage: "research", cost_usd: "0", created_at: "2026-12-01T00:00:00Z" };
    ctl.on = (path) =>
      path.startsWith("/api/v1/runs")
        ? json({
            items: [
              { ...run, id: "r-1", status: "blocked", blocked_reason: "cap_reached", error: null },
              { ...run, id: "r-2", status: "failed", blocked_reason: null, error: { message: "Feed timed out" } },
            ],
          })
        : undefined;
    open("/execucoes");
    expect(await screen.findByText("The cost limit of the run was reached.")).toBeTruthy();
    expect(screen.queryByText("Feed timed out")).toBeTruthy();
  });
});

describe("Settings stays truthful around writes and reloads", () => {
  const SAVED_BUT = "Your change was saved, but Acme did not reload.";
  const BRAND = { brand: { payload: { voice: "Warm and plain", positioning: "For small shops" } } };
  const SOURCE = { id: "s-1", name: "Desk News", domain: "news.example.test", url: "https://news.example.test/", fetch_mode: "feed", feed_url: null, tier: 1, role: "news", locales: ["en-US"], topics: null, enabled: true };
  const deferred = () => {
    let release!: (res: Response) => void;
    return { promise: new Promise<Response>((resolve) => (release = resolve)), release: (res: Response) => release(res) };
  };
  const isWrite = (init?: RequestInit) => init?.method !== undefined && init.method !== "GET";

  it("does not let an older capabilities read undo a later toggle", async () => {
    stub();
    let on = false;
    let held: ReturnType<typeof deferred> | null = null;
    const caps = (enabled: string[]) =>
      json({ available_capabilities: [{ slug: "seo-audit", always_enabled: false }], enabled_capabilities: enabled });
    ctl.on = (path, init) => {
      if (path.startsWith("/api/v1/admin/capabilities") && isWrite(init)) {
        on = true;
        ctl.caps = [...CAPS, "seo-audit"];
        return json({});
      }
      if (!path.startsWith("/api/v1/capabilities")) return undefined;
      if (held) {
        const parked = held;
        held = null;
        return parked.promise;
      }
      return caps(on ? [...CAPS, "seo-audit"] : CAPS);
    };
    open("/configuracoes/recursos");
    await screen.findByRole("switch", { name: /SEO/i });
    fireEvent.click(mainNav().getByRole("button", { name: "Home" }));
    const old = deferred();
    held = old;
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    const tileButton = await screen.findByRole("button", { name: /^Features and team/ });
    if (tileButton.getAttribute("aria-expanded") !== "true") fireEvent.click(tileButton);
    fireEvent.click(await screen.findByRole("switch", { name: /SEO/i }));
    await waitFor(() => expect((screen.getByRole("switch", { name: /SEO/i }) as HTMLInputElement).checked).toBe(true));

    old.release(caps(CAPS));
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect((screen.getByRole("switch", { name: /SEO/i }) as HTMLInputElement).checked).toBe(true);
  });

  it("disables Edit on a source while the sources are being reloaded", async () => {
    stub();
    const reload = deferred();
    let written = false;
    ctl.on = (path, init) => {
      if (isWrite(init)) {
        written = true;
        return json({});
      }
      if (!path.startsWith("/api/v1/sources")) return undefined;
      return written ? reload.promise : json({ items: [SOURCE] });
    };
    open("/configuracoes/fontes");
    const edit = () => screen.getByRole("button", { name: "Edit Desk News" }) as HTMLButtonElement;
    await screen.findByRole("button", { name: "Edit Desk News" });

    fireEvent.click(screen.getByRole("checkbox", { name: "Use Desk News" }));

    await waitFor(() => expect(edit().disabled).toBe(true));
    const note = screen.getByText("Reloading the sources…");
    expect(edit().getAttribute("aria-describedby")).toBe(note.id);
    reload.release(json({ items: [{ ...SOURCE, enabled: false }] }));
    await waitFor(() => expect(edit().disabled).toBe(false));
  });

  it("keeps the form of a newer write when the reload of an older one fails", async () => {
    stub();
    const homes = [deferred(), deferred()];
    let writes = 0;
    let parked = 0;
    ctl.on = (path, init) => {
      if (isWrite(init)) {
        writes += 1;
        return json({});
      }
      if (path.startsWith("/api/v1/brand")) return json(BRAND);
      // Each write reloads the workspace first: park that read, one per write.
      if (path.startsWith("/api/v1/home") && parked < writes) return homes[parked++].promise;
      return undefined;
    };
    open("/configuracoes/marca");
    const save = () => screen.getByRole("button", { name: "Save brand" });
    await screen.findByRole("button", { name: "Save brand" });
    fireEvent.click(save());
    await waitFor(() => expect(parked).toBe(1));
    fireEvent.click(save());
    await waitFor(() => expect(parked).toBe(2));

    homes[0].release(json({ code: "UNAVAILABLE" }, 503));
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(screen.queryByRole("button", { name: "Save brand" })).toBeTruthy();
    expect(hasAlert(SAVED_BUT)).toBe(false);
  });

  it.each([
    ["en-US", "Save brand", "Home", "Settings", "Your change was saved, but Acme did not reload."],
    ["pt-BR", "Salvar marca", "Início", "Configurações", "Sua alteração foi salva, mas Acme não recarregou."],
  ])("drops 'saved but not reloaded' after a later successful reload (%s)", async (lang, save, home, settings, message) => {
    await i18n.changeLanguage(lang);
    stub();
    ctl.on = (path, init) => {
      if (isWrite(init) && path.startsWith("/api/v1/admin/brand")) {
        ctl.failing = ["/api/v1/brand"];
        return json({});
      }
      return path.startsWith("/api/v1/brand") ? json(BRAND) : undefined;
    };
    open("/configuracoes/marca");
    fireEvent.click(await screen.findByRole("button", { name: save }));
    await findAlert(message);

    ctl.failing = [];
    fireEvent.click(screen.getByRole("button", { name: home }));
    fireEvent.click(screen.getByRole("button", { name: settings }));

    await waitFor(() => expect(hasAlert(message)).toBe(false));
  });

  it("keeps the message of a refused write when a panel is retried", async () => {
    stub(["/api/v1/brand"]);
    ctl.on = (_path, init) =>
      isWrite(init) ? json({ code: "INVALID", user_message: "That address is refused" }, 400) : undefined;
    open("/configuracoes/fontes");
    fireEvent.change(await screen.findByLabelText("Source name"), { target: { value: "Desk" } });
    fireEvent.change(screen.getByLabelText("Address", { exact: true }), { target: { value: "https://a.example.test/" } });
    fireEvent.click(screen.getByRole("button", { name: "Save source" }));
    await findAlert("That address is refused");
    fireEvent.click(tile(/^Brand Voice/));
    await findAlert("The brand voice of Acme did not load.");

    ctl.failing = [];
    fireEvent.click(within(alertOf("The brand voice of Acme")).getByRole("button", { name: "Try again" }));
    await screen.findByRole("button", { name: "Save brand" });

    expect(hasAlert("That address is refused")).toBe(true);
  });
});

describe("Review findings: failures name the right thing", () => {
  const card = (id: string, title: string) => ({ id, status: "draft", payload: { title } });
  const studio = (id: string, title: string) =>
    json({
      draft: { id, revision: 1, status: "draft", slug: id, title, meta_description: "", body_md: "Text." },
      claims: [],
      checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
      publication: null,
      has_publisher: false,
    });
  const deferred = () => {
    let release!: (res: Response) => void;
    return { promise: new Promise<Response>((resolve) => (release = resolve)), release: (res: Response) => release(res) };
  };
  const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

  it("does not say a queued run did not start when only the list read fails", async () => {
    stub();
    ctl.on = (path, init) => {
      if (path === "/api/v1/runs" && init?.method === "POST") {
        ctl.failing = ["/api/v1/runs"];
        return json({});
      }
      return undefined;
    };
    open("/");
    fireEvent.click(await screen.findByRole("button", { name: "Run now" }));
    await waitFor(() => expect(ctl.failing.length).toBe(1));
    await settle();

    expect(hasAlert("The run did not start")).toBe(false);
    fireEvent.click(mainNav().getByRole("button", { name: "Runs" }));
    await findAlert("The runs of Acme did not load.");
  });

  it("does not report a late action failure as a draft that did not open", async () => {
    stub();
    const check = deferred();
    ctl.on = (path) => {
      if (path === "/api/v1/drafts/d-1/check") return check.promise;
      if (path.startsWith("/api/v1/drafts?")) return json({ items: [card("d-1", "Shade trees")] });
      if (path.startsWith("/api/v1/drafts/d-1?")) return studio("d-1", "Shade trees");
      return undefined;
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("button", { name: "Full check" }));
    fireEvent.click(screen.getByRole("button", { name: "Back to drafts" }));
    await screen.findByRole("button", { name: /Shade trees/ });

    check.release(json({ code: "CAP", user_message: "Budget cap reached" }, 400));
    await settle();

    expect(hasAlert("did not open")).toBe(false);
  });

  it("says that another draft did not open while one is already open", async () => {
    stub();
    ctl.on = (path) => {
      if (path.startsWith("/api/v1/drafts?")) return json({ items: [card("d-1", "Shade trees"), card("d-2", "Rain barrels")] });
      if (path.startsWith("/api/v1/drafts/d-1?")) return studio("d-1", "Shade trees");
      if (path.startsWith("/api/v1/drafts/d-2")) return json({ code: "NOT_FOUND", user_message: "That draft is gone" }, 404);
      return undefined;
    };
    open("/rascunhos/d-1");
    await screen.findByRole("button", { name: "Full check" });
    fireEvent.click(mainNav().getByRole("button", { name: "Home" }));
    fireEvent.click(await screen.findByRole("button", { name: /Rain barrels/ }));

    await findAlert("The draft did not open: That draft is gone");
  });

  it("says that a draft did not open when the network is down", async () => {
    stub();
    ctl.on = (path) => {
      if (path.startsWith("/api/v1/drafts?")) return json({ items: [card("d-1", "Shade trees")] });
      if (path.startsWith("/api/v1/drafts/d-1")) return Promise.reject(new TypeError("Failed to fetch"));
      return undefined;
    };
    open("/");
    fireEvent.click(await screen.findByRole("button", { name: /Shade trees/ }));

    await findAlert("The draft did not open: Failed to fetch");
  });

  it("ignores an overtaken capabilities answer whole, panels included", async () => {
    stub();
    ctl.caps = ["team-collab"];
    let held: ReturnType<typeof deferred> | null = null;
    const caps = (enabled: string[]) =>
      json({ available_capabilities: [{ slug: "editorial-pipeline", always_enabled: false }], enabled_capabilities: enabled });
    ctl.on = (path, init) => {
      if (path.startsWith("/api/v1/admin/capabilities") && init?.method !== "GET") {
        ctl.caps = CAPS;
        return json({});
      }
      if (path.startsWith("/api/v1/campaign")) return json({ campaign: null });
      if (!path.startsWith("/api/v1/capabilities")) return undefined;
      if (held) {
        const parked = held;
        held = null;
        return parked.promise;
      }
      return caps(ctl.caps);
    };
    open("/configuracoes/recursos");
    await screen.findByRole("switch", { name: /editorial|content pipeline/i });
    fireEvent.click(mainNav().getByRole("button", { name: "Home" }));
    const old = deferred();
    held = old;
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    const features = await screen.findByRole("button", { name: /^Features and team/ });
    if (features.getAttribute("aria-expanded") !== "true") fireEvent.click(features);
    fireEvent.click(await screen.findByRole("switch", { name: /editorial|content pipeline/i }));
    fireEvent.click(await screen.findByRole("button", { name: /^Campaign/ }));
    await screen.findByRole("button", { name: "Save campaign" });

    old.release(caps(["team-collab"]));
    await settle();

    expect(screen.queryByRole("button", { name: "Save campaign" })).toBeTruthy();
  });

  it("keeps 'saved but not reloaded' when an older reload works afterwards", async () => {
    stub();
    const older = deferred();
    let writes = 0;
    let parked = false;
    let reads = 0;
    const brand = { brand: { payload: { voice: "Warm and plain", positioning: "For small shops" } } };
    ctl.on = (path, init) => {
      if (init?.method !== undefined && init.method !== "GET") {
        writes += 1;
        return json({});
      }
      if (!path.startsWith("/api/v1/brand")) return undefined;
      // The first write reads brand twice: with the workspace, then with Settings. Park the second.
      if (writes === 1 && ++reads === 2) {
        parked = true;
        return older.promise;
      }
      return writes >= 2 ? json({ code: "UNAVAILABLE" }, 503) : json(brand);
    };
    open("/configuracoes/marca");
    fireEvent.click(await screen.findByRole("button", { name: "Save brand" }));
    await waitFor(() => expect(parked).toBe(true));
    fireEvent.click(screen.getByRole("button", { name: "Save brand" }));
    await findAlert("Your change was saved, but Acme did not reload.");

    older.release(json(brand));
    await settle();

    expect(hasAlert("Your change was saved, but Acme did not reload.")).toBe(true);
  });
});

describe("Delta review: an action keeps its own result, retries keep focus", () => {
  const draft = (id: string, status: string, title: string) =>
    json({
      draft: { id, revision: 1, status, slug: id, title, meta_description: "", body_md: "Text." },
      claims: [],
      checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
      publication: null,
      has_publisher: true,
    });
  const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

  it("keeps the publish reason when the list reload after it fails", async () => {
    stub();
    ctl.on = (path) => {
      if (path === "/api/v1/drafts/d-1/publish") {
        ctl.failing = ["/api/v1/home"];
        return json({ status: "failed", error: "Connection refused" });
      }
      return path.startsWith("/api/v1/drafts/d-1?") ? draft("d-1", "approved", "Shade trees") : undefined;
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
    const dialog = screen.getByRole("dialog", { hidden: true, name: /Publish/ });
    fireEvent.click(within(dialog).getByRole("button", { hidden: true, name: "Yes, publish" }));
    await waitFor(() => expect(ctl.failing.length).toBe(1));
    await settle();

    expect(alertTexts().join(" | ")).toContain("Publishing failed: Connection refused");
  });

  it("moves to the next draft after an approve whose list reload fails", async () => {
    stub();
    ctl.on = (path) => {
      if (path === "/api/v1/drafts/d-1/decide") {
        ctl.failing = ["/api/v1/home"];
        return json({});
      }
      if (path.startsWith("/api/v1/drafts?"))
        return json({ items: ["d-1", "d-2"].map((id) => ({ id, status: "pass", payload: { title: `Draft ${id}` } })) });
      if (path.startsWith("/api/v1/drafts/d-1?")) return draft("d-1", "pass", "Draft d-1");
      if (path.startsWith("/api/v1/drafts/d-2?")) return draft("d-2", "pass", "Draft d-2");
      return undefined;
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("button", { name: "Approve & next (1)" }));

    expect(await screen.findByRole("heading", { name: "Draft d-2" })).toBeTruthy();
    expect(hasAlert("UNAVAILABLE")).toBe(false);
    expect(hasAlert("Request failed")).toBe(false);
  });

  it("moves focus to the list heading after Try again works", async () => {
    stub(["/api/v1/runs"]);
    open("/execucoes");
    await findAlert("The runs of Acme did not load.");
    const retry = within(alertOf("The runs of Acme")).getByRole("button", { name: "Try again" });
    retry.focus();

    ctl.failing = [];
    fireEvent.click(retry);

    await waitFor(() => expect(document.activeElement?.tagName).toBe("H2"));
  });

  it("shows the checklist retry as busy and moves focus to it when it works", async () => {
    stub(["/api/v1/sources"]);
    open("/");
    await findAlert("The trusted sources of Acme did not load.");
    const list = () => within(screen.getByRole("list", { name: "Before your first run" }));
    const retry = list().getByRole("button", { name: "Try again" });
    let release!: (res: Response) => void;
    const held = new Promise<Response>((resolve) => (release = resolve));
    ctl.failing = [];
    ctl.on = (path) => (path.startsWith("/api/v1/sources") ? held : undefined);
    retry.focus();
    fireEvent.click(retry);

    await waitFor(() => expect(retry.getAttribute("aria-disabled")).toBe("true"));
    expect(list().getByRole("status").textContent).toContain("Acme");
    release(json({ items: [] }));

    await waitFor(() => expect(document.activeElement?.id).toBe("first-run"));
  });
});

describe("Notices about a reload name only what is really out of date (#331)", () => {
  const SAVED_BUT = "Your change was saved, but Acme did not reload.";
  const BRAND = { brand: { payload: { voice: "Warm", positioning: "Small shops" } } };
  const SOURCE = { id: "s-1", name: "Desk News", domain: "news.example.test", url: "https://news.example.test/", fetch_mode: "feed", feed_url: null, tier: 1, role: "news", locales: ["en-US"], topics: null, enabled: true };
  const settle = () => new Promise((resolve) => setTimeout(resolve, 20));
  const held = () => {
    let release!: (res: Response) => void;
    return { promise: new Promise<Response>((resolve) => (release = resolve)), release: (res: Response) => release(res) };
  };

  it("does not say not reloaded when a later reload already read the value", async () => {
    stub();
    const first = held();
    let writes = 0;
    let parked = false;
    ctl.on = (path, init) => {
      if (init?.method && init.method !== "GET") {
        writes += 1;
        return json({});
      }
      if (path.startsWith("/api/v1/brand")) return json(BRAND);
      if (path.startsWith("/api/v1/sources")) return json({ items: [SOURCE] });
      if (path.startsWith("/api/v1/home") && writes === 1 && !parked) {
        parked = true;
        return first.promise;
      }
      return undefined;
    };
    open("/configuracoes/marca");
    fireEvent.click(await screen.findByRole("button", { name: "Save brand" }));
    await waitFor(() => expect(parked).toBe(true));
    fireEvent.click(tile(/^Trusted Sources/));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Use Desk News" }));
    await settle();

    first.release(json({ code: "UNAVAILABLE" }, 503));
    await settle();

    expect(hasAlert(SAVED_BUT)).toBe(false);
  });

  it("shows no reload banner on a workspace that was left and opened again", async () => {
    stub();
    const reload = held();
    let checked = false;
    let parked = false;
    const beta = { ...workspace, workspace_id: "ws-2", slug: "beta", name: "Beta Shop" };
    const draft = {
      draft: { id: "d-1", revision: 1, status: "draft", slug: "s", title: "Shade trees", meta_description: "", body_md: "Text." },
      claims: [],
      checklist: { verdict: null, score: null, checks: {}, findings: [] },
      publication: null,
      has_publisher: false,
    };
    ctl.on = (path) => {
      if (path.startsWith("/api/v1/auth/me"))
        return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces: [workspace, beta] });
      if (path === "/api/v1/drafts/d-1/check") {
        checked = true;
        return json({});
      }
      if (path.startsWith("/api/v1/drafts/d-1?")) return json(draft);
      if (checked && !parked && path.startsWith("/api/v1/home")) {
        parked = true;
        return reload.promise;
      }
      return undefined;
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("button", { name: "Full check" }));
    await waitFor(() => expect(parked).toBe(true));
    const workspaces = () => within(screen.getByRole("navigation", { name: "Workspace" }));
    fireEvent.click(workspaces().getByRole("button", { name: "Beta Shop" }));
    await settle();
    fireEvent.click(workspaces().getByRole("button", { name: "Acme" }));
    await settle();

    reload.release(json({ code: "UNAVAILABLE" }, 503));
    await settle();

    expect(hasAlert("did not load")).toBe(false);
  });
});

describe("A brief that was written never reads as failed (#352)", () => {
  const draft = (id: string, title: string) => ({
    draft: { id, revision: 1, status: "pass", slug: id, title, meta_description: "", body_md: "Text." },
    claims: [],
    checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
    publication: null,
    has_publisher: false,
    brief: { id: "b-1", opportunity_id: "o-1" },
  });
  const slots = [{ id: "hero", purpose: "hero", prompt: "Shop front", alt_text: "Shop", aspect_ratio: "16:9" }];
  const estimate = { estimate: { status: "estimated", cost_usd: "0.01", calls: 1 }, budget: { monthly_remaining_usd: "9" } };
  const brief = { brief: { id: "b-1", version: 1, payload: { topic: "Trees" }, keywords: [] }, versions: [{ id: "b-1", version: 1 }], draft_id: "d-1" };
  const settle = () => new Promise((resolve) => setTimeout(resolve, 20));
  let written = 0;

  /** Writes the brief; the answer names draft `made`, and then `failing` reads fail. */
  async function write(made: string, failing: string[], refuse = false) {
    stub();
    written = 0;
    ctl.on = (path, init) => {
      if (path === "/api/v1/briefs/b-1/write") {
        if (String(init?.body).includes("preview")) return json(estimate);
        if (refuse) return json({ code: "INVALID", user_message: "That brief was replaced" }, 400);
        written += 1;
        ctl.failing = failing;
        return json({ draft: { id: made } });
      }
      if (path.startsWith("/api/v1/ideas/o-1/brief")) return json(brief);
      if (path.startsWith("/api/v1/drafts/d-1?")) return json(draft("d-1", "Shade trees"));
      if (path.startsWith("/api/v1/drafts/d-2?")) return json(draft("d-2", "Rain barrels"));
      return undefined;
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("tab", { name: "Brief" }));
    fireEvent.click(await screen.findByRole("button", { name: "Write draft" }));
    fireEvent.click(await screen.findByRole("button", { name: "Write now" }));
    await settle();
  }

  it("keeps the write when only the list reload fails", async () => {
    await write("d-1", ["/api/v1/home"]);

    await findAlert("Some of Acme did not load.");
    expect(hasAlert("Request failed")).toBe(false);
    expect(screen.queryByRole("button", { name: "Write now" })).toBeNull();
    expect(written).toBe(1);
  });

  it("says that the new draft did not open, not that the write failed", async () => {
    await write("d-2", ["/api/v1/drafts/d-2"]);

    await findAlert("The draft was written but did not open:");
    // In the panel, because on a phone it covers the rest of the page.
    expect(screen.getByRole("button", { name: "Write draft" }).closest("section")?.textContent).toContain("The draft was written but did not open:");
    expect(screen.queryByRole("button", { name: "Write now" })).toBeNull();
    expect(written).toBe(1);
  });

  it.each([
    ["in the panel", null],
    ["on the page, when the panel is closed", "Findings"],
  ])("says %s that unsaved text kept the new draft from opening", async (_where, leaveFor) => {
    stub();
    let answer: ((res: Response) => void) | undefined;
    ctl.on = (path, init) => {
      if (path === "/api/v1/briefs/b-1/write")
        return String(init?.body).includes("preview") ? json(estimate) : new Promise<Response>((resolve) => (answer = resolve));
      // The message does not wait for the lists.
      if (answer && path.startsWith("/api/v1/home")) return new Promise<Response>(() => {});
      if (path.startsWith("/api/v1/ideas/o-1/brief")) return json(brief);
      const first = draft("d-1", "Shade trees");
      if (path.startsWith("/api/v1/drafts/d-1?")) return json({ ...first, draft: { ...first.draft, image_slots: slots } });
      if (path.startsWith("/api/v1/drafts/d-2?")) return json(draft("d-2", "Rain barrels"));
      return undefined;
    };
    open("/rascunhos/d-1");
    fireEvent.click(await screen.findByRole("tab", { name: "Brief" }));
    fireEvent.click(await screen.findByRole("button", { name: "Write draft" }));
    fireEvent.click(await screen.findByRole("button", { name: "Write now" }));
    fireEvent.change(screen.getByLabelText("Asset delivered (https address)"), { target: { value: "https://example.com/a.webp" } });
    if (leaveFor) fireEvent.click(screen.getByRole("tab", { name: leaveFor }));
    answer?.(json({ draft: { id: "d-2" } }));

    await findAlert("The draft was written. Open it from Drafts; unsaved changes kept it from opening here.");
    expect(alertTexts().filter((text) => text.includes("The draft was written")).length).toBe(1);
    expect(screen.getByRole("heading", { level: 1, name: "Shade trees" })).toBeTruthy();
    expect((screen.getByLabelText("Asset delivered (https address)") as HTMLInputElement).value).toBe("https://example.com/a.webp");
    expect(screen.queryByRole("button", { name: "Write now" })).toBeNull();

    // Beside the button that would pay again, also when the tab was closed meanwhile.
    fireEvent.click(screen.getByRole("tab", { name: "Brief" }));
    const section = (await screen.findByRole("button", { name: "Write draft" })).closest("section");
    expect(section?.textContent).toContain("The draft was written. Open it from Drafts");
    expect(alertTexts().filter((text) => text.includes("The draft was written")).length).toBe(1);
  });

  it("still says why the server refused a write", async () => {
    await write("d-2", [], true);

    await findAlert("That brief was replaced");
    expect(screen.getByRole("button", { name: "Write now" })).toBeTruthy();
  });
});

describe("An idea decision that worked says when the list did not reload (#353)", () => {
  it.each([
    ["Home", "/"],
    ["Ideas", "/ideias"],
  ])("on %s", async (_screen, path) => {
    stub();
    ctl.on = (url, init) => {
      if (url === "/api/v1/ideas/o-1/decide" && init?.method === "POST") {
        ctl.failing = ["/api/v1/home"];
        return json({});
      }
      return url.startsWith("/api/v1/ideas?") ? json({ items: [{ id: "o-1", title: "Shade trees", total: 90 }] }) : undefined;
    };
    open(path);
    await waitFor(() => expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));

    await findAlert("Some of Acme did not load.");
    expect(screen.queryByRole("article", { name: "Shade trees" })).toBeNull();
  });
});
