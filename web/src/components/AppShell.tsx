import {
  FileText,
  Gauge,
  History,
  Languages,
  LayoutDashboard,
  Lightbulb,
  Plug,
  Settings as SettingsIcon,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

export type StudioTab = "home" | "ideas" | "drafts" | "runs" | "seo" | "connect_ai" | "settings";
export type StudioRole = "admin" | "editor" | "viewer";

/** Any role other than admin or editor gets the least access (M15 exit review A3). */
export function studioRole(role: string | undefined): StudioRole {
  return role === "admin" || role === "editor" ? role : "viewer";
}

interface AppShellProps {
  workspaceName: string;
  role: StudioRole;
  workspaces?: Array<{ workspace_id: string; name: string; color?: string | null }>;
  activeWorkspaceId?: string;
  onSwitchWorkspace?: (workspaceId: string) => void;
  enabledCapabilities: string[];
  activeTab: StudioTab;
  onSelectTab: (tab: StudioTab) => void;
  onChangeLocale?: (locale: string) => void;
  /** Items waiting for the user, shown as a dot count on the tab. */
  counts?: Partial<Record<StudioTab, number>>;
  children: ReactNode;
}

// Each language names itself, so a reader finds theirs in any UI language.
export const LOCALES = [
  ["pt-BR", "Português (BR)"],
  ["en-US", "English (US)"],
] as const;

export function AppShell({
  workspaceName,
  role,
  workspaces = [],
  activeWorkspaceId,
  onSwitchWorkspace,
  enabledCapabilities,
  activeTab,
  onSelectTab,
  onChangeLocale,
  counts = {},
  children,
}: AppShellProps) {
  const { t, i18n } = useTranslation();
  const caps = new Set(enabledCapabilities);

  const navItems: Array<{ id: StudioTab; label: string; icon: LucideIcon; visible: boolean }> = [
    { id: "home", label: t("nav.home"), icon: LayoutDashboard, visible: true },
    { id: "ideas", label: t("nav.ideas"), icon: Lightbulb, visible: caps.has("editorial-pipeline") },
    { id: "drafts", label: t("nav.drafts"), icon: FileText, visible: true },
    { id: "runs", label: t("nav.runs"), icon: History, visible: caps.has("editorial-pipeline") },
    { id: "seo", label: t("nav.seoHealth"), icon: Gauge, visible: caps.has("seo-audit") },
    { id: "connect_ai", label: t("nav.connectAi"), icon: Plug, visible: true },
    { id: "settings", label: t("nav.settings"), icon: SettingsIcon, visible: role === "admin" },
  ];

  return (
    <div className="min-h-screen bg-neutral text-on-surface">
      <header className="sticky top-0 z-20 border-b border-rule bg-neutral/90 backdrop-blur">
        <div className="mx-auto flex max-w-[96rem] flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 md:flex-nowrap md:px-8">
          <div className="flex min-w-0 shrink-0 items-center gap-2">
            <span aria-hidden className="grid h-7 w-7 place-items-center rounded-md bg-on-surface font-serif text-base font-semibold text-neutral">
              M
            </span>
            {workspaces.length > 1 && onSwitchWorkspace ? (
              <select
                aria-label={t("nav.workspace")}
                value={activeWorkspaceId}
                onChange={(e) => onSwitchWorkspace(e.target.value)}
                className="max-w-44 truncate rounded-sm border border-transparent bg-transparent py-1 font-serif text-base font-semibold hover:border-rule"
              >
                {workspaces.map((w) => (
                  <option key={w.workspace_id} value={w.workspace_id}>
                    {w.name}
                  </option>
                ))}
              </select>
            ) : (
              <h1 className="max-w-44 truncate text-base font-semibold">{workspaceName}</h1>
            )}
          </div>

          <nav aria-label="Main navigation" className="order-last -mx-1 flex w-full min-w-0 gap-1 overflow-x-auto px-1 py-1 [scrollbar-width:none] md:order-none md:-my-2 md:mx-0 md:w-auto md:flex-1 md:px-0 md:py-2">
            {navItems
              .filter((item) => item.visible)
              .map(({ id, label, icon: Icon }) => {
                const active = activeTab === id;
                const count = counts[id] ?? 0;
                return (
                  <button
                    key={id}
                    type="button"
                    aria-current={active ? "page" : undefined}
                    onClick={() => onSelectTab(id)}
                    className={`relative flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-label transition-colors duration-[var(--dur-state)] ${
                      active ? "bg-surface text-on-surface ring-1 ring-rule" : "text-on-surface-muted hover:text-on-surface"
                    }`}
                  >
                    <Icon aria-hidden size={15} />
                    {label}
                    {count > 0 && (
                      <span aria-hidden className="rounded-full bg-query px-1.5 text-[11px] leading-4 font-semibold text-on-primary">
                        {count}
                      </span>
                    )}
                  </button>
                );
              })}
          </nav>

          {onChangeLocale && (
            <label className="ml-auto flex shrink-0 items-center gap-1 text-meta text-on-surface-muted">
              <Languages aria-hidden size={14} />
              <select
                aria-label={t("nav.language")}
                value={i18n.language}
                onChange={(e) => onChangeLocale(e.target.value)}
                className="rounded-md border border-transparent bg-transparent py-1 hover:border-rule hover:text-on-surface"
              >
                {LOCALES.map(([code, name]) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </header>
      <main className="mx-auto w-full max-w-[96rem] px-4 py-6 md:px-8">
        {children}
      </main>
    </div>
  );
}
