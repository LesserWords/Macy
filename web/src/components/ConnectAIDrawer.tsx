import { Copy, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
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
const code = "block min-w-0 flex-1 whitespace-pre-wrap break-all rounded-sm bg-surface-sunk p-2 font-mono text-xs text-on-surface";

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="relative pl-9">
      <span aria-hidden className="absolute left-0 top-0 grid h-6 w-6 place-items-center rounded-full bg-primary text-meta font-semibold text-on-primary">
        {n}
      </span>
      <h3 className="font-sans text-label text-on-surface">{title}</h3>
      <div className="mt-1.5 space-y-2">{children}</div>
    </li>
  );
}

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
  const [copied, setCopied] = useState(false);
  const remote = enabledCapabilities.includes("remote-mcp") && mcpUrl !== null;
  const prompts = ["audit", "topics", "draft"].map((key) => ({
    title: t(`connect.prompts.${key}.title`),
    text: t(`connect.prompts.${key}.text`, { workspace: workspaceSlug }),
  }));

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  const copyable = (value: string) => (
    <div className="flex items-start gap-2">
      <code className={code}>{value}</code>
      <button
        type="button"
        aria-label={t("connect.copy")}
        title={t("connect.copy")}
        onClick={() => void navigator.clipboard?.writeText(value).then(() => setCopied(true))}
        className="icon-btn shrink-0 hover:bg-surface-sunk"
      >
        <Copy size={15} />
      </button>
    </div>
  );

  const promptsStep = (
    <Step n={3} title={t("connect.steps.prompts")}>
      {prompts.map((p) => (
        <div key={p.title}>
          <p className="text-meta text-on-surface-muted">{p.title}</p>
          {copyable(p.text)}
        </div>
      ))}
    </Step>
  );

  return (
    <div
      role="dialog"
      aria-label={t("connect.title")}
      onKeyDown={(e) => e.key === "Escape" && onClose()}
      className="fixed inset-y-0 right-0 z-30 w-full max-w-md overflow-y-auto border-l border-rule bg-surface p-5 shadow-[0_12px_32px_rgb(24_33_43/0.14)]"
    >
      <div className="mb-5 flex items-center justify-between">
        <h2 className="text-headline font-semibold">{t("connect.title")}</h2>
        <button type="button" onClick={onClose} className="btn">
          <X aria-hidden size={14} />
          {t("connect.close")}
        </button>
      </div>
      <p role="status" aria-live="polite" className="sr-only">
        {copied ? t("connect.copied") : ""}
      </p>
      {copied && (
        <p aria-hidden className="fixed bottom-5 right-5 z-40 rounded-full bg-on-surface px-4 py-1.5 text-label text-neutral">
          {t("connect.copied")}
        </p>
      )}

      <ol aria-label={t("connect.stepsLabel")} className="space-y-6 text-sm">
        {remote ? (
          <>
            <Step n={1} title={t("connect.steps.url")}>
              <p className="text-on-surface-muted">{t("connect.urlHelp")}</p>
              {copyable(mcpUrl)}
            </Step>
            <Step n={2} title={t("connect.steps.token")}>
              <p className="text-on-surface-muted">{t("connect.tokenTitle")}</p>
              <button type="button" onClick={async () => setToken(await onCreateToken(TOKEN_NAME))} className="btn btn-primary">
                {t("connect.createToken")}
              </button>
              {token && (
                <>
                  <p className="text-query">{t("connect.tokenOnce")}</p>
                  {copyable(token)}
                  {copyable(
                    JSON.stringify(
                      { mcpServers: { macy: { serverUrl: mcpUrl, headers: { Authorization: `Bearer ${token}` } } } },
                      null,
                      2,
                    ),
                  )}
                </>
              )}
              <ul aria-label={t("connect.tokensTitle")} className="space-y-1">
                {tokens
                  .filter((tok) => !tok.revoked_at)
                  .map((tok) => (
                    <li key={tok.id} className="flex items-center justify-between gap-2">
                      <span>
                        {tok.name} <span className="font-mono text-xs text-on-surface-muted">{tok.token_prefix}…</span>
                      </span>
                      <button
                        type="button"
                        aria-label={t("connect.revokeToken", { name: tok.name })}
                        onClick={() => onRevokeToken(tok.id)}
                        className="text-xs text-strike underline"
                      >
                        {t("connect.revoke")}
                      </button>
                    </li>
                  ))}
              </ul>
            </Step>
            {promptsStep}
          </>
        ) : (
          <>
            <Step n={1} title={t("connect.steps.command")}>
              <p className="text-on-surface-muted">
                {enabledCapabilities.includes("remote-mcp") ? t("connect.noPublicUrl") : t("connect.stdioHelp")}
              </p>
              {copyable(STDIO_COMMAND)}
            </Step>
            <Step n={2} title={t("connect.steps.addTool")}>
              <p className="text-on-surface-muted">{t("connect.steps.addToolHelp")}</p>
            </Step>
            {promptsStep}
          </>
        )}
      </ol>
    </div>
  );
}
