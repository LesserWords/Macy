import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";

const WORKSPACES = [
  { workspace_id: "ws-1", slug: "acme", name: "Acme", role: "admin", color: null },
  { workspace_id: "ws-2", slug: "beta-shop", name: "Beta Shop", role: "admin", color: null },
];
const CAPS = ["editorial-pipeline"];
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const flush = () => new Promise((resolve) => setTimeout(resolve, 20));

const BRAND_FAILED = "The brand voice of Acme did not load.";
const CAMPAIGN_FAILED = "The campaign of Acme did not load.";
const APPS_FAILED = "The connected apps of Acme did not load.";

const CAMPAIGN = { prefix: "/api/v1/campaign", tile: /^Campaign/, title: "Campaign", ok: { campaign: null } };
const BRAND = { prefix: "/api/v1/brand", tile: /^Brand Voice/, title: "Brand Voice", ok: { brand: null } };
const APPS = { prefix: "/api/v1/integrations", tile: /^Connected Apps/, title: "Connected Apps", ok: { items: [], ports: {}, presets: [] } };

const ctl = {
  failing: [] as string[],
  held: null as null | { prefix: string; promise: Promise<Response> },
  hits: [] as string[],
  // Answers a request before the defaults, after held and failing ones.
  on: undefined as undefined | ((path: string, init?: RequestInit) => Response | undefined),
};

function stub(failing: string[], brand: unknown = null, caps: string[] = CAPS) {
  ctl.failing = failing;
  ctl.held = null;
  ctl.hits = [];
  ctl.on = undefined;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      ctl.hits.push(path);
      if (ctl.held && path.startsWith(ctl.held.prefix)) return ctl.held.promise;
      if (ctl.failing.some((p) => path.startsWith(p))) return json({ code: "UNAVAILABLE" }, 503);
      const own = ctl.on?.(path, init);
      if (own) return own;
      if (path.startsWith("/api/v1/auth/me")) return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces: WORKSPACES });
      if (path.startsWith("/api/v1/home")) {
        const id = new URL(path, "http://local").searchParams.get("workspace_id");
        const workspace = WORKSPACES.find((w) => w.workspace_id === id) ?? WORKSPACES[0];
        return json({ workspace, status: {}, enabled_capabilities: caps });
      }
      if (path.startsWith("/api/v1/capabilities")) return json({ available_capabilities: [], enabled_capabilities: caps });
      if (path.startsWith("/api/v1/auth/providers")) return json({ google: false });
      if (path.startsWith("/api/v1/mcp/connect")) return json({ mcp_url: null });
      if (path.startsWith("/api/v1/campaign")) return json({ campaign: null });
      if (path.startsWith("/api/v1/brand")) return json({ brand });
      if (path.startsWith("/api/v1/integrations")) return json({ items: [], ports: {}, presets: [] });
      if (path.startsWith("/api/v1/publications")) return json({ items: [], total: 0 });
      return json({ items: [] });
    }),
  );
}

const mainNav = () => within(screen.getByRole("navigation", { name: "Main navigation" }));

async function openSettings() {
  render(<App />);
  await screen.findByRole("navigation", { name: "Workspace" });
  await flush();
  fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
  await flush();
}

async function openPanel(tile: RegExp) {
  await openSettings();
  fireEvent.click(screen.getByRole("button", { name: tile }));
  await flush();
}

const hitCount = (prefix: string) => ctl.hits.filter((p) => p.startsWith(prefix)).length;
const retryButton = () => screen.getByRole("button", { name: "Try again" });

/** Fails the panel's request, then presses Try again with that request held. */
async function startRetry(panel: { prefix: string; tile: RegExp }) {
  stub([panel.prefix]);
  await openPanel(panel.tile);
  await screen.findByRole("alert");
  const button = retryButton();
  let release!: (res: Response) => void;
  ctl.held = { prefix: panel.prefix, promise: new Promise<Response>((resolve) => (release = resolve)) };
  button.focus();
  fireEvent.click(button);
  await flush();
  return { button, release };
}

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
  sessionStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Settings panels show a form only for loaded values", () => {
  it.each([
    ["the brand request", "/api/v1/brand", CAPS],
    // Without editorial the desk loads no setup, so Settings is the only loader.
    ["the capabilities request", "/api/v1/capabilities", []],
  ])("shows an alert and no form when %s fails", async (_name, prefix, caps) => {
    stub([prefix], null, caps);
    await openPanel(BRAND.tile);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(BRAND_FAILED);
    expect(screen.queryByRole("button", { name: "Try again" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeNull();
    expect(screen.queryByText(/No brand voice yet/)).toBeNull();
  });

  it("shows the empty form for a workspace with no brand profile", async () => {
    stub([], null);
    await openPanel(BRAND.tile);

    expect(screen.queryByRole("button", { name: "Save brand" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the saved brand when only the campaign request fails", async () => {
    stub([CAMPAIGN.prefix], { payload: { voice: "Warm and plain", positioning: "For small shops" } });
    await openPanel(BRAND.tile);

    expect(await screen.findByDisplayValue("Warm and plain")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows an alert and no app controls when the integrations request fails", async () => {
    stub([APPS.prefix]);
    await openPanel(APPS.tile);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(APPS_FAILED);
    expect(screen.queryByRole("button", { name: "Apply preset" })).toBeNull();
    expect(screen.queryByText(/0 of 0 verified/)).toBeNull();
  });
});

describe("Retry keeps keyboard focus", () => {

  it.each([CAMPAIGN, BRAND])("keeps the button, disabled and focused, and sends one request ($title)", async (panel) => {
    const { button } = await startRetry(panel);

    expect(button.isConnected).toBe(true);
    expect(button.getAttribute("aria-disabled")).toBe("true");
    expect(document.activeElement).toBe(button);

    const sent = hitCount(panel.prefix);
    fireEvent.click(button);
    await flush();
    expect(hitCount(panel.prefix)).toBe(sent);
  });

  it.each([CAMPAIGN, BRAND])("leaves focus on the button when the retry fails ($title)", async (panel) => {
    const { button, release } = await startRetry(panel);
    release(json({ code: "UNAVAILABLE" }, 503));
    await flush();

    expect(button.isConnected).toBe(true);
    expect(document.activeElement).toBe(button);
  });

  it.each([CAMPAIGN, BRAND])("moves focus to the loaded form when the retry works ($title)", async (panel) => {
    const { release } = await startRetry(panel);
    ctl.failing = [];
    release(json(panel.ok));

    await waitFor(() => {
      const heading = screen.getByRole("heading", { level: 3, name: panel.title });
      expect(document.activeElement).toBe(heading);
    });
    expect(document.activeElement).not.toBe(document.body);
  });
});

describe("The panel message differs from the banner", () => {
  it.each([
    ["en-US", CAMPAIGN, CAMPAIGN_FAILED],
    ["pt-BR", CAMPAIGN, "A campanha de Acme não carregou."],
    ["pt-BR", BRAND, "A voz da marca de Acme não carregou."],
    ["pt-BR", APPS, "Os apps conectados de Acme não carregaram."],
  ])("in %s names what did not load (%#)", async (locale, panel, message) => {
    stub(["/api/v1/ideas", panel.prefix]);
    await openPanel(panel.tile);
    await act(() => i18n.changeLanguage(locale));

    await waitFor(() => expect(screen.getAllByRole("alert").some((a) => a.textContent?.includes(message))).toBe(true));
    const texts = screen.getAllByRole("alert").map((a) => a.textContent ?? "");
    expect(texts.length).toBeGreaterThanOrEqual(2);
    expect(new Set(texts).size).toBe(texts.length);
    expect(texts.filter((text) => text.includes(message))).toHaveLength(1);
  });
});

describe("A panel never shows a form for a value it could not confirm", () => {
  const SAVED = { payload: { voice: "Warm and plain", positioning: "For small shops" } };
  const alertTexts = () => screen.queryAllByRole("alert").map((a) => a.textContent ?? "");

  it("shows the campaign alert when its feature is turned on while the campaign request fails", async () => {
    let enabled: string[] = [];
    stub([CAMPAIGN.prefix], null, []);
    ctl.on = (path, init) => {
      if (path.startsWith("/api/v1/admin/capabilities") && init?.method === "PUT") {
        enabled = CAPS;
        return json({});
      }
      if (path.startsWith("/api/v1/capabilities"))
        return json({ available_capabilities: [{ slug: "editorial-pipeline", always_enabled: false }], enabled_capabilities: enabled });
      if (path.startsWith("/api/v1/home")) return json({ workspace: WORKSPACES[0], status: {}, enabled_capabilities: enabled });
      return undefined;
    };
    await openPanel(/^Features and team/);
    fireEvent.click(screen.getByRole("switch", { name: "Editorial Pipeline" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: /^Campaign/ }));
    await flush();

    expect(alertTexts().some((text) => text.includes(CAMPAIGN_FAILED))).toBe(true);
    expect(screen.queryByRole("button", { name: "Save campaign" })).toBeNull();
  });

  it("shows the brand alert when a saved write is followed by a reload that fails", async () => {
    stub([], SAVED);
    ctl.on = (path, init) => {
      if (path.startsWith("/api/v1/admin/brand") && init?.method === "PUT") {
        ctl.failing = [BRAND.prefix];
        return json({});
      }
      return undefined;
    };
    await openPanel(BRAND.tile);
    fireEvent.click(await screen.findByRole("button", { name: "Save brand" }));
    await flush();

    expect(alertTexts().some((text) => text.includes(BRAND_FAILED))).toBe(true);
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeNull();
  });

  it.each([
    ["the home request", "/api/v1/home", CAPS],
    ["the capabilities request, with editorial off", "/api/v1/capabilities", []],
  ])("shows the brand alert when a saved write is followed by %s failing before the brand is read", async (_name, prefix, caps) => {
    stub([], SAVED, caps);
    ctl.on = (path, init) => {
      if (path.startsWith("/api/v1/admin/brand") && init?.method === "PUT") {
        ctl.failing = [prefix];
        return json({});
      }
      return undefined;
    };
    await openPanel(BRAND.tile);
    fireEvent.click(await screen.findByRole("button", { name: "Save brand" }));
    await flush();

    expect(alertTexts().some((text) => text.includes(BRAND_FAILED))).toBe(true);
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeNull();
  });

  it("keeps the loaded brand form when a later reload fails without a write", async () => {
    stub([], SAVED);
    await openPanel(BRAND.tile);
    expect(await screen.findByDisplayValue("Warm and plain")).toBeTruthy();
    ctl.failing = [BRAND.prefix];
    fireEvent.click(mainNav().getByRole("button", { name: "Home" }));
    await flush();
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    const tile = screen.getByRole("button", { name: BRAND.tile });
    if (tile.getAttribute("aria-expanded") !== "true") fireEvent.click(tile);
    await flush();

    expect(screen.queryByDisplayValue("Warm and plain")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeTruthy();
  });

  it("keeps the retry disabled and sends nothing when the panel is opened again mid-retry", async () => {
    await startRetry(BRAND);
    fireEvent.click(screen.getByRole("button", { name: APPS.tile }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: BRAND.tile }));
    await flush();

    const button = retryButton();
    expect(button.getAttribute("aria-disabled")).toBe("true");
    const sent = hitCount(BRAND.prefix);
    fireEvent.click(button);
    await flush();
    expect(hitCount(BRAND.prefix)).toBe(sent);
  });

  it("moves focus to the panel title when a background reload works while Try again has focus", async () => {
    stub([BRAND.prefix]);
    render(<App />);
    await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    let release!: (res: Response) => void;
    ctl.held = { prefix: BRAND.prefix, promise: new Promise<Response>((resolve) => (release = resolve)) };
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: BRAND.tile }));
    await flush();
    retryButton().focus();
    ctl.failing = [];
    release(json(BRAND.ok));

    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("heading", { level: 3, name: BRAND.title })));
  });

  it("leaves focus on another control the admin chose while the retry ran", async () => {
    const { release } = await startRetry(BRAND);
    const language = screen.getByRole("combobox", { name: "Language" });
    language.focus();
    ctl.failing = [];
    release(json(BRAND.ok));
    await flush();

    expect(screen.queryByRole("button", { name: "Save brand" })).toBeTruthy();
    expect(document.activeElement).toBe(language);
  });

  it("does not show the brand of the workspace left behind in the next workspace", async () => {
    stub([]);
    let release!: (res: Response) => void;
    ctl.held = { prefix: "/api/v1/brand?workspace_id=ws-1", promise: new Promise<Response>((resolve) => (release = resolve)) };
    render(<App />);
    const workspaces = await screen.findByRole("navigation", { name: "Workspace" });
    await flush();
    fireEvent.click(within(workspaces).getByRole("button", { name: "Beta Shop" }));
    await flush();
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: BRAND.tile }));
    await flush();
    release(json({ brand: { payload: { voice: "Acme voice", positioning: "Acme only" } } }));
    await flush();

    expect(screen.queryByRole("button", { name: "Save brand" })).toBeTruthy();
    expect(screen.queryByDisplayValue("Acme voice")).toBeNull();
  });
});

describe("Review findings on the settings load states", () => {
  const SAVED = { payload: { voice: "Warm and plain", positioning: "For small shops" } };
  const OLD = { brand: { payload: { voice: "Old voice", positioning: "Old" } } };
  const SOURCES_FAILED = "The trusted sources of Acme did not load.";
  const SAVED_BUT = "Your change was saved, but Acme did not reload.";
  const SOURCES = { prefix: "/api/v1/sources", tile: /^Trusted Sources/ };
  const alertTexts = () => screen.queryAllByRole("alert").map((a) => a.textContent ?? "");
  const hasAlert = (text: string) => alertTexts().some((t) => t.includes(text));
  const isWrite = (path: string, init?: RequestInit) => path.startsWith("/api/v1/admin/") && init?.method !== undefined && init.method !== "GET";
  const hold = (prefix: string) => {
    let release!: (res: Response) => void;
    ctl.held = { prefix, promise: new Promise<Response>((resolve) => (release = resolve)) };
    return release;
  };
  const brandBox = () => screen.getByRole("button", { name: "Save brand" });

  it("A: the Sources panel shows an alert and no form when its request fails", async () => {
    stub([SOURCES.prefix]);
    await openPanel(SOURCES.tile);

    expect(hasAlert(SOURCES_FAILED)).toBe(true);
    expect(screen.queryByRole("button", { name: "Save source" })).toBeNull();
    expect(screen.queryByText(/0 sources/)).toBeNull();
  });

  it.each([
    ["Brand", BRAND.tile, BRAND.prefix, BRAND_FAILED, "Save brand", async () => undefined],
    [
      "Campaign",
      CAMPAIGN.tile,
      CAMPAIGN.prefix,
      CAMPAIGN_FAILED,
      "Save campaign",
      async () => void fireEvent.click(screen.getByRole("checkbox", { name: "Monday" })),
    ],
    ["Apps", APPS.tile, APPS.prefix, APPS_FAILED, "Apply preset", async () => undefined],
    [
      "Sources",
      SOURCES.tile,
      SOURCES.prefix,
      SOURCES_FAILED,
      "Save source",
      async () => {
        fireEvent.change(screen.getByLabelText("Source name"), { target: { value: "Desk Search" } });
        fireEvent.change(screen.getByLabelText("Address", { exact: true }), { target: { value: "https://search.example.test/" } });
      },
    ],
  ])("B: %s shows its alert and no save control when the reload after a write fails", async (_name, tile, prefix, message, save, prepare) => {
    stub([], SAVED);
    ctl.on = (path, init) => {
      if (!isWrite(path, init)) return undefined;
      ctl.failing = [prefix];
      return json({});
    };
    await openPanel(tile);
    await prepare();
    fireEvent.click(screen.getByRole("button", { name: save }));
    await flush();

    expect(hasAlert(message)).toBe(true);
    expect(screen.queryByRole("button", { name: save })).toBeNull();
  });

  it("C: ignores an older brand response that returns after a newer write", async () => {
    stub([], SAVED);
    let writes = 0;
    let release!: (res: Response) => void;
    ctl.on = (path, init) => {
      if (!isWrite(path, init)) return undefined;
      if (++writes === 1) release = hold(BRAND.prefix);
      else {
        ctl.held = null;
        ctl.failing = [BRAND.prefix];
      }
      return json({});
    };
    await openPanel(BRAND.tile);
    fireEvent.click(brandBox());
    await flush();
    fireEvent.click(brandBox());
    await flush();
    release(json(OLD));
    await flush();

    expect(screen.queryByDisplayValue("Old voice")).toBeNull();
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeNull();
    expect(hasAlert(BRAND_FAILED)).toBe(true);
  });

  it("D: a failed brand request does not stop webhooks, members and invites from loading", async () => {
    const caps = ["editorial-pipeline", "team-collab"];
    stub([BRAND.prefix], null, caps);
    ctl.on = (path) => {
      if (path.startsWith("/api/v1/capabilities"))
        return json({ available_capabilities: [{ slug: "team-collab", always_enabled: false }], enabled_capabilities: caps });
      if (path.startsWith("/api/v1/webhooks/deliveries")) return json({ items: [] });
      if (path.startsWith("/api/v1/webhooks"))
        return json({ items: [{ id: "h-1", url: "https://hooks.example.test/a", event_types: [], enabled: true }] });
      if (path.startsWith("/api/v1/members")) return json({ items: [{ user_id: "u-2", email: "member@example.test", role: "editor" }] });
      if (path.startsWith("/api/v1/admin/invites")) return json({ items: [{ id: "i-1", email: "invited@example.test", role: "viewer" }] });
      return undefined;
    };
    await openPanel(/^Webhooks/);
    expect((await screen.findAllByText(/hooks\.example\.test/)).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /^Features and team/ }));
    expect(await screen.findByText("member@example.test")).toBeTruthy();
    expect(screen.queryByText(/invited@example\.test/)).toBeTruthy();
  });

  it("E: a refused write leaves the form and the typed text while an earlier reload is pending", async () => {
    stub([], SAVED);
    let writes = 0;
    ctl.on = (path, init) => {
      if (!isWrite(path, init)) return undefined;
      if (++writes === 1) {
        hold(BRAND.prefix);
        return json({});
      }
      return json({ code: "INVALID", user_message: "Voice is too long" }, 400);
    };
    await openPanel(BRAND.tile);
    fireEvent.click(brandBox());
    await flush();
    fireEvent.change(screen.getByDisplayValue("Warm and plain"), { target: { value: "Typed words" } });
    fireEvent.click(brandBox());
    await flush();

    expect(screen.queryByDisplayValue("Typed words")).toBeTruthy();
    expect(hasAlert("did not load")).toBe(false);
  });

  it("F: focus moves to Try again and the page says the change was saved, until the retry works", async () => {
    stub([], SAVED);
    ctl.on = (path, init) => {
      if (!isWrite(path, init)) return undefined;
      ctl.failing = [BRAND.prefix];
      return json({});
    };
    await openPanel(BRAND.tile);
    brandBox().focus();
    fireEvent.click(brandBox());
    await flush();

    expect(hasAlert(SAVED_BUT)).toBe(true);
    // The alert commits before the effect that moves focus runs (it is passive): wait for the move.
    await waitFor(() => expect(document.activeElement).toBe(retryButton()));
    ctl.failing = [];
    fireEvent.click(retryButton());
    await flush();
    expect(hasAlert(SAVED_BUT)).toBe(false);
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeTruthy();
  });

  it("G: lists no Campaign tile when the capabilities say editorial is now off", async () => {
    stub([], null, CAPS);
    ctl.on = (path) =>
      path.startsWith("/api/v1/capabilities") ? json({ available_capabilities: [], enabled_capabilities: [] }) : undefined;
    await openSettings();

    expect(screen.queryByRole("button", { name: /^Campaign/ })).toBeNull();
    expect(screen.queryByText("Opening Acme…")).toBeNull();
  });

  it("H: a retry pending in one workspace leaves nothing in the next", async () => {
    stub([]);
    ctl.on = (path) => (path.startsWith("/api/v1/brand") ? json({ code: "UNAVAILABLE" }, 503) : undefined);
    await openPanel(BRAND.tile);
    const release = hold("/api/v1/brand?workspace_id=ws-1");
    fireEvent.click(retryButton());
    await flush();
    fireEvent.click(within(screen.getByRole("navigation", { name: "Workspace" })).getByRole("button", { name: "Beta Shop" }));
    await flush();
    fireEvent.click(mainNav().getByRole("button", { name: "Settings" }));
    await flush();
    const tile = screen.getByRole("button", { name: BRAND.tile });
    if (tile.getAttribute("aria-expanded") !== "true") fireEvent.click(tile);
    await flush();
    release(json({ brand: { payload: { voice: "Acme voice", positioning: "Acme only" } } }));
    await flush();

    expect(screen.queryByDisplayValue("Acme voice")).toBeNull();
    expect(screen.queryByRole("button", { name: "Save brand" })).toBeNull();
    expect(retryButton().getAttribute("aria-disabled")).toBeNull();
  });
});
