import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface Source {
  id: string;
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

interface SourcesSettingsProps {
  sources: Source[];
  onSave: (payload: Record<string, unknown>) => void;
  onToggle: (sourceId: string, enabled: boolean) => void;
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

export function SourcesSettings({ sources, onSave, onToggle }: SourcesSettingsProps) {
  const { t, i18n } = useTranslation();
  const blank = { name: "", url: "", fetch_mode: "feed", feed_url: "", tier: 1, role: "news", locales: i18n.language };
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState(blank);
  const set = (key: keyof typeof blank) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: key === "tier" ? Number(e.target.value) : e.target.value });

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-sm">
      <h3 className="font-medium">{t("settings.sources.title")}</h3>
      <p className="text-slate-600">{t("settings.sources.help")}</p>
      <ul aria-label={t("settings.sources.list")} className="space-y-1">
        {sources.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-2">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                aria-label={t("settings.sources.use", { name: s.name })}
                checked={s.enabled}
                onChange={(e) => onToggle(s.id, e.target.checked)}
              />
              <span>
                {s.name} <span className="text-slate-500">({s.domain}) · {s.role}</span>
              </span>
            </label>
            <button
              type="button"
              aria-label={t("settings.sources.edit", { name: s.name })}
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
              className="text-xs underline"
            >
              {t("settings.sources.editShort")}
            </button>
          </li>
        ))}
      </ul>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="flex flex-col">
          {t("settings.sources.name")}
          <input value={form.name} onChange={set("name")} className={field} />
        </label>
        <label className="flex flex-col">
          {t("settings.sources.url")}
          <input type="url" value={form.url} onChange={set("url")} className={field} />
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
          className="rounded-lg bg-slate-900 px-3 py-1.5 text-white"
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
