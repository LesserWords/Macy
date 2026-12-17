export interface AiProposal {
  id: string;
  body_md: string;
  title: string | null;
  meta_description: string | null;
  note: string | null;
  stale: boolean;
}

interface ProposalsInboxProps {
  draft: Record<"title" | "meta_description" | "body_md", string>;
  proposals: AiProposal[];
  readOnlyReason?: string;
  onAccept: (id: string, confirmStale: boolean) => void;
  onDiscard: (id: string) => void;
}

/** Red stub: shows nothing yet. */
export function ProposalsInbox(_props: ProposalsInboxProps) {
  return null;
}
