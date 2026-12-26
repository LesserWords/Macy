import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

export interface RunItem {
  id: string;
  trigger: string;
  status: string;
  stage: string | null;
  cost_usd: string | number | null;
  created_at: string;
  blocked_reason?: string | null;
  error?: { message?: string } | null;
}

export interface RunOptions {
  candidate_themes_count?: number;
  research_depth?: string;
  window_days?: number;
}

interface RunsProps {
  runs: RunItem[];
  canStart: boolean;
  /** The list on screen could not be read again. */
  stale?: boolean;
  busy: boolean;
  error: string | null;
  onStart: (options?: RunOptions) => void;
  onRerun?: (runId: string, stage: string) => void;
  onRefresh?: () => void;
}

const ACTIVE = new Set(["queued", "running"]);
// Studio re-runs research or scoring, the stages the pipeline can resume (F18 AC3).
const rerunStage = (run: RunItem) => (run.stage === "score" ? "score" : "research");
const RERUNNABLE = new Set(["failed", "blocked"]);
const DEPTHS = ["shallow", "standard", "deep"];
const field = "rounded-sm border border-rule bg-surface px-2 py-1 text-sm text-on-surface";

/** Run now ▾ Options: the service bounds every value (themes 5–30, window 1–30 days). */
function RunOptionsPanel({ busy, onStart }: { busy: boolean; onStart: (options: RunOptions) => void }) {
  const { t } = useTranslation();
  const [themes, setThemes] = useState("");
  const [depth, setDepth] = useState("");
  const [days, setDays] = useState("");
  const options: RunOptions = {
    ...(themes && { candidate_themes_count: Number(themes) }),
    ...(depth && { research_depth: depth }),
    ...(days && { window_days: Number(days) }),
  };
  return (
    <details className="text-sm text-on-surface-muted">
      <summary className="cursor-pointer font-semibold">{t("runs.options")}</summary>
      <div className="mt-2 flex flex-wrap items-end gap-3">
        <label className="grid gap-1">
          {t("runs.themes")}
          <input type="number" min={5} max={30} value={themes} onChange={(e) => setThemes(e.target.value)} className={field} />
        </label>
        <label className="grid gap-1">
          {t("runs.depth")}
          <select value={depth} onChange={(e) => setDepth(e.target.value)} className={field}>
            <option value="">{t("runs.campaignDefault")}</option>
            {DEPTHS.map((d) => (
              <option key={d} value={d}>
                {t(`ideas.brief.values.${d}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          {t("runs.windowDays")}
          <input type="number" min={1} max={30} value={days} onChange={(e) => setDays(e.target.value)} className={field} />
        </label>
        <button type="button" onClick={() => onStart(options)} disabled={busy} className="btn">
          {t("runs.runWithOptions")}
        </button>
      </div>
    </details>
  );
}

export function Runs({ runs, canStart, stale = false, busy, error, onStart, onRerun, onRefresh }: RunsProps) {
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
        <h2 className="text-display text-on-surface">{t("runs.title")}</h2>
        {canStart && (
          <button
            type="button"
            onClick={() => onStart()}
            disabled={busy}
            className="btn btn-primary"
          >
            {busy ? t("runs.starting") : t("runs.runNow")}
          </button>
        )}
      </div>
      {canStart && <RunOptionsPanel busy={busy} onStart={onStart} />}
      {error && (
        <p role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      )}
      {stale && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg bg-strike-soft px-4 py-3 text-strike">
          <p>{t("runs.refreshFailed")}</p>
          <button type="button" className="btn" onClick={onRefresh}>
            {t("nav.retry")}
          </button>
        </div>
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
              {canStart && onRerun && <th className="p-2"><span className="sr-only">{t("runs.actions")}</span></th>}
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id} className="border-t border-slate-100">
                <td className="p-2">{new Date(run.created_at).toLocaleString(i18n.language)}</td>
                <td className="p-2">{t(`runs.triggers.${run.trigger}`, { defaultValue: run.trigger })}</td>
                <td className="p-2">
                  {t(`runs.status.${run.status}`, { defaultValue: run.status })}
                  {RERUNNABLE.has(run.status) && (
                    <>
                      {run.blocked_reason && (
                        <p className="text-meta text-strike">{t(`runs.blocked.${run.blocked_reason}`, { defaultValue: run.blocked_reason })}</p>
                      )}
                      {run.error?.message && <p className="text-meta text-strike">{run.error.message}</p>}
                    </>
                  )}
                </td>
                <td className="p-2">{run.stage ?? ""}</td>
                <td className="p-2">{money.format(Number(run.cost_usd ?? 0))}</td>
                {canStart && onRerun && (
                  <td className="p-2">
                    {RERUNNABLE.has(run.status) && (
                      <button type="button" disabled={busy} onClick={() => onRerun(run.id, rerunStage(run))} className="btn">
                        {t("runs.rerun", { stage: t(`runs.stages.${rerunStage(run)}`) })}
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
