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
  onOpen,
  onNavigate,
  importer,
}: {
  items: DraftQueueItem[];
  /** All drafts of the workspace; `items` holds the pages loaded so far. */
  total?: number;
  onMore?: () => void;
  onOpen: (id: string) => void;
  onNavigate?: (tab: StudioTab) => void;
  importer?: ImportDraftProps;
}) {
  const { t } = useTranslation();
  const ordered = [
    ...items.filter((i) => NEEDS_ACTION.includes(i.status)),
    ...items.filter((i) => !NEEDS_ACTION.includes(i.status)),
  ];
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
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {ordered.map((item) => (
              <DraftCard key={item.id} item={item} onOpen={onOpen} />
            ))}
          </div>
          {total > items.length && (
            <button type="button" className="btn" onClick={onMore}>
              {t("studio.showMore")}
            </button>
          )}
        </>
      )}
    </div>
  );
}
