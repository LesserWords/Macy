import { ExternalLink } from "lucide-react";
import type { StudioTab } from "../components/AppShell";
import { useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { IdeaCard } from "../components/Cards";
import { withTransition } from "../lib/motion";

export interface ContentIdeaItem {
  id: string;
  title: string;
  primaryKeyword: string;
  score: number;
  funnelStage: string;
  angle: string;
  summary?: string;
  sourceUrl?: string;
  publishedAt?: string | null;
  verifiedDate?: boolean;
  recommended?: boolean;
  scores?: Record<string, { score: number; evidence: string }>;
  runId?: string;
}

type Decision = "approved" | "rejected";

const BRIEF_OPTIONS = {
  research_depth: ["shallow", "standard", "deep"],
  format_slug: ["blog-short", "blog", "blog-long"],
  funnel_stage: ["tofu", "mofu", "bofu"],
} as const;
export type BriefOptions = { [K in keyof typeof BRIEF_OPTIONS]?: (typeof BRIEF_OPTIONS)[K][number] };
export interface DecisionExtra {
  note?: string;
  briefOptions?: BriefOptions;
}

interface ContentIdeasProps {
  items: ContentIdeaItem[];
  /** A promise that resolves false means the decision failed: the card comes back. */
  onDecide: (id: string, decision: Decision, extra?: DecisionExtra) => void | boolean | Promise<void | boolean>;
  onBulkDecide: (ids: string[], decision: Decision) => void | boolean | Promise<void | boolean>;
  /** Skips the listed ideas of one run that still await a decision. */
  onRejectRest?: (runId: string, ids: string[]) => void | boolean | Promise<void | boolean>;
  /** Set when this member cannot decide ideas: controls stay disabled and show the reason. */
  readOnlyReason?: string;
  onNavigate?: (tab: StudioTab) => void;
}

const CRITERIA = ["novelty", "audience_fit", "brand_fit", "competitor_gap", "trend", "urgency"];
const KEYS: Record<string, Decision | 1 | -1> = { j: 1, k: -1, a: "approved", s: "rejected" };

function IdeaDetails({ item }: { item: ContentIdeaItem }) {
  const { t, i18n } = useTranslation();
  const host = item.sourceUrl ? new URL(item.sourceUrl).hostname.replace(/^www\./, "") : null;
  const date = item.publishedAt ? new Date(item.publishedAt).toLocaleDateString(i18n.language) : null;
  return (
    <>
      {item.summary && <p className="mt-2 text-on-surface-muted">{item.summary}</p>}
      {item.angle && item.angle !== item.title && <p className="mt-1 text-meta italic text-on-surface-muted">{item.angle}</p>}
      {(host || date || item.primaryKeyword || item.funnelStage) && (
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-on-surface-muted">
          {host && (
            <a href={item.sourceUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
              <ExternalLink aria-hidden size={12} />
              {host}
            </a>
          )}
          {date && <span>{item.verifiedDate ? date : t("ideas.dateUnverified", { date })}</span>}
          {item.primaryKeyword && <span>{t("ideas.keyword", { keyword: item.primaryKeyword })}</span>}
          {item.funnelStage && <span>{t("ideas.stage", { stage: item.funnelStage })}</span>}
        </p>
      )}
      <details className="mt-2 text-meta text-on-surface-muted">
        <summary className="cursor-pointer font-semibold">{t("ideas.whyScore")}</summary>
        {item.scores ? (
          <ul aria-label={t("ideas.whyScore")} className="mt-2 space-y-2">
            {CRITERIA.filter((c) => item.scores?.[c]).map((c) => {
              const sub = item.scores![c];
              return (
                <li key={c}>
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="font-semibold text-on-surface">{t(`ideas.criteria.${c}`)}</span>
                    <span>{`${Math.round(sub.score)}/10`}</span>
                  </span>
                  <span className="mt-0.5 block h-1 overflow-hidden rounded-full bg-surface-sunk">
                    <span className="block h-full bg-primary" style={{ width: `${sub.score * 10}%` }} />
                  </span>
                  <span className="mt-0.5 block">{sub.evidence}</span>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="mt-1">{t("ideas.noBreakdown", { score: Math.round(item.score) })}</p>
        )}
      </details>
    </>
  );
}

const field = "rounded-sm border border-rule bg-surface px-2 py-1 text-sm text-on-surface";

interface DecisionOptionsProps {
  id: string;
  onDecide: (id: string, decision: Decision, extra: DecisionExtra) => void;
  disabledReason?: string;
}

/** Approve with brief options, or skip with a note (Gate 1, M18-06). */
function DecisionOptions({ id, onDecide, disabledReason }: DecisionOptionsProps) {
  const { t } = useTranslation();
  const [options, setOptions] = useState<BriefOptions>({});
  const [note, setNote] = useState("");
  const extra = (briefOptions?: BriefOptions): DecisionExtra => ({
    ...(note.trim() && { note: note.trim() }),
    ...(briefOptions && { briefOptions }),
  });
  const blocked = { disabled: disabledReason !== undefined, title: disabledReason };
  return (
    <details className="mt-2 text-meta text-on-surface-muted">
      <summary className="cursor-pointer font-semibold">{t("ideas.options")}</summary>
      <div className="mt-2 grid gap-2">
        {(Object.keys(BRIEF_OPTIONS) as Array<keyof BriefOptions>).map((key) => (
          <label key={key} className="flex items-center justify-between gap-2">
            {t(`ideas.brief.${key}`)}
            <select
              value={options[key] ?? ""}
              onChange={(e) => setOptions((prev) => ({ ...prev, [key]: e.target.value || undefined }))}
              className={field}
            >
              <option value="">{t("ideas.brief.default")}</option>
              {BRIEF_OPTIONS[key].map((value) => (
                <option key={value} value={value}>
                  {t(`ideas.brief.values.${value}`)}
                </option>
              ))}
            </select>
          </label>
        ))}
        <label className="grid gap-1">
          {t("ideas.note")}
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} className={field} />
        </label>
        <span className="flex flex-wrap gap-2">
          <button type="button" {...blocked} onClick={() => onDecide(id, "approved", extra(options))} className="btn btn-primary">
            {t("ideas.approveWithOptions")}
          </button>
          <button type="button" {...blocked} onClick={() => onDecide(id, "rejected", extra())} className="btn">
            {t("ideas.skipWithNote")}
          </button>
        </span>
      </div>
    </details>
  );
}

export function ContentIdeas({ items, onDecide, onBulkDecide, onRejectRest, readOnlyReason, onNavigate }: ContentIdeasProps) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<string[]>([]);
  const [decided, setDecided] = useState<string[]>([]);
  const open = items.filter((i) => !decided.includes(i.id));
  const recommended = open.filter((i) => i.recommended).map((i) => i.id);
  // Ids a failed bulk call left selected may be gone after the reload: only listed cards count.
  const chosen = selected.filter((id) => open.some((i) => i.id === id));
  const restRunId = open[0]?.runId;
  const rest = open.filter((i) => i.runId === restRunId).map((i) => i.id);

  const hide = (ids: string[]) =>
    withTransition(() => {
      setDecided((prev) => [...prev, ...ids]);
      setSelected((prev) => prev.filter((id) => !ids.includes(id)));
    });
  // Hides the cards at once; shows them again if the call resolves false.
  const hideUntilFailed = (ids: string[], call: () => void | boolean | Promise<void | boolean>) => {
    const wasSelected = ids.filter((id) => selected.includes(id));
    hide(ids);
    void Promise.resolve(call()).then((ok) => {
      if (ok !== false) return;
      setDecided((prev) => prev.filter((id) => !ids.includes(id)));
      setSelected((prev) => [...prev, ...wasSelected.filter((id) => !prev.includes(id))]);
    });
  };
  const decide = (id: string, decision: Decision, extra?: DecisionExtra) =>
    hideUntilFailed([id], () => (extra ? onDecide(id, decision, extra) : onDecide(id, decision)));
  const rejectRest = () => {
    if (!restRunId || !onRejectRest || !window.confirm(t("ideas.rejectRestConfirm", { count: rest.length }))) return;
    hideUntilFailed(rest, () => onRejectRest(restRunId, rest));
  };
  const bulk = (ids: string[], decision: Decision) => {
    hideUntilFailed(ids, () => onBulkDecide(ids, decision));
  };
  const toggleSelection = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  // J/K move between cards, A/S decide the focused card. Only the card itself listens, so fields keep their keys.
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const card = e.target as HTMLElement;
    const action = KEYS[e.key.toLowerCase()];
    if (!card.dataset.idea || action === undefined || e.metaKey || e.ctrlKey || e.altKey) return;
    if (typeof action === "string" && readOnlyReason) return;
    e.preventDefault();
    if (typeof action === "string") return decide(card.dataset.idea, action);
    const cards = [...e.currentTarget.querySelectorAll<HTMLElement>("[data-idea]")];
    cards[cards.indexOf(card) + action]?.focus();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-display text-on-surface">{t("ideas.title")}</h2>
          <p className="mt-1 text-on-surface-muted">{t("ideas.subtitle")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {onRejectRest && restRunId && (
            <button
              type="button"
              onClick={rejectRest}
              disabled={readOnlyReason !== undefined}
              title={readOnlyReason}
              className="btn border-strike text-strike"
            >
              {t("ideas.rejectRest", { count: rest.length })}
            </button>
          )}
          {chosen.length > 0 ? (
            <>
              <button type="button" onClick={() => bulk(chosen, "rejected")} disabled={readOnlyReason !== undefined} title={readOnlyReason} className="btn border-strike text-strike">
                {t("ideas.skipSelected", { count: chosen.length })}
              </button>
              <button type="button" onClick={() => bulk(chosen, "approved")} disabled={readOnlyReason !== undefined} title={readOnlyReason} className="btn btn-primary">
                {t("ideas.approveSelected", { count: chosen.length })}
              </button>
            </>
          ) : (
            recommended.length > 0 && (
              <button type="button" onClick={() => bulk(recommended, "approved")} disabled={readOnlyReason !== undefined} title={readOnlyReason} className="btn btn-primary">
                {t("ideas.approveRecommended", { count: recommended.length })}
              </button>
            )
          )}
        </div>
      </div>
      {readOnlyReason && <p className="text-meta text-on-surface-muted">{readOnlyReason}</p>}
      {open.length > 0 && <p className="text-meta text-on-surface-muted">{t("ideas.keysHint")}</p>}

      {open.length === 0 ? (
        <div className="lane max-w-md space-y-3 px-4 py-6 text-on-surface-muted">
          <p>{t("ideas.empty")}</p>
          {onNavigate && (
            <button type="button" onClick={() => onNavigate("runs")} className="btn w-fit">
              {t("ideas.goToRuns")}
            </button>
          )}
        </div>
      ) : (
        <div onKeyDown={onKeyDown} className="grid items-start gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {open.map((item) => (
            <IdeaCard
              key={item.id}
              item={item}
              focusable
              onDecide={decide}
              selected={selected.includes(item.id)}
              onSelect={() => toggleSelection(item.id)}
              disabledReason={readOnlyReason}
            >
              <IdeaDetails item={item} />
              <DecisionOptions id={item.id} onDecide={decide} disabledReason={readOnlyReason} />
            </IdeaCard>
          ))}
        </div>
      )}
    </div>
  );
}
