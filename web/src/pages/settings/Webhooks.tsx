import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface Subscription {
  id: string;
  url: string;
  event_types: string[];
  enabled: boolean;
}

export interface Delivery {
  subscription_id: string;
  event_id: string;
  event_type: string;
  subscription_url: string;
  status: string;
  attempts: number;
  last_http_status: number | null;
  last_error: string | null;
}

export interface WebhooksProps {
  subscriptions: Subscription[];
  deliveries: Delivery[];
  newSecret: string | null;
  onCreate: (url: string, eventTypes: string[]) => void;
  onDelete: (id: string) => void;
  onResend: (subscriptionId: string, eventId: string) => void;
  onDismissSecret: () => void;
}

const EVENTS = [
  "topics.awaiting_approval",
  "topic.decided",
  "brief.created",
  "run.completed",
  "run.failed",
  "budget.cap_reached",
  "draft.awaiting_approval",
  "draft.decided",
  "article.published",
];
const DEFAULT_EVENTS = ["topics.awaiting_approval", "topic.decided", "run.completed"];

export function Webhooks({ subscriptions, deliveries, newSecret, onCreate, onDelete, onResend, onDismissSecret }: WebhooksProps) {
  const { t } = useTranslation();
  const [url, setUrl] = useState("");
  const [picked, setPicked] = useState<string[]>(DEFAULT_EVENTS);
  const event = (e: string) => t(`hooks.events.${e}`, { defaultValue: e });

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4">
      <h3 className="font-semibold text-slate-900">{t("hooks.title")}</h3>
      {newSecret && (
        <div role="alert" className="space-y-2 rounded-lg bg-amber-50 p-3 text-sm">
          <p>{t("hooks.secretOnce")}</p>
          <code className="block break-all">{newSecret}</code>
          <button type="button" onClick={onDismissSecret} className="rounded-lg border border-slate-300 px-3 py-1 text-xs">
            {t("hooks.saved")}
          </button>
        </div>
      )}
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          onCreate(url, EVENTS.filter((ev) => picked.includes(ev)));
          setUrl("");
        }}
      >
        <label className="block text-sm font-medium text-slate-700">
          {t("hooks.url")}
          <input
            type="url"
            required
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </label>
        <fieldset className="grid grid-cols-2 gap-1 text-sm">
          <legend className="font-medium text-slate-700">{t("hooks.events.title")}</legend>
          {EVENTS.map((ev) => (
            <label key={ev} className="flex items-center gap-1">
              <input
                type="checkbox"
                checked={picked.includes(ev)}
                onChange={(e) => setPicked((prev) => (e.target.checked ? [...prev, ev] : prev.filter((p) => p !== ev)))}
              />
              {event(ev)}
            </label>
          ))}
        </fieldset>
        <button
          type="submit"
          disabled={picked.length === 0}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          {t("hooks.add")}
        </button>
      </form>
      <ul aria-label={t("hooks.list")} className="divide-y divide-slate-100 text-sm">
        {subscriptions.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-2 py-2">
            <span>
              <span className="font-medium">{s.url}</span>
              <span className="block text-xs text-slate-500">{s.event_types.map(event).join(", ")}</span>
            </span>
            <button
              type="button"
              aria-label={t("hooks.delete", { url: s.url })}
              onClick={() => onDelete(s.id)}
              className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
            >
              {t("hooks.deleteShort")}
            </button>
          </li>
        ))}
      </ul>
      {deliveries.length > 0 && (
        <table aria-label={t("hooks.log")} className="w-full text-left text-xs">
          <tbody>
            {deliveries.map((d) => (
              <tr key={`${d.subscription_id}-${d.event_id}`} className="border-t border-slate-100">
                <td className="p-1">{event(d.event_type)}</td>
                <td className="p-1">{d.subscription_url}</td>
                <td className="p-1">{t(`hooks.status.${d.status}`, { defaultValue: d.status })}</td>
                <td className="p-1 text-rose-600">{d.last_error ?? ""}</td>
                <td className="p-1">
                  <button type="button" onClick={() => onResend(d.subscription_id, d.event_id)} className="underline">
                    {t("hooks.resend")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
