import { useEffect, useId, useRef } from "react";
import { useTranslation } from "react-i18next";
import type { StudioTab } from "../components/AppShell";
import { DraftCard } from "../components/Cards";
import { ImportDraft, type ImportDraftProps } from "../components/ImportDraft";

export interface DraftQueueItem {
  id: string;
  title: string;
  status: string;
}

const NEEDS_ACTION = ["draft", "evaluating", "revision", "reject", "pass"];
/** The page of the list API: Show more asks for this many more. */
export const PAGE = 50;

export function DraftQueue({
  items,
  total = items.length,
  onMore,
  loadingMore = false,
  moreFailed = false,
  onOpen,
  onNavigate,
  importer,
}: {
  items: DraftQueueItem[];
  /** All drafts of the workspace; `items` holds the pages loaded so far. */
  total?: number;
  onMore?: () => void;
  loadingMore?: boolean;
  moreFailed?: boolean;
  onOpen: (id: string) => void;
  onNavigate?: (tab: StudioTab) => void;
  importer?: ImportDraftProps;
}) {
  const { t } = useTranslation();
  const ordered = [
    ...items.filter((i) => NEEDS_ACTION.includes(i.status)),
    ...items.filter((i) => !NEEDS_ACTION.includes(i.status)),
  ];
  const statusId = useId();
  const grid = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  /** The cards on screen at the last Show more. */
  const asked = useRef<Set<string> | null>(null);
  const focusAt = useRef(-1);
  // Read before the commit, which can remove the button: afterwards the focus is already lost.
  if (asked.current && button.current && document.activeElement === button.current) {
    const first = ordered.findIndex((i) => !asked.current?.has(i.id));
    if (first >= 0) {
      focusAt.current = first;
      asked.current = null;
    }
  }
  useEffect(() => {
    if (focusAt.current < 0) return;
    (grid.current?.children[focusAt.current] as HTMLElement | undefined)?.focus();
    focusAt.current = -1;
  }, [items]);
  return (
    <div className="space-y-5">
      <h2 className="text-display text-on-surface">{t("studio.queueTitle")}</h2>
      {importer && <ImportDraft {...importer} />}
      {items.length === 0 ? (
        <div className="lane max-w-md space-y-3 px-4 py-6 text-on-surface-muted">
          <p>{t("studio.queueEmpty")}</p>
          {onNavigate && (
            <button type="button" onClick={() => onNavigate("ideas")} className="btn w-fit">
              {t("studio.goToIdeas")}
            </button>
          )}
        </div>
      ) : (
        <>
          <div ref={grid} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {ordered.map((item) => (
              <DraftCard key={item.id} item={item} onOpen={onOpen} />
            ))}
          </div>
          {total > items.length && (
            <div className="flex flex-wrap items-center gap-3">
              <button
                ref={button}
                type="button"
                className="btn"
                aria-describedby={statusId}
                aria-disabled={loadingMore || undefined}
                onClick={() => {
                  if (loadingMore) return;
                  asked.current = new Set(items.map((i) => i.id));
                  onMore?.();
                }}
              >
                {t("studio.showMore")}
              </button>
              <p id={statusId} role="status" className={moreFailed ? "text-strike" : "text-on-surface-muted"}>
                {loadingMore ? t("studio.loadingMore") : moreFailed ? t("studio.moreFailed") : ""}
              </p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
