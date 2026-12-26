import { useTranslation } from "react-i18next";
import { lineDiff } from "../lib/diff";

/** Line diff of one draft field: kept, added (`ins`) and removed (`del`) lines (#207). */
export function LineDiff({ before, after }: { before: string; after: string }) {
  const { t } = useTranslation();
  return (
    <pre className="whitespace-pre-wrap rounded-sm bg-surface-sunk p-2 font-mono text-sm">
      {lineDiff(before, after).map((l, i) =>
        l.op === "same" ? (
          <span key={i} className="block">
            {l.line}
          </span>
        ) : l.op === "add" ? (
          <ins key={i} className="block bg-sourced-soft no-underline">
            <span aria-hidden>+ </span>
            <span className="sr-only">{t("ai.added")} </span>
            {l.line}
          </ins>
        ) : (
          <del key={i} className="block bg-query-soft">
            <span aria-hidden>− </span>
            <span className="sr-only">{t("ai.removed")} </span>
            {l.line}
          </del>
        ),
      )}
    </pre>
  );
}
