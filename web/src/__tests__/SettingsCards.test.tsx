import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { App } from "../App";

const ws = { workspace_id: "ws-1", slug: "demo", name: "Demo" };
const campaign = {
  id: "c-1",
  name: "Default Campaign",
  locale: "en-US",
  market: "US",
  articles_per_week: 2,
  schedule_cron: "0 9 * * 1",
  monthly_cap_usd: 25,
  run_cap_usd: 5,
  config: {},
};

function reply(path: string): unknown {
  if (path.startsWith("/api/v1/auth/me")) return { user: { user_id: "u-1", email: "a@example.test" }, workspaces: [{ ...ws, role: "admin" }] };
  if (path.startsWith("/api/v1/home")) return { workspace: ws, status: {}, enabled_capabilities: ["editorial-pipeline"] };
  if (path.startsWith("/api/v1/capabilities"))
    return { available_capabilities: [{ slug: "editorial-pipeline", always_enabled: false }], enabled_capabilities: ["editorial-pipeline"] };
  if (path.startsWith("/api/v1/campaign")) return { campaign };
  if (path.startsWith("/api/v1/brand")) return { brand: null };
  if (path.startsWith("/api/v1/integrations")) return { items: [], ports: [], presets: [] };
  if (path.startsWith("/api/v1/auth/providers")) return { google: false };
  if (path.startsWith("/api/v1/mcp/connect")) return { mcp_url: null };
  return { items: [] };
}

afterEach(() => vi.unstubAllGlobals());

describe("Workspace Settings cards", () => {
  it("shows one Campaign card after the saved campaign loads (no brand yet)", async () => {
    await i18n.changeLanguage("en-US");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => new Response(JSON.stringify(reply(path)), { status: 200 })),
    );
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Workspace Settings" }));
    fireEvent.click(await screen.findByRole("button", { name: /^Campaign 2 articles a week/ }));
    await screen.findByText("Every Monday at 09:00");
    expect(screen.getAllByRole("heading", { name: "Campaign" })).toHaveLength(1);
  });
});
