import { useEffect, useRef, useState } from "react";
import { blockedKey } from "../lib/status";
import { useTranslation } from "react-i18next";
import { ApiError } from "../lib/api";
import { locateAnchor } from "../lib/anchors";
import { LineDiff } from "./LineDiff";

export type AiKind = "apply_findings" | "change_request" | "improve" | "simplify" | "seo_optimize" | "adapt_brand" | "image_prompt";
export type FindingRef = { source: "quality" | "review"; index: number };
export type AiField = "title" | "meta_description" | "body_md";
/** A passage of the draft as the reader sees it; `occurrence` picks the n-th match (ADR-048). */
export type PassageRef = { text: string; occurrence: number };
/** An image slot whose prompt the AI rewrites (`image_prompt`, #211). */
export type SlotRef = { id: string; prompt: string };
type Changes = Partial<Record<AiField | "prompt", string>>;

export interface AiPreview {
  prompt_text: string;
  base_body_sha256: string;
  estimate: { status: "estimated" | "unknown" | "not_tracked"; cost_usd: string | null; calls: number };
  budget: { monthly_cap_usd: string; monthly_spend_usd: string; monthly_remaining_usd: string };
}

export interface AiActionInput {
  kind: AiKind;
  instructions?: string;
  findings: FindingRef[];
  passage?: PassageRef;
  slot_id?: string;
}

export type AiRunInput = AiActionInput & { target: "integrated" | "local"; confirm_unknown_cost: boolean };
export interface AiRunResult {
  /** The draft fields, or `prompt` for `image_prompt`. */
  proposal: Changes;
  base_body_sha256: string;
}
/** Sent with an accepted edit: the hash of the body the AI read, and the action (ADR-047). */
export interface AiAcceptMeta {
  base_body_sha256?: string;
  ai_action: { kind: AiKind; target: "integrated" | "local" | "chat" };
}
/** Sent with an accepted slot prompt: the hash of the prompt the AI read (#211). */
export type SlotAcceptMeta = { base_prompt_sha256?: string; ai_action: AiAcceptMeta["ai_action"] };

export interface SendToAIProps {
  draft: Record<AiField, string>;
  findings: FindingRef[];
  /** Texts of the sourced claims; the diff lists the ones the answer removes. */
  claims: string[];
  /** Unsaved edits in the Studio: the AI would read an older text, so save first. */
  dirty: boolean;
  /** Set when this member may preview and copy but not accept. */
  readOnlyReason?: string;
  onPreview: (action: AiActionInput) => Promise<AiPreview>;
  /** Resolves `false` or rejects (with the reason) when the save failed, so the dialog stays open. */
  onAccept: (changes: Partial<Record<AiField, string>>, meta?: AiAcceptMeta) => void | boolean | Promise<boolean>;
  /** Runs the action on the integrated or local AI app; unset leaves only the open chat. */
  onRun?: (action: AiRunInput) => Promise<AiRunResult>;
  /** The workspace has a local AI app (`llm_local`); without it Local AI stays off. */
  localAvailable?: boolean;
  /** Saves an accepted slot prompt (PUT image-slots); resolves `false` or rejects when the save failed. */
  onSlotAccept?: (slotId: string, prompt: string, meta: SlotAcceptMeta) => Promise<boolean>;
  /** The saved image slots: slot mode diffs and hashes the live prompt, not the one at click time. */
  slots?: SlotRef[];
  /** Opens the dialog on Apply findings with these findings (Ask AI to Fix), or on Change request for `passage`, or on the image prompt of slot `slotId`; `seq` reopens it. */
  request?: { findings: FindingRef[]; seq: number; passage?: PassageRef; slotId?: string };
  /** Id of the element that says why accepting is blocked (unsaved text in the Studio). */
  blockedBy?: string;
}

const KINDS: AiKind[] = ["apply_findings", "change_request", "improve", "simplify", "seo_optimize", "adapt_brand"];
const FIELDS: AiField[] = ["title", "meta_description", "body_md"];
const field = "mt-1 w-full rounded-sm border border-rule bg-surface px-3 py-2 text-body text-on-surface";

/** Fields that differ from the saved draft; a blank one is dropped (the server refuses it). */
function changedFields(next: Changes, draft: Record<AiField, string>): Changes {
  return Object.fromEntries(FIELDS.filter((f) => next[f]?.trim() && next[f] !== draft[f]).map((f) => [f, next[f]]));
}

/** The new slot prompt when it is set and differs from the saved one. */
function promptChange(prompt: string | undefined, slot: SlotRef): Changes {
  return prompt?.trim() && prompt !== slot.prompt ? { prompt } : {};
}

const unfence = (text: string) => text.trim().replace(/^```(?:json)?\s*\n/i, "").replace(/\n```$/, "");

/** An answer that starts as JSON (or names the key) but did not parse into the shape: broken, not Markdown. */
const looksJson = (text: string, key: string) =>
  /^(\{|```json)/i.test(text.trim()) || unfence(text).startsWith("{") || new RegExp(`["“”]${key}["“”]`).test(text);

/** A line that opens a JSON object, outside code fences (a fence may show JSON on purpose). */
const opensObject = (text: string) => /^\s*\{\s*"/m.test(text.replace(/```[\s\S]*?```/g, ""));

/** The answer is `{"prompt": …}` as JSON (optionally fenced) or the plain prompt; `null` when broken. */
function parsePrompt(text: string, slot: SlotRef): Changes | null {
  const raw = unfence(text);
  try {
    const json: unknown = JSON.parse(raw);
    const prompt = json && typeof json === "object" ? (json as Record<string, unknown>).prompt : undefined;
    // JSON of another shape is not a prompt.
    return typeof prompt === "string" ? promptChange(prompt, slot) : null;
  } catch {
    // not JSON: the whole answer is the prompt
  }
  return looksJson(text, "prompt") || opensObject(raw) ? null : promptChange(raw, slot);
}

/** The answer is a `ContentDraft` as JSON (optionally fenced) or plain Markdown for the body; `null` when broken. */
function parseAnswer(text: string, draft: Record<AiField, string>): Changes | null {
  const raw = unfence(text);
  let json: unknown;
  try {
    json = JSON.parse(raw);
  } catch {
    // Not JSON: Markdown for the body, unless it holds JSON that did not parse (a fence or an object).
    const broken =
      looksJson(text, "body_md") ||
      (opensObject(text) && !opensObject(draft.body_md)) ||
      (/```json/i.test(text) && !draft.body_md.includes("```json"));
    return broken ? null : changedFields({ body_md: raw }, draft);
  }
  const answer = json && typeof json === "object" ? (json as Record<string, unknown>) : {};
  if (typeof answer.body_md !== "string") return null;
  return changedFields(Object.fromEntries(FIELDS.map((f) => [f, answer[f]]).filter(([, v]) => typeof v === "string")), draft);
}

async function sha256(text: string): Promise<string | null> {
  if (!globalThis.crypto?.subtle) return null; // insecure context: skip the check
  const buf = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

const MAX_FINDINGS = 50; // the API accepts at most 50 finding references

/** Send to AI dialog (M18-06 S3b/S4, ADR-047): preview, then copy and paste back or run inside Macy; diff, accept. */
export function SendToAI({ draft, findings, claims, dirty, readOnlyReason, onPreview, onAccept, onRun, localAvailable, onSlotAccept, slots = [], request, blockedBy }: SendToAIProps) {
  const { t, i18n } = useTranslation();
  const usd = new Intl.NumberFormat(i18n.language, { style: "currency", currency: "USD" });
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<AiKind>("improve");
  const [instructions, setInstructions] = useState("");
  const [preview, setPreview] = useState<AiPreview | null>(null);
  const [pending, setPending] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  const [answer, setAnswer] = useState("");
  const [changes, setChanges] = useState<Changes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [broken, setBroken] = useState(false);
  // Keys the broken-paste alert, so each press is announced again.
  const [checks, setChecks] = useState(0);
  const [saving, setSaving] = useState(false);
  // Hash of the saved body the last preview read; it outlives the preview until the dialog closes.
  const [baseSha, setBaseSha] = useState<string | null>(null);
  const [target, setTarget] = useState<"chat" | "integrated" | "local">("chat");
  const [confirmed, setConfirmed] = useState(false);
  // Findings chosen by Ask AI to Fix; `null` sends every finding of the draft.
  const [picked, setPicked] = useState<FindingRef[] | null>(null);
  // The passage a change request is scoped to (#200); `null` sends the whole draft.
  const [passage, setPassage] = useState<PassageRef | null>(null);
  // The image slot an `image_prompt` run rewrites (#211); `null` works on the draft.
  const [slotId, setSlotId] = useState<string | null>(null);
  const slot = slotId === null ? null : (slots.find((s) => s.id === slotId) ?? null);
  // The kind and target of the answer on screen, for the accepted edit's `ai_action`.
  const [source, setSource] = useState<AiAcceptMeta["ai_action"] | null>(null);
  const promptBox = useRef<HTMLTextAreaElement>(null);
  const chosen = picked ?? findings;
  const scoped = kind === "change_request" ? passage : null;
  const integratedOff = onRun === undefined ? t("ai.notAvailable") : readOnlyReason;
  const localOff = onRun === undefined || !localAvailable ? t("ai.notAvailable") : readOnlyReason;

  useEffect(() => {
    if (!request) return;
    setKind(request.slotId ? "image_prompt" : request.passage ? "change_request" : "apply_findings");
    setPicked(request.findings);
    setPassage(request.passage ?? null);
    setSlotId(request.slotId ?? null);
    setPreview(null);
    setOpen(true);
  }, [request]);

  // Native modal: showModal() traps focus and Escape fires `cancel`. jsdom lacks it, so fall back to `open`.
  useEffect(() => {
    const el = dialog.current;
    if (!open || !el || el.open) return;
    if (typeof el.showModal === "function") el.showModal();
    else el.setAttribute("open", "");
  }, [open]);
  const close = () => {
    if (typeof dialog.current?.close === "function") dialog.current.close();
    setOpen(false);
    setPreview(null);
    setAnswer("");
    setChanges(null);
    setBroken(false);
    setError(null);
    setCopied(null);
    setBaseSha(null);
    setPicked(null);
    setPassage(null);
    setConfirmed(false);
    setSource(null);
    setSlotId(null);
    if (kind === "image_prompt") {
      // Leave slot mode: the next toolbar open works on the draft, without the slot's instructions.
      setKind("improve");
      setInstructions("");
    }
  };
  const reason = (err: unknown) =>
    err instanceof ApiError ? t(`studio.errors.${err.code}`, { defaultValue: err.message }) : err instanceof Error ? err.message : String(err);
  const runPreview = async () => {
    setPending(true);
    setError(null);
    try {
      const next = await onPreview({
        kind,
        instructions: instructions.trim() || undefined,
        findings: kind === "apply_findings" ? chosen.slice(0, MAX_FINDINGS) : [],
        ...(scoped ? { passage: scoped } : {}),
        ...(slot ? { slot_id: slot.id } : {}),
      });
      setPreview(next);
      setBaseSha(next.base_body_sha256);
      setCopied(null);
    } catch (err) {
      // the Studio banner sits behind the modal backdrop, so say it here too
      setError(reason(err));
    } finally {
      setPending(false);
    }
  };
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(t("ai.copied"));
    } catch {
      promptBox.current?.select();
      setCopied(t("ai.copyManual"));
    }
  };
  const run = async () => {
    if (!onRun) return;
    setPending(true);
    setError(null);
    try {
      const out = await onRun({
        kind,
        instructions: instructions.trim() || undefined,
        findings: kind === "apply_findings" ? chosen.slice(0, MAX_FINDINGS) : [],
        ...(scoped ? { passage: scoped } : {}),
        ...(slot ? { slot_id: slot.id } : {}),
        target: target === "local" ? "local" : "integrated",
        confirm_unknown_cost: target === "integrated" && confirmed,
      });
      // The server read the saved body: its hash, not the preview's, guards Accept.
      setBaseSha(out.base_body_sha256);
      setChanges(slot ? promptChange(out.proposal.prompt, slot) : changedFields(out.proposal, draft));
      setSource({ kind, target: target === "local" ? "local" : "integrated" });
    } catch (err) {
      setError(reason(err));
    } finally {
      setPending(false);
    }
  };
  const accept = async (picked: Changes) => {
    setError(null);
    setSaving(true);
    try {
      const now = baseSha === null ? null : await sha256(slot ? slot.prompt : draft.body_md);
      if (now !== null && now !== baseSha) {
        setError(t("ai.stale"));
        return;
      }
      const ai_action = source ?? { kind, target: "chat" as const };
      const saved =
        slot && onSlotAccept
          ? await onSlotAccept(slot.id, picked.prompt ?? "", { ...(baseSha === null ? {} : { base_prompt_sha256: baseSha }), ai_action })
          : await onAccept(picked, { ...(baseSha === null ? {} : { base_body_sha256: baseSha }), ai_action });
      if (saved !== false) close();
    } catch (err) {
      setError(reason(err));
    } finally {
      setSaving(false);
    }
  };
  const gone = scoped !== null && locateAnchor(draft.body_md, { kind: "quote", ...scoped }, draft.title) === null;
  const missing = gone
    ? t("ai.passageGone")
    : kind === "change_request" && !instructions.trim()
      ? t("ai.needInstructions")
      : kind === "apply_findings" && chosen.length === 0
        ? t("ai.noFindings")
        : null;
  const removedClaims = changes
    ? claims.filter((c) => draft.body_md.includes(c) && !(changes.body_md ?? draft.body_md).includes(c))
    : [];
  const estimate = (p: AiPreview) =>
    p.estimate.status === "estimated" && p.estimate.cost_usd !== null
      ? t("ai.estimate.estimated", { cost: usd.format(Number(p.estimate.cost_usd)), count: p.estimate.calls })
      : t(`ai.estimate.${p.estimate.status}`);

  return (
    <>
      <button type="button" className="btn" onClick={() => setOpen(true)}>
        {t("ai.open")}
      </button>
      {open && (
        <dialog
          ref={dialog}
          aria-labelledby="send-to-ai-title"
          onCancel={(e) => {
            e.preventDefault();
            close();
          }}
          className="m-auto max-h-[90dvh] w-full max-w-2xl overflow-y-auto rounded-lg bg-surface p-5 text-on-surface shadow-[0_12px_32px_rgb(24_33_43/0.14)] backdrop:bg-on-surface/40"
        >
          <h2 id="send-to-ai-title" className="text-label font-semibold">
            {t("ai.open")}
          </h2>
          <fieldset className="mt-3 space-y-1 text-sm">
            <legend className="text-label font-semibold">{t("ai.target")}</legend>
            {(["chat", "integrated", "local"] as const).map((option) => {
              const off = option === "local" ? localOff : option === "integrated" ? integratedOff : undefined;
              return (
                <div key={option}>
                  <label className="flex items-center gap-1.5" title={off}>
                    <input
                      type="radio"
                      name="ai-target"
                      checked={target === option}
                      disabled={off !== undefined}
                      aria-describedby={off === undefined ? undefined : `ai-target-${option}-off`}
                      onChange={() => {
                        setTarget(option);
                        setChanges(null);
                        setSource(null);
                      }}
                    />
                    {t(`ai.targets.${option}`)}
                  </label>
                  {off !== undefined && (
                    <p id={`ai-target-${option}-off`} className="ml-6 text-meta text-on-surface-muted">
                      {off}
                    </p>
                  )}
                </div>
              );
            })}
          </fieldset>
          {slot ? (
            <>
              <p className="mt-3 text-label font-semibold">{t("ai.kinds.image_prompt")}</p>
              <p className="text-meta text-on-surface-muted">{t("ai.forSlot", { id: slot.id })}</p>
            </>
          ) : (
            <label className="mt-3 block text-label">
              {t("ai.action")}
              <select
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value as AiKind);
                  setPreview(null);
                  setChanges(null);
                }}
                className={field}
              >
                {KINDS.map((k) => (
                  <option key={k} value={k}>
                    {t(`ai.kinds.${k}`)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {scoped && (
            <section aria-label={t("ai.passage")} className="mt-2 rounded-sm bg-surface-sunk p-2 text-sm">
              <p className="text-label font-semibold">{t("ai.passage")}</p>
              <blockquote className="mt-1">{scoped.text}</blockquote>
              <button type="button" className="btn mt-2" onClick={() => { setPassage(null); setPreview(null); }}>
                {t("ai.wholeDraft")}
              </button>
            </section>
          )}
          {kind === "apply_findings" && <p className="mt-1 text-meta text-on-surface-muted">{t("ai.findingsUsed", { count: Math.min(chosen.length, MAX_FINDINGS) })}</p>}
          <label className="mt-3 block text-label">
            {t(kind === "change_request" ? "ai.instructionsChange" : "ai.instructions")}
            <textarea rows={3} maxLength={4_000} value={instructions} onChange={(e) => {
                setInstructions(e.target.value);
                setPreview(null);
              }}
              className={field}
            />
          </label>
          {dirty && <p className="mt-2 text-meta text-query">{t("ai.unsaved")}</p>}
          {missing && <p className="mt-2 text-meta text-on-surface-muted">{missing}</p>}
          <button type="button" className="btn mt-3" disabled={dirty || pending || missing !== null} onClick={() => void runPreview()}>
            {t("ai.preview")}
          </button>

          {preview && (
            <section className="mt-4 space-y-2 text-sm">
              <label className="block text-label">
                {t("ai.prompt")}
                <textarea ref={promptBox} readOnly rows={8} value={preview.prompt_text} className={`${field} font-mono text-sm`} />
              </label>
              {target === "chat" && <p className="text-meta text-on-surface-muted">{t("ai.chatFree")}</p>}
              <p className="text-meta text-on-surface-muted">{target === "local" ? t("ai.localFree") : estimate(preview)}</p>
              <p className="text-meta text-on-surface-muted">
                {t("ai.budgetLeft", { amount: usd.format(Number(preview.budget.monthly_remaining_usd)) })}
              </p>
              {target !== "chat" ? (
                <>
                  {target === "integrated" && preview.estimate.status !== "estimated" && (
                    <label className="flex items-center gap-1.5">
                      <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                      {t("ai.confirmUnknown")}
                    </label>
                  )}
                  <p className="text-meta text-on-surface-muted">{t(target === "local" ? "ai.runNoteLocal" : "ai.runNote")}</p>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={pending || (target === "integrated" && preview.estimate.status !== "estimated" && !confirmed)}
                    onClick={() => void run()}
                  >
                    {t("ai.run")}
                  </button>
                </>
              ) : (
                <>
                  <button type="button" className="btn" onClick={() => void copy(preview.prompt_text)}>
                    {t("ai.copy")}
                  </button>
                  <span role="status" className="ml-2 text-meta text-sourced">
                    {copied}
                  </span>
                </>
              )}
            </section>
          )}

          {target === "chat" && (
            <>
              <label className="mt-4 block text-label">
                {t("ai.pasteBack")}
                <textarea
                  rows={6}
                  value={answer}
                  onChange={(e) => {
                    setAnswer(e.target.value);
                    setChanges(null);
                    setBroken(false);
                  }}
                  aria-describedby={broken ? "ai-paste-broken" : undefined}
                  aria-invalid={broken || undefined}
                  className={`${field} font-mono text-sm`}
                />
              </label>
              {broken && (
                <p key={checks} id="ai-paste-broken" role="alert" className="text-meta text-query">
                  {t(slot ? "ai.pasteBrokenSlot" : "ai.pasteBroken")}
                </p>
              )}
              <p className="text-meta text-on-surface-muted">{t(slot ? "ai.pasteHintSlot" : "ai.pasteHint")}</p>
              <button
                type="button"
                className="btn mt-2"
                disabled={answer.trim() === ""}
                onClick={(e) => {
                  // Safari does not focus a clicked button; the error is read from here.
                  e.currentTarget.focus();
                  const next = slot ? parsePrompt(answer, slot) : parseAnswer(answer, draft);
                  setBroken(next === null);
                  setChecks((n) => n + 1);
                  setChanges(next);
                  setSource({ kind, target: "chat" });
                }}
              >
                {t("ai.showChanges")}
              </button>
            </>
          )}

          {changes && (
            <section aria-label={t("ai.changes")} className="mt-3 space-y-3 text-sm">
              {Object.keys(changes).length === 0 ? (
                <p>{t("ai.noChanges")}</p>
              ) : (
                <>
                  {slot && changes.prompt !== undefined && (
                    <div>
                      <p className="text-label font-semibold">{t("images.prompt")}</p>
                      <LineDiff before={slot.prompt} after={changes.prompt} />
                    </div>
                  )}
                  {FIELDS.filter((f) => changes[f] !== undefined).map((f) => (
                    <div key={f}>
                      <p className="text-label font-semibold">{t(`studio.fields.${f}`)}</p>
                      <LineDiff before={draft[f]} after={changes[f] ?? ""} />
                    </div>
                  ))}
                  {removedClaims.length > 0 && (
                    <div>
                      <p className="text-label font-semibold">{t("ai.removedClaims")}</p>
                      <ul aria-label={t("ai.removedClaims")} className="list-disc pl-5">
                        {removedClaims.map((c) => (
                          <li key={c}>{c}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <p className="text-meta text-on-surface-muted">{t("ai.acceptNote")}</p>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={readOnlyReason !== undefined || saving || blockedBy !== undefined}
                    title={blockedBy ? t(blockedKey(blockedBy)) : undefined}
                    aria-describedby={blockedBy}
                    onClick={() => void accept(changes)}
                  >
                    {t("ai.accept")}
                  </button>
                  {readOnlyReason && <p className="text-meta text-on-surface-muted">{readOnlyReason}</p>}
                </>
              )}
            </section>
          )}
          {error && (
            <p role="alert" className="mt-3 text-sm text-query">
              {error}
            </p>
          )}
          <div className="mt-4 flex justify-end">
            <button type="button" className="btn" onClick={close}>
              {t("ai.discard")}
            </button>
          </div>
        </dialog>
      )}
    </>
  );
}
