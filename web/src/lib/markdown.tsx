import type { ReactNode } from "react";

/** A claim to mark in the text: `n` is its number in the fact panel, `sourced` whether it has a document. */
export interface Citation {
  n: number;
  text: string;
  sourced: boolean;
}

interface MarkdownProps {
  source: string;
  citations?: Citation[];
  onCite?: (n: number, link: HTMLElement) => void;
  /** Leading `# Heading` equal to this is dropped: the page already shows the title. */
  title?: string;
  sourceLabel: (n: number) => string;
  noSourceLabel: string;
}

// Link targets may hold one balanced pair of parentheses, e.g. a Wikipedia URL.
const TARGET = String.raw`[^()\s]*(?:\([^()\s]*\)[^()\s]*)?`;
const EMPHASIS = String.raw`\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|_[^_\s][^_]*_`;
// split() keeps every capture group, so INLINE has exactly one; LINK captures text and target.
const INLINE = new RegExp(String.raw`(${EMPHASIS}|` + "`[^`]+`" + String.raw`|\[[^\]]+\]\(${TARGET}\))`);
const LINK = new RegExp(String.raw`^\[([^\]]+)\]\((${TARGET})\)$`);
const SAFE_LINK = /^(https?:|mailto:)/i;
const LIST = /^\s*([-*+]|\d+[.)])\s+/;

/**
 * ponytail: a small Markdown subset rendered as React elements (never raw HTML), enough for drafts:
 * headings, paragraphs, lists, quotes, code blocks, emphasis, inline code and safe links.
 * Tables and images render as text; add them when drafts start using them.
 */
export function Markdown({ source, citations = [], onCite, title, sourceLabel, noSourceLabel }: MarkdownProps) {
  const used = new Set<number>();

  const cite = (text: string, key: string): ReactNode[] => {
    const hit = citations.find((c) => !used.has(c.n) && c.text && text.includes(c.text));
    if (!hit) return [text];
    used.add(hit.n);
    const at = text.indexOf(hit.text);
    return [
      text.slice(0, at),
      <mark key={`${key}m`} className={hit.sourced ? "cite" : "cite cite-missing"}>
        {hit.text}
        <sup>
          {hit.sourced ? (
            <a
              href={`#claim-${hit.n}`}
              aria-label={sourceLabel(hit.n)}
              onClick={(e) => {
                e.preventDefault();
                onCite?.(hit.n, e.currentTarget);
              }}
            >
              {hit.n}
            </a>
          ) : (
            <span aria-label={noSourceLabel}>?</span>
          )}
        </sup>
      </mark>,
      ...cite(text.slice(at + hit.text.length), `${key}r`),
    ];
  };

  const inline = (text: string, key: string): ReactNode[] =>
    text.split(INLINE).flatMap((part, i): ReactNode[] => {
      const k = `${key}-${i}`;
      if (!part) return [];
      if (/^(\*\*|__)/.test(part)) return [<strong key={k}>{inline(part.slice(2, -2), k)}</strong>];
      if (/^[*_]/.test(part)) return [<em key={k}>{inline(part.slice(1, -1), k)}</em>];
      if (part.startsWith("`")) return [<code key={k}>{part.slice(1, -1)}</code>];
      const link = LINK.exec(part);
      if (link) {
        return SAFE_LINK.test(link[2])
          ? [<a key={k} href={link[2]} target="_blank" rel="noreferrer">{inline(link[1], k)}</a>]
          : inline(link[1], k);
      }
      return cite(part, k);
    });

  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  if (title && lines[0]?.trim() === `# ${title}`) i = 1;
  while (i < lines.length) {
    const line = lines[i];
    const key = `b${i}`;
    if (!line.trim()) {
      i += 1;
    } else if (line.startsWith("```")) {
      const code: string[] = [];
      for (i += 1; i < lines.length && !lines[i].startsWith("```"); i += 1) code.push(lines[i]);
      i += 1;
      blocks.push(<pre key={key}><code>{code.join("\n")}</code></pre>);
    } else if (/^#{1,6}\s/.test(line)) {
      const level = line.indexOf(" ");
      const text = inline(line.slice(level + 1).trim(), key);
      blocks.push(level <= 2 ? <h2 key={key}>{text}</h2> : <h3 key={key}>{text}</h3>);
      i += 1;
    } else if (LIST.test(line)) {
      const ordered = /^\s*\d/.test(line);
      const items: ReactNode[] = [];
      for (; i < lines.length && LIST.test(lines[i]); i += 1) {
        items.push(<li key={`${key}-${i}`}>{inline(lines[i].replace(LIST, ""), `${key}-${i}`)}</li>);
      }
      blocks.push(ordered ? <ol key={key}>{items}</ol> : <ul key={key}>{items}</ul>);
    } else if (line.startsWith(">")) {
      const quote: string[] = [];
      for (; i < lines.length && lines[i].startsWith(">"); i += 1) quote.push(lines[i].replace(/^>\s?/, ""));
      blocks.push(<blockquote key={key}>{inline(quote.join(" "), key)}</blockquote>);
    } else {
      const para: string[] = [];
      for (; i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|>)/.test(lines[i]) && !LIST.test(lines[i]); i += 1) {
        para.push(lines[i].trim());
      }
      blocks.push(<p key={key}>{inline(para.join(" "), key)}</p>);
    }
  }
  return <>{blocks}</>;
}

/** Whole minutes at 220 words a minute, never less than one. */
export const readingMinutes = (text: string) => Math.max(1, Math.round(text.split(/\s+/).filter(Boolean).length / 220));
