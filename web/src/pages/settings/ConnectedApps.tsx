import { CircleCheck, CircleDashed, CircleX, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

/** The server answers a saved value in its own form: decimals as strings, object keys reordered. */
const canonical = (value: unknown) =>
  JSON.stringify(value, (_key, v: unknown) =>
    typeof v === "number"
      ? String(v)
      : v && typeof v === "object" && !Array.isArray(v)
        ? Object.fromEntries(Object.entries(v).sort())
        : v,
  );

export interface FieldSpec {
  name: string;
  title: string;
  widget: string;
  is_secret: boolean;
  default: unknown;
  options: string[] | null;
}

export interface Integration {
  port: string;
  plugin: string;
  settings: Record<string, unknown>;
  secret_set: Record<string, boolean>;
  last_test_ok: boolean | null;
  last_tested_at?: string | null;
  /** Workspace whose key this app uses (ADR-046); the key itself never reaches the browser. */
  inherited_from?: { workspace_id: string; slug: string; name: string } | null;
}

type TestResult = { ok: boolean; message?: string; at?: string };
type AppState = "ok" | "failed" | "untested";

const STATE_STYLE: Record<AppState, { icon: LucideIcon; tone: string }> = {
  ok: { icon: CircleCheck, tone: "bg-sourced-soft text-sourced" },
  failed: { icon: CircleX, tone: "bg-strike-soft text-strike" },
  untested: { icon: CircleDashed, tone: "bg-query-soft text-query" },
};

function appState(item: Integration, results: Record<string, TestResult>): AppState {
  const ok = results[item.port]?.ok ?? item.last_test_ok;
  return ok === true ? "ok" : ok === false ? "failed" : "untested";
}

/** Apps whose latest test passed: the Settings tile counts these, not saved rows (M18-03 R3). */
export function verifiedCount(items: Integration[], results: Record<string, TestResult>): number {
  return items.filter((i) => appState(i, results) === "ok").length;
}

export interface Preset {
  name: string;
  label: string;
  description: string;
  ports: Record<string, string>;
}

export interface ConnectedAppsProps {
  items: Integration[];
  ports: Record<string, Array<{ plugin: string; fields: FieldSpec[] }>>;
  presets: Preset[];
  results: Record<string, TestResult>;
  onApplyPreset: (name: string) => void;
  onSave: (port: string, plugin: string, settings: Record<string, unknown>, secrets: Record<string, string>) => void;
  onTest: (port: string) => void;
  /** Other workspaces this member administers: candidates to inherit apps from. */
  parents: Array<{ workspace_id: string; name: string }>;
  onInherit: (parentWorkspaceId: string, replaceOwn: boolean) => void;
  onStopInheriting: (port: string) => void;
}

const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm";

function AppForm({ items, ports, onSave }: Pick<ConnectedAppsProps, "items" | "ports" | "onSave">) {
  const { t } = useTranslation();
  const portNames = Object.keys(ports);
  const [port, setPort] = useState(portNames[0] ?? "");
  const saved = items.find((i) => i.port === port);
  const [plugin, setPlugin] = useState(saved?.plugin ?? ports[port]?.[0]?.plugin ?? "");
  const fields = ports[port]?.find((p) => p.plugin === plugin)?.fields ?? [];
  const current = saved?.plugin === plugin ? saved : undefined;
  const initial = () =>
    Object.fromEntries(
      fields.filter((f) => !f.is_secret).map((f) => [f.name, current?.settings[f.name] ?? f.default]),
    );
  const [values, setValues] = useState<Record<string, unknown>>(initial);
  const [secrets, setSecrets] = useState<Record<string, string>>({});
  // A preset or an inherit changes the saved app under the form: follow it, or Save app undoes it (#313).
  const stored = JSON.stringify([port, saved?.plugin, saved?.settings]);
  const [seen, setSeen] = useState(stored);
  // What Save app sent, and the fields as they were then, until the saved app comes back.
  const [sent, setSent] = useState<Record<"posted" | "typed", Record<string, unknown>> | null>(null);
  const [version, setVersion] = useState(0);
  if (stored !== seen) {
    setSeen(stored);
    // Not when the person chose another app: `choose` already filled its values.
    if (JSON.parse(seen)[0] === port) {
      const next = saved?.plugin ?? plugin;
      const specs = ports[port]?.find((p) => p.plugin === next)?.fields ?? [];
      // The reload after this form's own save: what was typed since then stays.
      const fresh = specs.filter((f) => !f.is_secret).map((f) => [f.name, saved?.settings[f.name] ?? f.default] as const);
      // Any other saved values come from a preset or an inherit, also after a save that changed no setting.
      const own = next === plugin && fresh.every(([k, v]) => canonical(v) === canonical(sent?.posted[k]));
      const mine = own ? sent?.typed : undefined;
      setSent(null);
      setPlugin(next);
      setValues(
        Object.fromEntries(
          fresh.map(([k, v]) => [k, mine && JSON.stringify(values[k]) !== JSON.stringify(mine[k]) ? values[k] : v]),
        ),
      );
      if (!mine) {
        setSecrets({});
        setVersion((n) => n + 1);
      }
    }
  }

  const choose = (nextPort: string, nextPlugin: string) => {
    setSent(null);
    setPort(nextPort);
    setPlugin(nextPlugin);
    setSecrets({});
    const row = items.find((i) => i.port === nextPort && i.plugin === nextPlugin);
    const specs = ports[nextPort]?.find((p) => p.plugin === nextPlugin)?.fields ?? [];
    setValues(Object.fromEntries(specs.filter((f) => !f.is_secret).map((f) => [f.name, row?.settings[f.name] ?? f.default])));
  };

  const field = (f: FieldSpec) => {
    const set = (v: unknown) => setValues((prev) => ({ ...prev, [f.name]: v }));
    const value = values[f.name];
    if (f.is_secret)
      return (
        <input
          type="password"
          className={input}
          value={secrets[f.name] ?? ""}
          placeholder={current?.secret_set[f.name] ? t("apps.secretSaved") : ""}
          onChange={(e) => setSecrets((prev) => ({ ...prev, [f.name]: e.target.value }))}
        />
      );
    if (f.widget === "checkbox") return <input type="checkbox" checked={Boolean(value)} onChange={(e) => set(e.target.checked)} />;
    if (f.widget === "select")
      return (
        <select className={input} value={String(value ?? "")} onChange={(e) => set(e.target.value)}>
          {(f.options ?? []).map((o) => (
            <option key={o} value={o}>
              {t(`apps.options.${o}`, { defaultValue: o })}
            </option>
          ))}
        </select>
      );
    if (f.widget === "number")
      return <input type="number" className={input} value={Number(value ?? 0)} onChange={(e) => set(Number(e.target.value))} />;
    if (f.widget === "list") {
      const items = Array.isArray(value) ? (value as unknown[]).map(String) : [];
      const title = t(`apps.fields.${f.name}`, { defaultValue: f.title });
      return (
        <ul className="mt-1 space-y-1">
          {items.map((item, index) => (
            <li key={index} className="flex gap-2">
              <input
                className={input}
                aria-label={`${title} ${index + 1}`}
                value={item}
                onChange={(e) => set(items.map((x, i) => (i === index ? e.target.value : x)))}
              />
              <button
                type="button"
                className="btn"
                aria-label={t("apps.listField.remove", { field: `${title} ${index + 1}` })}
                onClick={() => set(items.filter((_, i) => i !== index))}
              >
                {t("apps.listField.removeShort")}
              </button>
            </li>
          ))}
          <li>
            <button type="button" className="btn" aria-label={t("apps.listField.add", { field: title })} onClick={() => set([...items, ""])}>
              {t("apps.listField.addShort")}
            </button>
          </li>
        </ul>
      );
    }
    if (f.widget === "json")
      return (
        <textarea
          className={input}
          defaultValue={JSON.stringify(value ?? {})}
          onBlur={(e) => {
            try {
              set(JSON.parse(e.target.value || "{}"));
            } catch {
              set(e.target.value);
            }
          }}
        />
      );
    return <input className={input} value={String(value ?? "")} onChange={(e) => set(e.target.value)} />;
  };

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        const filled = Object.fromEntries(Object.entries(secrets).filter(([, v]) => v.trim() !== ""));
        const clean = Object.fromEntries(
          Object.entries(values).map(([k, v]) => [
            k,
            fields.find((f) => f.name === k)?.widget === "list" && Array.isArray(v)
              ? v.map((x) => String(x).trim()).filter(Boolean)
              : v,
          ]),
        );
        onSave(port, plugin, clean, filled);
        setSent({ posted: clean, typed: values });
        setSecrets({});
      }}
    >
      <div className="grid grid-cols-2 gap-3">
        <label className="text-sm font-medium text-slate-700">
          {t("apps.port")}
          <select className={input} value={port} onChange={(e) => choose(e.target.value, items.find((i) => i.port === e.target.value)?.plugin ?? ports[e.target.value]?.[0]?.plugin ?? "")}>
            {portNames.map((p) => (
              <option key={p} value={p}>
                {t(`apps.ports.${p}`, { defaultValue: p })}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">
          {t("apps.plugin")}
          <select className={input} value={plugin} onChange={(e) => choose(port, e.target.value)}>
            {(ports[port] ?? []).map((p) => (
              <option key={p.plugin}>{p.plugin}</option>
            ))}
          </select>
        </label>
      </div>
      {/* ponytail: per-stage model maps keep their saved value; edit them via the CLI or MCP. */}
      {fields
        .filter((f) => f.widget !== "stage_models")
        .map((f) => (
          // The JSON field is uncontrolled, so a changed saved app remounts it.
          <label key={f.widget === "json" ? `${f.name} ${port} ${plugin} ${version}` : f.name} className="block text-sm font-medium text-slate-700">
            {t(`apps.fields.${f.name}`, { defaultValue: f.title })}
            {field(f)}
          </label>
        ))}
      <button type="submit" className="btn btn-primary">
        {t("apps.save")}
      </button>
    </form>
  );
}

// ADR-046: publisher and analytics_source always stay per workspace.
const INHERITABLE = ["llm", "news_search", "extractor", "keyword_provider", "feed_source"];

function InheritForm({ items, parents, onInherit }: Pick<ConnectedAppsProps, "items" | "parents" | "onInherit">) {
  const { t } = useTranslation();
  const [parent, setParent] = useState(parents[0]?.workspace_id ?? "");
  const [replaceOwn, setReplaceOwn] = useState(false);
  const owned = items
    .filter((i) => !i.inherited_from && INHERITABLE.includes(i.port))
    .map((i) => t(`apps.ports.${i.port}`, { defaultValue: i.port }));
  const submit = () => {
    if (replaceOwn && owned.length > 0 && !window.confirm(t("apps.replaceConfirm", { apps: owned.join(", ") }))) return;
    onInherit(parent, replaceOwn);
  };
  return (
    <div className="space-y-2">
      <div className="flex items-end gap-2">
        <label className="flex-1 text-sm font-medium text-slate-700">
          {t("apps.inheritFrom")}
          <select className={input} value={parent} onChange={(e) => setParent(e.target.value)}>
            {parents.map((p) => (
              <option key={p.workspace_id} value={p.workspace_id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={submit} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {t("apps.inherit")}
        </button>
      </div>
      <label className="flex items-center gap-2 text-xs text-slate-600">
        <input type="checkbox" checked={replaceOwn} onChange={(e) => setReplaceOwn(e.target.checked)} />
        {t("apps.replaceOwn")}
      </label>
      <p className="text-xs text-slate-500">{t("apps.inheritHint")}</p>
    </div>
  );
}

export function ConnectedApps(props: ConnectedAppsProps) {
  const { items, ports, presets, results, onApplyPreset, onSave, onTest, parents, onInherit, onStopInheriting } = props;
  const { t, i18n } = useTranslation();
  const [preset, setPreset] = useState(presets[0]?.name ?? "");
  const chosen = presets.find((p) => p.name === preset);
  const testedAt = (i: Integration) => results[i.port]?.at ?? i.last_tested_at;
  const when = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language, { dateStyle: "short", timeStyle: "short" }).format(new Date(iso));

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4">
      <h3 className="font-semibold text-slate-900">{t("apps.title")}</h3>
      <div className="flex items-end gap-2">
        <label className="flex-1 text-sm font-medium text-slate-700">
          {t("apps.preset")}
          <select className={input} value={preset} onChange={(e) => setPreset(e.target.value)}>
            {presets.map((p) => (
              <option key={p.name} value={p.name}>
                {t(`presetNames.${p.name}.label`, { defaultValue: p.label })}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => onApplyPreset(preset)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {t("apps.applyPreset")}
        </button>
      </div>
      {chosen && <p className="text-xs text-slate-500">{t(`presetNames.${chosen.name}.description`, { defaultValue: chosen.description })}</p>}
      {parents.length > 0 && <InheritForm key={parents.map((p) => p.workspace_id).join()} items={items} parents={parents} onInherit={onInherit} />}
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-semibold">{t("apps.verified", { ok: verifiedCount(items, results), count: items.length })}</p>
        {items.length > 0 && (
          <button type="button" onClick={() => items.forEach((i) => onTest(i.port))} className="btn">
            {t("apps.testAll")}
          </button>
        )}
      </div>
      <ul aria-label={t("apps.list")} className="divide-y divide-slate-100 text-sm">
        {items.map((i) => {
          const label = t(`apps.ports.${i.port}`, { defaultValue: i.port });
          const state = appState(i, results);
          const { icon: Icon, tone } = STATE_STYLE[state];
          const at = testedAt(i);
          return (
            <li key={i.port} className="flex items-center justify-between gap-2 py-2">
              <span>
                <span className="font-medium">{label}</span> · {i.plugin}
                {i.inherited_from && (
                  <span className="ml-2 text-xs text-on-surface-muted">{t("apps.inheritedFrom", { name: i.inherited_from.name })}</span>
                )}
              </span>
              <span className="flex items-center gap-2">
                {at && <span className="text-xs text-on-surface-muted">{t("apps.lastTest", { when: when(at) })}</span>}
                <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${tone}`}>
                  <Icon aria-hidden size={12} />
                  {t(`apps.${state}`)}
                </span>
                {results[i.port]?.message && <span className="text-xs text-rose-600">{results[i.port]?.message}</span>}
                <button
                  type="button"
                  aria-label={t("apps.test", { app: label })}
                  onClick={() => onTest(i.port)}
                  className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
                >
                  {t("apps.testShort")}
                </button>
                {i.inherited_from && (
                  <button
                    type="button"
                    aria-label={t("apps.stopInheriting", { app: label })}
                    onClick={() => onStopInheriting(i.port)}
                    className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
                  >
                    {t("apps.stopShort")}
                  </button>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {/* Remount when ports arrive: a deep link (M18-03 R4) can open this panel before they load. */}
      <AppForm key={Object.keys(ports).join()} items={items} ports={ports} onSave={onSave} />
    </section>
  );
}
