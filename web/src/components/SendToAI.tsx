export type AiKind = "apply_findings" | "change_request" | "improve" | "simplify" | "seo_optimize" | "adapt_brand";
export type FindingRef = { source: "quality" | "review"; index: number };
export type AiField = "title" | "meta_description" | "body_md";

export interface AiPreview {
  prompt_text: string;
  base_body_sha256: string;
  estimate: { status: "estimated" | "unknown" | "not_tracked"; cost_usd: string | null; calls: number };
  budget: { monthly_cap_usd: string; monthly_spend_usd: string; monthly_remaining_usd: string };
}

export interface AiActionInput {
  kind: AiKind;
  instructions?: string;
  findings: FindingRef[];
}

export interface SendToAIProps {
  draft: Record<AiField, string>;
  findings: FindingRef[];
  /** Unsaved edits in the Studio: the AI would read an older text, so save first. */
  dirty: boolean;
  /** Set when this member may preview and copy but not accept. */
  readOnlyReason?: string;
  onPreview: (action: AiActionInput) => Promise<AiPreview>;
  onAccept: (changes: Partial<Record<AiField, string>>) => void;
}

/** Send to AI dialog (M18-06 S3b, ADR-047): prompt preview, copy, paste back, diff, accept. */
export function SendToAI(_props: SendToAIProps): never {
  throw new Error("not implemented");
}
