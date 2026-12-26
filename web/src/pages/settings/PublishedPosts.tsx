import { useState } from "react";
import { useTranslation } from "react-i18next";
import { draftMark } from "../../lib/status";

export interface Publication {
  id: string;
  url: string;
  title: string;
  published_at: string | null;
  /** `draft` when it was sent in draft mode; null (an imported post) or `live` read as live. */
  mode?: string | null;
}

export interface SitemapImport {
  total: number;
  inserted: number;
  updated: number;
  skipped: number;
}

interface PublishedPostsProps {
  items: Publication[];
  lastImport: SitemapImport | null;
  onImport: (url: string, fetchTitles: boolean) => void;
}

/** Posts already out, so Macy skips ideas you have written (M18-06 S13). */
export function PublishedPosts({ items, lastImport, onImport }: PublishedPostsProps) {
  const { t, i18n } = useTranslation();
  const [url, setUrl] = useState("");
  const [fetchTitles, setFetchTitles] = useState(false);

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-sm">
      <h3 className="font-medium">{t("posts.title")}</h3>
      <p className="text-slate-600">{t("posts.help")}</p>
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          onImport(url, fetchTitles);
        }}
      >
        <label className="block font-medium text-slate-700">
          {t("posts.sitemap")}
          <input
            type="url"
            required
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={fetchTitles} onChange={(e) => setFetchTitles(e.target.checked)} />
          {t("posts.fetchTitles")}
        </label>
        <button type="submit" className="btn btn-primary">
          {t("posts.import")}
        </button>
      </form>
      <p role="status" className="text-meta font-semibold text-sourced">
        {lastImport && t("posts.result", {
            count: lastImport.total,
            inserted: lastImport.inserted,
            updated: lastImport.updated,
            skipped: lastImport.skipped,
          })}
      </p>
      {items.length === 0 ? (
        <p className="text-slate-500">{t("posts.empty")}</p>
      ) : (
        <ul aria-label={t("posts.list")} className="space-y-1">
          {items.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-2">
              {/* Sitemap URLs are outside data: link only http(s). */}
              {/^https?:\/\//.test(p.url) ? (
                <a href={p.url} target="_blank" rel="noreferrer" className="text-primary hover:underline">
                  {p.title || p.url}
                </a>
              ) : (
                <span>{p.title || p.url}</span>
              )}
              {p.published_at && (
                <span className="text-meta text-on-surface-muted">
                  {new Date(p.published_at).toLocaleDateString(i18n.language)}
                </span>
              )}
              {p.mode === "draft" && <span className={`chip mark-${draftMark("sent_draft")}`}>{t("studio.status.sent_draft")}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
