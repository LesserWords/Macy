import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface DraftImport {
  body_md: string;
  format: string;
  adapt: boolean;
  deterministic_only: boolean;
}

const FORMATS = ["blog", "blog-short", "blog-long"];

export interface ImportDraftProps {
  canImport: boolean;
  onImport: (draft: DraftImport) => Promise<void>;
  error?: string | null;
}

/** Bring a draft written elsewhere to Gate 2; it still needs a human approval (M18-06 S14). */
export function ImportDraft({ canImport, onImport, error }: ImportDraftProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState("");
  const [format, setFormat] = useState("blog");
  const [adapt, setAdapt] = useState(false);
  const [pending, setPending] = useState(false);

  return (
    <div className="space-y-2">
      <button
        type="button"
        className="btn w-fit"
        disabled={!canImport}
        aria-expanded={open}
        aria-describedby={canImport ? undefined : "import-draft-reason"}
        onClick={() => setOpen(!open)}
      >
        {t("importDraft.open")}
      </button>
      {!canImport && (
        <p id="import-draft-reason" className="text-meta text-on-surface-muted">
          {t("importDraft.viewer")}
        </p>
      )}
      {open && canImport && (
        <form
          aria-label={t("importDraft.open")}
          className="lane max-w-2xl space-y-3 p-4"
          onSubmit={async (e) => {
            e.preventDefault();
            if (pending) return;
            setPending(true);
            try {
              await onImport({ body_md: body, format, adapt, deterministic_only: true });
            } finally {
              setPending(false);
            }
          }}
        >
          <label className="block text-sm font-medium">
            {t("importDraft.body")}
            <textarea
              required
              maxLength={200_000}
              rows={10}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm"
            />
          </label>
          <label className="block text-sm font-medium">
            {t("importDraft.format")}
            <select value={format} onChange={(e) => setFormat(e.target.value)} className="ml-2 rounded-lg border border-slate-200 px-2 py-1">
              {FORMATS.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={adapt} onChange={(e) => setAdapt(e.target.checked)} />
            {t("importDraft.adapt")}
          </label>
          {adapt && <p className="text-meta text-query">{t("importDraft.adaptCost")}</p>}
          <p className="text-meta text-on-surface-muted">{t("importDraft.gate")}</p>
          {error && (
            <p role="alert" className="text-meta text-strike">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary" disabled={pending}>
            {t("importDraft.submit")}
          </button>
        </form>
      )}
    </div>
  );
}
