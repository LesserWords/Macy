export const WORKSPACE_COLORS: ReadonlyArray<{ id: string; hex: string }> = [];

export function workspaceColor(ws: { workspace_id: string; color?: string | null }): string {
  void ws;
  return "#000000";
}

export const LAST_WORKSPACE_KEY = "macy.lastWorkspace";
