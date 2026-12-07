import { useState } from "react";
import { useTranslation } from "react-i18next";

export interface PersonalToken {
  id: string;
  name: string;
  token_prefix: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

interface ConnectAIDrawerProps {
  enabledCapabilities: string[];
  mcpUrl: string | null;
  workspaceSlug: string;
  onCreateToken: (name: string) => Promise<string>;
  tokens: PersonalToken[];
  onRevokeToken: (tokenId: string) => void;
  onClose: () => void;
}

const STDIO_COMMAND = "macy mcp --transport stdio";
const TOKEN_NAME = "Cursor / Antigravity";
const code = "block whitespace-pre-wrap break-all rounded-lg bg-slate-100 p-2 font-mono text-xs";

export function ConnectAIDrawer({
  enabledCapabilities,
  mcpUrl,
  workspaceSlug,
  onCreateToken,
  tokens,
  onRevokeToken,
  onClose,
}: ConnectAIDrawerProps) {
  const { t } = useTranslation();
  const [token, setToken] = useState<string | null>(null);
  const remote = enabledCapabilities.includes("remote-mcp") && mcpUrl !== null;
  const prompts = ["audit", "topics", "draft"].map((key) => ({
    title: t(`connect.prompts.${key}.title`),
    text: t(`connect.prompts.${key}.text`, { workspace: workspaceSlug }),
  }));

  return (
    <div role="dialog" aria-label={t("connect.title")} className="fixed inset-y-0 right-0 z-10 w-full max-w-md overflow-y-auto border-l border-slate-200 bg-white p-5 shadow-xl">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold">{t("connect.title")}</h2>
        <button type="button" onClick={onClose} className="text-sm text-slate-600 underline">
          {t("connect.close")}
        </button>
      </div>
      <div className="space-y-4 text-sm">
        {remote ? (
          <>
            <section>
              <h3 className="font-medium">{t("connect.urlTitle")}</h3>
              <p className="text-slate-600">{t("connect.urlHelp")}</p>
              <code className={code}>{mcpUrl}</code>
            </section>
            <section>
              <h3 className="font-medium">{t("connect.tokenTitle")}</h3>
              <button
                type="button"
                onClick={async () => setToken(await onCreateToken(TOKEN_NAME))}
                className="mt-1 rounded-lg bg-slate-900 px-3 py-1.5 text-white"
              >
                {t("connect.createToken")}
              </button>
              {token && (
                <div className="mt-2 space-y-2">
                  <p className="text-amber-700">{t("connect.tokenOnce")}</p>
                  <code className={code}>{token}</code>
                  <code className={code}>
                    {JSON.stringify(
                      { mcpServers: { macy: { serverUrl: mcpUrl, headers: { Authorization: `Bearer ${token}` } } } },
                      null,
                      2,
                    )}
                  </code>
                </div>
              )}
              <ul aria-label={t("connect.tokensTitle")} className="mt-3 space-y-1">
                {tokens
                  .filter((tok) => !tok.revoked_at)
                  .map((tok) => (
                    <li key={tok.id} className="flex items-center justify-between gap-2">
                      <span>
                        {tok.name} <span className="font-mono text-xs text-slate-500">{tok.token_prefix}…</span>
                      </span>
                      <button
                        type="button"
                        aria-label={t("connect.revokeToken", { name: tok.name })}
                        onClick={() => onRevokeToken(tok.id)}
                        className="text-xs text-red-700 underline"
                      >
                        {t("connect.revoke")}
                      </button>
                    </li>
                  ))}
              </ul>
            </section>
          </>
        ) : (
          <section>
            <p className="text-slate-600">
              {enabledCapabilities.includes("remote-mcp") ? t("connect.noPublicUrl") : t("connect.stdioHelp")}
            </p>
            <code className={code}>{STDIO_COMMAND}</code>
          </section>
        )}
        <section>
          <h3 className="font-medium">{t("connect.promptsTitle")}</h3>
          {prompts.map((p) => (
            <div key={p.title} className="mt-2">
              <p className="text-slate-700">{p.title}</p>
              <code className={code}>{p.text}</code>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
