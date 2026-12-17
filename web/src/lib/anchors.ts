import { parseDocument, plainInline } from "./mdparse";

/**
 * Passage anchors (ADR-048): how a finding, claim or image slot points into a draft.
 *
 * - `quote`: the text as the reader sees it (Markdown syntax in the quote is ignored);
 *   `occurrence` picks the n-th match (0-based, default 0) when a sentence repeats.
 * - `marker`: an image slot's `<!-- macy:image <id> -->` comment.
 * - `document`: the whole draft, for checks with no passage (word count).
 *
 * Use `locateAnchor(body_md, …)`: it is what Draft Studio marks, so `null` there means "Not found in the text".
 */
export type Anchor = { kind: "quote"; text: string; occurrence?: number } | { kind: "marker"; id: string } | { kind: "document" };
export type Range = { start: number; end: number };

const FOLD: Record<string, string> = { "“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "‘": "'", "’": "'", "‚": "'", "–": "-", "—": "-", " ": " " };
// One character in, one out, so a range in the folded text is the same range in `text`.
const fold = (text: string) => text.replace(/[“”„«»‘’‚–— ]/g, (c) => FOLD[c]);
const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// A reviewer quotes what the reader sees: line breaks and paragraph gaps read as spaces.
const quotePattern = (text: string) => fold(text.normalize("NFC")).trim().split(/\s+/).map(escape).join("\\s+");

/** Character range of the anchor in `text` as given, or `null` when the passage is gone. Quotes are compared in NFC. */
export function resolveAnchor(text: string, anchor: Anchor): Range | null {
  if (anchor.kind === "document") return { start: 0, end: text.length };
  const pattern =
    anchor.kind === "marker" ? String.raw`<!--\s*macy:image\s+${escape(anchor.id)}\s*-->` : anchor.text.trim() && quotePattern(anchor.text);
  if (!pattern) return null;
  const matches = [...fold(text).matchAll(new RegExp(pattern, "g"))];
  const hit = matches[anchor.kind === "quote" ? (anchor.occurrence ?? 0) : 0];
  return hit ? { start: hit.index, end: hit.index + hit[0].length } : null;
}

let last = { source: "", title: "", text: "" };

/** The draft as the reader sees it, without Markdown syntax: the text quote ranges index. */
export function documentText(body: string, title = ""): string {
  // ponytail: one-entry cache; Studio asks for the same draft once per item on every render.
  if (last.source !== body || last.title !== title) last = { source: body, title, text: parseDocument(body, title).text };
  return last.text;
}

/** Where an anchor sits in a draft: quote ranges index `documentText` (NFC, Markdown stripped), marker ranges the raw `body`. */
export function locateAnchor(body: string, anchor: Anchor, title?: string): Range | null {
  if (anchor.kind === "marker") return resolveAnchor(body, anchor);
  const text = documentText(body, title);
  return anchor.kind === "quote" ? resolveAnchor(text, { ...anchor, text: plainInline(anchor.text) }) : resolveAnchor(text, anchor);
}

/** A selected passage as a quote anchor; `before` is the text ahead of it, which sets `occurrence` (#200). */
export function passageAnchor(selected: string, before: string): { text: string; occurrence: number } | null {
  const text = selected.trim();
  if (!text) return null;
  return { text, occurrence: [...fold(before).matchAll(new RegExp(quotePattern(text), "g"))].length };
}

const BLOCKS = "p,li,h1,h2,h3,h4,blockquote,pre,td,th,figure,div";
// Labels (`<sup>`) and image slot cards are drawn in the article but are not part of `documentText`.
const SKIP = "sup,[data-skip-quote]";

/** Text of `range` in `root` as quotes read it: labels and slot cards left out, blocks split by a line break. */
function readerText(root: Element, range: globalThis.Range): string {
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let out = "";
  let block: Element | null = null;
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const parent = n.parentElement;
    if (!parent || !range.intersectsNode(n) || parent.closest(SKIP)) continue;
    const b = parent.closest(BLOCKS);
    if (out && b !== block) out += "\n";
    block = b;
    const text = n.textContent ?? "";
    out += text.slice(n === range.startContainer ? range.startOffset : 0, n === range.endContainer ? range.endOffset : text.length);
  }
  return out;
}

/** The passage a reader selected in the article `root`, as a quote anchor that `locateAnchor` finds (#200). */
export function selectionPassage(root: Element, range: globalThis.Range): { text: string; occurrence: number } | null {
  const before = document.createRange();
  before.selectNodeContents(root);
  before.setEnd(range.startContainer, range.startOffset);
  return passageAnchor(readerText(root, range), readerText(root, before));
}

const LEADING_QUOTE = /^\s*["“]([^"”]+)["”]/;

/** A finding's anchor: its `quote`, else the leading `"…"` of `detail` (older findings), else the whole draft. */
export function findingAnchor(finding: { quote?: string | null; detail: string }): Anchor {
  const text = finding.quote?.trim() || LEADING_QUOTE.exec(finding.detail)?.[1].trim();
  return text ? { kind: "quote", text } : { kind: "document" };
}
