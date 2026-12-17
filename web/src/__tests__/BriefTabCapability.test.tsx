import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { App } from "../App";

const ws = { workspace_id: "ws-1", slug: "demo", name: "Demo" };

function setup(enabled: string[]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      let out: unknown = { items: [] };
      if (path.startsWith("/api/v1/auth/me")) out = { user: { user_id: "u-1", email: "a@example.test" }, workspaces: [{ ...ws, role: "editor" }] };
      else if (path.startsWith("/api/v1/home")) out = { workspace: ws, status: {}, enabled_capabilities: enabled };
      else if (path.startsWith("/api/v1/capabilities")) out = { available_capabilities: [], enabled_capabilities: enabled };
      else if (path.startsWith("/api/v1/drafts/d-1"))
        out = {
          draft: { id: "d-1", revision: 0, status: "draft", slug: "g", title: "Guide", meta_description: "Short.", body_md: "# Guide" },
          claims: [],
          checklist: { verdict: null, score: null, checks: {}, findings: [] },
          review: null,
          publication: null,
          has_publisher: false,
          brief: { id: "b-1", opportunity_id: "o-1" },
        };
      return new Response(JSON.stringify(out), { status: 200 });
    }),
  );
}

async function open() {
  await i18n.changeLanguage("en-US");
  window.history.pushState({}, "", "/rascunhos/d-1");
  render(<App />);
  await screen.findByRole("heading", { name: "Guide" });
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

describe("Brief tab follows the editorial-pipeline capability (M18-06 S9)", () => {
  it("shows the Brief tab when the capability is on", async () => {
    setup(["editorial-pipeline"]);
    await open();
    expect(screen.getByRole("tab", { name: "Brief" })).toBeTruthy();
  });

  it("hides the Brief tab when the capability is off", async () => {
    setup(["core-compliance"]);
    await open();
    expect(screen.queryByRole("tab", { name: "Brief" })).toBeNull();
  });
});
