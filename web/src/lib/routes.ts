import type { StudioTab } from "../components/AppShell";

export interface StudioRoute {
  tab: StudioTab;
  panel?: string;
  draftId?: string;
}

// Slugs follow the owner's UX review (M18-03); the UI text stays bilingual.
const TAB_PATH: Record<StudioTab, string> = {
  home: "",
  ideas: "ideias",
  drafts: "rascunhos",
  runs: "execucoes",
  seo: "seo",
  connect_ai: "conectar-ia",
  settings: "configuracoes",
};

const PANEL_PATH: Record<string, string> = {
  campaign: "campanha",
  sources: "fontes",
  brand: "marca",
  apps: "apps",
  posts: "publicados",
  hooks: "webhooks",
  color: "cor",
  features: "recursos",
};

const findKey = (table: Record<string, string>, slug: string) =>
  Object.keys(table).find((key) => table[key] === slug);

export function routeToPath({ tab, panel, draftId }: StudioRoute): string {
  const sub = tab === "settings" && panel ? PANEL_PATH[panel] : tab === "drafts" && draftId ? encodeURIComponent(draftId) : undefined;
  return "/" + [TAB_PATH[tab], sub].filter(Boolean).join("/");
}

export function pathToRoute(path: string): StudioRoute {
  const [first = "", second] = path.split("/").filter(Boolean);
  const tab = findKey(TAB_PATH, first) as StudioTab | undefined;
  if (!tab) return { tab: "home" };
  if (tab === "settings" && second) {
    const panel = findKey(PANEL_PATH, second);
    return panel ? { tab, panel } : { tab };
  }
  if (tab === "drafts" && second) return { tab, draftId: decodeURIComponent(second) };
  return { tab };
}
