import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { withTransition } from "../lib/motion";

export interface SettingsPanel {
  id: string;
  title: string;
  summary: string;
  icon: LucideIcon;
  content: ReactNode;
}

/** Settings as a deck of tiles: each shows one summary line, and its form opens only when asked. */
export function SettingsDeck({
  panels,
  open,
  onOpen,
}: {
  panels: SettingsPanel[];
  open: string | null;
  onOpen: (id: string | null) => void;
}) {
  const { t } = useTranslation();
  const active = panels.find((p) => p.id === open);

  return (
    <div className="space-y-5">
      <h2 className="text-display text-on-surface">{t("nav.settings")}</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {panels.map(({ id, title, summary, icon: Icon }) => (
          <button
            key={id}
            type="button"
            aria-expanded={open === id}
            onClick={() => withTransition(() => onOpen(open === id ? null : id))}
            className={`card flex items-start gap-3 ${open === id ? "mark-work border-primary" : ""}`}
          >
            <Icon aria-hidden size={18} className="mt-0.5 shrink-0 text-on-surface-muted" />
            <span className="min-w-0">
              <span className="card-title block">{title}</span>
              {summary && (
                <>
                  {" "}
                  <span className="mt-0.5 block text-meta text-on-surface-muted">{summary}</span>
                </>
              )}
            </span>
          </button>
        ))}
      </div>
      {active && (
        <div key={active.id} style={{ viewTransitionName: "settings-panel" }}>
          {active.content}
        </div>
      )}
    </div>
  );
}
