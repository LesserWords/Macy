import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

interface LoadGateProps {
  loaded: boolean;
  failed: boolean;
  name: string;
  message: string;
  onRetry: () => Promise<unknown>;
  children: ReactNode;
}

/** Shows a settings panel only once its value has loaded; a failed load is an alert with a retry. */
export function LoadGate({ loaded, failed, name, message, onRetry, children }: LoadGateProps) {
  const { t } = useTranslation();
  const id = useId();
  const [retrying, setRetrying] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const pressed = useRef(false);

  useEffect(() => {
    if (!loaded || !pressed.current) return;
    pressed.current = false;
    // Not when the admin moved focus to another control while the retry ran.
    if (document.activeElement !== document.body) return;
    const heading = panel.current?.querySelector("h3");
    if (!heading) return;
    heading.tabIndex = -1;
    heading.focus();
  }, [loaded]);

  if (loaded)
    return <div ref={panel}>{children}</div>;
  if (!failed)
    return (
      <p role="status" className="text-on-surface-muted">
        {t("nav.opening", { name })}
      </p>
    );
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg bg-strike-soft px-4 py-3 text-strike">
      <p id={id}>{retrying ? t("nav.opening", { name }) : message}</p>
      <button
        type="button"
        className="btn"
        aria-describedby={id}
        aria-disabled={retrying || undefined}
        onClick={() => {
          if (retrying) return;
          pressed.current = true;
          setRetrying(true);
          onRetry()
            .catch(() => undefined)
            .finally(() => setRetrying(false));
        }}
      >
        {t("nav.retry")}
      </button>
    </div>
  );
}
