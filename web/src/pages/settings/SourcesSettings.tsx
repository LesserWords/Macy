import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface Source {
  id: string;
  workspace_id: string | null; // null: a shared source of the industry pack
  name: string;
  domain: string;
  url: string;
  fetch_mode: string;
  feed_url: string | null;
  tier: number | null;
  role: string | null;
  locales: string[];
  topics: string[] | null;
  enabled: boolean;
}

export interface SourceCheck {
  source_id: string;
  name: string;
  status: "ok" | "no_records" | "disabled" | "error";
  dated_records_count: number;
  error: string | null;
}

interface SourcesSettingsProps {
  sources: Source[];
  onSave: (payload: Record<string, unknown>) => void;
  onToggle: (sourceId: string, enabled: boolean) => void;
  onVerify?: () => Promise<SourceCheck[] | null>;
  /** A saved change is being read again: the rows on screen may be the old ones. */
  reloading?: boolean;
}

const ROLES = ["news", "company", "data", "management"];
const field = "rounded-lg border border-slate-200 px-2 py-1 text-sm";

function hostOf(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

// The asterisk is CSS only, so labels keep their plain accessible names.
const requiredMark = "after:ml-0.5 after:text-strike after:content-['*']";

export function SourcesSettings({ sources, onSave, onToggle, onVerify, reloading }: SourcesSettingsProps) {
  const { t, i18n } = useTranslation();
  const blank = { name: "", url: "", fetch_mode: "feed", feed_url: "", tier: 1, role: "news", locales: i18n.language };
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState(blank);
  const [errors, setErrors] = useState<{ name?: string; url?: string }>({});
  const [checks, setChecks] = useState<SourceCheck[] | null>(null);
  const [checking, setChecking] = useState(false);
  // Errors sit next to their field and are its accessible description (M18-04 Y6).
  const fieldError = (key: "name" | "url") =>
    errors[key] ? { "aria-invalid": true, "aria-describedby": `source-${key}-error` } : {};
  const errorText = (key: "name" | "url") =>
    errors[key] && (
      <span id={`source-${key}-error`} className="text-meta text-strike">
        {errors[key]}
      </span>
    );
  const set = (key: keyof typeof blank) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: key === "tier" ? Number(e.target.value) : e.target.value });

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-sm">
      <h3 className="font-medium">{t("settings.sources.title")}</h3>
      <p className="text-slate-600">{t("settings.sources.help")}</p>
      <p className="text-meta text-on-surface-muted">{t("settings.sources.requiredHint")}</p>
      {reloading && (
        <p id="sources-reloading" role="status" className="text-meta text-on-surface-muted">
          {t("settings.sources.reloading")}
        </p>
      )}
      {sources.some((s) => s.workspace_id === null) && (
        <p id="source-shared-reason" className="text-meta text-on-surface-muted">
          {t("settings.sources.sharedReason")}
        </p>
      )}
      <ul aria-label={t("settings.sources.list")} className="space-y-1">
        {sources.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-2">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                aria-label={t("settings.sources.use", { name: s.name })}
                aria-describedby={s.workspace_id === null ? "source-shared-reason" : undefined}
                checked={s.enabled}
                onChange={(e) => onToggle(s.id, e.target.checked)}
              />
              <span>
                {s.name} <span className="text-slate-500">({s.domain}) · {s.role}</span>
              </span>
            </label>
            {s.workspace_id === null ? (
              <span className="text-meta text-on-surface-muted">{t("settings.sources.shared")}</span>
            ) : (
              <button
                type="button"
                aria-label={t("settings.sources.edit", { name: s.name })}
                disabled={reloading}
                aria-describedby={reloading ? "sources-reloading" : undefined}
                onClick={() => {
                  setEditing(s.id);
                  setForm({
                    name: s.name,
                    url: s.url,
                    fetch_mode: s.fetch_mode,
                    feed_url: s.feed_url ?? "",
                    tier: s.tier ?? 1,
                    role: s.role ?? "news",
                    locales: s.locales.join(", "),
                  });
                }}
                className="text-xs underline disabled:opacity-40"
              >
                {t("settings.sources.editShort")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {onVerify && (
        <div className="space-y-2">
          <button
            type="button"
            disabled={checking}
            onClick={async () => {
              setChecking(true);
              setChecks(await onVerify());
              setChecking(false);
            }}
            className="btn"
          >
            {checking ? t("settings.sources.checking") : t("settings.sources.checkAll")}
          </button>
          {checks && (
            <ul aria-label={t("settings.sources.checkResults")} className="space-y-1" aria-live="polite">
              {checks.map((c) => (
                <li key={c.source_id} className={c.status === "ok" ? "text-sourced" : c.status === "disabled" ? "text-slate-500" : "text-strike"}>
                  {c.name}: {t(`settings.sources.checkStatus.${c.status}`, { count: c.dated_records_count, error: c.error })}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="flex flex-col">
          <span className={requiredMark}>{t("settings.sources.name")}</span>
          <input required value={form.name} onChange={set("name")} className={field} {...fieldError("name")} />
          {errorText("name")}
        </label>
        <label className="flex flex-col">
          <span className={requiredMark}>{t("settings.sources.url")}</span>
          <input required type="url" value={form.url} onChange={set("url")} className={field} {...fieldError("url")} />
          {errorText("url")}
        </label>
        <label className="flex flex-col">
          {t("settings.sources.fetchMode")}
          <select value={form.fetch_mode} onChange={set("fetch_mode")} className={field}>
            <option value="feed">{t("settings.sources.modes.feed")}</option>
            <option value="site_search">{t("settings.sources.modes.site_search")}</option>
          </select>
        </label>
        {form.fetch_mode === "feed" && (
          <label className="flex flex-col">
            {t("settings.sources.feedUrl")}
            <input type="url" value={form.feed_url} onChange={set("feed_url")} className={field} />
          </label>
        )}
        <label className="flex flex-col">
          {t("settings.sources.tier")}
          <select value={form.tier} onChange={set("tier")} className={field}>
            {[1, 2, 3].map((n) => (
              <option key={n} value={n}>
                {t(`settings.sources.tiers.${n}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col">
          {t("settings.sources.role")}
          <select value={form.role} onChange={set("role")} className={field}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {t(`settings.sources.roles.${r}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col">
          {t("settings.sources.locales")}
          <input value={form.locales} onChange={set("locales")} className={field} />
        </label>
      </div>
      <div className="flex gap-3">
        <button
          type="button"
          onClick={() => {
            const next = {
              name: form.name.trim() ? undefined : t("settings.sources.nameRequired"),
              url: /^https?:\/\/\S+$/.test(form.url.trim()) ? undefined : t("settings.sources.urlRequired"),
            };
            setErrors(next);
            if (next.name || next.url) return;
            onSave({
              source_id: editing ?? undefined,
              name: form.name,
              url: form.url,
              domain: hostOf(form.url),
              fetch_mode: form.fetch_mode,
              feed_url: form.fetch_mode === "feed" && form.feed_url ? form.feed_url : null,
              tier: form.tier,
              role: form.role,
              locales: form.locales.split(",").map((l) => l.trim()).filter(Boolean),
            });
            setEditing(null);
            setForm(blank);
          }}
          className="btn btn-primary"
        >
          {t("settings.sources.save")}
        </button>
        {editing && (
          <button
            type="button"
            onClick={() => {
              setEditing(null);
              setForm(blank);
            }}
            className="underline"
          >
            {t("settings.sources.cancel")}
          </button>
        )}
      </div>
    </section>
  );
}
