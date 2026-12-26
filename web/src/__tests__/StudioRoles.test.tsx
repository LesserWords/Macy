import { down, draftRoutes, stubApp } from "../test/appStub";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

/** A signed-in member with the given role; `own` answers a request first. */
function stub(role: string, own: (path: string, init?: RequestInit) => Response | undefined) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const answer = own(path, init);
      if (answer) return answer;
      const workspace = { workspace_id: "ws-1", slug: "acme", name: "Acme", role, color: null };
      if (path.startsWith("/api/v1/auth/me")) return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces: [workspace] });
      if (path.startsWith("/api/v1/home")) return json({ workspace, status: {}, enabled_capabilities: ["editorial-pipeline"] });
      if (path.startsWith("/api/v1/capabilities")) return json({ available_capabilities: [], enabled_capabilities: ["editorial-pipeline"] });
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

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
  sessionStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Connected apps form follows the saved app (#313)", () => {
  const fields = [{ name: "model", title: "Model", widget: "text", is_secret: false, default: "", options: null }];
  const apps = (plugin: string, model: string) => ({
    items: [{ port: "llm", plugin, settings: { model }, secret_set: {}, last_test_ok: null }],
    ports: { llm: [{ plugin: "first", fields }, { plugin: "second", fields }] },
    presets: [{ name: "p", label: "Preset P", description: "d", ports: {} }],
  });

  it("shows the plugin and settings of an applied preset without a page reload", async () => {
    let applied = false;
    stub("admin", (path, init) => {
      if (init?.method === "POST" && path.startsWith("/api/v1/admin/integrations/preset")) {
        applied = true;
        return json({});
      }
      if (path.startsWith("/api/v1/integrations")) return json(applied ? apps("second", "new-model") : apps("first", "old-model"));
      return undefined;
    });
    window.history.replaceState(null, "", "/configuracoes/apps");
    render(<App />);
    expect(await screen.findByDisplayValue("old-model")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Apply preset" }));

    expect(await screen.findByDisplayValue("new-model")).toBeTruthy();
    expect((screen.getByRole("combobox", { name: "App" }) as HTMLSelectElement).value).toBe("second");
  });
});

describe("Home disables the idea decisions a viewer may not take (#309)", () => {
  it.each([
    ["en-US", "Approve", "Skip", "Only the person who created the campaign decides ideas. With Team collaboration on, admins and editors decide too."],
    ["pt-BR", "Aprovar", "Pular", "Só quem criou a campanha decide as ideias. Com Colaboração em equipe ativa, admins e editores também decidem."],
  ])("disables Approve and Skip and says why (%s)", async (lang, approve, skip, reason) => {
    await i18n.changeLanguage(lang);
    stub("viewer", (path) =>
      path.startsWith("/api/v1/ideas") ? json({ items: [{ id: "o-1", title: "Shade trees", total: 90 }] }) : undefined,
    );
    render(<App />);
    const card = within(await screen.findByRole("article", { name: "Shade trees" }));
    const note = await screen.findByText(reason);
    for (const name of [approve, skip]) {
      const button = card.getByRole("button", { name }) as HTMLButtonElement;
      await waitFor(() => expect(button.disabled).toBe(true));
      expect(button.getAttribute("aria-describedby")).toBe(note.id);
    }
  });
});

describe("Draft Studio offers a viewer nothing the server refuses (#309)", () => {
  it.each(["pass", "approved"])("disables the controls of a %s draft, with a readable reason", async (status) => {
    stub("viewer", draftRoutes(status));
    window.history.replaceState(null, "", "/rascunhos/d-1");
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: "Shade trees" });
    const note = screen.getByText("Viewers can read drafts but not change them.");
    const names = status === "pass" ? ["Edit text", "Publish", "Approve", "Decline"] : ["Edit text", "Publish"];
    for (const name of names) {
      const button = screen.getByRole("button", { name }) as HTMLButtonElement;
      expect([name, button.disabled, button.getAttribute("aria-describedby")]).toEqual([name, true, note.id]);
    }
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
  });
});

describe("Home does not offer Approve and Skip before it knows who created the campaign (#331)", () => {
  const ideas = (path: string) => (path.startsWith("/api/v1/ideas") ? json({ items: [{ id: "o-1", title: "Shade trees", total: 90 }] }) : undefined);
  const buttons = async () => {
    const card = within(await screen.findByRole("article", { name: "Shade trees" }));
    return ["Approve", "Skip"].map((name) => card.getByRole("button", { name }) as HTMLButtonElement);
  };

  it("keeps them disabled for an admin who is not the creator", async () => {
    stub("admin", (path) => (path.startsWith("/api/v1/campaign") ? json({ campaign: { created_by: "u-2" } }) : ideas(path)));
    render(<App />);
    for (const button of await buttons()) await waitFor(() => expect(button.disabled).toBe(true));
  });

  it("keeps them disabled while the campaign did not load, and says so", async () => {
    let failing = true;
    stub("admin", (path) => {
      if (!path.startsWith("/api/v1/campaign")) return ideas(path);
      return failing ? json({ code: "UNAVAILABLE" }, 503) : json({ campaign: { created_by: "u-1" } });
    });
    render(<App />);
    expect((await screen.findAllByText("The campaign of Acme did not load.")).length).toBeGreaterThan(0);
    for (const button of await buttons()) expect(button.disabled).toBe(true);

    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(async () => expect((await buttons())[0].disabled).toBe(false));
  });
});

describe("Draft Studio decides like Home: the campaign creator, or the team with Team collaboration (#353)", () => {
  const REASON =
    "Only the admin who created the campaign approves, declines and publishes drafts. With Team collaboration on, admins and editors can too.";
  const PT_REASON =
    "Só o admin que criou a campanha aprova, recusa e publica rascunhos. Com Colaboração em equipe ativa, admins e editores também podem.";
  const TEAM = ["editorial-pipeline", "team-collab"];
  const SOLO = ["editorial-pipeline"];
  const list = {
    items: [
      { id: "d-1", status: "pass", payload: { title: "Shade trees" } },
      { id: "d-2", status: "pass", payload: { title: "Rain barrels" } },
    ],
  };

  async function open(role: string, caps: string[], creator: string, status = "pass", campaign?: () => Response) {
    const routes = draftRoutes(status);
    stubApp({
      role,
      caps,
      on: (path) => {
        if (path.startsWith("/api/v1/campaign")) return campaign?.() ?? json({ campaign: { created_by: creator } });
        return path.startsWith("/api/v1/drafts?") ? json(list) : routes(path);
      },
    });
    window.history.replaceState(null, "", "/rascunhos/d-1");
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: "Shade trees" });
  }
  const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;

  it.each([
    ["an editor", "editor"],
    ["an admin who did not create the campaign", "admin"],
  ])("disables the decisions for %s and says why, but not the edits", async (_who, role) => {
    await open(role, SOLO, "u-2");
    await waitFor(() => expect(screen.queryByText(REASON)).not.toBeNull());
    const note = screen.getByText(REASON);
    for (const name of ["Approve", "Approve & next (1)", "Decline", "Publish"])
      expect([name, button(name).disabled, button(name).getAttribute("aria-describedby")]).toEqual([name, true, note.id]);
    expect(button("Edit text").disabled).toBe(false);
  });

  it("disables Publish on an approved draft, with the reason in Portuguese", async () => {
    await i18n.changeLanguage("pt-BR");
    await open("editor", SOLO, "u-2", "approved");
    await waitFor(() => expect(screen.queryByText(PT_REASON)).not.toBeNull());
    expect(button("Publicar").disabled).toBe(true);
  });

  it.each([
    ["the admin who created the campaign", "admin", SOLO, "u-1"],
    ["an editor with Team collaboration", "editor", TEAM, "u-2"],
  ])("offers them to %s", async (_who, role, caps, creator) => {
    await open(role, caps, creator);
    await waitFor(() => expect(button("Approve").disabled).toBe(false));
    expect(button("Decline").disabled).toBe(false);
    expect(screen.queryByText(REASON)).toBeNull();
  });

  it.each([
    ["refuses an admin who did not create the campaign", "u-2", true],
    ["offers them to the admin who created it", "u-1", false],
  ])("with the editorial pipeline off, %s", async (_what, creator, refused) => {
    await open("admin", ["core-compliance"], creator);
    await waitFor(() => expect([button("Approve").disabled, screen.queryByText(REASON) !== null]).toEqual([refused, refused]));
    // The answer of the campaign read must not change it afterwards.
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect([button("Approve").disabled, button("Publish").disabled]).toEqual([refused, true]);
  });

  it("with the editorial pipeline off, says that the campaign did not load", async () => {
    let failing = true;
    await open("admin", ["core-compliance"], "u-1", "pass", () => (failing ? down() : json({ campaign: { created_by: "u-1" } })));
    await waitFor(() => expect(screen.queryByText("The campaign of Acme did not load.")).not.toBeNull());
    expect(button("Approve").disabled).toBe(true);

    failing = false;
    fireEvent.click(button("Try again"));
    await waitFor(() => expect(button("Approve").disabled).toBe(false));
  });

  it("says that the campaign did not load, and Try again enables them", async () => {
    let failing = true;
    await open("admin", SOLO, "u-1", "pass", () => (failing ? down() : json({ campaign: { created_by: "u-1" } })));
    await waitFor(() => expect(screen.queryByText("The campaign of Acme did not load.")).not.toBeNull());
    expect(button("Approve").disabled).toBe(true);

    failing = false;
    fireEvent.click(button("Try again"));
    await waitFor(() => expect(button("Approve").disabled).toBe(false));
  });
});
