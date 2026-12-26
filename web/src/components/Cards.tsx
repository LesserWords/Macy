import { Check, X } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { cardName } from "../lib/motion";
import { draftMark, scoreMark } from "../lib/status";
import type { ContentIdeaItem } from "../pages/ContentIdeas";
import type { DraftQueueItem } from "../pages/DraftQueue";

const MATCH_KEY = { sourced: "ideas.highMatch", query: "ideas.mediumMatch", strike: "ideas.lowMatch", work: "" };

interface IdeaCardProps {
  item: ContentIdeaItem;
  onDecide: (id: string, decision: "approved" | "rejected") => void;
  selected?: boolean;
  onSelect?: () => void;
  /** Makes the card a keyboard stop for J/K/A/S triage (Content Ideas). */
  focusable?: boolean;
  /** Disables Approve and Skip and shows why (the role cannot decide). */
  disabledReason?: string;
  /** Element that shows `disabledReason` on screen. */
  reasonId?: string;
  children?: ReactNode;
}

/** Topic card: spine height is the match score, so strong ideas stand out before reading. */
export function IdeaCard({ item, onDecide, selected, onSelect, focusable, disabledReason, reasonId, children }: IdeaCardProps) {
  const { t } = useTranslation();
  const mark = scoreMark(item.score);
  const style = { ...cardName("idea", item.id), "--fill": Math.min(1, item.score / 100) } as CSSProperties;
  return (
    <article
      aria-label={item.title}
      data-idea={item.id}
      tabIndex={focusable ? 0 : undefined}
      className={`card mark-${mark}`}
      style={style}
    >
      <div className="flex items-start gap-2">
        {onSelect && (
          <input
            type="checkbox"
            aria-label={t("ideas.select", { title: item.title })}
            checked={selected}
            onChange={onSelect}
            className="mt-1 h-4 w-4 accent-[var(--color-primary)]"
          />
        )}
        <h3 className="card-title min-w-0 flex-1">{item.title}</h3>
      </div>
      <div className="mt-1.5 flex items-center gap-2 text-meta text-on-surface-muted">
        <span className={`chip mark-${mark} shrink-0`}>{t(MATCH_KEY[mark])}</span>
        <span className="-mr-1 ml-auto flex shrink-0 gap-0.5">
          <button
            type="button"
            aria-label={t("ideas.approve")}
            title={disabledReason ?? t("ideas.approve")}
            disabled={disabledReason !== undefined}
            aria-describedby={disabledReason ? reasonId : undefined}
            onClick={() => onDecide(item.id, "approved")}
            className="icon-btn mark-sourced disabled:opacity-40"
          >
            <Check size={16} strokeWidth={2.5} />
          </button>
          <button
            type="button"
            aria-label={t("ideas.skip")}
            title={disabledReason ?? t("ideas.skip")}
            disabled={disabledReason !== undefined}
            aria-describedby={disabledReason ? reasonId : undefined}
            onClick={() => onDecide(item.id, "rejected")}
            className="icon-btn mark-strike disabled:opacity-40"
          >
            <X size={16} strokeWidth={2.5} />
          </button>
        </span>
      </div>
      {children}
    </article>
  );
}

/** Draft card: the whole card opens the draft; spine colour is its stage. */
export function DraftCard({ item, onOpen }: { item: DraftQueueItem; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  const mark = draftMark(item.status);
  return (
    <button type="button" onClick={() => onOpen(item.id)} className={`card mark-${mark}`} style={cardName("draft", item.id)}>
      <span className="card-title">{item.title}</span>
      <span className={`chip mark-${mark} mt-1.5`}>{t(`studio.status.${item.status}`, { defaultValue: item.status })}</span>
    </button>
  );
}
