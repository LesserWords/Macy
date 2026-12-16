/**
 * Passage anchors (ADR-048): how a finding, claim or image slot points into `body_md`.
 *
 * - `quote`: the exact text; `occurrence` picks the n-th match (0-based, default 0) when a sentence repeats.
 * - `marker`: an image slot's `<!-- macy:image <id> -->` comment.
 * - `document`: the whole draft, for checks with no passage (word count).
 */
export type Anchor = { kind: "quote"; text: string; occurrence?: number } | { kind: "marker"; id: string } | { kind: "document" };
export type Range = { start: number; end: number };

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// A reviewer quotes what the reader sees: a paragraph's line breaks read as spaces.
const quotePattern = (text: string) => text.trim().split(/\s+/).map(escape).join("\\s+");

/** Character range of the anchor in `body`, or `null` when its passage is gone ("Not found in the text"). */
export function resolveAnchor(body: string, anchor: Anchor): Range | null {
  if (anchor.kind === "document") return { start: 0, end: body.length };
  const pattern =
    anchor.kind === "marker" ? String.raw`<!--\s*macy:image\s+${escape(anchor.id)}\s*-->` : anchor.text.trim() && quotePattern(anchor.text);
  if (!pattern) return null;
  const matches = [...body.matchAll(new RegExp(pattern, "g"))];
  const hit = matches[anchor.kind === "quote" ? (anchor.occurrence ?? 0) : 0];
  return hit ? { start: hit.index, end: hit.index + hit[0].length } : null;
}

const LEADING_QUOTE = /^\s*["“]([^"”]+)["”]/;

/** A finding's anchor: its `quote`, else the leading `"…"` of `detail` (older findings), else the whole draft. */
export function findingAnchor(finding: { quote?: string | null; detail: string }): Anchor {
  const text = finding.quote?.trim() || LEADING_QUOTE.exec(finding.detail)?.[1].trim();
  return text ? { kind: "quote", text } : { kind: "document" };
}
