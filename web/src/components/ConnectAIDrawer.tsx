import { Copy, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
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
  /** Rejects when the revoke failed. */
  onRevokeToken: (tokenId: string) => unknown;
  /** Set when the token list on screen could not be read again. */
  listFailed?: boolean;
  onReloadTokens?: () => void;
  onClose: () => void;
}

const STDIO_COMMAND = "macy mcp --transport stdio";
const TOKEN_NAME = "Cursor / Antigravity";
const code = "block min-w-0 flex-1 whitespace-pre-wrap break-all rounded-sm bg-surface-sunk p-2 font-mono text-xs text-on-surface";

const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]"]);

/** Why a remote AI client may fail to reach this MCP address (M18-04 Y3). */
function addressWarnings(mcpUrl: string): { otherOrigin: string | null; loopback: boolean } {
  try {
    const url = new URL(mcpUrl);
    return {
      otherOrigin: url.origin === window.location.origin ? null : url.origin,
      loopback: LOOPBACK.has(url.hostname) || url.hostname.endsWith(".localhost"),
    };
  } catch {
    return { otherOrigin: null, loopback: false };
  }
}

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
  listFailed = false,
  onReloadTokens,
  onClose,
}: ConnectAIDrawerProps) {
  const { t } = useTranslation();
  const [token, setToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [revokeError, setRevokeError] = useState<string | null>(null);
  const revoke = async (tokenId: string) => {
    setRevokeError(null);
    try {
      await onRevokeToken(tokenId);
    } catch (err) {
      setRevokeError(err instanceof Error ? err.message : String(err));
    }
  };
  const remote = enabledCapabilities.includes("remote-mcp") && mcpUrl !== null;
  const warn = remote ? addressWarnings(mcpUrl) : null;
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);

  // Native modal: focus trap, dimmed backdrop, and `cancel` on Escape. jsdom lacks showModal(), so fall back to `open`.
  useEffect(() => {
    const el = dialog.current;
    if (!el || el.open) return;
    if (typeof el.showModal === "function") el.showModal();
    else el.setAttribute("open", "");
    closeButton.current?.focus();
  }, []);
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
    <dialog
      ref={dialog}
      aria-label={t("connect.title")}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      // The inner panel fills the dialog, so a click on the dialog itself is a click on the backdrop.
      onClick={(e) => e.target === e.currentTarget && onClose()}
      className="fixed inset-y-0 right-0 left-auto z-30 m-0 h-full max-h-none w-full max-w-md border-l border-rule bg-surface p-0 text-on-surface shadow-[0_12px_32px_rgb(24_33_43/0.14)] backdrop:bg-on-surface/40"
    >
      <div className="h-full overflow-y-auto p-5">
      <div className="mb-5 flex items-center justify-between">
        <h2 className="text-headline font-semibold">{t("connect.title")}</h2>
        <button ref={closeButton} type="button" onClick={onClose} className="btn">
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
              {warn && (warn.otherOrigin || warn.loopback) && (
                <div role="note" className="space-y-1 rounded-md bg-query-soft p-2 text-meta text-query">
                  {warn.otherOrigin && (
                    <p>{t("connect.otherOrigin", { studio: window.location.origin, mcp: warn.otherOrigin })}</p>
                  )}
                  {warn.loopback && <p>{t("connect.loopback")}</p>}
                </div>
              )}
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
              {revokeError !== null && (
                <p role="alert" className="text-strike">
                  {t("connect.revokeFailed", { error: revokeError })}
                </p>
              )}
              {listFailed && (
                <div role="alert" className="flex flex-wrap items-center gap-2 text-strike">
                  <p>{t("connect.tokensLoadFailed")}</p>
                  <button type="button" className="btn" onClick={onReloadTokens}>
                    {t("nav.retry")}
                  </button>
                </div>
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
                        onClick={() => void revoke(tok.id)}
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
    </dialog>
  );
}
