import { useTranslation } from "react-i18next";

export interface DraftQueueItem {
  id: string;
  title: string;
  status: string;
}

export function DraftQueue({ items, onOpen }: { items: DraftQueueItem[]; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-3">
      <h2 className="text-2xl font-semibold text-slate-900">{t("studio.queueTitle")}</h2>
      {items.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">{t("studio.queueEmpty")}</p>
      ) : (
        items.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onOpen(item.id)}
            className="block w-full rounded-xl border border-slate-200 bg-white p-4 text-left hover:bg-slate-50"
          >
            <span className="font-medium text-slate-900">{item.title}</span>
            <span className="ml-2 text-xs text-slate-500">{t(`studio.status.${item.status}`, { defaultValue: item.status })}</span>
          </button>
        ))
      )}
    </div>
  );
}
