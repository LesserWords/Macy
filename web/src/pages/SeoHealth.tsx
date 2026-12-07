import { useState } from "react";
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
  onAudit: (url: string) => void;
  onCrawl: (url: string) => void;
}

function GradeCard({ grade, score }: { grade: string; score: number }) {
  const { t } = useTranslation();
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 text-center">
      <p className="text-xs text-slate-500">{t("seo.grade")}</p>
      <p aria-label={t("seo.grade")} className="text-4xl font-bold text-slate-900">
        {grade}
      </p>
      <p className="text-xs text-slate-500">{Math.round(score)} / 100</p>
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

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold text-slate-900">{t("seo.title")}</h2>
      <fieldset className="flex gap-4 text-sm text-slate-700">
        <legend className="sr-only">{t("seo.mode")}</legend>
        <label className="flex items-center gap-1">
          <input type="radio" name="seo-mode" checked={!site} onChange={() => setSite(false)} />
          {t("seo.modePage")}
        </label>
        <label className="flex items-center gap-1">
          <input type="radio" name="seo-mode" checked={site} onChange={() => setSite(true)} />
          {t("seo.modeSite")}
        </label>
      </fieldset>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          (site ? onCrawl : onAudit)(url);
        }}
      >
        <label className="flex-1 text-sm font-medium text-slate-700">
          {t("seo.url")}
          <input
            type="url"
            required
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="self-end rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          {busy ? t("seo.checking") : site ? t("seo.checkSite") : t("seo.check")}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      )}
      {site && crawl && (
        <div className="grid gap-4 md:grid-cols-[10rem_1fr]">
          <GradeCard grade={crawl.grade} score={crawl.overall_score} />
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 text-sm">
            <p className="font-semibold">{t("seo.pagesChecked", { count: crawl.pages_crawled })}</p>
            <ul aria-label={t("seo.siteFindings")} className="space-y-1">
              <li>{t("seo.brokenLinks", { count: crawl.broken_internal_links.length })}</li>
              <li>{t("seo.duplicateTitles", { count: Object.keys(crawl.duplicate_titles).length })}</li>
              <li>{t("seo.orphanPages", { count: crawl.orphan_pages.length })}</li>
            </ul>
            <ul aria-label={t("seo.pages")} className="space-y-1 text-xs text-slate-600">
              {crawl.pages.map((page) => (
                <li key={page.url}>
                  {page.url}: {Math.round(page.overall_score)}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
      {!site && report && (
        <div className="grid gap-4 md:grid-cols-[10rem_1fr]">
          <GradeCard grade={report.grade} score={report.overall_score} />
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 text-sm">
            <h3 className="font-semibold">{t("seo.topFixes")}</h3>
            <ol aria-label={t("seo.topFixes")} className="list-decimal space-y-1 pl-5">
              {topFixes(report).map((fix) => (
                <li key={fix}>{fix}</li>
              ))}
            </ol>
            <ul className="grid grid-cols-2 gap-1 text-xs text-slate-600">
              {Object.values(report.categories).map((c) => (
                <li key={c.category}>
                  {t(`seo.categories.${c.category}`, { defaultValue: c.category })}: {Math.round(c.score)}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
