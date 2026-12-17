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

export interface ImageSlotCardProps {
  slot: ImageSlot;
  status: string;
  /** Set when this member cannot change the draft. */
  readOnlyReason?: string;
  onSave?: (slotId: string, changes: SlotChanges) => Promise<boolean> | void;
}

export function ImageSlotCard(_props: ImageSlotCardProps) {
  return null;
}
