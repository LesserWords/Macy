import { useState } from "react";
import { blockedKey } from "../lib/status";
import { useTranslation } from "react-i18next";

export type ImagePurpose = "hero" | "inline" | "diagram" | "social";

/** One image placeholder of a draft (ADR-048). `asset_url` is set once an image is delivered. */
export interface ImageSlot {
  id: string;
  purpose: ImagePurpose;
  prompt: string;
  alt_text: string;
  aspect_ratio: string;
  style_notes?: string;
  asset_url?: string | null;
}

export type SlotChanges = Partial<Record<"asset_url" | "alt_text" | "prompt", string>>;

/** What the person typed into a slot's fields and has not saved. */
export interface SlotEdit {
  asset?: string;
  /** Set while the alt text and prompt fields are open; holds only the fields that differ. */
  text?: { alt_text?: string; prompt?: string };
}
export type SlotEdits = Record<string, SlotEdit | undefined>;

export const slotDirty = (slot: ImageSlot, edit: SlotEdit | undefined): boolean =>
  (edit?.asset !== undefined && edit.asset.trim() !== (slot.asset_url ?? "")) ||
  (["alt_text", "prompt"] as const).some((k) => (edit?.text?.[k] ?? slot[k]).trim() !== slot[k].trim());

export interface ImageSlotCardProps {
  edit?: SlotEdit;
  onEdit: (update: (prev: SlotEdit) => SlotEdit) => void;
  slot: ImageSlot;
  status: string;
  /** Set when this member cannot change the draft. */
  readOnlyReason?: string;
  onSave?: (slotId: string, changes: SlotChanges) => Promise<boolean> | void;
  /** Opens Send to AI on this slot's prompt (#211); unset hides the button. */
  onAskAi?: () => void;
  /** Id of the element that says why saving is blocked (unsaved text in the Studio). */
  blockedBy?: string;
}

// Same rules as the server (ADR-048): text only while editable; an asset also once approved.
const TEXT_STATUSES = ["draft", "pass", "revision", "reject"];
const SLOT_ID = /^[a-z0-9-]{1,32}$/;
const input = "mt-1 w-full rounded-sm border border-rule bg-surface px-3 py-2 text-body text-on-surface";

const isHttps = (value: string) => {
  try {
    return new URL(value).protocol === "https:";
  } catch {
    return false;
  }
};

export function ImageSlotCard({ slot, status, readOnlyReason, onSave, onAskAi, blockedBy, edit, onEdit }: ImageSlotCardProps) {
  const { t } = useTranslation();
  const asset = edit?.asset ?? slot.asset_url ?? "";
  const [assetError, setAssetError] = useState(false);
  const editing = edit?.text !== undefined;
  const alt = edit?.text?.alt_text ?? slot.alt_text;
  const prompt = edit?.text?.prompt ?? slot.prompt;
  // An untouched field keeps following the slot, which an accepted AI answer changes under the form.
  const setText = (change: NonNullable<SlotEdit["text"]>) =>
    onEdit((prev) => {
      const text = { ...prev.text, ...change };
      for (const k of ["alt_text", "prompt"] as const) if (text[k] === slot[k]) delete text[k];
      return { ...prev, text };
    });
  const closeText = () => onEdit((prev) => ({ ...prev, text: undefined }));
  const [copied, setCopied] = useState<"ok" | "failed" | null>(null);
  const assetOk = TEXT_STATUSES.includes(status) || status === "approved";
  const textOk = TEXT_STATUSES.includes(status);
  // Slot ids come from model output: only a plain id may reach the route.
  const badId = SLOT_ID.test(slot.id) ? undefined : t("images.badId");
  const assetWhy = readOnlyReason ?? badId ?? (assetOk ? undefined : t("images.statusLocked"));
  const textWhy =
    readOnlyReason ?? badId ?? (!assetOk ? t("images.statusLocked") : textOk ? undefined : t("images.textLocked"));
  const textId = `slot-${slot.id}-why`;
  const assetId = assetWhy === textWhy ? textId : `slot-${slot.id}-asset-why`;
  const textChanges: SlotChanges = {
    ...(alt !== slot.alt_text ? { alt_text: alt } : {}),
    ...(prompt !== slot.prompt ? { prompt } : {}),
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(slot.prompt);
      setCopied("ok");
    } catch {
      setCopied("failed");
    }
  };
  const saveAsset = async () => {
    const value = asset.trim();
    setAssetError(!isHttps(value));
    if (isHttps(value) && (await onSave?.(slot.id, { asset_url: value })) !== false)
      // Not what was typed while the save ran.
      onEdit((prev) => (prev.asset?.trim() === value ? { ...prev, asset: undefined } : prev));
  };
  const saveText = async () => {
    const sent = edit?.text;
    if ((await onSave?.(slot.id, textChanges)) !== false)
      // Not what was typed while the save ran.
      onEdit((prev) =>
        prev.text?.alt_text === sent?.alt_text && prev.text?.prompt === sent?.prompt ? { ...prev, text: undefined } : prev,
      );
  };

  return (
    <section
      id={`slot-${slot.id}`}
      tabIndex={-1}
      aria-label={t("images.slotLabel", { id: slot.id })}
      className="card not-prose my-4 space-y-3 text-sm outline-offset-4"
    >
      <p className="flex flex-wrap items-center gap-2">
        <span className="chip">{t(`images.purpose.${slot.purpose}`)}</span>
        <span className="text-meta text-on-surface-muted">{t("images.aspect", { ratio: slot.aspect_ratio })}</span>
        <span className={`chip ml-auto ${slot.asset_url ? "mark-sourced" : "mark-query"}`}>
          {slot.asset_url ? t("images.assetDelivered") : t("images.assetPending")}
        </span>
      </p>
      {slot.asset_url && (
        <a href={slot.asset_url} target="_blank" rel="noreferrer" className="block break-all text-primary underline">
          {slot.asset_url}
        </a>
      )}

      {editing ? (
        <div className="space-y-2">
          <label className="block text-label">
            {t("images.altText")}
            <input value={alt} onChange={(e) => setText({ alt_text: e.target.value })} className={input} />
          </label>
          <label className="block text-label">
            {t("images.prompt")}
            <textarea rows={3} value={prompt} onChange={(e) => setText({ prompt: e.target.value })} className={input} />
          </label>
          <div className="flex gap-2">
            <button
              type="button"
              className="btn btn-primary"
              disabled={Object.keys(textChanges).length === 0 || !prompt.trim() || blockedBy !== undefined}
              title={blockedBy ? t(blockedKey(blockedBy)) : undefined}
              aria-describedby={blockedBy}
              onClick={() => void saveText()}
            >
              {t("images.saveText")}
            </button>
            <button type="button" className="btn" onClick={closeText}>
              {t("images.cancel")}
            </button>
          </div>
        </div>
      ) : (
        <dl className="space-y-1">
          <dt className="text-label text-on-surface-muted">{t("images.altText")}</dt>
          <dd>{slot.alt_text}</dd>
          <dt className="text-label text-on-surface-muted">{t("images.prompt")}</dt>
          <dd>{slot.prompt}</dd>
        </dl>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn" onClick={() => void copy()}>
          {t("images.copyPrompt")}
        </button>
        <span role="status" className="text-meta text-on-surface-muted">
          {copied === "ok" ? t("images.copied") : copied === "failed" ? t("images.copyFailed") : ""}
        </span>
        {!editing && (
          <button
            type="button"
            className="btn"
            disabled={textWhy !== undefined}
            aria-describedby={textWhy ? textId : undefined}
            onClick={() => setText({})}
          >
            {t("images.editText")}
          </button>
        )}
        {onAskAi && (
          <button
            type="button"
            className="btn"
            disabled={textWhy !== undefined}
            aria-describedby={textWhy ? textId : undefined}
            onClick={onAskAi}
          >
            {t("ai.open")}
          </button>
        )}
      </div>

      <div>
        <label className="block text-label">
          {t("images.assetLabel")}
          <input
            type="url"
            inputMode="url"
            value={asset}
            disabled={assetWhy !== undefined}
            aria-describedby={assetWhy ? assetId : undefined}
            aria-invalid={(assetError && edit?.asset !== undefined) || undefined}
            onChange={(e) => {
              const value = e.target.value;
              onEdit((prev) => ({ ...prev, asset: value }));
              setAssetError(false);
            }}
            className={input}
          />
        </label>
        {assetError && edit?.asset !== undefined && (
          <p role="alert" className="mt-1 text-meta text-strike">
            {t("images.httpsOnly")}
          </p>
        )}
        <button
          type="button"
          className="btn mt-2"
          disabled={assetWhy !== undefined || !asset.trim() || asset.trim() === (slot.asset_url ?? "") || blockedBy !== undefined}
          title={blockedBy ? t(blockedKey(blockedBy)) : undefined}
          aria-describedby={[assetWhy && assetId, blockedBy].filter(Boolean).join(" ") || undefined}
          onClick={() => void saveAsset()}
        >
          {t("images.assetSave")}
        </button>
      </div>

      {textWhy && (
        <p id={textId} className="text-meta text-on-surface-muted">
          {textWhy}
        </p>
      )}
      {assetWhy && assetWhy !== textWhy && (
        <p id={assetId} className="text-meta text-on-surface-muted">
          {assetWhy}
        </p>
      )}
    </section>
  );
}
