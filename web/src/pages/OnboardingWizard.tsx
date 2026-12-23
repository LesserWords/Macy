import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { PASSWORD_LENGTH, passwordFits } from "../lib/password";

export interface WizardCapability {
  slug: string;
  always_enabled: boolean;
  default_enabled: boolean;
}

export interface WizardPreset {
  name: string;
  label: string;
  description: string;
}

export interface SetupAnswers {
  email: string;
  password: string;
  workspace_name: string;
  workspace_slug: string;
  enabled_capabilities: string[];
  preset_name: string;
  llm_base_url: string;
  free_local: boolean;
  api_key: string;
  site_url: string;
}

export interface OnboardingWizardProps {
  capabilities: WizardCapability[];
  presets: WizardPreset[];
  busy: boolean;
  error: string | null;
  onFinish: (answers: SetupAnswers) => void;
}

const slugify = (name: string) =>
  name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

const isLoopback = (url: string) => {
  try {
    const host = new URL(url).hostname;
    return host === "localhost" || host === "[::1]" || /^127\./.test(host);
  } catch {
    return false;
  }
};

const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm";
const label = "block text-sm font-medium text-slate-700";

export function OnboardingWizard({ capabilities, presets, busy, error, onFinish }: OnboardingWizardProps) {
  const { t } = useTranslation();
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [refused, setRefused] = useState(false);
  const passwordField = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [caps, setCaps] = useState(() => capabilities.filter((c) => c.default_enabled || c.always_enabled).map((c) => c.slug));
  const [preset, setPreset] = useState(presets[0]?.name ?? "pocket_free");
  const [baseUrl, setBaseUrl] = useState("");
  const [freeLocal, setFreeLocal] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [site, setSite] = useState("");
  const chosen = presets.find((p) => p.name === preset);

  return (
    <form
      className="mx-auto mt-16 max-w-md space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
      onSubmit={(e) => {
        e.preventDefault();
        if (step === 1 && !passwordFits(password)) {
          setRefused(true);
          return passwordField.current?.focus();
        }
        if (step < 3) return setStep(step + 1);
        onFinish({
          email,
          password,
          workspace_name: name,
          workspace_slug: slugify(name),
          enabled_capabilities: capabilities.map((c) => c.slug).filter((s) => caps.includes(s)),
          preset_name: preset,
          llm_base_url: baseUrl,
          free_local: preset === "local_ollama" && !isLoopback(baseUrl) && freeLocal,
          api_key: apiKey,
          site_url: site,
        });
      }}
    >
      <h1 className="text-lg font-semibold text-slate-900">{t("wizard.title")}</h1>
      <p className="text-xs text-slate-500">{t("wizard.step", { step, total: 3 })}</p>
      {error && (
        <p role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      )}
      {step === 1 && (
        <>
          <p className="text-sm text-slate-600">{t("wizard.accountHint")}</p>
          <label className={label}>
            {t("auth.email")}
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={input} />
          </label>
          <label className={label}>
            {t("auth.password")}
            <input
              ref={passwordField}
              type="password"
              autoComplete="new-password"
              required
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setRefused(false);
              }}
              aria-invalid={refused}
              aria-describedby={refused ? "wizard-password-refused" : "wizard-password-hint"}
              className={`${input} aria-invalid:border-rose-600`}
            />
          </label>
          <p id="wizard-password-hint" className="text-xs text-slate-500">
            {t("auth.passwordRule", PASSWORD_LENGTH)}
          </p>
          {refused && (
            <p id="wizard-password-refused" role="alert" className="text-sm text-rose-600">
              {t("auth.passwordRefused", PASSWORD_LENGTH)}
            </p>
          )}
          <label className={label}>
            {t("wizard.workspace")}
            <input required value={name} onChange={(e) => setName(e.target.value)} className={input} />
          </label>
        </>
      )}
      {step === 2 && (
        <>
          <fieldset className="space-y-1 text-sm">
            <legend className="font-medium text-slate-700">{t("wizard.features")}</legend>
            {capabilities.map((c) => (
              <label key={c.slug} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  disabled={c.always_enabled}
                  checked={c.always_enabled || caps.includes(c.slug)}
                  onChange={(e) =>
                    setCaps((prev) => (e.target.checked ? [...prev, c.slug] : prev.filter((s) => s !== c.slug)))
                  }
                />
                {t(`settings.caps.${c.slug}`, { defaultValue: c.slug })}
              </label>
            ))}
          </fieldset>
          <label className={label}>
            {t("wizard.preset")}
            <select value={preset} onChange={(e) => setPreset(e.target.value)} className={input}>
              {presets.map((p) => (
                <option key={p.name} value={p.name}>
                  {t(`presetNames.${p.name}.label`, { defaultValue: p.label })}
                </option>
              ))}
            </select>
          </label>
          {chosen && <p className="text-xs text-slate-500">{t(`presetNames.${chosen.name}.description`, { defaultValue: chosen.description })}</p>}
          {preset === "local_ollama" && (
            <>
              <label className={label}>
                {t("wizard.baseUrl")}
                <input
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder="http://localhost:11434/v1"
                  aria-describedby="wizard-base-url-hint"
                  className={input}
                />
              </label>
              <p id="wizard-base-url-hint" className="text-xs text-slate-500">
                {t("wizard.baseUrlHint")}
              </p>
              {!isLoopback(baseUrl) && (
                <label className="flex items-start gap-2 text-sm text-slate-700">
                  <input type="checkbox" checked={freeLocal} onChange={(e) => setFreeLocal(e.target.checked)} className="mt-1" />
                  {t("wizard.freeLocal")}
                </label>
              )}
            </>
          )}
          <label className={label}>
            {t("wizard.apiKey")}
            <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} className={input} />
          </label>
          <p className="text-xs text-slate-500">{t("wizard.apiKeyHint")}</p>
        </>
      )}
      {step === 3 && (
        <>
          <label className={label}>
            {t("wizard.site")}
            <input
              type="url"
              value={site}
              onChange={(e) => setSite(e.target.value)}
              placeholder="https://"
              className={input}
            />
          </label>
          <p className="text-xs text-slate-500">{t("wizard.siteHint")}</p>
        </>
      )}
      <div className="flex justify-between">
        {step > 1 ? (
          <button type="button" onClick={() => setStep(step - 1)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">
            {t("wizard.back")}
          </button>
        ) : (
          <span />
        )}
        <button
          type="submit"
          disabled={busy}
          className="btn btn-primary"
        >
          {step < 3 ? t("wizard.next") : t("wizard.finish")}
        </button>
      </div>
    </form>
  );
}
