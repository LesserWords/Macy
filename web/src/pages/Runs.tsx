import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

export interface RunItem {
  id: string;
  trigger: string;
  status: string;
  stage: string | null;
  cost_usd: string | number | null;
  created_at: string;
}

interface RunsProps {
  runs: RunItem[];
  canStart: boolean;
  busy: boolean;
  error: string | null;
  onStart: () => void;
  onRefresh?: () => void;
}

const ACTIVE = new Set(["queued", "running"]);

export function Runs({ runs, canStart, busy, error, onStart, onRefresh }: RunsProps) {
  const { t, i18n } = useTranslation();
  const active = runs.some((run) => ACTIVE.has(run.status));

  // The parent passes a new callback each render; the ref keeps one interval alive while a run is active.
  const refresh = useRef(onRefresh);
  refresh.current = onRefresh;

  // ponytail: 5 s polling while a run is active; switch to server-sent events if runs get many viewers.
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => refresh.current?.(), 5000);
    return () => clearInterval(timer);
  }, [active]);
  const money = new Intl.NumberFormat(i18n.language, { style: "currency", currency: "USD" });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-900">{t("runs.title")}</h2>
        {canStart && (
          <button
            type="button"
            onClick={onStart}
            disabled={busy}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
          >
            {busy ? t("runs.starting") : t("runs.runNow")}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      )}
      {runs.length === 0 ? (
        <p className="text-sm text-slate-500">{t("runs.empty")}</p>
      ) : (
        <table aria-label={t("runs.history")} className="w-full rounded-xl border border-slate-200 bg-white text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className="p-2">{t("runs.started")}</th>
              <th className="p-2">{t("runs.trigger")}</th>
              <th className="p-2">{t("runs.statusLabel")}</th>
              <th className="p-2">{t("runs.stage")}</th>
              <th className="p-2">{t("runs.cost")}</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id} className="border-t border-slate-100">
                <td className="p-2">{new Date(run.created_at).toLocaleString(i18n.language)}</td>
                <td className="p-2">{t(`runs.triggers.${run.trigger}`, { defaultValue: run.trigger })}</td>
                <td className="p-2">{t(`runs.status.${run.status}`, { defaultValue: run.status })}</td>
                <td className="p-2">{run.stage ?? ""}</td>
                <td className="p-2">{money.format(Number(run.cost_usd ?? 0))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
