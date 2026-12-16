import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { LOCALES } from "../../components/AppShell";
import { cronToSchedule, scheduleToCron, STRATEGY_PRESETS, type StrategyPreset } from "../../lib/schedule";

export interface Campaign {
  id: string;
  name: string;
  locale: string;
  market: string;
  articles_per_week: number;
  schedule_cron: string;
  monthly_cap_usd: number | null;
  run_cap_usd: number | null;
  config: Record<string, unknown> | null;
}

export interface EstimateQuery {
  articles_per_week: number;
  candidate_themes_count: number;
  research_depth: Depth;
}

interface CampaignSettingsProps {
  campaign: Campaign | null;
  onSave: (payload: Record<string, unknown>) => void;
  /** Resolves to the monthly estimate in USD, e.g. "58.50" (M18-06 S11). */
  onEstimate?: (query: EstimateQuery) => Promise<string>;
}

const field = "rounded-lg border border-slate-200 px-2 py-1 text-sm";
const DEPTHS = ["shallow", "standard", "deep"] as const;
type Depth = (typeof DEPTHS)[number];
const STAGES = ["TOFU", "MOFU", "BOFU"] as const;
const INTENSITIES = ["low", "medium", "high"];

interface CampaignForm {
  days: number[];
  time: string;
  perWeek: number;
  monthlyCap: number;
  runCap: number;
  strategy: StrategyPreset | "";
  locale: string;
  market: string;
  themes: number;
  depth: Depth;
  autoWiden: boolean;
  imageBriefs: boolean;
  maxPerSource: string;
  pillars: string;
  goal: string;
  cta: Record<string, string>;
}

/** The form unmounts on a tab change, so unsaved values wait in sessionStorage (M18-03 R1). */
function readDraft(key: string, base: string): Partial<CampaignForm> | null {
  try {
    const stored = JSON.parse(sessionStorage.getItem(key) ?? "null") as { base: string; form: CampaignForm } | null;
    return stored?.base === base ? stored.form : null;
  } catch {
    return null;
  }
}

/** Defaults match `CampaignConfig` in engine/contracts.py. */
function savedForm(campaign: Campaign | null, pt: boolean): CampaignForm {
  const parsed = campaign ? cronToSchedule(campaign.schedule_cron) : { days: [], time: "09:00" };
  const cfg = campaign?.config ?? {};
  return {
    days: parsed?.days ?? [],
    time: parsed?.time ?? "09:00",
    perWeek: campaign?.articles_per_week ?? 2,
    monthlyCap: campaign?.monthly_cap_usd ?? 25,
    runCap: campaign?.run_cap_usd ?? 5,
    strategy: "",
    locale: campaign?.locale ?? (pt ? "pt-BR" : "en-US"),
    market: campaign?.market ?? (pt ? "BR" : "US"),
    themes: (cfg.candidate_themes_count as number | undefined) ?? 10,
    depth: (cfg.research_depth as Depth | undefined) ?? "standard",
    autoWiden: (cfg.auto_widen_window as boolean | undefined) ?? true,
    imageBriefs: (cfg.image_briefs as boolean | undefined) ?? true,
    maxPerSource: cfg.max_per_source == null ? "" : String(cfg.max_per_source),
    pillars: ((cfg.pillars as string[] | undefined) ?? []).join(", "),
    goal: (cfg.goal as string | undefined) ?? "authority",
    cta: (cfg.cta_intensity_limits as Record<string, string> | undefined) ?? { TOFU: "low", MOFU: "medium", BOFU: "high" },
  };
}

export function CampaignSettings({ campaign, onSave, onEstimate }: CampaignSettingsProps) {
  const { t, i18n } = useTranslation();
  const pt = i18n.language === "pt-BR";
  const parsed = campaign ? cronToSchedule(campaign.schedule_cron) : { days: [], time: "09:00" };
  const saved = savedForm(campaign, pt);
  const draftKey = `macy:campaign-draft:${campaign?.id ?? "new"}`;
  const base = JSON.stringify(campaign);
  const [form, setForm] = useState<CampaignForm>(() => ({ ...saved, ...readDraft(draftKey, base) }));
  const set = <K extends keyof CampaignForm>(key: K, value: CampaignForm[K]) => setForm((f) => ({ ...f, [key]: value }));
  const { days, time, perWeek, monthlyCap, runCap, strategy, themes, depth } = form;
  const sortDays = (f: CampaignForm) => JSON.stringify({ ...f, days: [...f.days].sort() });
  const dirty = sortDays(form) !== sortDays(saved);
  const formJson = JSON.stringify(form);
  useEffect(() => {
    if (dirty) sessionStorage.setItem(draftKey, JSON.stringify({ base, form }));
    else sessionStorage.removeItem(draftKey);
  }, [formJson, dirty]);
  const [estimate, setEstimate] = useState<number | null>(null);
  useEffect(() => {
    // Out-of-range values would only return 400 while the member is still typing.
    if (!onEstimate || perWeek < 1 || perWeek > 20 || themes < 5 || themes > 30) {
      setEstimate(null);
      return;
    }
    let current = true;
    onEstimate({ articles_per_week: perWeek, candidate_themes_count: themes, research_depth: depth })
      .then((usd) => current && setEstimate(Number(usd)))
      .catch(() => current && setEstimate(null));
    return () => {
      current = false;
    };
  }, [perWeek, themes, depth]);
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
  const usd = new Intl.NumberFormat(i18n.language, { style: "currency", currency: "USD" });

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
              onChange={(e) => set("days", e.target.checked ? [...days, d] : days.filter((x) => x !== d))}
            />
            {dayName(d)}
          </label>
        ))}
      </fieldset>
      <label className="flex items-center gap-2">
        {t("settings.campaign.time")}
        <input type="time" value={time} onChange={(e) => set("time", e.target.value)} className={field} />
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
        <input type="number" min={1} max={14} value={perWeek} onChange={(e) => set("perWeek", Number(e.target.value))} className={field} />
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.monthlyCap")}
        <input type="number" min={0} step="0.01" value={monthlyCap} onChange={(e) => set("monthlyCap", Number(e.target.value))} className={field} />
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.runCap")}
        <input type="number" min={0} step="0.01" value={runCap} onChange={(e) => set("runCap", Number(e.target.value))} className={field} />
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.strategy")}
        <select value={strategy} onChange={(e) => set("strategy", e.target.value as StrategyPreset | "")} className={field}>
          <option value="">{t("settings.campaign.keepStrategy")}</option>
          {Object.keys(STRATEGY_PRESETS).map((key) => (
            <option key={key} value={key}>
              {t(`settings.campaign.presets.${key}`)}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.locale")}
        <select value={form.locale} onChange={(e) => set("locale", e.target.value)} className={field}>
          {Object.entries({ [form.locale]: form.locale, ...Object.fromEntries(LOCALES) }).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2">
        {t("settings.campaign.market")}
        <input value={form.market} maxLength={2} onChange={(e) => set("market", e.target.value.toUpperCase())} className={`${field} w-16`} />
      </label>
      <h4 className="font-medium">{t("settings.campaign.research")}</h4>
      <label className="flex items-center gap-2">
        {t("settings.campaign.themes")}
        <input type="number" min={5} max={30} value={themes} onChange={(e) => set("themes", Number(e.target.value))} className={field} />
      </label>
      <fieldset className="flex flex-wrap gap-3">
        <legend className="mb-1 text-slate-600">{t("settings.campaign.depth")}</legend>
        {DEPTHS.map((d) => (
          <label key={d} className="flex items-center gap-1">
            <input type="radio" name="research-depth" checked={depth === d} onChange={() => set("depth", d)} />
            {t(`settings.campaign.depths.${d}`)}
          </label>
        ))}
      </fieldset>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={form.autoWiden} onChange={(e) => set("autoWiden", e.target.checked)} />
        {t("settings.campaign.autoWiden")}
      </label>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={form.imageBriefs} onChange={(e) => set("imageBriefs", e.target.checked)} />
        {t("settings.campaign.imageBriefs")}
      </label>
      {estimate !== null && (
        <p role="status" className="font-semibold">
          {t("settings.campaign.estimate", { amount: usd.format(estimate) })}
        </p>
      )}
      <details className="space-y-2">
        <summary className="cursor-pointer">{t("settings.campaign.advanced")}</summary>
        <label className="flex items-center gap-2">
          {t("settings.campaign.maxPerSource")}
          <input type="number" min={1} max={30} value={form.maxPerSource} onChange={(e) => set("maxPerSource", e.target.value)} className={field} />
        </label>
        <label className="flex items-center gap-2">
          {t("settings.campaign.pillars")}
          <input value={form.pillars} onChange={(e) => set("pillars", e.target.value)} className={field} />
        </label>
        <label className="flex items-center gap-2">
          {t("settings.campaign.goal")}
          <input value={form.goal} onChange={(e) => set("goal", e.target.value)} className={field} />
        </label>
        {STAGES.map((stage) => (
          <label key={stage} className="flex items-center gap-2">
            {t("settings.campaign.cta", { stage })}
            <select value={form.cta[stage]} onChange={(e) => set("cta", { ...form.cta, [stage]: e.target.value })} className={field}>
              {INTENSITIES.map((level) => (
                <option key={level} value={level}>
                  {t(`settings.campaign.intensity.${level}`)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </details>
      <button
        type="button"
        disabled={Boolean(saveBlocked)}
        aria-describedby={saveBlocked ? "campaign-save-reason" : undefined}
        onClick={() => {
          sessionStorage.removeItem(draftKey);
          onSave({
            campaign_id: campaign?.id,
            name: campaign?.name ?? "Default Campaign",
            locale: form.locale,
            market: form.market,
            articles_per_week: perWeek,
            schedule_cron: custom && campaign ? campaign.schedule_cron : scheduleToCron({ days, time }),
            monthly_cap_usd: monthlyCap,
            run_cap_usd: runCap,
            config: {
              ...(campaign?.config ?? {}),
              ...(strategy ? { scoring_weights: STRATEGY_PRESETS[strategy] } : {}),
              candidate_themes_count: themes,
              research_depth: depth,
              auto_widen_window: form.autoWiden,
              image_briefs: form.imageBriefs,
              max_per_source: form.maxPerSource === "" ? null : Number(form.maxPerSource),
              pillars: form.pillars.split(",").map((p) => p.trim()).filter(Boolean),
              goal: form.goal,
              cta_intensity_limits: form.cta,
            },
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
