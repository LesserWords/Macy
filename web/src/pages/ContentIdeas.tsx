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
}

type Decision = "approved" | "rejected";

interface ContentIdeasProps {
  items: ContentIdeaItem[];
  onDecide: (id: string, decision: Decision) => void;
  onBulkDecide: (ids: string[], decision: Decision) => void;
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

export function ContentIdeas({ items, onDecide, onBulkDecide, onNavigate }: ContentIdeasProps) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<string[]>([]);
  const [decided, setDecided] = useState<string[]>([]);
  const open = items.filter((i) => !decided.includes(i.id));
  const recommended = open.filter((i) => i.recommended).map((i) => i.id);

  const hide = (ids: string[]) =>
    withTransition(() => {
      setDecided((prev) => [...prev, ...ids]);
      setSelected((prev) => prev.filter((id) => !ids.includes(id)));
    });
  const decide = (id: string, decision: Decision) => {
    hide([id]);
    onDecide(id, decision);
  };
  const bulk = (ids: string[], decision: Decision) => {
    onBulkDecide(ids, decision);
    hide(ids);
  };
  const toggleSelection = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  // J/K move between cards, A/S decide the focused card. Only the card itself listens, so fields keep their keys.
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const card = e.target as HTMLElement;
    const action = KEYS[e.key.toLowerCase()];
    if (!card.dataset.idea || action === undefined || e.metaKey || e.ctrlKey || e.altKey) return;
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
          {selected.length > 0 ? (
            <>
              <button type="button" onClick={() => bulk(selected, "rejected")} className="btn border-strike text-strike">
                {t("ideas.skipSelected", { count: selected.length })}
              </button>
              <button type="button" onClick={() => bulk(selected, "approved")} className="btn btn-primary">
                {t("ideas.approveSelected", { count: selected.length })}
              </button>
            </>
          ) : (
            recommended.length > 0 && (
              <button type="button" onClick={() => bulk(recommended, "approved")} className="btn btn-primary">
                {t("ideas.approveRecommended", { count: recommended.length })}
              </button>
            )
          )}
        </div>
      </div>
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
            >
              <IdeaDetails item={item} />
            </IdeaCard>
          ))}
        </div>
      )}
    </div>
  );
}
