import { useTranslation } from "react-i18next";
import type { StudioTab } from "../components/AppShell";
import { DraftCard } from "../components/Cards";
import { ImportDraft, type ImportDraftProps } from "../components/ImportDraft";

export interface DraftQueueItem {
  id: string;
  title: string;
  status: string;
}

export function DraftQueue({
  items,
  onOpen,
  onNavigate,
  importer,
}: {
  items: DraftQueueItem[];
  onOpen: (id: string) => void;
  onNavigate?: (tab: StudioTab) => void;
  importer?: ImportDraftProps;
}) {
  const { t } = useTranslation();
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
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {items.map((item) => (
            <DraftCard key={item.id} item={item} onOpen={onOpen} />
          ))}
        </div>
      )}
    </div>
  );
}
