import { vi } from "vitest";

export const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
export const down = () => json({ code: "UNAVAILABLE" }, 503);
export const WORKSPACE = { workspace_id: "ws-1", slug: "acme", name: "Acme", role: "admin", color: null };

export function deferred() {
  let release!: (res: Response) => void;
  return { promise: new Promise<Response>((resolve) => (release = resolve)), release: (res: Response) => release(res) };
}

export interface StubOptions {
  role?: string;
  caps?: string[];
  /** Answers a request before the defaults. */
  on?: (path: string, init?: RequestInit) => Response | Promise<Response> | undefined;
}

/** `fetch` for a signed-in member of one workspace. */
export function stubApp({ role = "admin", caps = ["editorial-pipeline"], on }: StubOptions = {}) {
  const workspace = { ...WORKSPACE, role };
  const answers: Array<[string, unknown]> = [
    ["/api/v1/auth/me", { user: { user_id: "u-1", email: "a@example.test" }, workspaces: [workspace] }],
    ["/api/v1/home", { workspace, status: {}, enabled_capabilities: caps }],
    ["/api/v1/capabilities", { available_capabilities: [], enabled_capabilities: caps }],
    ["/api/v1/auth/providers", { google: false }],
    ["/api/v1/mcp/connect", { mcp_url: null }],
    ["/api/v1/campaign", { campaign: null }],
    ["/api/v1/brand", { brand: null }],
    ["/api/v1/integrations", { items: [], ports: {}, presets: [] }],
    ["/api/v1/publications", { items: [], total: 0, live: 0 }],
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const own = on?.(path, init);
      if (own) return own;
      return json(answers.find(([prefix]) => path.startsWith(prefix))?.[1] ?? { items: [] });
    }),
  );
}

export const studioDraft = (status = "pass", extra: Record<string, unknown> = {}) => ({
  draft: { id: "d-1", revision: 1, status, slug: "s", title: "Shade trees", meta_description: "", body_md: "Text." },
  claims: [],
  checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
  publication: null,
  has_publisher: true,
  ...extra,
});

/** Answers the draft list and the draft `d-1`. */
export const draftRoutes = (status = "pass", extra: Record<string, unknown> = {}) => (path: string) => {
  if (path.startsWith("/api/v1/drafts?")) return json({ items: [{ id: "d-1", status, payload: { title: "Shade trees" } }] });
  if (path.startsWith("/api/v1/drafts/d-1?")) return json(studioDraft(status, extra));
  return undefined;
};
