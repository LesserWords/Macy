export type BriefKind = "regenerate_brief" | "revise_brief";
export type BriefDepth = "shallow" | "standard" | "deep";

export interface BriefData {
  brief: { id: string; version: number; payload: Record<string, unknown> };
  versions: { id: string; version: number }[];
  draft_id: string | null;
}
export interface BriefEstimate {
  status: "estimated" | "unknown" | "not_tracked";
  cost_usd: string | null;
  calls: number;
}
export interface BriefPreview {
  estimate: BriefEstimate;
  budget: { monthly_cap_usd: string; monthly_spend_usd: string; monthly_remaining_usd: string };
}
export interface BriefActionInput {
  kind: BriefKind;
  instructions?: string;
  research_depth?: BriefDepth;
}
export type BriefRunInput = BriefActionInput & { confirm_unknown_cost: boolean };

export interface BriefPanelProps {
  data: BriefData;
  readOnlyReason?: string;
  onPreview: (action: BriefActionInput) => Promise<BriefPreview>;
  onRun: (action: BriefRunInput) => Promise<void>;
  onWritePreview: () => Promise<BriefPreview>;
  onWrite: (confirmUnknownCost: boolean) => Promise<void>;
}

export function BriefPanel(_props: BriefPanelProps) {
  return null;
}
