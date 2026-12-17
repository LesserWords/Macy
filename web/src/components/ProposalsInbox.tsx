import { useTranslation } from "react-i18next";
import { lineDiff } from "../lib/diff";

export interface AiProposal {
  id: string;
  body_md: string;
  title: string | null;
  meta_description: string | null;
  note: string | null;
  /** Made against an older revision or body than the saved one. */
  stale: boolean;
}

type Field = "title" | "meta_description" | "body_md";
const FIELDS: Field[] = ["title", "meta_description", "body_md"];

interface ProposalsInboxProps {
  draft: Record<Field, string>;
  proposals: AiProposal[];
  /** Set when this member may read but not accept or discard. */
  readOnlyReason?: string;
  onAccept: (id: string, confirmStale: boolean) => void;
  onDiscard: (id: string) => void;
}

/** Edits an open chat sent over MCP (M18-06 S15, ADR-047): diff, then accept once or discard. */
export function ProposalsInbox({ draft, proposals, readOnlyReason, onAccept, onDiscard }: ProposalsInboxProps) {
  const { t } = useTranslation();
  if (proposals.length === 0) return null;
  const blocked = { disabled: readOnlyReason !== undefined, title: readOnlyReason };
  return (
    <section aria-labelledby="proposals-title" className="mb-5 space-y-4 rounded-lg border border-rule bg-surface p-4">
      <h2 id="proposals-title" className="text-label font-semibold">
        {t("proposals.title", { count: proposals.length })}
      </h2>
      <p className="text-meta text-on-surface-muted">{t("proposals.hint")}</p>
      <ul className="space-y-4">
        {proposals.map((p) => (
          <li key={p.id} className="space-y-2 border-t border-rule pt-3 text-sm">
            {p.stale && <p className="text-meta font-semibold text-query">{t("proposals.stale")}</p>}
            {p.note && <p>{p.note}</p>}
            {FIELDS.filter((f) => p[f] !== null && p[f] !== draft[f]).map((f) => (
              <div key={f}>
                <p className="text-label font-semibold">{t(`studio.fields.${f}`)}</p>
                <pre className="whitespace-pre-wrap rounded-sm bg-surface-sunk p-2 font-mono text-sm">
                  {lineDiff(draft[f], p[f] ?? "").map((l, i) =>
                    l.op === "same" ? (
                      <span key={i} className="block">
                        {l.line}
                      </span>
                    ) : l.op === "add" ? (
                      <ins key={i} className="block bg-sourced-soft no-underline">
                        <span aria-hidden>+ </span>
                        <span className="sr-only">{t("ai.added")} </span>
                        {l.line}
                      </ins>
                    ) : (
                      <del key={i} className="block bg-query-soft">
                        <span aria-hidden>− </span>
                        <span className="sr-only">{t("ai.removed")} </span>
                        {l.line}
                      </del>
                    ),
                  )}
                </pre>
              </div>
            ))}
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-primary" onClick={() => onAccept(p.id, p.stale)} {...blocked}>
                {p.stale ? t("proposals.acceptStale") : t("proposals.accept")}
              </button>
              <button type="button" className="btn" onClick={() => onDiscard(p.id)} {...blocked}>
                {t("proposals.discard")}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
