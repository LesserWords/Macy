export type Anchor = { kind: "quote"; text: string; occurrence?: number } | { kind: "marker"; id: string } | { kind: "document" };
export type Range = { start: number; end: number };

export function resolveAnchor(_body: string, _anchor: Anchor): Range | null {
  return null;
}

export function findingAnchor(_finding: { quote?: string | null; detail: string }): Anchor {
  return { kind: "document" };
}
