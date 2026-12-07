import { useState } from "react";
import { useTranslation } from "react-i18next";

type Role = "admin" | "editor" | "viewer";
const ROLES: Role[] = ["admin", "editor", "viewer"];

export interface SettingsProps {
  available: Array<{ slug: string; always_enabled: boolean }>;
  enabled: string[];
  members: Array<{ user_id: string; email: string; role: string }>;
  invites: Array<{ id: string; email: string; role: string }>;
  inviteLink: string | null;
  currentUserId: string;
  onSetCapabilities: (enabled: string[]) => void;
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
  const roleOptions = ROLES.map((r) => (
    <option key={r} value={r}>
      {t(`settings.roles.${r}`)}
    </option>
  ));

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">{t("nav.settings")}</h2>
      <section className={card}>
        <h3 className="font-medium">{t("settings.capabilities")}</h3>
        <p className="text-sm text-slate-600">{t("settings.capabilitiesHelp")}</p>
        {p.available.map((cap) => (
          <label key={cap.slug} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={cap.always_enabled || on.has(cap.slug)}
              disabled={cap.always_enabled}
              onChange={(e) =>
                p.onSetCapabilities(
                  e.target.checked ? [...p.enabled, cap.slug] : p.enabled.filter((s) => s !== cap.slug),
                )
              }
            />
            {t(`settings.caps.${cap.slug}`, { defaultValue: cap.slug })}
          </label>
        ))}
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
            <button type="submit" className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm text-white">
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
