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
  workspaces?: Array<{ workspace_id: string; name: string }>;
  activeWorkspaceId?: string;
  onSwitchWorkspace?: (workspaceId: string) => void;
  enabledCapabilities: string[];
  activeTab: StudioTab;
  onSelectTab: (tab: StudioTab) => void;
  onToggleLocale?: () => void;
  children: ReactNode;
}

export function AppShell({
  workspaceName,
  role,
  workspaces = [],
  activeWorkspaceId,
  onSwitchWorkspace,
  enabledCapabilities,
  activeTab,
  onSelectTab,
  onToggleLocale,
  children,
}: AppShellProps) {
  const { t, i18n } = useTranslation();
  const caps = new Set(enabledCapabilities);

  const navItems: Array<{ id: StudioTab; label: string; visible: boolean }> = [
    { id: "home", label: t("nav.home"), visible: true },
    { id: "ideas", label: t("nav.ideas"), visible: caps.has("editorial-pipeline") },
    { id: "drafts", label: t("nav.drafts"), visible: true },
    { id: "runs", label: t("nav.runs"), visible: caps.has("editorial-pipeline") },
    { id: "seo", label: t("nav.seoHealth"), visible: caps.has("seo-audit") },
    { id: "connect_ai", label: t("nav.connectAi"), visible: true },
    { id: "settings", label: t("nav.settings"), visible: role === "admin" },
  ];

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="w-64 border-r border-slate-200 bg-white p-5 flex flex-col justify-between">
        <div>
          <div className="mb-6">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Macy</p>
            <h1 className="text-base font-semibold text-slate-900 truncate">{workspaceName}</h1>
            {workspaces.length > 1 && onSwitchWorkspace && (
              <select
                aria-label={t("nav.workspace")}
                value={activeWorkspaceId}
                onChange={(e) => onSwitchWorkspace(e.target.value)}
                className="mt-2 w-full rounded-lg border border-slate-200 px-2 py-1 text-sm"
              >
                {workspaces.map((w) => (
                  <option key={w.workspace_id} value={w.workspace_id}>
                    {w.name}
                  </option>
                ))}
              </select>
            )}
          </div>
          <nav className="space-y-1" aria-label="Main navigation">
            {navItems
              .filter((item) => item.visible)
              .map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  className={`w-full rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                    activeTab === item.id
                      ? "bg-slate-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {item.label}
                </button>
              ))}
          </nav>
        </div>
        {onToggleLocale && (
          <button
            type="button"
            onClick={onToggleLocale}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
          >
            {i18n.language === "pt-BR" ? "Português (BR)" : "English (US)"}
          </button>
        )}
      </aside>
      <main className="flex-1 p-8 max-w-5xl">{children}</main>
    </div>
  );
}
