import { useTranslation } from "react-i18next";
import type { StudioTab } from "../components/AppShell";

interface HomeProps {
  pendingIdeasCount: number;
  pendingDraftsCount: number;
  monthlySpentUsd: number;
  monthlyCapUsd: number;
  onNavigate: (tab: StudioTab) => void;
}

export function Home({
  pendingIdeasCount,
  pendingDraftsCount,
  monthlySpentUsd,
  monthlyCapUsd,
  onNavigate,
}: HomeProps) {
  const { t } = useTranslation();
  const pct = monthlyCapUsd > 0 ? Math.min(100, Math.round((monthlySpentUsd / monthlyCapUsd) * 100)) : 0;

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold text-slate-900">{t("home.welcome")}</h2>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-sm text-slate-500">{t("home.ideasWaiting")}</p>
          <p className="mt-1 text-3xl font-bold text-slate-900">{pendingIdeasCount}</p>
          <button
            type="button"
            onClick={() => onNavigate("ideas")}
            className="mt-4 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            {t("home.reviewIdeas")}
          </button>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <p className="text-sm text-slate-500">{t("home.draftsWaiting")}</p>
          <p className="mt-1 text-3xl font-bold text-slate-900">{pendingDraftsCount}</p>
          <button
            type="button"
            onClick={() => onNavigate("drafts")}
            className="mt-4 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            {t("home.reviewDrafts")}
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium text-slate-700">{t("home.monthlyBudget")}</span>
          <span className="text-slate-600">
            {t("home.spentOf", {
              spent: monthlySpentUsd.toFixed(2),
              cap: monthlyCapUsd.toFixed(2),
            })}
          </span>
        </div>
        <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full rounded-full bg-emerald-600 transition-all"
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>
    </div>
  );
}
