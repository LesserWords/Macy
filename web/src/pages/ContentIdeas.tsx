import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface ContentIdeaItem {
  id: string;
  title: string;
  primaryKeyword: string;
  score: number;
  funnelStage: string;
  angle: string;
}

interface ContentIdeasProps {
  items: ContentIdeaItem[];
  onDecide: (id: string, decision: "approved" | "rejected") => void;
  onBulkSkip: (ids: string[]) => void;
}

function relevanceBadge(score: number): { labelKey: string; classes: string } {
  if (score >= 80) {
    return { labelKey: "ideas.highMatch", classes: "bg-emerald-50 text-emerald-700 border-emerald-200" };
  }
  if (score >= 55) {
    return { labelKey: "ideas.mediumMatch", classes: "bg-amber-50 text-amber-700 border-amber-200" };
  }
  return { labelKey: "ideas.lowMatch", classes: "bg-rose-50 text-rose-700 border-rose-200" };
}

export function ContentIdeas({ items, onDecide, onBulkSkip }: ContentIdeasProps) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<string[]>([]);

  const toggleSelection = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold text-slate-900">{t("ideas.title")}</h2>
          <p className="text-sm text-slate-500">{t("ideas.subtitle")}</p>
        </div>
        {selected.length > 0 && (
          <button
            type="button"
            onClick={() => {
              onBulkSkip(selected);
              setSelected([]);
            }}
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-sm font-medium text-rose-700 hover:bg-rose-100"
          >
            {t("ideas.skipSelected", { count: selected.length })}
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          {t("ideas.empty")}
        </p>
      ) : (
        <div className="space-y-3">
          {items.map((item) => {
            const badge = relevanceBadge(item.score);
            return (
              <div
                key={item.id}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <input
                      type="checkbox"
                      checked={selected.includes(item.id)}
                      onChange={() => toggleSelection(item.id)}
                      className="mt-1 h-4 w-4 rounded border-slate-300"
                    />
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="font-medium text-slate-900">{item.title}</h3>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.classes}`}
                        >
                          {t(badge.labelKey)}
                        </span>
                      </div>
                      <p className="mt-1 text-sm text-slate-600">{item.angle}</p>
                    </div>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      onClick={() => onDecide(item.id, "approved")}
                      className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
                    >
                      {t("ideas.approve")}
                    </button>
                    <button
                      type="button"
                      onClick={() => onDecide(item.id, "rejected")}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {t("ideas.skip")}
                    </button>
                  </div>
                </div>
                <details className="mt-3 text-xs text-slate-500">
                  <summary className="cursor-pointer font-medium">{t("ideas.advancedDetails")}</summary>
                  <p className="mt-1">
                    Keyword: {item.primaryKeyword} · Stage: {item.funnelStage} · Score: {item.score}
                  </p>
                </details>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
