import { createElement, Fragment, type ReactNode } from "react";
import { locateAnchor, type Anchor, type Range } from "./anchors";
import { parseDocument, type Block, type Segment, type Style } from "./mdparse";

/** A passage to mark in the text: a claim or a finding. `label` goes in the superscript after it. */
export interface PassageMark {
  id: string;
  anchor: Anchor;
  className: string;
  label: ReactNode;
}

interface MarkdownProps {
  source: string;
  /** Leading `# Heading` equal to this is dropped: the page already shows the title. */
  title?: string;
  marks?: PassageMark[];
  /** Draws the image slot whose `<!-- macy:image id -->` marker sits here; none draws nothing. */
  renderMarker?: (id: string) => ReactNode;
}

type Placed = PassageMark & Range;

function wrap(styles: Style[], children: ReactNode, key: string): ReactNode {
  return styles.reduceRight<ReactNode>(
    (inner, s, i) =>
      s.tag === "a" ? (
        <a key={`${key}s${i}`} href={s.href} target="_blank" rel="noreferrer">
          {inner}
        </a>
      ) : (
        createElement(s.tag, { key: `${key}s${i}` }, inner)
      ),
    <Fragment key={key}>{children}</Fragment>,
  );
}

/**
 * One run of text, cut where marks start or end. A mark that crosses bold, a link or a paragraph is
 * drawn as several pieces; only the first holds its `id` (and takes focus), the last holds its label.
 * Inside link text the label goes after the link: a label is a link itself, and links do not nest.
 */
function renderSegment(seg: Segment, marks: Placed[], key: string): ReactNode {
  const end = seg.start + seg.text.length;
  const inLink = seg.styles.some((s) => s.tag === "a");
  const inside = marks.flatMap((m) => [m.start, m.end]).filter((x) => x > seg.start && x < end);
  const cuts = [...new Set([seg.start, ...inside, end])].sort((a, b) => a - b);
  const pieces = cuts.slice(0, -1).map((a, i) => {
    const b = cuts[i + 1];
    // Outer marks first: the one that starts earlier, or the longer one.
    const over = marks.filter((m) => m.start <= a && m.end >= b).sort((x, y) => x.start - y.start || y.end - x.end);
    const text: ReactNode = seg.text.slice(a - seg.start, b - seg.start);
    const node = over.reduceRight<ReactNode>(
      (inner, m) => (
        <mark id={a === m.start ? m.id : undefined} tabIndex={a === m.start ? -1 : undefined} className={m.className}>
          {inner}
          {b === m.end && !inLink && <sup>{m.label}</sup>}
        </mark>
      ),
      text,
    );
    return <Fragment key={`${key}p${i}`}>{node}</Fragment>;
  });
  if (!inLink) return wrap(seg.styles, pieces, key);
  const labels = marks.filter((m) => m.end > seg.start && m.end <= end).map((m) => <sup key={`${key}l${m.id}`}>{m.label}</sup>);
  return [wrap(seg.styles, pieces, key), ...labels];
}

function renderBlock(block: Block, marks: Placed[], key: string, renderMarker?: (id: string) => ReactNode): ReactNode {
  if (block.kind === "marker") return <Fragment key={key}>{renderMarker?.(block.id)}</Fragment>;
  const items = block.items.map((item, j) => item.map((seg, s) => renderSegment(seg, marks, `${key}-${j}-${s}`)));
  switch (block.kind) {
    case "h2":
      return <h2 key={key}>{items[0]}</h2>;
    case "h3":
      return <h3 key={key}>{items[0]}</h3>;
    case "p":
      return <p key={key}>{items[0]}</p>;
    case "blockquote":
      return <blockquote key={key}>{items[0]}</blockquote>;
    case "pre":
      return (
        <pre key={key}>
          <code>{items[0]}</code>
        </pre>
      );
    case "ul":
    case "ol":
      return createElement(block.kind, { key }, items.map((item, j) => <li key={`${key}-${j}`}>{item}</li>));
  }
}

/**
 * ponytail: a small Markdown subset rendered as React elements (never raw HTML), enough for drafts:
 * headings, paragraphs, lists, quotes, code blocks, emphasis, inline code and safe links.
 * Tables and images render as text; an image marker renders what `renderMarker` returns, else nothing.
 */
export function Markdown({ source, title, marks = [], renderMarker }: MarkdownProps) {
  const doc = parseDocument(source, title);
  const placed = marks.flatMap((m): Placed[] => {
    const at = m.anchor.kind === "quote" ? locateAnchor(source, m.anchor, title) : null;
    return at ? [{ ...m, ...at }] : [];
  });
  return <>{doc.blocks.map((block, i) => renderBlock(block, placed, `b${i}`, renderMarker))}</>;
}

/** Whole minutes at 220 words a minute, never less than one. */
export const readingMinutes = (text: string) => Math.max(1, Math.round(text.split(/\s+/).filter(Boolean).length / 220));
