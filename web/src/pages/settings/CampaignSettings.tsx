import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { cronToSchedule, scheduleToCron, STRATEGY_PRESETS, type StrategyPreset } from "../../lib/schedule";

export interface Campaign {
  id: string;
  created_by?: string;
  name: string;
  locale: string;
  market: string;
  articles_per_week: number;
  schedule_cron: string;
  monthly_cap_usd: number | null;
  run_cap_usd: number | null;
  config: Record<string, unknown> | null;
}

interface CampaignSettingsProps {
  campaign: Campaign | null;
  onSave: (payload: Record<string, unknown>) => void;
}

const field = "rounded-lg border border-slate-200 px-2 py-1 text-sm";

interface CampaignForm {
  days: number[];
  time: string;
  perWeek: number;
  monthlyCap: number;
  runCap: number;
  strategy: StrategyPreset | "";
}

/** The form unmounts on a tab change, so unsaved values wait in sessionStorage (M18-03 R1). */
function readDraft(key: string, base: string): CampaignForm | null {
  try {
    const stored = JSON.parse(sessionStorage.getItem(key) ?? "null") as { base: string; form: CampaignForm } | null;
    return stored?.base === base ? stored.form : null;
  } catch {
    return null;
  }
}

export function CampaignSettings({ campaign, onSave }: CampaignSettingsProps) {
  const { t, i18n } = useTranslation();
  const parsed = campaign ? cronToSchedule(campaign.schedule_cron) : { days: [], time: "09:00" };
  const saved: CampaignForm = {
    days: parsed?.days ?? [],
    time: parsed?.time ?? "09:00",
    perWeek: campaign?.articles_per_week ?? 2,
    monthlyCap: campaign?.monthly_cap_usd ?? 25,
    runCap: campaign?.run_cap_usd ?? 5,
    strategy: "",
  };
  const draftKey = `macy:campaign-draft:${campaign?.id ?? "new"}`;
  const base = JSON.stringify(campaign);
  const [draft] = useState(() => readDraft(draftKey, base) ?? saved);
  const [days, setDays] = useState<number[]>(draft.days);
  const [time, setTime] = useState(draft.time);
  const [perWeek, setPerWeek] = useState(draft.perWeek);
  const [monthlyCap, setMonthlyCap] = useState(draft.monthlyCap);
  const [runCap, setRunCap] = useState(draft.runCap);
  const [strategy, setStrategy] = useState<StrategyPreset | "">(draft.strategy);
  const form: CampaignForm = { days, time, perWeek, monthlyCap, runCap, strategy };
  const dirty = JSON.stringify({ ...form, days: [...days].sort() }) !== JSON.stringify({ ...saved, days: [...saved.days].sort() });
  const formJson = JSON.stringify(form);
  useEffect(() => {
    if (dirty) sessionStorage.setItem(draftKey, JSON.stringify({ base, form }));
    else sessionStorage.removeItem(draftKey);
  }, [formJson, dirty]);
  const custom = parsed === null && days.length === 0;
  // A disabled Save always says why (M18-04 Y5).
  const saveBlocked =
    days.length === 0 && !custom
      ? t("settings.campaign.needDay")
      : campaign && !dirty
        ? t("settings.campaign.nothingToSave")
        : null;
  // 2025-01-05 is a Sunday, so day d is 5 + d.
  const dayName = (d: number) =>
    new Intl.DateTimeFormat(i18n.language, { weekday: "long" }).format(new Date(2025, 0, 5 + d));
  const ordered = [1, 2, 3, 4, 5, 6, 0];
  const pt = i18n.language === "pt-BR";

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-sm">
      <h3 className="font-medium">{t("settings.campaign.title")}</h3>
      <fieldset className="flex flex-wrap gap-3">
        <legend className="mb-1 text-slate-600">{t("settings.campaign.days")}</legend>
        {ordered.map((d) => (
          <label key={d} className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={days.includes(d)}
              onChange={(e) => setDays(e.target.checked ? [...days, d] : days.filter((x) => x !== d))}
            />
            {dayName(d)}
          </label>
        ))}
      </fieldset>
      <label className="flex items-center gap-2">
        {t("settings.campaign.time")}
        <input type="time" value={time} onChange={(e) => setTime(e.target.value)} className={field} />
      </label>
      <p className="text-slate-600">
        {custom
          ? t("settings.campaign.custom", { cron: campaign?.schedule_cron })
          : days.length > 0 &&
            t("settings.campaign.every", {
              days: ordered.filter((d) => days.includes(d)).map(dayName).join(", "),
              time,
            })}
      </p>
      <label className="flex items-center gap-2">
        {t("settings.campaign.perWeek")}
        <input type="number" min={1} max={14} value={perWeek} onChange={(e) => setPerWeek(Number(e.target.value))} className={field} />
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.monthlyCap")}
        <input type="number" min={0} step="0.01" value={monthlyCap} onChange={(e) => setMonthlyCap(Number(e.target.value))} className={field} />
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.runCap")}
        <input type="number" min={0} step="0.01" value={runCap} onChange={(e) => setRunCap(Number(e.target.value))} className={field} />
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.strategy")}
        <select value={strategy} onChange={(e) => setStrategy(e.target.value as StrategyPreset | "")} className={field}>
          <option value="">{t("settings.campaign.keepStrategy")}</option>
          {Object.keys(STRATEGY_PRESETS).map((key) => (
            <option key={key} value={key}>
              {t(`settings.campaign.presets.${key}`)}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        disabled={Boolean(saveBlocked)}
        aria-describedby={saveBlocked ? "campaign-save-reason" : undefined}
        onClick={() => {
          sessionStorage.removeItem(draftKey);
          onSave({
            campaign_id: campaign?.id,
            name: campaign?.name ?? "Default Campaign",
            locale: campaign?.locale ?? (pt ? "pt-BR" : "en-US"),
            market: campaign?.market ?? (pt ? "BR" : "US"),
            articles_per_week: perWeek,
            schedule_cron: custom && campaign ? campaign.schedule_cron : scheduleToCron({ days, time }),
            monthly_cap_usd: monthlyCap,
            run_cap_usd: runCap,
            config: { ...(campaign?.config ?? {}), ...(strategy ? { scoring_weights: STRATEGY_PRESETS[strategy] } : {}) },
          });
        }}
        className="btn btn-primary"
      >
        {t("settings.campaign.save")}
      </button>
      {saveBlocked && (
        <span id="campaign-save-reason" className="ml-3 text-meta text-on-surface-muted">
          {saveBlocked}
        </span>
      )}
      {dirty && (
        <span role="status" className="ml-3 text-meta font-semibold text-query">
          {t("settings.campaign.unsaved")}
        </span>
      )}
    </section>
  );
}
