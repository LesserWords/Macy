export const WORKSPACE_COLORS: ReadonlyArray<{ id: string; hex: string }> = [
  { id: "indigo", hex: "#3b4cb8" },
  { id: "teal", hex: "#0f766e" },
  { id: "forest", hex: "#2f6b2f" },
  { id: "ochre", hex: "#8a6100" },
  { id: "rust", hex: "#b4471f" },
  { id: "crimson", hex: "#a8204a" },
  { id: "violet", hex: "#6d3fc0" },
  { id: "slate", hex: "#475569" },
];

export const LAST_WORKSPACE_KEY = "macy.lastWorkspace";

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;

export function isHexColor(value: string): boolean {
  return HEX_COLOR_RE.test(value);
}

export function workspaceColor(ws: { workspace_id: string; color?: string | null }): string {
  if (typeof ws.color === "string" && HEX_COLOR_RE.test(ws.color)) {
    return ws.color.toLowerCase();
  }
  let sum = 0;
  for (let i = 0; i < ws.workspace_id.length; i++) {
    sum += ws.workspace_id.charCodeAt(i);
  }
  return WORKSPACE_COLORS[sum % WORKSPACE_COLORS.length].hex;
}

export function rememberWorkspace(id: string): void {
  try {
    localStorage.setItem(LAST_WORKSPACE_KEY, id);
  } catch {
    // Storage may be unavailable in private browsing or restricted contexts.
  }
}

export function rememberedWorkspace<T extends { workspace_id: string }>(list: readonly T[]): T | undefined {
  if (list.length === 0) return undefined;
  try {
    const stored = localStorage.getItem(LAST_WORKSPACE_KEY);
    if (stored) {
      const match = list.find((w) => w.workspace_id === stored);
      if (match) return match;
    }
  } catch {
    // Ignore storage read failures and fall back to the first workspace.
  }
  return list[0];
}
