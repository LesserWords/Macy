import { App } from "../App";
import i18n from "../i18n";
import { WORKSPACE, deferred, down, json, stubApp } from "../test/appStub";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { Settings, type SettingsProps } from "../pages/Settings";

const available = [
  { slug: "core-compliance", always_enabled: true },
  { slug: "seo-audit", always_enabled: false },
  { slug: "team-collab", always_enabled: false },
];

function props(over: Partial<SettingsProps> = {}): SettingsProps {
  return {
    available,
    enabled: ["core-compliance", "team-collab"],
    members: [
      { user_id: "u-admin", email: "admin@example.com", role: "admin" },
      { user_id: "u-ed", email: "ed@example.com", role: "editor" },
    ],
    invites: [{ id: "i-1", email: "pending@example.com", role: "viewer" }],
    inviteLink: null,
    currentUserId: "u-admin",
    onSetCapabilities: vi.fn(),
    onInvite: vi.fn(),
    onRevokeInvite: vi.fn(),
    onSetRole: vi.fn(),
    onRemoveMember: vi.fn(),
    ...over,
  };
}

describe("Workspace Settings", () => {
  it("toggles a capability and keeps the core one locked", () => {
    const p = props();
    render(<Settings {...p} />);
    expect(screen.getByRole("switch", { name: /Content Compliance/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("switch", { name: /SEO & GEO Audit/ }));
    expect(p.onSetCapabilities).toHaveBeenCalledWith(["core-compliance", "team-collab", "seo-audit"]);
    expect(screen.getByRole("status")).toHaveTextContent("Turned on: SEO & GEO Audit");
    fireEvent.click(screen.getByRole("switch", { name: /Team collaboration/ }));
    expect(p.onSetCapabilities).toHaveBeenLastCalledWith(["core-compliance"]);
    expect(screen.getByRole("status")).toHaveTextContent("Turned off: Team collaboration");
  });

  it("hides the Team section while team-collab is off", () => {
    render(<Settings {...props({ enabled: ["core-compliance"] })} />);
    expect(screen.queryByRole("heading", { name: "Team" })).toBeNull();
  });

  it("invites, changes roles, removes members, and revokes invites", () => {
    const p = props({ inviteLink: "https://studio.example.com/?invite=macy_inv_x" });
    render(<Settings {...p} />);
    fireEvent.change(screen.getByLabelText("Email to invite"), { target: { value: "new@example.com" } });
    fireEvent.change(screen.getByLabelText("Role for the invite"), { target: { value: "viewer" } });
    fireEvent.click(screen.getByRole("button", { name: "Send invite" }));
    expect(p.onInvite).toHaveBeenCalledWith("new@example.com", "viewer");
    expect(screen.getByText("https://studio.example.com/?invite=macy_inv_x")).toBeInTheDocument();

    const members = screen.getByRole("list", { name: "Members" });
    fireEvent.change(within(members).getByLabelText("Role for ed@example.com"), { target: { value: "viewer" } });
    expect(p.onSetRole).toHaveBeenCalledWith("u-ed", "viewer");
    fireEvent.click(within(members).getByRole("button", { name: "Remove ed@example.com" }));
    expect(p.onRemoveMember).toHaveBeenCalledWith("u-ed");
    expect(within(members).queryByRole("button", { name: "Remove admin@example.com" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Revoke invite for pending@example.com" }));
    expect(p.onRevokeInvite).toHaveBeenCalledWith("i-1");
  });
});

describe("A saved feature switch stays saved when the reload fails (#338)", () => {
  it("turns on A, fails the reload, turns on B: both are on at the server", async () => {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/configuracoes/recursos");
    let server = ["editorial-pipeline"];
    let failReload = false;
    stubApp({
      on: (path, init) => {
        if (path.startsWith("/api/v1/admin/capabilities")) {
          server = (JSON.parse(String(init?.body)) as { enabled_capabilities: string[] }).enabled_capabilities;
          failReload = true;
          return json({ enabled_capabilities: server });
        }
        if (failReload && path.startsWith("/api/v1/home")) return down();
        if (path.startsWith("/api/v1/capabilities"))
          return json({
            available_capabilities: available.filter((c) => c.slug !== "core-compliance"),
            enabled_capabilities: server,
          });
        return undefined;
      },
    });
    render(<App />);
    const a = () => screen.getByRole("switch", { name: /SEO & GEO Audit/ }) as HTMLInputElement;
    await screen.findByRole("switch", { name: /SEO & GEO Audit/ });
    fireEvent.click(a());
    await screen.findByText("Your change was saved, but Acme did not reload.");
    expect(a().checked).toBe(true);

    fireEvent.click(screen.getByRole("switch", { name: /Team collaboration/ }));
    await waitFor(() => expect(server).toContain("team-collab"));
    expect(server).toContain("seo-audit");
    vi.unstubAllGlobals();
  });
});

describe("A second switch cannot undo a first one that is still on its way (#338)", () => {
  const seo = () => screen.getByRole("switch", { name: /SEO & GEO Audit/ }) as HTMLInputElement;
  const team = () => screen.getByRole("switch", { name: /Team collaboration/ }) as HTMLInputElement;
  const caps = (enabled: string[]) =>
    json({ available_capabilities: available.filter((c) => c.slug !== "core-compliance"), enabled_capabilities: enabled });
  const lists: string[][] = [];

  async function openFeatures(on: NonNullable<Parameters<typeof stubApp>[0]>["on"]) {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/configuracoes/recursos");
    lists.length = 0;
    stubApp({ on });
    render(<App />);
    await screen.findByRole("switch", { name: /SEO & GEO Audit/ });
  }
  const put = (init?: RequestInit) => {
    const list = (JSON.parse(String(init?.body)) as { enabled_capabilities: string[] }).enabled_capabilities;
    lists.push(list);
    return list;
  };

  it("does not say a feature was turned on when the server refuses", async () => {
    await openFeatures((path) => {
      if (path.startsWith("/api/v1/admin/capabilities")) return down();
      return path.startsWith("/api/v1/capabilities") ? caps(["editorial-pipeline"]) : undefined;
    });
    fireEvent.click(seo());
    await waitFor(() => expect(team().getAttribute("aria-disabled")).toBeNull());
    expect(screen.queryByText("Turned on: SEO & GEO Audit")).toBeNull();
    vi.unstubAllGlobals();
  });

  it("takes no other switch until the save answered", async () => {
    const save = deferred();
    await openFeatures((path, init) => {
      if (path.startsWith("/api/v1/admin/capabilities")) {
        put(init);
        return save.promise;
      }
      return path.startsWith("/api/v1/capabilities") ? caps(["editorial-pipeline"]) : undefined;
    });
    fireEvent.click(seo());
    expect(team().getAttribute("aria-disabled")).toBe("true");
    fireEvent.click(team());
    expect(lists).toHaveLength(1);
    save.release(json({ enabled_capabilities: lists[0] }));
    await waitFor(() => expect(team().getAttribute("aria-disabled")).toBeNull());
    vi.unstubAllGlobals();
  });

  it("keeps the saved list when an older read of the workspace answers later", async () => {
    let server = ["editorial-pipeline"];
    const old = deferred();
    let park = false;
    await openFeatures((path, init) => {
      if (path.startsWith("/api/v1/admin/capabilities")) {
        server = put(init);
        if (lists.length === 1) park = true;
        return json({ enabled_capabilities: server });
      }
      if (path.startsWith("/api/v1/home")) {
        if (park) {
          park = false;
          return old.promise;
        }
        if (lists.length > 1) return down();
      }
      return path.startsWith("/api/v1/capabilities") ? caps(server) : undefined;
    });
    fireEvent.click(seo());
    await waitFor(() => expect(team().getAttribute("aria-disabled")).toBeNull());
    fireEvent.click(team());
    await screen.findByText("Your change was saved, but Acme did not reload.");
    await act(async () => {
      old.release(json({ workspace: WORKSPACE, status: {}, enabled_capabilities: ["editorial-pipeline", "seo-audit"] }));
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(team().checked).toBe(true);
    vi.unstubAllGlobals();
  });
});
