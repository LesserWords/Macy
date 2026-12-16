/**
 * The Markdown subset drafts use, parsed to the text the reader sees (ADR-048).
 * `markdown.tsx` renders these blocks and `anchors.ts` resolves quotes on `text`,
 * so "found" means the same thing in both: a passage Studio can mark.
 */
export type Style = { tag: "strong" | "em" | "code" } | { tag: "a"; href: string };
/** A run of text with one style stack; `start` is its offset in `Doc.text`. */
export type Segment = { text: string; start: number; styles: Style[] };
/** Lists have one item per entry; other blocks have one item; a marker has none. */
export type Block = { kind: "h2" | "h3" | "p" | "blockquote" | "pre" | "ul" | "ol"; items: Segment[][] } | { kind: "marker"; id: string };
export type Doc = { blocks: Block[]; text: string };

// Link targets may hold one balanced pair of parentheses, e.g. a Wikipedia URL.
const TARGET = String.raw`[^()\s]*(?:\([^()\s]*\)[^()\s]*)?`;
// `_` only opens and closes at a word edge (snake_case stays text); a backslash escapes `*` and `_`.
const EMPHASIS = String.raw`(?<!\\)\*\*[^*]+\*\*|(?<![\\\w])__[^_]+__(?!\w)|(?<!\\)\*[^*\s][^*]*\*|(?<![\\\w])_[^_\s][^_]*_(?!\w)`;
const ESCAPE = String.raw`\\[\\\x60*_{}\[\]()#+\-.!>]`;
// split() keeps every capture group, so INLINE has exactly one: odd pieces are matches. LINK captures text and target.
const INLINE = new RegExp(String.raw`(${ESCAPE}|${EMPHASIS}|` + "`[^`]+`" + String.raw`|\[[^\]]+\]\(${TARGET}\))`);
const LINK = new RegExp(String.raw`^\[([^\]]+)\]\((${TARGET})\)$`);
const SAFE_LINK = /^(https?:|mailto:)/i;
const LIST = /^\s*([-*+]|\d+[.)])\s+/;
const MARKER = /^\s*<!--\s*macy:image\s+([a-z0-9-]{1,32})\s*-->\s*$/;

type Run = Omit<Segment, "start">;

function inline(text: string, styles: Style[] = []): Run[] {
  return text.split(INLINE).flatMap((part, i): Run[] => {
    if (!part) return [];
    if (i % 2 === 0) return [{ text: part, styles }];
    if (part.startsWith("\\")) return [{ text: part.slice(1), styles }];
    if (/^(\*\*|__)/.test(part)) return inline(part.slice(2, -2), [...styles, { tag: "strong" }]);
    if (/^[*_]/.test(part)) return inline(part.slice(1, -1), [...styles, { tag: "em" }]);
    if (part.startsWith("`")) return [{ text: part.slice(1, -1), styles: [...styles, { tag: "code" }] }];
    const link = LINK.exec(part);
    if (link) return inline(link[1], SAFE_LINK.test(link[2]) ? [...styles, { tag: "a", href: link[2] }] : styles);
    return [{ text: part, styles }];
  });
}

/** What a line of Markdown reads as: `Sales **doubled**, [see](u)` → `Sales doubled, see`. */
export const plainInline = (text: string) =>
  inline(text.normalize("NFC"))
    .map((r) => r.text)
    .join("");

/** Headings, paragraphs, lists, quotes, code blocks and image markers; a leading `# <title>` is dropped. */
export function parseDocument(source: string, title?: string): Doc {
  let text = "";
  const add = (runs: Run[], sep: string): Segment[] => {
    if (text) text += sep;
    return runs.map((r) => {
      const seg = { ...r, start: text.length };
      text += r.text;
      return seg;
    });
  };
  const lines = source.normalize("NFC").replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = title && lines[0]?.trim() === `# ${title}` ? 1 : 0;
  while (i < lines.length) {
    const line = lines[i];
    const marker = MARKER.exec(line);
    if (!line.trim()) {
      i += 1;
    } else if (marker) {
      blocks.push({ kind: "marker", id: marker[1] });
      i += 1;
    } else if (line.startsWith("```")) {
      const code: string[] = [];
      for (i += 1; i < lines.length && !lines[i].startsWith("```"); i += 1) code.push(lines[i]);
      i += 1;
      blocks.push({ kind: "pre", items: [add([{ text: code.join("\n"), styles: [] }], "\n\n")] });
    } else if (/^#{1,6}\s/.test(line)) {
      const level = line.indexOf(" ");
      blocks.push({ kind: level <= 2 ? "h2" : "h3", items: [add(inline(line.slice(level + 1).trim()), "\n\n")] });
      i += 1;
    } else if (LIST.test(line)) {
      const kind = /^\s*\d/.test(line) ? "ol" : "ul";
      const items: Segment[][] = [];
      for (; i < lines.length && LIST.test(lines[i]); i += 1) {
        items.push(add(inline(lines[i].replace(LIST, "")), items.length ? "\n" : "\n\n"));
      }
      blocks.push({ kind, items });
    } else if (line.startsWith(">")) {
      const quote: string[] = [];
      for (; i < lines.length && lines[i].startsWith(">"); i += 1) quote.push(lines[i].replace(/^>\s?/, ""));
      blocks.push({ kind: "blockquote", items: [add(inline(quote.join(" ")), "\n\n")] });
    } else {
      const para: string[] = [];
      for (; i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|>)/.test(lines[i]) && !LIST.test(lines[i]) && !MARKER.test(lines[i]); i += 1) {
        para.push(lines[i].trim());
      }
      blocks.push({ kind: "p", items: [add(inline(para.join(" ")), "\n\n")] });
    }
  }
  return { blocks, text };
}
