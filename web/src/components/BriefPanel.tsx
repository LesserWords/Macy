import { useEffect, useId, useState } from "react";
import { blockedKey } from "../lib/status";
import { useTranslation } from "react-i18next";

export type BriefKind = "regenerate_brief" | "revise_brief";
export type BriefDepth = "shallow" | "standard" | "deep";
const DEPTHS: BriefDepth[] = ["shallow", "standard", "deep"];

export interface BriefKeyword {
  keyword: string;
  search_volume: number;
  is_estimate: boolean;
  source?: string | null;
}
export interface BriefData {
  brief: { id: string; version: number; payload: Record<string, unknown>; keywords?: BriefKeyword[] };
  versions: { id: string; version: number }[];
  draft_id: string | null;
  /** The installed formats; filled only when the stored format of the brief is unknown (#329). */
  format_choices?: string[];
}
export interface BriefPreview {
  estimate: { status: "estimated" | "unknown" | "not_tracked"; cost_usd: string | null; calls: number };
  budget: { monthly_cap_usd: string; monthly_spend_usd: string; monthly_remaining_usd: string };
}
export interface BriefActionInput {
  kind: BriefKind;
  instructions?: string;
  research_depth?: BriefDepth;
  format_slug?: string;
}
export type BriefRunInput = BriefActionInput & { confirm_unknown_cost: boolean };

export interface BriefPanelProps {
  data: BriefData;
  /** Set when this member may read but not change the brief. */
  readOnlyReason?: string;
  onPreview: (action: BriefActionInput) => Promise<BriefPreview>;
  /** Creates the new version; the parent reloads the brief. A rejection keeps the preview open. */
  onRun: (action: BriefRunInput) => Promise<void>;
  onWritePreview: () => Promise<BriefPreview>;
  onWrite: (confirmUnknownCost: boolean) => Promise<void>;
  notice?: string;
  /** Id of the element that says why Run and Write are blocked (unsaved text in the Studio). */
  blockedBy?: string;
}

type Pending = { action: BriefActionInput | "write"; preview: BriefPreview };

const field = "mt-1 w-full rounded-sm border border-rule bg-surface px-2 py-1 text-sm text-on-surface";
const SOURCES = ["gsc", "autocomplete", "dataforseo"];
const text = (v: unknown) => (typeof v === "string" ? v : "");

export function BriefPanel({ data, readOnlyReason, onPreview, onRun, onWritePreview, onWrite, notice, blockedBy }: BriefPanelProps) {
  const { t, i18n } = useTranslation();
  const ids = useId();
  const usd = new Intl.NumberFormat(i18n.language, { style: "currency", currency: "USD" });
  const [depth, setDepth] = useState<BriefDepth | "">("");
  const [notes, setNotes] = useState("");
  const [format, setFormat] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const payload = data.brief.payload;
  const outline = Array.isArray(payload.outline) ? (payload.outline as unknown[]).map(String) : [];
  const keywords = data.brief.keywords ?? [];
  const count = new Intl.NumberFormat(i18n.language);
  const sourceOf = (k: BriefKeyword) => (k.source && SOURCES.includes(k.source) ? k.source : "unknown");
  const valueOf = (k: BriefKeyword) =>
    t(k.is_estimate ? "brief.keywords.estimate" : k.source === "gsc" ? "brief.keywords.impressions" : "brief.keywords.volume", {
      value: count.format(k.search_volume),
    });
  const total = Math.max(data.versions.length, data.brief.version);
  const trimmed = notes.trim();
  const reasonId = `${ids}-reason`;
  const notesReasonId = `${ids}-notes`;
  const formatReasonId = `${ids}-format`;
  const choices = data.format_choices ?? [];
  // Writing and revising reuse the stored format, so only a regeneration can replace it (#329).
  const unknownFormat = choices.length > 0 ? formatReasonId : undefined;

  // A new version replaces what the preview was made for.
  useEffect(() => {
    setPending(null);
    setConfirmed(false);
    setError(null);
  }, [data.brief.id]);

  const ask = async (action: BriefActionInput | "write") => {
    setBusy(true);
    setError(null);
    setConfirmed(false);
    try {
      const preview = action === "write" ? await onWritePreview() : await onPreview(action);
      setPending({ action, preview });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  const run = async () => {
    if (!pending) return;
    setBusy(true);
    setError(null);
    try {
      if (pending.action === "write") await onWrite(confirmed);
      else await onRun({ ...pending.action, confirm_unknown_cost: confirmed });
      setPending(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  /** A preview is made for one format and depth, so another choice needs a new one (#329). */
  const dropPreview = () => {
    setPending(null);
    setConfirmed(false);
  };
  const costLine = (p: BriefPreview) =>
    p.estimate.status === "estimated" && p.estimate.cost_usd !== null
      ? t("brief.estimate.estimated", { cost: usd.format(Number(p.estimate.cost_usd)), count: p.estimate.calls })
      : t(`brief.estimate.${p.estimate.status}`);
  /** `own` is the id of the text that says why this action is off. */
  const blocked = (own?: string) => ({
    disabled: busy || readOnlyReason !== undefined || own !== undefined || blockedBy !== undefined,
    title: blockedBy ? t(blockedKey(blockedBy)) : undefined,
    "aria-describedby": [readOnlyReason && reasonId, own, blockedBy].filter(Boolean).join(" ") || undefined,
  });
  const unconfirmed = pending !== null && pending.preview.estimate.status !== "estimated" && !confirmed;
  const writing = pending?.action === "write";

  return (
    <section aria-labelledby={`${ids}-title`} className="space-y-3 text-sm">
      <header>
        <h3 id={`${ids}-title`} className="text-label font-semibold">
          {t("brief.title")}
        </h3>
        <p className="text-meta text-on-surface-muted">{t("brief.version", { version: data.brief.version, total })}</p>
      </header>
      {readOnlyReason && (
        <p id={reasonId} className="text-meta text-on-surface-muted">
          {readOnlyReason}
        </p>
      )}
      <dl className="space-y-1">
        {(["topic", "angle", "target_audience", "primary_keyword", "cta_goal"] as const).map(
          (key) =>
            text(payload[key]) && (
              <div key={key}>
                <dt className="text-meta text-on-surface-muted">{t(`brief.fields.${key}`)}</dt>
                <dd>{text(payload[key])}</dd>
              </div>
            ),
        )}
        {text(payload.research_depth) && (
          <div>
            <dt className="text-meta text-on-surface-muted">{t("brief.fields.research_depth")}</dt>
            <dd>{t(`ideas.brief.values.${text(payload.research_depth)}`, { defaultValue: text(payload.research_depth) })}</dd>
          </div>
        )}
      </dl>
      {outline.length > 0 && (
        <div>
          <p className="text-meta text-on-surface-muted">{t("brief.fields.outline")}</p>
          <ol className="list-decimal pl-5">
            {outline.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ol>
        </div>
      )}
      {keywords.length > 0 && (
        <table className="w-full text-left">
          <caption className="text-meta text-on-surface-muted text-left">{t("brief.keywords.title")}</caption>
          <thead>
            <tr className="text-meta text-on-surface-muted">
              <th scope="col">{t("brief.keywords.keyword")}</th>
              <th scope="col">{t("brief.keywords.source")}</th>
              <th scope="col">{t("brief.keywords.value")}</th>
            </tr>
          </thead>
          <tbody>
            {keywords.map((k) => (
              <tr key={k.keyword}>
                <td>{k.keyword}</td>
                <td>{t(`brief.keywords.sources.${sourceOf(k)}`)}</td>
                <td>{valueOf(k)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div className="space-y-2 border-t border-rule pt-3">
        {unknownFormat && (
          <>
            <p id={formatReasonId} className="text-strike">
              {t("brief.formatUnknown", { format: text(payload.format) })}
            </p>
            <label className="block">
              {t("brief.format")}
              <select
                value={format}
                onChange={(e) => {
                  setFormat(e.target.value);
                  dropPreview();
                }}
                className={field}
                disabled={busy || readOnlyReason !== undefined}
                aria-describedby={readOnlyReason ? reasonId : formatReasonId}
              >
                <option value="">{t("brief.chooseFormat")}</option>
                {choices.map((slug) => (
                  <option key={slug} value={slug}>
                    {t(`ideas.brief.values.${slug}`, { defaultValue: slug })}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <label className="block">
          {t("brief.depth")}
          <select
            value={depth}
            onChange={(e) => {
              setDepth(e.target.value as BriefDepth | "");
              dropPreview();
            }}
            className={field}
            disabled={busy || readOnlyReason !== undefined}
            aria-describedby={readOnlyReason ? reasonId : undefined}
          >
            <option value="">{t("ideas.brief.default")}</option>
            {DEPTHS.map((d) => (
              <option key={d} value={d}>
                {t(`ideas.brief.values.${d}`)}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="btn"
          {...blocked(format ? undefined : unknownFormat)}
          onClick={() =>
            void ask({
              kind: "regenerate_brief",
              ...(depth && { research_depth: depth }),
              ...(unknownFormat && { format_slug: format }),
            })
          }
        >
          {t("brief.regenerate")}
        </button>
      </div>

      <div className="space-y-2">
        <label className="block">
          {t("brief.notes")}
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={3}
            className={field}
            disabled={readOnlyReason !== undefined}
            aria-describedby={readOnlyReason ? reasonId : undefined}
          />
        </label>
        {!trimmed && !unknownFormat && (
          <p id={notesReasonId} className="text-meta text-on-surface-muted">
            {t("brief.needNotes")}
          </p>
        )}
        <button
          type="button"
          className="btn"
          {...blocked(unknownFormat ?? (trimmed ? undefined : notesReasonId))}
          onClick={() => void ask({ kind: "revise_brief", instructions: trimmed })}
        >
          {t("brief.revise")}
        </button>
      </div>

      <div className="border-t border-rule pt-3">
        <button type="button" className="btn btn-primary" {...blocked(unknownFormat)} onClick={() => void ask("write")}>
          {t("brief.write")}
        </button>
      </div>

      {pending && (
        <div className="space-y-2 rounded-sm border border-rule p-3" role="group" aria-label={t("brief.previewTitle")}>
          <p>{costLine(pending.preview)}</p>
          <p className="text-meta text-on-surface-muted">
            {writing ? t("brief.writeScope") : t("brief.searchNotIncluded")}
          </p>
          <p className="text-meta text-on-surface-muted">
            {t("brief.budgetLeft", { amount: usd.format(Number(pending.preview.budget.monthly_remaining_usd)) })}
          </p>
          {pending.preview.estimate.status !== "estimated" && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
              {t("brief.confirmUnknown")}
            </label>
          )}
          <span className="flex gap-2">
            <button type="button" className="btn btn-primary" disabled={busy || unconfirmed || blockedBy !== undefined} title={blockedBy ? t(blockedKey(blockedBy)) : undefined} aria-describedby={blockedBy} onClick={() => void run()}>
              {writing ? t("brief.writeNow") : t("brief.createVersion")}
            </button>
            <button type="button" className="btn" disabled={busy} onClick={() => setPending(null)}>
              {t("brief.cancel")}
            </button>
          </span>
        </div>
      )}
      {(error ?? notice) && (
        <p role="alert" className="text-strike">
          {error ?? notice}
        </p>
      )}
    </section>
  );
}

export interface BriefTabApi {
  load: () => Promise<BriefData>;
  preview: (briefId: string, action: BriefActionInput) => Promise<BriefPreview>;
  run: (briefId: string, action: BriefRunInput) => Promise<void>;
  writePreview: (briefId: string) => Promise<BriefPreview>;
  write: (briefId: string, confirmUnknownCost: boolean) => Promise<void>;
  /** A draft was written but is not on screen: where it is, so nobody pays for it again (#352). */
  notice?: string;
}

/** Loads the idea's latest brief for the panel and reloads it after a new version. */
export function BriefTab({ api, readOnlyReason, blockedBy }: { api: BriefTabApi; readOnlyReason?: string; blockedBy?: string }) {
  const { t } = useTranslation();
  const [data, setData] = useState<BriefData | null>(null);
  const [failed, setFailed] = useState(false);
  const load = () =>
    api
      .load()
      .then((d) => {
        setData(d);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one load per mount
  }, []);
  if (failed) return <p role="alert">{t("brief.loadFailed")}</p>;
  if (!data) return <p aria-busy="true">{t("brief.loading")}</p>;
  const id = data.brief.id;
  return (
    <BriefPanel
      data={data}
      readOnlyReason={readOnlyReason}
      blockedBy={blockedBy}
      onPreview={(a) => api.preview(id, a)}
      onRun={async (a) => {
        await api.run(id, a);
        await load();
      }}
      onWritePreview={() => api.writePreview(id)}
      onWrite={(c) => api.write(id, c)}
      notice={api.notice}
    />
  );
}
