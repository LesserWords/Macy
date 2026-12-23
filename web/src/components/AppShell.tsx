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
import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { workspaceColor } from "../lib/workspaceColor";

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
  const activeWsRef = useRef<HTMLButtonElement | null>(null);
  const headerRef = useRef<HTMLElement | null>(null);
  // Sticky bars below the header need its height, which changes with the workspace strip (#312).
  useEffect(() => {
    const header = headerRef.current;
    if (!header) return;
    const root = document.documentElement.style;
    const publish = () => root.setProperty("--header-h", `${header.offsetHeight}px`);
    publish();
    const observer = typeof ResizeObserver === "undefined" ? undefined : new ResizeObserver(publish);
    observer?.observe(header);
    return () => {
      observer?.disconnect();
      root.removeProperty("--header-h");
    };
  }, []);
  const activeTabRef = useRef<HTMLButtonElement | null>(null);
  const multi = workspaces.length > 1 && Boolean(onSwitchWorkspace);
  const activeWs = workspaces.find((w) => w.workspace_id === activeWorkspaceId) ?? workspaces[0];
  const barColor = activeWs ? workspaceColor(activeWs) : undefined;

  useEffect(() => {
    activeWsRef.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [activeWorkspaceId]);

  useEffect(() => {
    activeTabRef.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [activeTab, enabledCapabilities.length, i18n.language]);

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
      <header ref={headerRef} className="sticky top-0 z-20 border-b border-rule bg-neutral/90 backdrop-blur">
        {multi && barColor && (
          <>
            <div
              data-testid="workspace-bar"
              aria-hidden
              className="h-1 border-b border-on-surface-muted bg-[var(--ws)] transition-colors duration-[var(--dur-state)]"
              style={{ "--ws": barColor } as CSSProperties}
            />
            <div className="border-b border-rule">
              <div className="mx-auto flex max-w-[96rem] items-center gap-3 px-4 py-0.5 md:px-8 md:py-1">
                <span aria-hidden className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-on-surface font-serif text-base font-semibold text-neutral">
                  M
                </span>
                <h1 className="sr-only">{workspaceName}</h1>
                <nav
                  aria-label={t("nav.workspace")}
                  className="flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto px-1 py-1 [scrollbar-width:thin] md:max-h-24 md:flex-wrap md:scroll-py-1.5 md:py-1.5 md:overflow-x-hidden md:overflow-y-auto"
                >
                  {workspaces.map((w) => {
                    const active = w.workspace_id === activeWorkspaceId;
                    return (
                      <button
                        key={w.workspace_id}
                        ref={active ? activeWsRef : undefined}
                        type="button"
                        aria-current={active ? "true" : undefined}
                        title={w.name}
                        style={{ "--ws": workspaceColor(w) } as CSSProperties}
                        onClick={() => {
                          if (!active) onSwitchWorkspace?.(w.workspace_id);
                        }}
                        className={`flex shrink-0 items-center gap-2 rounded-sm border py-1 pr-2.5 pl-3 text-label transition-colors duration-[var(--dur-state)] ${
                          active
                            ? "border-on-surface bg-surface font-semibold text-on-surface shadow-[inset_4px_0_0_var(--ws)]"
                            : "border-transparent text-on-surface-muted hover:text-on-surface forced-colors:border-[Canvas]"
                        }`}
                      >
                        <span aria-hidden className="h-2.5 w-2.5 shrink-0 rounded-full bg-[var(--ws)] ring-1 ring-on-surface-muted" />
                        <span className="max-w-44 truncate">{w.name}</span>
                      </button>
                    );
                  })}
                </nav>
              </div>
            </div>
          </>
        )}

        {/* With workspace tabs above, phones keep the screen tabs on one scrolling row so the header does not grow. */}
        {/* 3px below on phones: the header stays exactly as tall as it was with the dropdown. */}
        <div
          className={`mx-auto flex max-w-[96rem] items-center gap-y-1 px-4 md:flex-nowrap md:gap-x-4 md:px-8 md:py-2 ${
            multi ? "gap-x-2 pt-1 pb-[3px]" : "flex-wrap gap-x-4 py-2"
          }`}
        >
          {!multi && (
            <div className="flex min-w-0 shrink-0 items-center gap-2">
              <span aria-hidden className="grid h-7 w-7 place-items-center rounded-md bg-on-surface font-serif text-base font-semibold text-neutral">
                M
              </span>
              <h1 className="max-w-44 truncate text-base font-semibold">{workspaceName}</h1>
            </div>
          )}

          <nav
            aria-label="Main navigation"
            className={`-mx-1 flex min-w-0 gap-1 overflow-x-auto px-1 py-1 [scrollbar-width:none] md:-my-2 md:mx-0 md:w-auto md:flex-1 md:px-0 md:py-2 ${
              // Phones fade the right edge, so hidden screen tabs do not look like the end of the row.
              multi
                ? "flex-1 max-md:pr-10 max-md:scroll-pr-10 max-md:[mask-image:linear-gradient(to_right,#000_calc(100%-2.5rem),transparent)]"
                : "order-last w-full md:order-none"
            }`}
          >
            {navItems
              .filter((item) => item.visible)
              .map(({ id, label, icon: Icon }) => {
                const active = activeTab === id;
                const count = counts[id] ?? 0;
                return (
                  <button
                    key={id}
                    ref={active ? activeTabRef : undefined}
                    type="button"
                    aria-current={active ? "page" : undefined}
                    onClick={() => onSelectTab(id)}
                    className={`relative flex shrink-0 items-center gap-1.5 rounded-md py-1.5 text-label ${multi ? "px-2 md:px-2.5" : "px-2.5"} transition-colors duration-[var(--dur-state)] ${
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

          {/* With tabs, phones get an icon beside the scrolling row; the native list opens over it. */}
          {onChangeLocale && (
            <label
              className={`ml-auto flex shrink-0 items-center gap-1 text-meta text-on-surface-muted ${
                multi ? "max-md:relative max-md:h-8 max-md:w-8 max-md:justify-center max-md:rounded-md max-md:focus-within:ring-2 max-md:focus-within:ring-primary" : ""
              }`}
            >
              <Languages aria-hidden size={14} />
              <select
                aria-label={t("nav.language")}
                value={i18n.language}
                onChange={(e) => onChangeLocale(e.target.value)}
                className={`rounded-md border border-transparent bg-transparent py-1 hover:border-rule hover:text-on-surface ${multi ? "max-md:absolute max-md:inset-0 max-md:opacity-0" : ""}`}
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
