import { CircleAlert, CircleCheck, Pencil, BookOpen } from "lucide-react";
import { useEffect, useRef, useState, type MouseEvent, type ReactNode, type RefObject } from "react";
import { useTranslation } from "react-i18next";
import { BriefTab, type BriefTabApi } from "../components/BriefPanel";
import { findingAnchor, locateAnchor, selectionPassage, type Anchor } from "../lib/anchors";
import { ApiError } from "../lib/api";
import { parseDocument } from "../lib/mdparse";
import { Markdown, readingMinutes, type PassageMark } from "../lib/markdown";
import { cardName, withTransition } from "../lib/motion";
import { draftMark, scoreMark, blockedKey } from "../lib/status";
import { ImageSlotCard, slotDirty, type ImageSlot, type SlotChanges, type SlotEdits } from "../components/ImageSlots";
import { ProposalsInbox, type AiProposal } from "../components/ProposalsInbox";
import {
  SendToAI,
  type AiAcceptMeta,
  type AiActionInput,
  type AiField,
  type AiPreview,
  type AiRunInput,
  type AiRunResult,
  type FindingRef,
  type PassageRef,
  type SlotAcceptMeta,
} from "../components/SendToAI";

type EditableField = "title" | "meta_description" | "body_md";
type PublishMode = "draft" | "live" | undefined;

export type StudioFinding = { criterion: string; severity: string; detail: string; responsible_module?: string; quote?: string | null };

export interface StudioDraft {
  draft: {
    id: string;
    revision: number;
    status: string;
    slug: string;
    decision_note?: string | null;
    image_slots?: ImageSlot[];
  } & Record<
    EditableField,
    string
  >;
  claims: Array<{ idx: number; text: string; document_title: string | null; document_url: string | null }>;
  checklist: {
    verdict: string | null;
    score: number | null;
    checks: Record<string, { passed: boolean }>;
    findings: StudioFinding[];
  };
  review?: { verdict: string; human_input_notes: string[]; findings?: StudioFinding[] } | null;
  publication: Record<string, unknown> | null;
  /** Every publication row of the draft; `mode` is `draft` or `live`. */
  publications?: Array<{ mode?: string | null; status: string; destination: string; published_at: string | null; url: string | null }>;
  has_publisher: boolean;
  /** The brief this draft was written from (M18-06 S9). */
  brief?: { id: string; opportunity_id: string };
  has_llm_local?: boolean;
  /** US$ strings: the run that wrote the draft, and later costs tagged to this draft. */
  cost?: { run_usd: string; draft_usd: string };
}

export interface VerifyPreview {
  claims_count: number;
  estimate_usd: string | null;
  cost_tracked: boolean;
}

export interface VerifyResult {
  results: Array<{ claim: string; verdict: string }>;
}

interface DraftStudioProps {
  data: StudioDraft;
  error: ApiError | null;
  /** Resolves false when the save failed. */
  onSave: (changes: Partial<Record<EditableField, string>>) => Promise<boolean> | void;
  /** `true` runs only the free deterministic checks (Quick check). */
  onCheck: (deterministicOnly: boolean) => void;
  onApprove: () => void;
  onPublish: (mode: PublishMode) => void;
  /** Drafts still waiting for review after this one. */
  nextCount?: number;
  onApproveNext?: () => void;
  onDecline?: (note: string) => void;
  onPreviewVerify?: () => Promise<VerifyPreview>;
  onVerify?: () => Promise<VerifyResult>;
  /** Send to AI: preview the prompt (no spend), and save an accepted answer as an edit. */
  onAiPreview?: (action: AiActionInput) => Promise<AiPreview>;
  onAiAccept?: (changes: Partial<Record<AiField, string>>, meta?: AiAcceptMeta) => Promise<boolean>;
  onAiRun?: (action: AiRunInput) => Promise<AiRunResult>;
  /** Send to AI on an image slot: save the accepted prompt through the slot route (#211). */
  onAiSlotAccept?: (slotId: string, prompt: string, meta: SlotAcceptMeta) => Promise<boolean>;
  /** Brief panel: shown as a tab when set. */
  briefApi?: BriefTabApi;
  /** Stored open-chat proposals with their accept and discard handlers (S15). */
  proposals?: AiProposal[];
  onProposalAccept?: (id: string, confirmStale: boolean) => void;
  onProposalDiscard?: (id: string) => void;
  /** Deliver an image or edit a slot's text (PUT image-slots); true once saved. */
  onSlotSave?: (slotId: string, changes: SlotChanges) => Promise<boolean> | void;
  /** Set when this member cannot change the draft: Gate 2 controls stay disabled and show it. */
  readOnlyReason?: string;
  /** Set when this member may edit but not decide: Approve, Decline and Publish stay disabled and show it. */
  decideReadOnlyReason?: string;
  /** Reports whether the text has unsaved changes, so App can ask before the person leaves. */
  onUnsavedChange?: (unsaved: boolean) => void;
  /** A request that reloads this draft is pending: the text fields stay read-only. */
  busy?: boolean;
  /** Unsaved image slot text, kept by the parent across a remount of this draft. */
  initialSlotEdits?: SlotEdits;
  onSlotEdits?: (edits: SlotEdits) => void;
}

const UNSAVED_ID = "studio-unsaved";
const WORKING_ID = "studio-working";
const READ_ONLY_ID = "studio-read-only";
const DECIDE_ID = "studio-decide-read-only";
/** The statuses the server lets a person edit (`EDITABLE_DRAFT_STATUSES`). */
const EDITABLE = ["draft", "pass", "revision", "reject"];
// Save remounts the studio when the status changes: the new one takes the focus back.
let refocusDraft: string | null = null;
type InspectorTab = "findings" | "facts" | "quality" | "images" | "brief";
const FIELDS: EditableField[] = ["title", "meta_description", "body_md"];
// The Studio string of these names the repair itself, so the server's English hint stays out.
const OWN_REPAIR = ["BRIEF_FORMAT_UNKNOWN", "BRIEF_FORMAT_REPAIRED"];
const KNOWN_ERRORS = ["BUDGET_CAP_EXCEEDED", "PERMISSION_DENIED", "NOT_FOUND", "DRAFT_CHANGED", ...OWN_REPAIR];
const humanize = (key: string) => key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const SCORE_TEXT = { sourced: "text-sourced", query: "text-query", strike: "text-strike", work: "text-primary" };
const field = "mt-1 w-full rounded-sm border border-rule bg-surface px-3 py-2 text-body text-on-surface";
// Findings are lettered (A … Z, AA, AB, …) so they never read as the numbered sources.
const letter = (i: number): string => (i >= 26 ? letter(Math.floor(i / 26) - 1) : "") + String.fromCharCode(65 + (i % 26));

/** Quality findings, then review findings the quality report does not already hold. */
function studioFindings(data: StudioDraft) {
  const quality = data.checklist.findings;
  const review = (data.review?.findings ?? []).filter(
    (r) => !quality.some((q) => q.criterion === r.criterion && q.detail === r.detail),
  );
  return [...quality, ...review].map((f, i) => {
    const anchor = findingAnchor(f);
    return { ...f, n: i + 1, label: letter(i), anchor };
  });
}

function ErrorBanner({ error }: { error: ApiError }) {
  const { t } = useTranslation();
  const known = KNOWN_ERRORS.includes(error.code);
  // #221: both accept paths send their own hint for DRAFT_CHANGED; the banner shows it.
  const key = error.code === "DRAFT_CHANGED" ? "DRAFT_CHANGED_SAVED" : error.code;
  return (
    <div role="alert" className="rounded-lg border border-query bg-query-soft p-4 text-sm text-amber-900">
      <p className="font-medium">{known ? t(`studio.errors.${key}`) : error.message}</p>
      {error.recoveryHint && !OWN_REPAIR.includes(error.code) && <p className="mt-1">{error.recoveryHint}</p>}
    </div>
  );
}

const WIDE = "(min-width: 64rem)"; // Tailwind `lg`

/** True on screens wide enough for the side panel; jsdom has no matchMedia, so it counts as wide. */
function useWide(): boolean {
  const [wide, setWide] = useState(() => (window.matchMedia ? window.matchMedia(WIDE).matches : true));
  useEffect(() => {
    const query = window.matchMedia?.(WIDE);
    if (!query) return;
    const update = () => setWide(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return wide;
}

// Native modal: showModal() traps focus and Escape fires `cancel`. jsdom lacks it, so fall back to `open`.
function useModal(ref: RefObject<HTMLDialogElement | null>, open: boolean) {
  useEffect(() => {
    const el = ref.current;
    if (!open || !el || el.open) return;
    if (typeof el.showModal === "function") el.showModal();
    else el.setAttribute("open", "");
  }, [ref, open]);
}

/** **Show in text** when the passage is in the text (`locateAnchor`), else **Not found in the text**. */
function PassageLink({ found, onShow }: { found: boolean; onShow: () => void }) {
  const { t } = useTranslation();
  return found ? (
    <button type="button" onClick={onShow} className="btn">
      {t("anchors.showInText")}
    </button>
  ) : (
    <span className="text-meta text-query">{t("anchors.notFound")}</span>
  );
}

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className="text-meta text-on-surface-muted">{label}</span>
      {children}
    </div>
  );
}

export function DraftStudio({
  data,
  error,
  onSave,
  onCheck,
  onApprove,
  onPublish,
  nextCount = 0,
  onApproveNext,
  onDecline,
  onPreviewVerify,
  onVerify,
  onAiPreview,
  onAiAccept,
  onAiRun,
  onAiSlotAccept,
  briefApi,
  proposals = [],
  onProposalAccept,
  onProposalDiscard,
  onSlotSave,
  readOnlyReason,
  decideReadOnlyReason,
  onUnsavedChange,
  busy = false,
  initialSlotEdits,
  onSlotEdits,
}: DraftStudioProps) {
  const { t, i18n } = useTranslation();
  const usd = new Intl.NumberFormat(i18n.language, { style: "currency", currency: "USD" });
  const readOnly = readOnlyReason !== undefined;
  const readOnlyBy = readOnly ? READ_ONLY_ID : undefined;
  const blocked = { disabled: readOnly, title: readOnlyReason, "aria-describedby": readOnlyBy };
  const briefReadOnlyReason = readOnlyReason === undefined ? undefined : t("brief.readOnly");
  const d = data.draft;
  const [fields, setFields] = useState<Record<EditableField, string>>({
    title: d.title,
    meta_description: d.meta_description,
    body_md: d.body_md,
  });
  // An accepted AI edit changes the saved text without a new status or revision: follow it.
  useEffect(() => {
    setFields({ title: d.title, meta_description: d.meta_description, body_md: d.body_md });
  }, [d.title, d.meta_description, d.body_md]);
  const [editing, setEditing] = useState(false);
  // Ask AI to Fix opens Send to AI on Apply findings with these findings (ADR-047).
  const [aiRequest, setAiRequest] = useState<
    { findings: FindingRef[]; seq: number; passage?: PassageRef; slotId?: string } | undefined
  >(undefined);
  const askAi = (refs: FindingRef[], passage?: PassageRef) =>
    setAiRequest((prev) => ({ findings: refs, seq: (prev?.seq ?? 0) + 1, passage }));
  const askSlot = (s: ImageSlot) =>
    setAiRequest((prev) => ({ findings: [], seq: (prev?.seq ?? 0) + 1, slotId: s.id }));
  const askPassage = (a: Anchor) => a.kind === "quote" && askAi([], { text: a.text, occurrence: a.occurrence ?? 0 });
  // Text the reader selected in the article: Send to AI can change just that passage (#200).
  const reading = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState<PassageRef | null>(null);
  const pickSelection = () => {
    const sel = window.getSelection();
    const el = reading.current;
    if (!el || !sel || sel.isCollapsed || sel.rangeCount === 0 || !el.contains(sel.anchorNode) || !el.contains(sel.focusNode))
      return setSelected(null);
    setSelected(selectionPassage(el, sel.getRangeAt(0)));
  };
  // A click outside the article clears the selection without a mouseup inside it (#224).
  useEffect(() => {
    const dropGone = () => {
      const sel = window.getSelection();
      const el = reading.current;
      if (!sel || sel.isCollapsed || !el?.contains(sel.anchorNode)) setSelected(null);
    };
    document.addEventListener("selectionchange", dropGone);
    return () => document.removeEventListener("selectionchange", dropGone);
  }, []);
  const [saved, setSaved] = useState(false);
  const [tab, setTab] = useState<InspectorTab>("facts");
  const [confirming, setConfirming] = useState(false);
  const [publishMode, setPublishMode] = useState<PublishMode>(undefined);
  const [cited, setCited] = useState<number | null>(null);
  const [active, setActive] = useState<number | null>(null);
  // One-shot scroll request: the id of a panel item or a passage mark; cleared once it scrolled.
  const [jump, setJump] = useState<string | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [declining, setDeclining] = useState(false);
  // A draft with no rubric score passed only the free quick check: approving it asks first (#229).
  const [approveAsk, setApproveAsk] = useState<(() => void) | null>(null);
  const [declineNote, setDeclineNote] = useState("");
  const [verifyAsk, setVerifyAsk] = useState<VerifyPreview | null>(null);
  const [verdicts, setVerdicts] = useState<Record<string, string>>({});
  const wide = useWide();
  const declineDialog = useRef<HTMLDialogElement>(null);
  const approveDialog = useRef<HTMLDialogElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const drawerRef = useRef<HTMLDialogElement>(null);
  const notesButton = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const changes = Object.fromEntries(FIELDS.filter((f) => fields[f] !== d[f]).map((f) => [f, fields[f]]));
  const textUnsaved = Object.keys(changes).length > 0;
  const [slotEdits, setSlotEdits] = useState<SlotEdits>(() =>
    // A slot that was saved meanwhile has nothing left to carry.
    Object.fromEntries(
      (d.image_slots ?? []).flatMap((s) => {
        const edit = initialSlotEdits?.[s.id];
        return edit && slotDirty(s, edit) ? [[s.id, edit]] : [];
      }),
    ),
  );
  useEffect(() => {
    onSlotEdits?.(slotEdits);
  }, [slotEdits]); // eslint-disable-line react-hooks/exhaustive-deps
  const unsaved = textUnsaved || (d.image_slots ?? []).some((s) => slotDirty(s, slotEdits[s.id]));
  const blockedBy = unsaved ? UNSAVED_ID : busy ? WORKING_ID : undefined;
  const blockedText = t(blockedKey(blockedBy));
  const stop = blockedBy && !readOnly ? { disabled: true, title: blockedText, "aria-describedby": blockedBy } : {};
  // A viewer's own reason comes first; without the right to decide, unsaved text is not the reason.
  const decideWhy = readOnlyReason ?? decideReadOnlyReason;
  const decideBy = readOnlyBy ?? (decideWhy ? DECIDE_ID : undefined);
  const decideStop = decideWhy ? { disabled: true, title: decideWhy, "aria-describedby": decideBy } : stop;
  const editToggle = useRef<HTMLButtonElement>(null);
  const statusChip = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (refocusDraft !== d.id) return;
    refocusDraft = null;
    editToggle.current?.focus();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // The request settled and this studio stayed (a failed save): no later mount takes the focus.
  useEffect(() => {
    if (!busy && refocusDraft === d.id) refocusDraft = null;
  }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    onUnsavedChange?.(unsaved);
  }, [unsaved]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(
    () => () => {
      onUnsavedChange?.(false);
    },
    [], // eslint-disable-line react-hooks/exhaustive-deps
  );
  useEffect(() => {
    if (!unsaved) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);
  const canPublish = data.has_publisher && (d.status === "approved" || d.status === "published");
  const sourced = data.claims.filter((c) => c.document_url).length;
  const score = data.checklist.score;
  const approve = (send: () => void) => (score === null ? setApproveAsk(() => send) : send());
  const findings = studioFindings(data);
  const findingRefs: FindingRef[] = [
    ...data.checklist.findings.map((_, index) => ({ source: "quality" as const, index })),
    ...(data.review?.findings ?? []).flatMap((r, index) =>
      data.checklist.findings.some((q) => q.criterion === r.criterion && q.detail === r.detail)
        ? []
        : [{ source: "review" as const, index }],
    ),
  ];
  const slots = d.image_slots ?? [];
  // A hero sits at the top and a marked slot at its marker; the rest (social, unmarked) live in the Images tab.
  // Same parser as the reading view, so a marker counts only where Studio draws it.
  const markerIds = new Set(parseDocument(d.body_md, d.title).blocks.flatMap((b) => (b.kind === "marker" ? [b.id] : [])));
  const inText = (slot: ImageSlot) => slot.purpose === "hero" || (slot.purpose !== "social" && markerIds.has(slot.id));
  const slotCard = (slot: ImageSlot) => (
    <ImageSlotCard
      key={slot.id}
      slot={slot}
      status={d.status}
      readOnlyReason={readOnlyReason}
      onSave={onSlotSave}
      // A slot's own save is not blocked by slot text: it is how that text gets saved.
      blockedBy={textUnsaved ? UNSAVED_ID : busy ? WORKING_ID : undefined}
      edit={slotEdits[slot.id]}
      onEdit={(update) => setSlotEdits((prev) => ({ ...prev, [slot.id]: update(prev[slot.id] ?? {}) }))}
      onAskAi={onAiPreview && onAiAccept && onAiSlotAccept ? () => askSlot(slot) : undefined}
    />
  );
  const found = (anchor: Anchor) => locateAnchor(d.body_md, anchor, d.title) !== null;
  const open = (e: MouseEvent<HTMLAnchorElement>, tabId: InspectorTab, target: string) => {
    e.preventDefault();
    setTab(tabId);
    setJump(target);
    if (wide) return;
    opener.current = e.currentTarget;
    setDrawer(true);
  };
  const marks: PassageMark[] = [
    ...data.claims.map((c, i) => ({
      id: `passage-c${i + 1}`,
      anchor: { kind: "quote" as const, text: c.text },
      className: c.document_url ? "cite" : "cite cite-missing",
      label: c.document_url ? (
        <a
          href={`#claim-${i + 1}`}
          aria-label={t("studio.sourceN", { n: i + 1 })}
          onClick={(e) => {
            setCited(i + 1);
            open(e, "facts", `claim-${i + 1}`);
          }}
        >
          {i + 1}
        </a>
      ) : (
        <span aria-label={t("studio.noSource")}>?</span>
      ),
    })),
    ...findings.map((f) => ({
      id: `passage-${f.n}`,
      anchor: f.anchor,
      className: `cite cite-finding${active === f.n ? " anchor-active" : ""}`,
      label: (
        <a
          href={`#finding-${f.n}`}
          aria-label={t("anchors.openFinding", { label: f.label })}
          onClick={(e) => {
            setActive(f.n);
            open(e, "findings", `finding-${f.n}`);
          }}
        >
          {f.label}
        </a>
      ),
    })),
  ];
  const showPassage = (id: string) => {
    setEditing(false);
    setJump(id);
    if (!wide && drawer) closeDrawer();
  };

  const showDrawer = drawer && !wide;
  const closeDrawer = () => {
    // Leave the modal first: while it is open the page behind it is inert and cannot take focus.
    if (typeof drawerRef.current?.close === "function") drawerRef.current.close();
    setDrawer(false);
    (opener.current ?? notesButton.current)?.focus();
  };
  useModal(dialog, confirming);
  useModal(declineDialog, declining);
  useModal(approveDialog, approveAsk !== null && d.status === "pass");
  const pub = data.publication;
  const pubUrl = pub?.status === "published" && typeof pub.url === "string" ? pub.url : null;
  // A published row whose mode is not "draft" is live; a draft-mode row alone is "sent as draft".
  const published = (data.publications ?? []).filter((p) => p.status === "published");
  const live = published.find((p) => p.mode !== "draft");
  const sent = live ? undefined : published.find((p) => p.mode === "draft");
  const shownStatus = d.status === "published" && sent ? "sent_draft" : d.status;
  const mark = draftMark(shownStatus);
  const dateOf = (value: string | null | undefined) => (value ? new Date(value).toLocaleDateString(i18n.language) : "");
  const liveUrl = live ? live.url : pubUrl;
  const liveDate = dateOf(live ? live.published_at : typeof pub?.published_at === "string" ? pub.published_at : null);
  const liveText = liveDate ? t("studio.publishedOn", { date: liveDate }) : t("studio.status.published");
  const liveLink = liveUrl && /^https?:\/\//.test(liveUrl) ? liveUrl : undefined;
  const verifyPrompt = (p: VerifyPreview) =>
    !p.cost_tracked
      ? t("studio.reverifyAskUntracked", { count: p.claims_count })
      : p.estimate_usd === null
        ? t("studio.reverifyAskUnknown", { count: p.claims_count })
        : t("studio.reverifyAsk", { count: p.claims_count, cost: usd.format(Number(p.estimate_usd)) });
  useModal(drawerRef, showDrawer);

  useEffect(() => {
    const el = jump ? document.getElementById(jump) : null;
    if (!el) return; // not drawn yet: runs again after the tab, drawer or reading view renders
    el.scrollIntoView?.({ block: "center", behavior: "smooth" });
    el.focus();
    setJump(null);
  }, [jump, tab, showDrawer, editing]);

  const notes = (
    <>
      <div role="tablist" className="mb-3 flex gap-1 rounded-md bg-surface-sunk p-1">
        {(["findings", "facts", "quality", ...(slots.length ? ["images"] : []), ...(briefApi ? ["brief"] : [])] as InspectorTab[]).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`flex-1 rounded-sm px-2 py-1 text-label ${tab === id ? "bg-surface text-on-surface" : "text-on-surface-muted"}`}
          >
            {t(`studio.tabs.${id}`)}
          </button>
        ))}
      </div>

      {tab === "facts" && onPreviewVerify && onVerify && (
        <div className="mb-3 space-y-2 text-sm">
          {verifyAsk ? (
            <div className="card">
              <p>{verifyPrompt(verifyAsk)}</p>
              <div className="mt-2 flex gap-2">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={blocked.disabled || verifyAsk.claims_count === 0}
                  title={blocked.title}
                  onClick={() => {
                    setVerifyAsk(null);
                    // The App shows the error banner; nothing else to do here.
                    void onVerify()
                      .then((r) => setVerdicts(Object.fromEntries(r.results.map((v) => [v.claim, v.verdict]))))
                      .catch(() => undefined);
                  }}
                >
                  {t("studio.reverifyYes")}
                </button>
                <button type="button" className="btn" onClick={() => setVerifyAsk(null)}>
                  {t("studio.cancel")}
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              className="btn"
              {...blocked}
              onClick={() => void onPreviewVerify().then(setVerifyAsk).catch(() => undefined)}
            >
              {t("studio.reverify")}
            </button>
          )}
        </div>
      )}

      {tab === "facts" && (
        <ul className="space-y-3 text-sm">
          {data.claims.map((c, i) => (
            <li
              key={c.idx}
              id={`claim-${i + 1}`}
              tabIndex={-1}
              className={`border-l-2 pl-3 outline-offset-4 ${c.document_url ? "border-sourced" : "border-strike"} ${cited === i + 1 ? "bg-sourced-soft" : ""}`}
            >
              <p className="text-on-surface">
                <span className="mr-1 font-semibold text-on-surface-muted">{i + 1}.</span>
                {c.text}
              </p>
              {c.document_url ? (
                <p className="mt-1 flex flex-wrap items-center gap-2 text-meta">
                  <span className="chip mark-sourced">{t("studio.verifiedSource")}</span>
                  <a href={c.document_url} target="_blank" rel="noreferrer" className="text-primary underline">
                    {c.document_title ?? c.document_url}
                  </a>
                </p>
              ) : (
                <span className="chip mark-strike mt-1">{t("studio.noSource")}</span>
              )}
              {verdicts[c.text] && (
                <span className={`chip mt-1 ${verdicts[c.text] === "supported" ? "mark-sourced" : "mark-query"}`}>
                  {t(`studio.verdicts.${verdicts[c.text]}`, { defaultValue: verdicts[c.text] })}
                </span>
              )}
              <div className="mt-2">
                <PassageLink found={found({ kind: "quote", text: c.text })} onShow={() => showPassage(`passage-c${i + 1}`)} />
              </div>
            </li>
          ))}
        </ul>
      )}

      {tab === "quality" && (
        <ul className="space-y-1.5 text-sm">
          {Object.entries(data.checklist.checks).map(([name, check]) => (
            <li key={name} className="flex items-center gap-2">
              {check.passed ? (
                <CircleCheck aria-hidden size={16} className="shrink-0 text-sourced" />
              ) : (
                <CircleAlert aria-hidden size={16} className="shrink-0 text-query" />
              )}
              <span>{t(`studio.checks.${name}`, { defaultValue: humanize(name) })}</span>
              <span className={`ml-auto shrink-0 text-meta ${check.passed ? "text-sourced" : "text-query"}`}>
                {t(check.passed ? "studio.checkPassed" : "studio.checkOpen")}
              </span>
            </li>
          ))}
        </ul>
      )}

      {tab === "brief" && briefApi && <BriefTab api={briefApi} readOnlyReason={briefReadOnlyReason} blockedBy={blockedBy} />}

      {tab === "images" && (
        <div className="space-y-3 text-sm">
          <p className="font-semibold">{t("images.summary", { count: slots.length })}</p>
          <p className="text-meta text-on-surface-muted">
            {t("images.deliveredOf", { delivered: slots.filter((x) => x.asset_url).length, count: slots.length })}
          </p>
          {slots
            .filter((x) => !inText(x))
            .map((x) => (
              <div key={x.id}>
                {slotCard(x)}
                {x.purpose !== "social" && <p className="text-meta text-query">{t("anchors.notFound")}</p>}
              </div>
            ))}
          {slots.some(inText) && (
            <ul className="space-y-2">
              {slots.filter(inText).map((x) => (
                <li key={x.id} className="flex flex-wrap items-center gap-2">
                  <span className="chip">{t(`images.purpose.${x.purpose}`)}</span>
                  <span>{x.id}</span>
                  <span className="text-meta text-on-surface-muted">{x.asset_url ? t("images.assetDelivered") : t("images.assetPending")}</span>
                  <button type="button" className="btn ml-auto" onClick={() => showPassage(`slot-${x.id}`)}>
                    {t("anchors.showInText")}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {tab === "findings" && (
        <div className="space-y-3 text-sm">
          <ul className="space-y-3">
            {findings.map((f) => (
              <li
                key={f.n}
                id={`finding-${f.n}`}
                tabIndex={-1}
                aria-current={active === f.n ? "true" : undefined}
                className={`card mark-query outline-offset-4 ${active === f.n ? "bg-query-soft" : ""}`}
              >
                <p className="flex items-baseline gap-2 font-semibold">
                  <span className="text-on-surface-muted">{f.label}.</span>
                  {t(`studio.criteria.${f.criterion}`, { defaultValue: humanize(f.criterion) })}
                  <span className="chip ml-auto">{t(`anchors.severity.${f.severity}`, { defaultValue: f.severity })}</span>
                </p>
                <p className="text-on-surface-muted">{f.detail}</p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  {f.anchor.kind === "quote" && (
                    <PassageLink
                      found={found(f.anchor)}
                      onShow={() => {
                        setActive(f.n);
                        showPassage(`passage-${f.n}`);
                      }}
                    />
                  )}
                  {onAiPreview && onAiAccept && (
                    <button type="button" onClick={() => askAi([findingRefs[f.n - 1]])} className="btn">
                      {t("studio.askAiFix")}
                    </button>
                  )}
                  {onAiPreview && onAiAccept && f.anchor.kind === "quote" && found(f.anchor) && (
                    <button type="button" onClick={() => askPassage(f.anchor)} className="btn">
                      {t("studio.changePassage")}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {onAiPreview && onAiAccept && findings.length > 1 && (
            <button type="button" onClick={() => askAi(findingRefs)} className="btn btn-primary w-full justify-center">
              {t("studio.askAiFixAll")}
            </button>
          )}
          {!!data.review?.human_input_notes.length && (
            <section aria-labelledby="human-input" className="card">
              <h3 id="human-input" className="font-semibold">{t("studio.humanInput")}</h3>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-on-surface-muted">
                {data.review.human_input_notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </>
  );

  const discard = (
    <button
      type="button"
      disabled={!unsaved || busy}
      className="btn"
      onClick={() => {
        setSlotEdits({});
        setFields({ title: d.title, meta_description: d.meta_description, body_md: d.body_md });
        // Edit text is disabled on an approved draft and takes no focus: the status chip does (#353).
        (editToggle.current?.disabled ? statusChip : editToggle).current?.focus();
      }}
    >
      {t("studio.discard")}
    </button>
  );

  return (
    <div className="space-y-4">
      {pub?.status === "failed" && error?.code !== "PUBLISH_FAILED" && (
        <p role="alert" className="rounded-lg bg-strike-soft px-4 py-3 text-strike">
          {t("desk.publishFailedPlain")}
        </p>
      )}
      {error && <ErrorBanner error={error} />}
      {/* The Brief tab shows it itself while it is open. */}
      {briefApi?.notice && !(tab === "brief" && (wide || drawer)) && <ErrorBanner error={new ApiError(0, "DRAFT_WRITTEN", briefApi.notice, "")} />}

      {/* Beside the side panel the bar stops at its column, so it never covers it (#312). */}
      <div
        className={`sticky top-[calc(var(--header-h,0px)+0.5rem)] z-10 flex flex-wrap items-center gap-x-6 gap-y-3 rounded-lg border border-rule bg-surface/95 px-4 py-3 backdrop-blur ${wide ? "mr-[23.25rem]" : ""}`}
      >
        <span ref={statusChip} tabIndex={-1} className={`chip mark-${mark}`}>{t(`studio.status.${shownStatus}`, { defaultValue: shownStatus })}</span>
        <Stat label={t("studio.quality")}>
          <span className={`count text-headline ${score === null ? "text-on-surface-muted" : SCORE_TEXT[scoreMark(score)]}`}>
            {score === null ? "–" : Math.round(score)}
          </span>
          {d.status === "pass" && score === null && <span className="chip mark-query">{t("studio.quickCheckOnly")}</span>}
        </Stat>
        <Stat label={t("studio.facts")}>
          <span className="count text-headline">{t("studio.factsOf", { sourced, total: data.claims.length })}</span>
        </Stat>
        <span className="text-meta text-on-surface-muted">{t("studio.readTime", { count: readingMinutes(d.body_md) })}</span>
        {data.cost && (
          <Stat label={t("studio.cost")}>
            <span className="text-meta" title={t("studio.costHint")}>
              {t("studio.costValue", {
                run: usd.format(Number(data.cost.run_usd)),
                draft: usd.format(Number(data.cost.draft_usd)),
              })}
            </span>
          </Stat>
        )}
        {(live || (pubUrl && !sent)) &&
          (liveLink ? (
            <a href={liveLink} target="_blank" rel="noreferrer" className="text-meta text-primary underline">
              {liveText}
            </a>
          ) : (
            <span className="text-meta text-on-surface-muted">{liveText}</span>
          ))}
        {sent && (
          <p className="text-meta text-on-surface-muted">
            {t("studio.sentAsDraftOn", {
                destination: t(`studio.destinations.${sent.destination}`, { defaultValue: sent.destination }),
                date: dateOf(sent.published_at),
              })}
          </p>
        )}
        {d.status === "declined" && d.decision_note && (
          <p className="text-meta text-on-surface-muted">
            <span className="font-semibold">{t("studio.declineNoteLabel")}: </span>
            <span>{d.decision_note}</span>
          </p>
        )}
        {(saved || d.status === "draft") && <p className="text-meta text-query">{t("studio.needsCheck")}</p>}
        {readOnly && (
          <p id={READ_ONLY_ID} className="text-meta text-on-surface-muted">
            {readOnlyReason}
          </p>
        )}
        {!readOnly && decideReadOnlyReason && (
          <p id={DECIDE_ID} className="text-meta text-on-surface-muted">
            {decideReadOnlyReason}
          </p>
        )}
        {/* Hangs below the bar: a line that appears on the first change must not move it. */}
        <div className="pointer-events-none absolute inset-x-0 top-full mt-1 flex flex-wrap justify-end gap-2 text-meta text-query">
          <p id={UNSAVED_ID} role="status" className="rounded-sm not-empty:bg-query-soft not-empty:px-2">
            {unsaved ? t("studio.unsaved") : ""}
          </p>
          {/* Image slot text alone: a button in the bar would grow it on the first change. */}
          {!editing && !textUnsaved && unsaved && <div className="pointer-events-auto">{discard}</div>}
          <p id={WORKING_ID} role="status" className="rounded-sm not-empty:bg-query-soft not-empty:px-2">
            {busy ? t("studio.working") : ""}
          </p>
        </div>
        {(editing || textUnsaved) && (
          <>
            <button
              type="button"
              disabled={!textUnsaved || busy}
              onClick={() => {
                refocusDraft = d.id;
                editToggle.current?.focus();
                void Promise.resolve(onSave(changes)).then((ok) => {
                  if (ok !== false) setSaved(true);
                });
              }}
              className="btn btn-primary"
            >
              {t("studio.save")}
            </button>
            {discard}
          </>
        )}
        <div className="ml-auto flex flex-wrap gap-2">
          {!wide && (
            <button
              ref={notesButton}
              type="button"
              onClick={() => {
                opener.current = notesButton.current;
                setDrawer(true);
              }}
              className="btn"
            >
              {t("studio.notesCount", { count: data.claims.length + findings.length })}
            </button>
          )}
          {d.status === "draft" && (
            <>
              <button type="button" onClick={() => onCheck(true)} className="btn" {...blocked} {...stop}>
                {t("studio.quickCheck")}
              </button>
              <button type="button" onClick={() => onCheck(false)} className="btn" {...blocked} {...stop}>
                {t("studio.fullCheck")}
              </button>
            </>
          )}
          {d.status === "pass" && onDecline && (
            <button type="button" onClick={() => setDeclining(true)} className="btn" {...decideStop}>
              {t("studio.decline")}
            </button>
          )}
          {d.status === "pass" && (
            <button
              type="button"
              onClick={() => approve(onApprove)}
              className={`btn ${nextCount > 0 && onApproveNext ? "" : "btn-primary"}`}
              {...decideStop}
            >
              {t("studio.approve")}
            </button>
          )}
          {d.status === "pass" && nextCount > 0 && onApproveNext && (
            <button type="button" onClick={() => approve(onApproveNext)} className="btn btn-primary" {...decideStop}>
              {t("studio.approveNext", { count: nextCount })}
            </button>
          )}
          <button
            type="button"
            disabled={decideWhy !== undefined || !canPublish || blockedBy !== undefined}
            title={decideWhy ?? (blockedBy ? blockedText : canPublish ? t("studio.publishReady") : t("studio.publishNotReady"))}
            aria-describedby={decideBy ?? blockedBy}
            onClick={() => setConfirming(true)}
            className={`btn ${d.status === "pass" ? "" : "btn-primary"}`}
          >
            {t("studio.publish")}
          </button>
          {onAiPreview && onAiAccept && selected && !editing && (
            // Keep the selection on mousedown, so the selectionchange guard (#224) leaves the button.
            <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => askAi([], selected)} className="btn">
              {t("studio.changeSelection")}
            </button>
          )}
          {onAiPreview && onAiAccept && (
            <SendToAI
              draft={{ title: d.title, meta_description: d.meta_description, body_md: d.body_md }}
              findings={findingRefs}
              claims={data.claims.filter((c) => c.document_url).map((c) => c.text)}
              dirty={Object.keys(changes).length > 0}
              readOnlyReason={readOnlyReason}
              onPreview={onAiPreview}
              onAccept={onAiAccept}
              onRun={onAiRun}
              localAvailable={data.has_llm_local}
              onSlotAccept={onAiSlotAccept}
              slots={slots}
              request={aiRequest}
              blockedBy={blockedBy}
            />
          )}
          <button
            ref={editToggle}
            type="button"
            disabled={!editing && (readOnly || !EDITABLE.includes(d.status))}
            title={readOnlyReason ?? (EDITABLE.includes(d.status) ? undefined : t("studio.notEditable"))}
            aria-describedby={readOnlyBy}
            onClick={() => void withTransition(() => setEditing(!editing))}
            className="btn"
          >
            {editing ? <BookOpen size={14} /> : <Pencil size={14} />}
            {editing ? t("studio.doneEditing") : t("studio.edit")}
          </button>
        </div>
      </div>

      {onProposalAccept && onProposalDiscard && (
        <ProposalsInbox
          draft={{ title: d.title, meta_description: d.meta_description, body_md: d.body_md }}
          proposals={proposals}
          slots={slots}
          readOnlyReason={readOnlyReason}
          blockedBy={blockedBy}
          onAccept={onProposalAccept}
          onDiscard={onProposalDiscard}
        />
      )}

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <article className="rounded-lg border border-rule bg-surface px-6 py-8 md:px-10">
          {editing ? (
            <div className="space-y-4">
              {FIELDS.map((f) => (
                <label key={f} className="block text-label text-on-surface">
                  {t(`studio.fields.${f}`)}
                  {f === "body_md" ? (
                    <textarea
                      rows={20}
                      readOnly={busy}
                      value={fields[f]}
                      onChange={(e) => setFields({ ...fields, [f]: e.target.value })}
                      className={`${field} font-mono text-sm`}
                    />
                  ) : (
                    <input readOnly={busy} value={fields[f]} onChange={(e) => setFields({ ...fields, [f]: e.target.value })} className={field} />
                  )}
                </label>
              ))}
            </div>
          ) : (
            <>
              <h1 className="text-display font-semibold text-on-surface" style={cardName("draft", d.id)}>
                {d.title}
              </h1>
              {d.meta_description && <p className="mt-2 max-w-[68ch] text-on-surface-muted">{d.meta_description}</p>}
              {slots.filter((x) => x.purpose === "hero").map(slotCard)}
              <div ref={reading} onMouseUp={pickSelection} onKeyUp={pickSelection} className="reading prose-reader mt-6 text-on-surface">
                <Markdown
                  source={d.body_md}
                  title={d.title}
                  marks={marks}
                  renderMarker={(id) => {
                    const slot = slots.find((x) => x.id === id && x.purpose !== "hero" && x.purpose !== "social");
                    return slot ? <div data-skip-quote>{slotCard(slot)}</div> : null;
                  }}
                />
              </div>
            </>
          )}
        </article>

        {wide && (
          <aside
            aria-label={t("studio.notes")}
            className="rounded-lg border border-rule bg-surface p-4 lg:sticky lg:top-[max(5rem,calc(var(--header-h,0px)+0.5rem))] lg:max-h-[calc(100dvh-max(6rem,var(--header-h,0px)+1.5rem))] lg:overflow-y-auto"
          >
            {notes}
          </aside>
        )}
      </div>

      {showDrawer && (
        <dialog
          ref={drawerRef}
          aria-labelledby="notes-title"
          onCancel={(e) => {
            e.preventDefault();
            closeDrawer();
          }}
          // The panel fills the dialog, so only a click on the backdrop targets the dialog itself.
          onClick={(e) => e.target === e.currentTarget && closeDrawer()}
          className="mx-0 mt-auto mb-0 w-full max-w-none overflow-hidden rounded-t-lg bg-surface p-0 text-on-surface backdrop:bg-on-surface/40"
        >
          <section aria-labelledby="notes-title" className="max-h-[85dvh] overflow-y-auto p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 id="notes-title" className="text-label font-semibold">
                {t("studio.notes")}
              </h2>
              <button type="button" onClick={closeDrawer} className="btn">
                {t("studio.closeNotes")}
              </button>
            </div>
            {unsaved && <p className="mb-3 text-meta text-query">{t("studio.unsaved")}</p>}
            {notes}
          </section>
        </dialog>
      )}

      {declining && onDecline && (
        <dialog
          ref={declineDialog}
          aria-labelledby="decline-title"
          onCancel={(e) => {
            e.preventDefault();
            setDeclining(false);
          }}
          className="m-auto w-full max-w-sm rounded-lg bg-surface p-5 text-on-surface shadow-[0_12px_32px_rgb(24_33_43/0.14)] backdrop:bg-on-surface/40"
        >
          <p id="decline-title" className="font-semibold">
            {t("studio.declineTitle")}
          </p>
          <label className="mt-3 block text-label">
            {t("studio.declineNote")}
            <textarea rows={3} value={declineNote} onChange={(e) => setDeclineNote(e.target.value)} className={field} />
          </label>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => setDeclining(false)} className="btn">
              {t("studio.cancel")}
            </button>
            <button
              type="button"
              onClick={() => {
                setDeclining(false);
                onDecline(declineNote.trim());
              }}
              className="btn btn-primary"
            >
              {t("studio.declineYes")}
            </button>
          </div>
        </dialog>
      )}

      {approveAsk && d.status === "pass" && (
        <dialog
          ref={approveDialog}
          aria-labelledby="approve-quick-title"
          onCancel={(e) => {
            e.preventDefault();
            setApproveAsk(null);
          }}
          className="m-auto w-full max-w-sm rounded-lg bg-surface p-5 text-on-surface shadow-[0_12px_32px_rgb(24_33_43/0.14)] backdrop:bg-on-surface/40"
        >
          <p id="approve-quick-title" className="font-semibold">
            {t("studio.approveQuickTitle")}
          </p>
          <p className="mt-2 text-sm">{t("studio.approveQuickBody")}</p>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => setApproveAsk(null)} className="btn">
              {t("studio.cancel")}
            </button>
            <button
              type="button"
              onClick={() => {
                setApproveAsk(null);
                approveAsk();
              }}
              className="btn btn-primary"
            >
              {t("studio.approveQuickYes")}
            </button>
          </div>
        </dialog>
      )}

      {confirming && (
        <dialog
          ref={dialog}
          aria-labelledby="publish-confirm"
          onCancel={(e) => {
            e.preventDefault();
            setConfirming(false);
          }}
          className="m-auto max-w-sm rounded-lg bg-surface p-5 text-on-surface shadow-[0_12px_32px_rgb(24_33_43/0.14)] backdrop:bg-on-surface/40"
        >
          <p id="publish-confirm">{t("studio.publishConfirm", { title: d.title })}</p>
          <fieldset className="mt-3 space-y-1 text-sm">
            <legend className="text-label font-semibold">{t("studio.publishAs")}</legend>
            {([undefined, "draft", "live"] as const).map((mode) => (
              <label key={mode ?? "default"} className="flex items-center gap-1.5">
                <input
                  type="radio"
                  name="publish-mode"
                  checked={publishMode === mode}
                  onChange={() => setPublishMode(mode)}
                  className="accent-[var(--color-primary)]"
                />
                {t(`studio.publishModes.${mode ?? "default"}`)}
              </label>
            ))}
          </fieldset>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => setConfirming(false)} className="btn">
              {t("studio.cancel")}
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirming(false);
                onPublish(publishMode);
              }}
              className="btn btn-primary"
            >
              {t("studio.publishYes")}
            </button>
          </div>
        </dialog>
      )}
    </div>
  );
}
