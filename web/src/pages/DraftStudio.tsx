import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { ApiError } from "../lib/api";

type EditableField = "title" | "meta_description" | "body_md";

export interface StudioDraft {
  draft: { id: string; revision: number; status: string; slug: string } & Record<EditableField, string>;
  claims: Array<{ idx: number; text: string; document_title: string | null; document_url: string | null }>;
  checklist: {
    verdict: string | null;
    score: number | null;
    checks: Record<string, { passed: boolean }>;
    findings: Array<{ criterion: string; severity: string; detail: string }>;
  };
  can_ask_ai_fix: boolean;
  publication: Record<string, unknown> | null;
  has_publisher: boolean;
}

interface DraftStudioProps {
  data: StudioDraft;
  error: ApiError | null;
  onSave: (changes: Partial<Record<EditableField, string>>) => void;
  onCheck: () => void;
  onFix: (criteria: string[]) => void;
  onApprove: () => void;
  onPublish: () => void;
}

type InspectorTab = "facts" | "quality" | "publish";
const FIELDS: EditableField[] = ["title", "meta_description", "body_md"];
const KNOWN_ERRORS = ["BUDGET_CAP_EXCEEDED", "PERMISSION_DENIED", "NOT_FOUND"];
const humanize = (key: string) => key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const btn = "rounded-lg px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-40";

function ErrorBanner({ error }: { error: ApiError }) {
  const { t } = useTranslation();
  const known = KNOWN_ERRORS.includes(error.code);
  return (
    <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
      <p className="font-medium">{known ? t(`studio.errors.${error.code}`) : error.message}</p>
      {error.recoveryHint && <p className="mt-1">{error.recoveryHint}</p>}
    </div>
  );
}

export function DraftStudio({ data, error, onSave, onCheck, onFix, onApprove, onPublish }: DraftStudioProps) {
  const { t } = useTranslation();
  const d = data.draft;
  const [fields, setFields] = useState<Record<EditableField, string>>({
    title: d.title,
    meta_description: d.meta_description,
    body_md: d.body_md,
  });
  const [saved, setSaved] = useState(false);
  const [tab, setTab] = useState<InspectorTab>("facts");
  const [confirming, setConfirming] = useState(false);
  const changes = Object.fromEntries(FIELDS.filter((f) => fields[f] !== d[f]).map((f) => [f, fields[f]]));
  const canPublish = data.has_publisher && (d.status === "approved" || d.status === "published");

  return (
    <div className="space-y-4">
      {error && <ErrorBanner error={error} />}
      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
          {FIELDS.map((f) => (
            <label key={f} className="block text-sm font-medium text-slate-700">
              {t(`studio.fields.${f}`)}
              {f === "body_md" ? (
                <textarea
                  rows={18}
                  value={fields[f]}
                  onChange={(e) => setFields({ ...fields, [f]: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 p-2 font-mono text-sm"
                />
              ) : (
                <input
                  value={fields[f]}
                  onChange={(e) => setFields({ ...fields, [f]: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              )}
            </label>
          ))}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={Object.keys(changes).length === 0}
              onClick={() => {
                onSave(changes);
                setSaved(true);
              }}
              className={`${btn} bg-slate-900 text-white`}
            >
              {t("studio.save")}
            </button>
            {d.status === "draft" && (
              <button type="button" onClick={onCheck} className={`${btn} border border-slate-300`}>
                {t("studio.checkAgain")}
              </button>
            )}
            {(saved || d.status === "draft") && <p className="text-sm text-slate-500">{t("studio.needsCheck")}</p>}
          </div>
        </section>

        <aside className="rounded-xl border border-slate-200 bg-white p-4">
          <div role="tablist" className="mb-3 flex gap-1">
            {(["facts", "quality", "publish"] as InspectorTab[]).map((id) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                onClick={() => setTab(id)}
                className={`${btn} ${tab === id ? "bg-slate-100 text-slate-900" : "text-slate-500"}`}
              >
                {t(`studio.tabs.${id}`)}
              </button>
            ))}
          </div>

          {tab === "facts" && (
            <ul className="space-y-3 text-sm">
              {data.claims.map((c) => (
                <li key={c.idx}>
                  <p className="text-slate-800">{c.text}</p>
                  {c.document_url ? (
                    <p className="mt-1 text-xs">
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-700">
                        {t("studio.verifiedSource")}
                      </span>{" "}
                      <a href={c.document_url} target="_blank" rel="noreferrer" className="underline">
                        {c.document_title ?? c.document_url}
                      </a>
                    </p>
                  ) : (
                    <span className="mt-1 inline-block rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-700">
                      {t("studio.noSource")}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}

          {tab === "quality" && (
            <div className="space-y-3 text-sm">
              <ul className="space-y-1">
                {Object.entries(data.checklist.checks).map(([name, check]) => (
                  <li key={name}>
                    <span aria-hidden="true">{check.passed ? "✅" : "⚠️"}</span>{" "}
                    <span>{t(`studio.checks.${name}`, { defaultValue: humanize(name) })}</span>
                  </li>
                ))}
              </ul>
              {data.checklist.findings.map((f) => (
                <div key={f.criterion} className="rounded-lg border border-slate-200 p-3">
                  <p className="font-medium">{t(`studio.criteria.${f.criterion}`, { defaultValue: humanize(f.criterion) })}</p>
                  <p className="text-slate-600">{f.detail}</p>
                  <button
                    type="button"
                    disabled={!data.can_ask_ai_fix}
                    onClick={() => onFix([f.criterion])}
                    className={`${btn} mt-2 border border-slate-300`}
                  >
                    {t("studio.askAiFix")}
                  </button>
                </div>
              ))}
              <p className="text-xs text-slate-500">
                {data.can_ask_ai_fix ? t("studio.fixRewrites") : t("studio.fixLimit")}
              </p>
            </div>
          )}

          {tab === "publish" && (
            <div className="space-y-2 text-sm">
              {d.status === "pass" && (
                <button type="button" onClick={onApprove} className={`${btn} border border-slate-300`}>
                  {t("studio.approve")}
                </button>
              )}
              <p className="text-slate-600">{canPublish ? t("studio.publishReady") : t("studio.publishNotReady")}</p>
              <button
                type="button"
                disabled={!canPublish}
                onClick={() => setConfirming(true)}
                className={`${btn} bg-slate-900 text-white`}
              >
                {t("studio.publish")}
              </button>
            </div>
          )}
        </aside>
      </div>

      {confirming && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 flex items-center justify-center bg-slate-900/40">
          <div className="max-w-sm rounded-xl bg-white p-5 shadow-lg">
            <p className="text-sm text-slate-800">{t("studio.publishConfirm", { title: d.title })}</p>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setConfirming(false)} className={`${btn} border border-slate-300`}>
                {t("studio.cancel")}
              </button>
              <button
                type="button"
                onClick={() => {
                  setConfirming(false);
                  onPublish();
                }}
                className={`${btn} bg-slate-900 text-white`}
              >
                {t("studio.publishYes")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
