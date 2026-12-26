import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { PASSWORD_LENGTH } from "../lib/password";

export interface InviteInfo {
  workspace_name: string;
  email: string;
  role: string;
}

export interface JoinProps {
  invite: InviteInfo | null;
  error: string | null;
  passwordRefused?: boolean;
  google: boolean;
  token: string;
  signedInEmail: string | null;
  onRetype?: () => void;
  onAccept: (password?: string) => void;
}

export function Join({ invite, error, passwordRefused = false, google, token, signedInEmail, onRetype, onAccept }: JoinProps) {
  const { t } = useTranslation();
  const [password, setPassword] = useState("");
  const passwordField = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (passwordRefused) passwordField.current?.focus();
  }, [passwordRefused]);
  const asInvitee = invite !== null && signedInEmail?.toLowerCase() === invite.email.toLowerCase();

  return (
    <div className="mx-auto mt-20 max-w-sm space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
      {invite && (
        <>
          <h1 className="text-lg font-semibold text-slate-900">{t("join.title", { workspace: invite.workspace_name })}</h1>
          <p className="text-sm text-slate-600">
            {t("join.details", { email: invite.email, role: t(`settings.roles.${invite.role}`, { defaultValue: invite.role }) })}
          </p>
        </>
      )}
      {error && (
        <p id="join-error" role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      )}
      {invite && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            onAccept(asInvitee ? undefined : password);
          }}
        >
          {!asInvitee && (
            <>
              {google && (
                <a
                  href={`/api/v1/auth/google/start?invite=${encodeURIComponent(token)}`}
                  className="block w-full rounded-lg border border-slate-300 py-2 text-center text-sm font-medium text-slate-900"
                >
                  {t("auth.google")}
                </a>
              )}
              <label className="block text-sm font-medium text-slate-700">
                {t("auth.password")}
                <input
                  ref={passwordField}
                  type="password"
                  required
                  aria-invalid={passwordRefused}
                  aria-describedby={error ? "join-error join-password-hint" : "join-password-hint"}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (passwordRefused) onRetype?.();
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm aria-invalid:border-rose-600"
                />
              </label>
              <p id="join-password-hint" className="text-xs text-slate-500">
                {t("join.passwordHint", PASSWORD_LENGTH)}
              </p>
            </>
          )}
          <button type="submit" className="btn btn-primary w-full justify-center">
            {t("join.accept")}
          </button>
        </form>
      )}
    </div>
  );
}
