import { useId, useState, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";
import { WORKSPACE_COLORS, isHexColor } from "../../lib/workspaceColor";

export interface WorkspaceColorProps {
  color: string | null;
  fallback: string;
  onSave: (color: string | null) => Promise<boolean>;
}

const Swatch = ({ hex }: { hex: string }) => (
  <span
    aria-hidden
    className="h-3.5 w-3.5 shrink-0 rounded-full bg-[var(--ws)] ring-1 ring-on-surface-muted"
    style={{ "--ws": hex } as CSSProperties}
  />
);

export function WorkspaceColor({ color, fallback, onSave }: WorkspaceColorProps) {
  const { t } = useTranslation();
  const savedLower = color?.toLowerCase() ?? null;
  const isPreset = savedLower !== null && WORKSPACE_COLORS.some((c) => c.hex === savedLower);
  const [selected, setSelected] = useState<string | null>(savedLower === null ? null : isPreset ? savedLower : "custom");
  const [custom, setCustom] = useState(savedLower && !isPreset ? savedLower : "");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<"saved" | "failed" | null>(null);
  const inputId = useId();
  const errId = useId();

  const trimmed = custom.trim();
  const invalid = selected === "custom" && !isHexColor(trimmed);
  const effective = selected === "custom" ? (isHexColor(trimmed) ? trimmed.toLowerCase() : fallback) : (selected ?? fallback);
  const pick = (next: string | null) => {
    // Not a disabled fieldset: that drops keyboard focus from the radio to the page body.
    if (busy) return;
    setSelected(next);
    setCustom("");
    setResult(null);
  };
  const options = [
    { key: "default", value: null as string | null, hex: fallback, label: t("settings.color.default") },
    ...WORKSPACE_COLORS.map((c) => ({ key: c.id, value: c.hex as string | null, hex: c.hex, label: t(`settings.color.names.${c.id}`) })),
  ];

  return (
    <section className="space-y-3 rounded-xl border border-rule bg-surface p-5">
      <div>
        <h3 className="font-medium">{t("settings.color.title")}</h3>
        <p className="mt-1 text-sm text-on-surface-muted">{t("settings.color.help")}</p>
      </div>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (invalid || busy) return;
          setBusy(true);
          setResult(null);
          const ok = await onSave(selected === "custom" ? trimmed.toLowerCase() : selected);
          setBusy(false);
          setResult(ok ? "saved" : "failed");
        }}
      >
        <fieldset className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <legend className="sr-only">{t("settings.color.choose")}</legend>
          {options.map((o) => (
            <label
              key={o.key}
              className="flex min-h-8 cursor-pointer items-center gap-2 rounded-sm border border-rule px-2.5 py-1 text-label text-on-surface"
            >
              <input type="radio" name="workspace-color" checked={selected === o.value} onChange={() => pick(o.value)} />
              <Swatch hex={o.hex} />
              <span>{o.label}</span>
            </label>
          ))}
        </fieldset>
        <div className="max-w-xs space-y-1">
          <label htmlFor={inputId} className="block text-label text-on-surface">
            {t("settings.color.custom")}
          </label>
          <input
            id={inputId}
            type="text"
            value={custom}
            readOnly={busy}
            placeholder={effective}
            aria-invalid={invalid || undefined}
            aria-describedby={invalid ? errId : undefined}
            onChange={(e) => {
              const next = e.target.value;
              setCustom(next);
              // An emptied field goes back to the saved preset, never silently to Default.
              setSelected(next.trim() === "" && (isPreset || savedLower === null) ? savedLower : "custom");
              setResult(null);
            }}
            className="w-full rounded-sm border border-rule bg-surface px-2.5 py-1.5 text-on-surface"
          />
          {invalid && <p id={errId} className="text-meta text-strike">{t("settings.color.invalid")}</p>}
        </div>
        <div className="flex items-center gap-3">
          <button type="submit" disabled={invalid} aria-disabled={busy || undefined} className="btn btn-primary shrink-0">
            {t("settings.color.save")}
          </button>
          <p role="status" className="text-meta text-sourced">{result === "saved" ? t("settings.color.saved") : ""}</p>
          {result === "failed" && (
            <p role="alert" className="text-meta text-strike">{t("settings.color.failed")}</p>
          )}
        </div>
      </form>
    </section>
  );
}
