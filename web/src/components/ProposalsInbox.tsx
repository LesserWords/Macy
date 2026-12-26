import { useTranslation } from "react-i18next";
import { blockedKey } from "../lib/status";
import { LineDiff } from "./LineDiff";

export interface AiProposal {
  id: string;
  body_md: string;
  title: string | null;
  meta_description: string | null;
  note: string | null;
  /** Made against an older revision or body than the saved one. */
  stale: boolean;
  /** `image_prompt`: `body_md` is the new prompt of image slot `slot_id` (#211). */
  kind?: "draft_edit" | "image_prompt";
  slot_id?: string | null;
}

type Field = "title" | "meta_description" | "body_md";
const FIELDS: Field[] = ["title", "meta_description", "body_md"];

interface ProposalsInboxProps {
  draft: Record<Field, string>;
  proposals: AiProposal[];
  /** The draft's image slots, to diff a slot proposal against the saved prompt. */
  slots?: { id: string; prompt: string }[];
  /** Set when this member may read but not accept or discard. */
  readOnlyReason?: string;
  onAccept: (id: string, confirmStale: boolean) => void;
  onDiscard: (id: string) => void;
  /** Id of the element that says why accepting is blocked (unsaved text in the Studio). */
  blockedBy?: string;
}

/** Edits an open chat sent over MCP (M18-06 S15, ADR-047): diff, then accept once or discard. */
export function ProposalsInbox({ draft, proposals, slots = [], readOnlyReason, onAccept, onDiscard, blockedBy }: ProposalsInboxProps) {
  const { t } = useTranslation();
  if (proposals.length === 0) return null;
  const blocked = { disabled: readOnlyReason !== undefined, title: readOnlyReason };
  const stop = blockedBy ? { disabled: true, title: t(blockedKey(blockedBy)), "aria-describedby": blockedBy } : {};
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
            {p.kind === "image_prompt" ? (
              <div>
                <p className="text-label font-semibold">{t("proposals.slotPrompt", { id: p.slot_id })}</p>
                <LineDiff before={slots.find((s) => s.id === p.slot_id)?.prompt ?? ""} after={p.body_md} />
              </div>
            ) : (
              FIELDS.filter((f) => p[f] !== null && p[f] !== draft[f]).map((f) => (
                <div key={f}>
                  <p className="text-label font-semibold">{t(`studio.fields.${f}`)}</p>
                  <LineDiff before={draft[f]} after={p[f] ?? ""} />
                </div>
              ))
            )}
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-primary" onClick={() => onAccept(p.id, p.stale)} {...blocked} {...stop}>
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
