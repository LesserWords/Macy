import { useState, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";

type Status = "pass" | "warning" | "error" | "info";

export interface AuditReport {
  url: string;
  overall_score: number;
  grade: string;
  categories: Record<string, { category: string; weight: number; score: number }>;
  checks: Array<{
    check: string;
    category: string;
    status: Status;
    score: number;
    detail: string;
    recommendation: string | null;
  }>;
}

export interface SiteReport {
  start_url: string;
  pages_crawled: number;
  max_pages: number;
  overall_score: number;
  grade: string;
  pages: Array<{ url: string; overall_score: number }>;
  broken_internal_links: Array<{ url: string }>;
  duplicate_titles: Record<string, string[]>;
  orphan_pages: string[];
}

interface SeoHealthProps {
  report: AuditReport | null;
  crawl: SiteReport | null;
  busy: boolean;
  error: string | null;
  onAudit: (url: string, options: { check_external: boolean }) => void;
  onCrawl: (url: string, options: { max_pages: number }) => void;
}

function GradeCard({ grade, score }: { grade: string; score: number }) {
  const { t } = useTranslation();
  const mark = score >= 80 ? "text-sourced" : score >= 55 ? "text-query" : "text-strike";
  return (
    <div className="card mark-work self-start text-center" style={{ "--fill": score / 100 } as CSSProperties}>
      <p className="text-meta text-on-surface-muted">{t("seo.grade")}</p>
      <p aria-label={t("seo.grade")} className={`count text-[56px] ${mark}`}>
        {grade}
      </p>
      <p className="text-meta text-on-surface-muted">{Math.round(score)} / 100</p>
    </div>
  );
}

function Meter({ label, value }: { label: string; value: number }) {
  const v = Math.round(value);
  const tone = v >= 80 ? "bg-sourced" : v >= 55 ? "bg-query" : "bg-strike";
  return (
    <div>
      <div className="flex justify-between text-meta">
        <span className="text-on-surface">{label}</span>
        <span className="text-on-surface-muted">{v}</span>
      </div>
      <div role="meter" aria-label={label} aria-valuenow={v} aria-valuemin={0} aria-valuemax={100} className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-sunk">
        <div className={`h-full ${tone}`} style={{ width: `${v}%` }} />
      </div>
    </div>
  );
}

const SEVERITY: Record<Status, number> = { error: 0, warning: 1, info: 2, pass: 3 };

export function topFixes(report: AuditReport): string[] {
  const weight = (c: string) => report.categories[c]?.weight ?? 0;
  return report.checks
    .filter((c) => c.recommendation && (c.status === "error" || c.status === "warning"))
    .sort(
      (a, b) =>
        SEVERITY[a.status] - SEVERITY[b.status] ||
        weight(b.category) - weight(a.category) ||
        a.score - b.score,
    )
    .slice(0, 3)
    .map((c) => c.recommendation as string);
}

export function SeoHealth({ report, crawl, busy, error, onAudit, onCrawl }: SeoHealthProps) {
  const { t } = useTranslation();
  const [url, setUrl] = useState("");
  const [site, setSite] = useState(false);
  const [checkExternal, setCheckExternal] = useState(false);
  const [maxPages, setMaxPages] = useState(20);

  return (
    <div className="space-y-5">
      <h2 className="text-display text-on-surface">{t("seo.title")}</h2>
      <div className="card space-y-3 p-4">
        <fieldset className="flex gap-4 text-sm text-on-surface">
          <legend className="sr-only">{t("seo.mode")}</legend>
          <label className="flex items-center gap-1.5">
            <input type="radio" name="seo-mode" checked={!site} onChange={() => setSite(false)} className="accent-[var(--color-primary)]" />
            {t("seo.modePage")}
          </label>
          <label className="flex items-center gap-1.5">
            <input type="radio" name="seo-mode" checked={site} onChange={() => setSite(true)} className="accent-[var(--color-primary)]" />
            {t("seo.modeSite")}
          </label>
        </fieldset>
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (site) onCrawl(url, { max_pages: maxPages });
            else onAudit(url, { check_external: checkExternal });
          }}
        >
          <label className="min-w-60 flex-1 text-label text-on-surface">
            {t("seo.url")}
            <input
              type="url"
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://"
              className="mt-1 w-full rounded-sm border border-rule bg-surface px-3 py-2 text-body"
            />
          </label>
          <button type="submit" disabled={busy} className="btn btn-primary self-end py-2">
            {busy ? t("seo.checking") : site ? t("seo.checkSite") : t("seo.check")}
          </button>
          <details className="w-full text-sm text-on-surface">
            <summary className="cursor-pointer text-on-surface-muted">{t("seo.advanced")}</summary>
            {site ? (
              <label className="mt-2 flex items-center gap-2">
                {t("seo.maxPages")}
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={maxPages}
                  onChange={(e) => setMaxPages(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
                  className="w-20 rounded-sm border border-rule bg-surface px-2 py-1"
                />
              </label>
            ) : (
              <label className="mt-2 flex items-center gap-2">
                <input type="checkbox" checked={checkExternal} onChange={(e) => setCheckExternal(e.target.checked)} />
                {t("seo.checkExternal")}
              </label>
            )}
          </details>
        </form>
      </div>
      {error && (
        <p role="alert" className="rounded-lg bg-strike-soft px-4 py-3 text-strike">
          {error}
        </p>
      )}
      {site && crawl && (
        <div className="grid gap-4 md:grid-cols-[11rem_1fr]">
          <GradeCard grade={crawl.grade} score={crawl.overall_score} />
          <div className="card space-y-4 p-5">
            <p className="text-headline font-semibold font-serif">{t("seo.pagesChecked", { count: crawl.pages_crawled })}</p>
            <ul aria-label={t("seo.siteFindings")} className="grid gap-2 sm:grid-cols-3">
              {[
                [t("seo.brokenLinks", { count: crawl.broken_internal_links.length }), crawl.broken_internal_links.length],
                [t("seo.duplicateTitles", { count: Object.keys(crawl.duplicate_titles).length }), Object.keys(crawl.duplicate_titles).length],
                [t("seo.orphanPages", { count: crawl.orphan_pages.length }), crawl.orphan_pages.length],
              ].map(([text, n]) => (
                <li key={String(text)} className={`chip ${n ? "mark-query" : "mark-sourced"} justify-self-start`}>
                  {text}
                </li>
              ))}
            </ul>
            <div aria-label={t("seo.pages")} role="group" className="space-y-2">
              {crawl.pages.map((page) => (
                <Meter key={page.url} label={page.url} value={page.overall_score} />
              ))}
            </div>
          </div>
        </div>
      )}
      {!site && report && (
        <div className="grid gap-4 md:grid-cols-[11rem_1fr]">
          <GradeCard grade={report.grade} score={report.overall_score} />
          <div className="space-y-4">
            <section className="card mark-query p-5">
              <h3 className="text-headline font-semibold">{t("seo.topFixes")}</h3>
              <ol aria-label={t("seo.topFixes")} className="reading mt-2 list-decimal space-y-2 pl-5 text-[17px]">
                {topFixes(report).map((fix) => (
                  <li key={fix}>{fix}</li>
                ))}
              </ol>
            </section>
            <div className="card grid gap-3 p-5 sm:grid-cols-2">
              {Object.values(report.categories).map((c) => (
                <Meter key={c.category} label={t(`seo.categories.${c.category}`, { defaultValue: c.category })} value={c.score} />
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
