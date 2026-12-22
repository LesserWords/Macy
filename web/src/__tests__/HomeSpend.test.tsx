import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { App } from "../App";

const ws = { workspace_id: "ws-1", slug: "demo", name: "Demo" };

function setup() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      let out: unknown = { items: [] };
      if (path.startsWith("/api/v1/auth/me")) out = { user: { user_id: "u-1", email: "a@example.test" }, workspaces: [{ ...ws, role: "editor" }] };
      else if (path.startsWith("/api/v1/home"))
        out = { workspace: ws, status: { monthly_spend_usd: "8.00", monthly_cap_usd: "20.00" }, enabled_capabilities: ["editorial-pipeline"] };
      else if (path.startsWith("/api/v1/capabilities")) out = { available_capabilities: [], enabled_capabilities: ["editorial-pipeline"] };
      return new Response(JSON.stringify(out), { status: 200 });
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

describe("Home shows the monthly spend the API returns (#276)", () => {
  it("renders the spent amount from monthly_spend_usd", async () => {
    setup();
    await i18n.changeLanguage("en-US");
    window.history.pushState({}, "", "/");
    render(<App />);
    expect(await screen.findByText(/8\.00/)).toBeTruthy();
  });
});
