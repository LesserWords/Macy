import { useState } from "react";
import { useTranslation } from "react-i18next";
import { safeNext } from "../lib/api";

const GOOGLE_ERRORS = ["google_failed", "google_no_account", "invite_failed"];

interface SignInProps {
  google: boolean;
  search: string;
  error: string | null;
  onLogin: (email: string, password: string) => void;
}

export function SignIn({ google, search, error, onLogin }: SignInProps) {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const loginError = new URLSearchParams(search).get("login_error");
  const next = safeNext(search);
  const field = "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm";

  return (
    <div className="mx-auto mt-20 max-w-sm rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
      <h1 className="text-lg font-semibold text-slate-900">
        {t("auth.signInTitle")}
      </h1>
      {loginError && GOOGLE_ERRORS.includes(loginError) && (
        <p role="alert" className="mt-2 text-sm text-rose-600">
          {t(`auth.errors.${loginError}`)}
        </p>
      )}
      {error && <p className="mt-2 text-sm text-rose-600">{error}</p>}
      {google && (
        <a
          href={`/api/v1/auth/google/start${next ? `?next=${encodeURIComponent(next)}` : ""}`}
          className="mt-4 block w-full rounded-lg border border-slate-300 py-2 text-center text-sm font-medium text-slate-900"
        >
          {t("auth.google")}
        </a>
      )}
      <form
        className="mt-4 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          onLogin(email, password);
        }}
      >
        <input
          type="email"
          placeholder={t("auth.email")}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className={field}
          required
        />
        <input
          type="password"
          placeholder={t("auth.password")}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className={field}
          required
        />
        <button
          type="submit"
          className="w-full rounded-lg bg-slate-900 py-2 text-sm font-medium text-white"
        >
          {t("auth.signIn")}
        </button>
      </form>
    </div>
  );
}
