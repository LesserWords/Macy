import { CircleCheck, CircleDashed } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { StudioTab } from "../components/AppShell";
import { DraftCard, IdeaCard } from "../components/Cards";
import { withTransition } from "../lib/motion";
import { DRAFT_LANE, LANE_MARK, type Lane } from "../lib/status";
import type { ContentIdeaItem } from "./ContentIdeas";
import type { DraftQueueItem } from "./DraftQueue";

interface HomeProps {
  pendingIdeasCount: number;
  pendingDraftsCount: number;
  monthlySpentUsd: number;
  monthlyCapUsd: number;
  onNavigate: (tab: StudioTab) => void;
  ideas?: ContentIdeaItem[];
  drafts?: DraftQueueItem[];
  /** Drafts of each card status, also those not loaded. */
  counts?: Record<string, number>;
  showIdeas?: boolean;
  /** A promise that resolves false means the decision failed: the card comes back. */
  onDecideIdea?: (id: string, decision: "approved" | "rejected") => void | boolean | Promise<void | boolean>;
  onOpenDraft?: (id: string) => void;
  canStartRun?: boolean;
  onStartRun?: () => void;
  readiness?: Readiness;
  onOpenSettings?: (panel: string) => void;
  /** Set when this member may not decide ideas: Approve and Skip stay disabled and show it. */
  ideasReadOnlyReason?: string;
  /** Set while the ideas or drafts are not loaded: their lanes say it instead of being empty. */
  unloaded?: { ideas?: string; drafts?: string };
}

/** A value is undefined until it has loaded: the list never reads that as "not done". */
export interface Readiness {
  sources?: number;
  brand?: boolean;
  appsVerified: number;
  appsTotal?: number;
  runCapUsd?: number | null;
  published?: number;
  /** Panel → message, for a value that did not load. */
  failed?: Record<string, string | undefined>;
  onRetry?: () => void;
  /** Set while the retry runs: what to say meanwhile. */
  busy?: string;
}

/** Sources → brand voice → apps → published posts → run, so nobody starts a run blind (M18-03 R2, M18-06 S13). */
function ReadinessList({ readiness: r, onOpenSettings, onStartRun }: { readiness: Readiness; onOpenSettings?: (panel: string) => void; onStartRun: () => void }) {
  const { t } = useTranslation();
  const steps = [
    { panel: "sources", done: r.sources === undefined ? undefined : r.sources > 0, label: r.sources ? t("desk.ready.sourcesDone", { count: r.sources }) : t("desk.ready.sources") },
    { panel: "brand", done: r.brand, label: r.brand ? t("desk.ready.brandDone") : t("desk.ready.brand") },
    { panel: "apps", done: r.appsTotal === undefined ? undefined : r.appsTotal > 0 && r.appsVerified === r.appsTotal, label: t("apps.verified", { ok: r.appsVerified, count: r.appsTotal }) },
    { panel: "posts", done: r.published === undefined ? undefined : r.published > 0, label: r.published ? t("desk.ready.postsDone", { count: r.published }) : t("desk.ready.posts") },
  ];
  const capFailed = r.runCapUsd === undefined ? r.failed?.campaign : undefined;
  const anyFailed = Boolean(capFailed) || steps.some(({ panel, done }) => done === undefined && r.failed?.[panel]);
  const retry = useRef<HTMLButtonElement>(null);
  const held = useRef(false);
  // Read before the commit removes the button: afterwards the focus is already lost.
  if (!anyFailed && retry.current && document.activeElement === retry.current) held.current = true;
  useEffect(() => {
    if (anyFailed || !held.current) return;
    held.current = false;
    const heading = document.getElementById("first-run");
    if (!heading || document.activeElement !== document.body) return;
    heading.tabIndex = -1;
    heading.focus();
  }, [anyFailed]);
  return (
    <ol aria-label={t("desk.ready.title")} className="mt-3 space-y-2">
      {steps.map(({ panel, done, label }) => {
        const Icon = done ? CircleCheck : CircleDashed;
        const failed = done === undefined ? r.failed?.[panel] : undefined;
        return (
          <li key={panel} className="flex items-center gap-2">
            <Icon aria-hidden size={16} className={done ? "text-sourced" : "text-query"} />
            {done === undefined ? (
              <span role={failed ? "alert" : undefined} className={failed ? "text-strike" : "text-on-surface-muted"}>
                {failed ?? t("desk.ready.loading")}
              </span>
            ) : onOpenSettings ? (
              <button type="button" onClick={() => onOpenSettings(panel)} className="text-left font-semibold text-primary hover:underline">
                {label}
              </button>
            ) : (
              <span className="font-semibold">{label}</span>
            )}
            {done !== undefined && (
              <span className={`text-meta ${done ? "text-sourced" : "text-query"}`}>{done ? t("desk.ready.done") : t("desk.ready.todo")}</span>
            )}
          </li>
        );
      })}
      {anyFailed && (
        <li className="flex flex-wrap items-center gap-3">
          <button
            ref={retry}
            type="button"
            aria-disabled={r.busy ? true : undefined}
            onClick={() => {
              if (!r.busy) r.onRetry?.();
            }}
            className="btn"
          >
            {t("nav.retry")}
          </button>
          {r.busy && (
            <span role="status" className="text-on-surface-muted">
              {r.busy}
            </span>
          )}
        </li>
      )}
      <li className="flex flex-wrap items-center gap-3 pt-1">
        <button type="button" onClick={onStartRun} className="btn btn-primary">
          {t("runs.runNow")}
        </button>
        {capFailed && (
          <span role="alert" className="text-meta text-strike">
            {capFailed}
          </span>
        )}
        {typeof r.runCapUsd === "number" ? (
          <span className="text-meta text-on-surface-muted">{t("desk.ready.runCap", { cap: r.runCapUsd.toFixed(2) })}</span>
        ) : (
          r.runCapUsd === null &&
          onOpenSettings && (
            <button type="button" onClick={() => onOpenSettings("campaign")} className="text-meta font-semibold text-primary hover:underline">
              {t("desk.ready.setCap")}
            </button>
          )
        )}
      </li>
    </ol>
  );
}

const LANES: Lane[] = ["ideas", "writing", "review", "ready", "published"];
const PER_LANE = 5;

function LaneColumn({ lane, index, count, missing, more, children }: { lane: Lane; index: number; count: number; missing?: string; more: ReactNode; children: ReactNode }) {
  const { t } = useTranslation();
  const id = `lane-${lane}`;
  return (
    <section aria-labelledby={id} className="lane settle" style={{ "--i": index } as CSSProperties}>
      <header id={id} className="flex items-baseline justify-between px-1.5 pb-1">
        <span className="text-label text-on-surface">{t(`desk.lanes.${lane}`)}</span>
        <span className={`count ${count > 0 && LANE_MARK[lane] === "query" ? "text-query" : "text-on-surface-muted"}`}>{missing ? "–" : count}</span>
      </header>
      {missing || count === 0 ? <p className="px-1.5 py-3 text-meta text-on-surface-muted">{missing ?? t(`desk.empty.${lane}`)}</p> : children}
      {more}
    </section>
  );
}

function Budget({ spent, cap }: { spent: number; cap: number }) {
  const { t } = useTranslation();
  const pct = cap > 0 ? Math.min(100, Math.round((spent / cap) * 100)) : 0;
  const tone = pct >= 100 ? "bg-strike" : pct >= 80 ? "bg-query" : "bg-primary";
  return (
    <div className="w-full sm:w-80">
      <div className="flex items-baseline justify-between gap-3 text-meta">
        <span className="font-semibold text-on-surface">{t("home.monthlyBudget")}</span>
        <span className="text-on-surface-muted">{t("home.spentOf", { spent: spent.toFixed(2), cap: cap.toFixed(2) })}</span>
      </div>
      <div role="meter" aria-label={t("home.monthlyBudget")} aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-sunk">
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/** The Desk: the whole editorial pipeline as lanes, readable at a glance. */
export function Home({
  pendingIdeasCount,
  pendingDraftsCount,
  monthlySpentUsd,
  monthlyCapUsd,
  onNavigate,
  ideas = [],
  drafts = [],
  counts = {},
  showIdeas = true,
  onDecideIdea,
  onOpenDraft,
  canStartRun = false,
  onStartRun,
  readiness,
  onOpenSettings,
  ideasReadOnlyReason,
  unloaded = {},
}: HomeProps) {
  const { t } = useTranslation();
  const [decided, setDecided] = useState<string[]>([]);
  const openIdeas = ideas.filter((i) => !decided.includes(i.id));
  const byLane = (lane: Lane) => drafts.filter((d) => DRAFT_LANE[d.status] === lane);
  const lanes = LANES.filter((l) => showIdeas || l !== "ideas");

  const decide = (id: string, decision: "approved" | "rejected") => {
    withTransition(() => setDecided((prev) => [...prev, id]));
    void Promise.resolve(onDecideIdea?.(id, decision)).then((ok) => {
      if (ok === false) setDecided((prev) => prev.filter((x) => x !== id));
    });
  };

  const moreButton = (hidden: number, tab: StudioTab) =>
    hidden > 0 && (
      <button type="button" onClick={() => onNavigate(tab)} className="rounded-md px-1.5 py-1 text-left text-meta font-semibold text-primary hover:underline">
        {t("desk.more", { count: hidden })}
      </button>
    );

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-display text-on-surface">{t("home.welcome")}</h2>
          <p className="mt-1 text-on-surface-muted">
            {t("desk.summary", { ideas: pendingIdeasCount, drafts: pendingDraftsCount })}
          </p>
        </div>
        <Budget spent={monthlySpentUsd} cap={monthlyCapUsd} />
      </header>

      {ideas.length === 0 && drafts.length === 0 && !unloaded.ideas && !unloaded.drafts && (
        <section aria-labelledby="first-run" className="card mark-work max-w-xl p-5">
          <h3 id="first-run" className="text-headline font-semibold text-on-surface">
            {t("desk.firstRun.title")}
          </h3>
          <p className="mt-1 text-on-surface-muted">{t("desk.firstRun.text")}</p>
          {canStartRun && onStartRun && readiness ? (
            <ReadinessList readiness={readiness} onOpenSettings={onOpenSettings} onStartRun={onStartRun} />
          ) : (
            canStartRun &&
            onStartRun && (
              <button type="button" onClick={onStartRun} className="btn btn-primary mt-3">
                {t("runs.runNow")}
              </button>
            )
          )}
        </section>
      )}

      <div className="-mx-1 grid snap-x auto-cols-[minmax(15rem,1fr)] grid-flow-col gap-3 overflow-x-auto px-1 pb-2">
        {lanes.map((lane, i) => {
          if (lane === "ideas") {
            return (
              <LaneColumn key={lane} lane={lane} index={i} count={openIdeas.length} missing={unloaded.ideas} more={moreButton(openIdeas.length - PER_LANE, "ideas")}>
                {ideasReadOnlyReason && (
                  <p id="ideas-read-only" className="text-meta text-on-surface-muted">
                    {ideasReadOnlyReason}
                  </p>
                )}
                {openIdeas.slice(0, PER_LANE).map((item) => (
                  <IdeaCard key={item.id} item={item} onDecide={decide} disabledReason={ideasReadOnlyReason} reasonId="ideas-read-only" />
                ))}
              </LaneColumn>
            );
          }
          const items = byLane(lane);
          const total = Object.entries(counts).reduce((sum, [status, n]) => (DRAFT_LANE[status] === lane ? sum + n : sum), 0);
          const count = Math.max(total, items.length);
          return (
            <LaneColumn key={lane} lane={lane} index={i} count={count} missing={unloaded.drafts} more={moreButton(count - PER_LANE, "drafts")}>
              {items.slice(0, PER_LANE).map((item) => (
                <DraftCard key={item.id} item={item} onOpen={(id) => onOpenDraft?.(id)} />
              ))}
            </LaneColumn>
          );
        })}
      </div>
    </div>
  );
}
