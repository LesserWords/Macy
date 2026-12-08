export type Lane = "ideas" | "writing" | "review" | "ready" | "published";
export type Mark = "sourced" | "query" | "strike" | "work";

/** Draft status → Desk lane. Rejected and declined drafts leave the board. */
export const DRAFT_LANE: Record<string, Lane | undefined> = {
  draft: "writing",
  evaluating: "writing",
  revision: "writing",
  pass: "review",
  approved: "ready",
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
