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

const ctl = { failing: [] as string[], held: null as null | { prefix: string; promise: Promise<Response> }, hits: [] as string[] };

function stub(failing: string[], brand: unknown = null, caps: string[] = CAPS) {
  ctl.failing = failing;
  ctl.held = null;
  ctl.hits = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      ctl.hits.push(path);
      if (ctl.held && path.startsWith(ctl.held.prefix)) return ctl.held.promise;
      if (ctl.failing.some((p) => path.startsWith(p))) return json({ code: "UNAVAILABLE" }, 503);
      if (path.startsWith("/api/v1/auth/me")) return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces: WORKSPACES });
      if (path.startsWith("/api/v1/home")) return json({ workspace: WORKSPACES[0], status: {}, enabled_capabilities: caps });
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

async function openPanel(tile: RegExp) {
  render(<App />);
  await screen.findByRole("navigation", { name: "Workspace" });
  await flush();
  const main = screen.getByRole("navigation", { name: "Main navigation" });
  fireEvent.click(within(main).getByRole("button", { name: "Settings" }));
  await flush();
  fireEvent.click(screen.getByRole("button", { name: tile }));
  await flush();
}

const hitCount = (prefix: string) => ctl.hits.filter((p) => p.startsWith(prefix)).length;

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
  const retryButton = () => screen.getByRole("button", { name: "Try again" });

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
