export type Lane = "ideas" | "writing" | "review" | "ready" | "published";
export type Mark = "sourced" | "query" | "strike" | "work";

/** Draft status → Desk lane. Only declined drafts leave the board. */
export const DRAFT_LANE: Record<string, Lane | undefined> = {
  draft: "writing",
  evaluating: "writing",
  revision: "writing",
  reject: "writing",
  pass: "review",
  approved: "ready",
  sent_draft: "ready",
  published: "published",
};

export const LANE_MARK: Record<Lane, Mark> = {
  ideas: "query",
  writing: "work",
  review: "query",
  ready: "sourced",
  published: "sourced",
};

export const draftMark = (status: string): Mark =>
  status === "reject" || status === "declined" ? "strike" : LANE_MARK[DRAFT_LANE[status] ?? "writing"];

export const scoreMark = (score: number): Mark => (score >= 80 ? "sourced" : score >= 55 ? "query" : "strike");

/** Why an action waits, from the id of the Draft Studio line that says it. */
export const blockedKey = (id?: string) => (id === "studio-working" ? "studio.working" : "studio.unsaved");
