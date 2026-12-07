import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface BrandProfile {
  voice: string;
  positioning: string;
  prohibited_phrases?: string[];
  [key: string]: unknown;
}

interface BrandSettingsProps {
  brand: BrandProfile | null;
  onSave: (profile: BrandProfile) => void;
  onExportYaml: () => Promise<string>;
  onImportYaml: (yamlText: string) => void;
}

const field = "w-full rounded-lg border border-slate-200 px-2 py-1 text-sm";

export function BrandSettings({ brand, onSave, onExportYaml, onImportYaml }: BrandSettingsProps) {
  const { t } = useTranslation();
  const [voice, setVoice] = useState(brand?.voice ?? "");
  const [positioning, setPositioning] = useState(brand?.positioning ?? "");
  const [chips, setChips] = useState<string[]>(brand?.prohibited_phrases ?? []);
  const [draft, setDraft] = useState("");
  const [yamlText, setYamlText] = useState("");

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-sm">
      <h3 className="font-medium">{t("settings.brand.title")}</h3>
      <label className="block">
        {t("settings.brand.voice")}
        <textarea value={voice} onChange={(e) => setVoice(e.target.value)} className={field} />
      </label>
      <label className="block">
        {t("settings.brand.positioning")}
        <textarea value={positioning} onChange={(e) => setPositioning(e.target.value)} className={field} />
      </label>
      <div>
        <ul className="flex flex-wrap gap-2">
          {chips.map((chip) => (
            <li key={chip} className="flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5">
              {chip}
              <button
                type="button"
                aria-label={t("settings.brand.removeChip", { word: chip })}
                onClick={() => setChips(chips.filter((c) => c !== chip))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <input
          aria-label={t("settings.brand.addChip")}
          placeholder={t("settings.brand.addChip")}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            const word = draft.trim();
            if (e.key !== "Enter" || !word) return;
            e.preventDefault();
            if (!chips.includes(word)) setChips([...chips, word]);
            setDraft("");
          }}
          className={`mt-2 ${field}`}
        />
      </div>
      <button
        type="button"
        onClick={() => onSave({ ...(brand ?? {}), voice, positioning, prohibited_phrases: chips })}
        className="rounded-lg bg-slate-900 px-3 py-1.5 text-white"
      >
        {t("settings.brand.save")}
      </button>
      <details>
        <summary className="cursor-pointer text-slate-600">{t("settings.brand.advanced")}</summary>
        <div className="mt-2 space-y-2">
          <button type="button" onClick={async () => setYamlText(await onExportYaml())} className="underline">
            {t("settings.brand.exportYaml")}
          </button>
          <textarea
            aria-label={t("settings.brand.yaml")}
            rows={8}
            value={yamlText}
            onChange={(e) => setYamlText(e.target.value)}
            className={`font-mono ${field}`}
          />
          <button type="button" onClick={() => onImportYaml(yamlText)} className="underline">
            {t("settings.brand.importYaml")}
          </button>
        </div>
      </details>
    </section>
  );
}
