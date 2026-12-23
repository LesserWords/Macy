import { useState } from "react";
import { useTranslation } from "react-i18next";

type Role = "admin" | "editor" | "viewer";
const ROLES: Role[] = ["admin", "editor", "viewer"];

export interface SettingsProps {
  available: Array<{ slug: string; always_enabled: boolean }>;
  enabled: string[];
  /** A switch is being saved: the others wait, or they would send the list without it. */
  saving?: boolean;
  members: Array<{ user_id: string; email: string; role: string }>;
  invites: Array<{ id: string; email: string; role: string }>;
  inviteLink: string | null;
  currentUserId: string;
  /** Resolves `false` when the server did not take the change. */
  onSetCapabilities: (enabled: string[]) => Promise<boolean> | void;
  onInvite: (email: string, role: Role) => void;
  onRevokeInvite: (inviteId: string) => void;
  onSetRole: (userId: string, role: Role) => void;
  onRemoveMember: (userId: string) => void;
}

const card = "rounded-xl border border-slate-200 bg-white p-5 space-y-3";
const select = "rounded-lg border border-slate-200 px-2 py-1 text-sm";

export function Settings(p: SettingsProps) {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("editor");
  const on = new Set(p.enabled);
  const [notice, setNotice] = useState("");
  const roleOptions = ROLES.map((r) => (
    <option key={r} value={r}>
      {t(`settings.roles.${r}`)}
    </option>
  ));

  return (
    <div className="space-y-6">
      <section className={card}>
        <h3 className="font-medium">{t("settings.capabilities")}</h3>
        <p className="text-sm text-slate-600">{t("settings.capabilitiesHelp")}</p>
        {p.available.map((cap) => {
          const name = t(`settings.caps.${cap.slug}`, { defaultValue: cap.slug });
          return (
            <label key={cap.slug} className="flex items-center gap-2 text-sm">
              {/* A switch, not a checkbox: the change applies at once, with no Save (M18-04 Y8). */}
              <input
                type="checkbox"
                role="switch"
                checked={cap.always_enabled || on.has(cap.slug)}
                disabled={cap.always_enabled}
                aria-disabled={p.saving || undefined}
                onChange={(e) => {
                  if (p.saving) return;
                  const done = p.onSetCapabilities(
                    e.target.checked ? [...p.enabled, cap.slug] : p.enabled.filter((s) => s !== cap.slug),
                  );
                  setNotice(t(e.target.checked ? "settings.turnedOn" : "settings.turnedOff", { name }));
                  void Promise.resolve(done).then((ok) => ok === false && setNotice(""));
                }}
                className="relative h-5 w-9 shrink-0 appearance-none rounded-full bg-surface-sunk ring-1 ring-rule transition-colors before:absolute before:top-0.5 before:left-0.5 before:h-4 before:w-4 before:rounded-full before:bg-surface before:shadow before:transition-transform checked:bg-primary checked:before:translate-x-4 disabled:opacity-50 aria-disabled:opacity-50"
              />
              {name}
            </label>
          );
        })}
        <p role="status" className="text-meta font-semibold text-sourced">
          {p.saving ? t("settings.saving") : notice}
        </p>
      </section>

      {on.has("team-collab") && (
        <section className={card}>
          <h3 className="font-medium">{t("settings.team")}</h3>
          <ul aria-label={t("settings.members")} className="space-y-2">
            {p.members.map((m) => (
              <li key={m.user_id} className="flex items-center justify-between gap-2 text-sm">
                <span>{m.email}</span>
                {m.user_id !== p.currentUserId && (
                  <span className="flex items-center gap-2">
                    <select
                      aria-label={t("settings.roleFor", { email: m.email })}
                      value={m.role}
                      onChange={(e) => p.onSetRole(m.user_id, e.target.value as Role)}
                      className={select}
                    >
                      {roleOptions}
                    </select>
                    <button
                      type="button"
                      aria-label={t("settings.removeMember", { email: m.email })}
                      onClick={() => p.onRemoveMember(m.user_id)}
                      className="text-xs text-red-700 underline"
                    >
                      {t("settings.remove")}
                    </button>
                  </span>
                )}
              </li>
            ))}
          </ul>

          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              p.onInvite(email, role);
            }}
          >
            <input
              type="email"
              required
              aria-label={t("settings.inviteEmail")}
              placeholder="name@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="rounded-lg border border-slate-200 px-2 py-1 text-sm"
            />
            <select
              aria-label={t("settings.inviteRole")}
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
              className={select}
            >
              {roleOptions}
            </select>
            <button type="submit" className="btn btn-primary">
              {t("settings.sendInvite")}
            </button>
          </form>
          {p.inviteLink && (
            <div className="space-y-1 text-sm">
              <p className="text-amber-700">{t("settings.inviteOnce")}</p>
              <code className="block break-all rounded-lg bg-slate-100 p-2 font-mono text-xs">{p.inviteLink}</code>
            </div>
          )}
          {p.invites.length > 0 && (
            <ul aria-label={t("settings.pendingInvites")} className="space-y-1 text-sm">
              {p.invites.map((i) => (
                <li key={i.id} className="flex items-center justify-between gap-2">
                  <span>
                    {i.email} · {t(`settings.roles.${i.role}`, { defaultValue: i.role })}
                  </span>
                  <button
                    type="button"
                    aria-label={t("settings.revokeInvite", { email: i.email })}
                    onClick={() => p.onRevokeInvite(i.id)}
                    className="text-xs text-red-700 underline"
                  >
                    {t("connect.revoke")}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
