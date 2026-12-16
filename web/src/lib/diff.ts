export type DiffOp = "same" | "add" | "del";
export interface DiffLine {
  op: DiffOp;
  line: string;
}

/** Line diff of two texts (longest common subsequence); no dependency. */
export function lineDiff(_before: string, _after: string): DiffLine[] {
  throw new Error("not implemented");
}
