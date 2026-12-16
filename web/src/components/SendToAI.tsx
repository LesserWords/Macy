import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { lineDiff } from "../lib/diff";

export type AiKind = "apply_findings" | "change_request" | "improve" | "simplify" | "seo_optimize" | "adapt_brand";
export type FindingRef = { source: "quality" | "review"; index: number };
export type AiField = "title" | "meta_description" | "body_md";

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
}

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
  /** Resolves `false` when the save failed, so the dialog stays open. */
  onAccept: (changes: Partial<Record<AiField, string>>) => void | boolean | Promise<boolean>;
}

const KINDS: AiKind[] = ["apply_findings", "change_request", "improve", "simplify", "seo_optimize", "adapt_brand"];
const FIELDS: AiField[] = ["title", "meta_description", "body_md"];
const field = "mt-1 w-full rounded-sm border border-rule bg-surface px-3 py-2 text-body text-on-surface";

/** The answer is a `ContentDraft` as JSON (optionally fenced) or plain Markdown for the body. */
function parseAnswer(text: string, draft: Record<AiField, string>): Partial<Record<AiField, string>> {
  const raw = text.trim().replace(/^```(?:json)?\s*\n/i, "").replace(/\n```$/, "");
  let next: Partial<Record<AiField, string>> = { body_md: raw };
  try {
    const json: unknown = JSON.parse(raw);
    if (json && typeof json === "object" && typeof (json as Record<string, unknown>).body_md === "string") {
      next = Object.fromEntries(FIELDS.map((f) => [f, (json as Record<string, unknown>)[f]]).filter(([, v]) => typeof v === "string"));
    }
  } catch {
    // not JSON: the whole answer is the body
  }
  return Object.fromEntries(FIELDS.filter((f) => next[f] !== undefined && next[f] !== draft[f]).map((f) => [f, next[f]]));
}

/** Send to AI dialog (M18-06 S3b, ADR-047): prompt preview, copy, paste back, diff, accept. */
export function SendToAI({ draft, findings, claims: _claims, dirty, readOnlyReason, onPreview, onAccept }: SendToAIProps) {
  const { t, i18n } = useTranslation();
  const usd = new Intl.NumberFormat(i18n.language, { style: "currency", currency: "USD" });
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<AiKind>("improve");
  const [instructions, setInstructions] = useState("");
  const [preview, setPreview] = useState<AiPreview | null>(null);
  const [pending, setPending] = useState(false);
  const [copied, setCopied] = useState(false);
  const [answer, setAnswer] = useState("");
  const [changes, setChanges] = useState<Partial<Record<AiField, string>> | null>(null);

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
  };
  const runPreview = async () => {
    setPending(true);
    try {
      setPreview(
        await onPreview({
          kind,
          instructions: instructions.trim() || undefined,
          findings: kind === "apply_findings" ? findings : [],
        }),
      );
      setCopied(false);
    } catch {
      // the App shows the error banner; the dialog stays open
    } finally {
      setPending(false);
    }
  };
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
            {(["chat", "integrated", "local"] as const).map((target) => (
              <label key={target} className="flex items-center gap-1.5">
                <input type="radio" name="ai-target" checked={target === "chat"} disabled={target !== "chat"} readOnly />
                {t(`ai.targets.${target}`)}
              </label>
            ))}
          </fieldset>
          <label className="mt-3 block text-label">
            {t("ai.action")}
            <select value={kind} onChange={(e) => setKind(e.target.value as AiKind)} className={field}>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {t(`ai.kinds.${k}`)}
                </option>
              ))}
            </select>
          </label>
          {kind === "apply_findings" && <p className="mt-1 text-meta text-on-surface-muted">{t("ai.findingsUsed", { count: findings.length })}</p>}
          <label className="mt-3 block text-label">
            {t("ai.instructions")}
            <textarea rows={3} maxLength={4_000} value={instructions} onChange={(e) => setInstructions(e.target.value)} className={field} />
          </label>
          {dirty && <p className="mt-2 text-meta text-query">{t("ai.unsaved")}</p>}
          <button type="button" className="btn mt-3" disabled={dirty || pending} onClick={() => void runPreview()}>
            {t("ai.preview")}
          </button>

          {preview && (
            <section className="mt-4 space-y-2 text-sm">
              <label className="block text-label">
                {t("ai.prompt")}
                <textarea readOnly rows={8} value={preview.prompt_text} className={`${field} font-mono text-sm`} />
              </label>
              <p className="text-meta text-on-surface-muted">{t("ai.chatFree")}</p>
              <p className="text-meta text-on-surface-muted">{estimate(preview)}</p>
              <p className="text-meta text-on-surface-muted">
                {t("ai.budgetLeft", { amount: usd.format(Number(preview.budget.monthly_remaining_usd)) })}
              </p>
              <button
                type="button"
                className="btn"
                onClick={() => void navigator.clipboard?.writeText(preview.prompt_text).then(() => setCopied(true))}
              >
                {t("ai.copy")}
              </button>
              {copied && <span className="ml-2 text-meta text-sourced">{t("ai.copied")}</span>}
            </section>
          )}

          <label className="mt-4 block text-label">
            {t("ai.pasteBack")}
            <textarea
              rows={6}
              value={answer}
              onChange={(e) => {
                setAnswer(e.target.value);
                setChanges(null);
              }}
              className={`${field} font-mono text-sm`}
            />
          </label>
          <p className="text-meta text-on-surface-muted">{t("ai.pasteHint")}</p>
          <button type="button" className="btn mt-2" disabled={answer.trim() === ""} onClick={() => setChanges(parseAnswer(answer, draft))}>
            {t("ai.showChanges")}
          </button>

          {changes && (
            <section aria-label={t("ai.changes")} className="mt-3 space-y-3 text-sm">
              {Object.keys(changes).length === 0 ? (
                <p>{t("ai.noChanges")}</p>
              ) : (
                <>
                  {FIELDS.filter((f) => changes[f] !== undefined).map((f) => (
                    <div key={f}>
                      <p className="text-label font-semibold">{t(`studio.fields.${f}`)}</p>
                      <pre className="whitespace-pre-wrap rounded-sm bg-surface-sunk p-2 font-mono text-sm">
                        {lineDiff(draft[f], changes[f] ?? "").map((l, i) =>
                          l.op === "same" ? (
                            <div key={i}>{l.line}</div>
                          ) : l.op === "add" ? (
                            <ins key={i} className="block bg-sourced-soft no-underline">
                              {l.line}
                            </ins>
                          ) : (
                            <del key={i} className="block bg-query-soft">
                              {l.line}
                            </del>
                          ),
                        )}
                      </pre>
                    </div>
                  ))}
                  <p className="text-meta text-on-surface-muted">{t("ai.acceptNote")}</p>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={readOnlyReason !== undefined}
                    title={readOnlyReason}
                    onClick={() => {
                      onAccept(changes);
                      close();
                    }}
                  >
                    {t("ai.accept")}
                  </button>
                </>
              )}
            </section>
          )}
          <div className="mt-4 flex justify-end">
            <button type="button" className="btn" onClick={close}>
              {t("ai.close")}
            </button>
          </div>
        </dialog>
      )}
    </>
  );
}
