import { useTranslation } from "react-i18next";
import { DraftCard } from "../components/Cards";

export interface DraftQueueItem {
  id: string;
  title: string;
  status: string;
}

export function DraftQueue({ items, onOpen }: { items: DraftQueueItem[]; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-5">
      <h2 className="text-display text-on-surface">{t("studio.queueTitle")}</h2>
      {items.length === 0 ? (
        <p className="lane max-w-md px-4 py-6 text-on-surface-muted">{t("studio.queueEmpty")}</p>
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
