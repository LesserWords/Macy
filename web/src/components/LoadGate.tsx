import { useEffect, useId, useRef, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

interface LoadGateProps {
  loaded: boolean;
  failed: boolean;
  retrying: boolean;
  name: string;
  message: string;
  onRetry: () => void;
  children: ReactNode;
}

/** Shows a settings panel only once its value has loaded; a failed load is an alert with a retry. */
export function LoadGate({ loaded, failed, retrying, name, message, onRetry, children }: LoadGateProps) {
  const { t } = useTranslation();
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const held = useRef(false);
  const inside = useRef(false);

  // Read before the commit removes the button: afterwards the focus is already lost.
  if (loaded && button.current && document.activeElement === button.current) held.current = true;

  // Same for the content: it is replaced by the alert, so focus goes to Try again.
  if (!loaded && panel.current?.contains(document.activeElement)) inside.current = true;

  useEffect(() => {
    if (loaded) inside.current = false;
    if (loaded || !failed || !inside.current) return;
    inside.current = false;
    if (document.activeElement === document.body) button.current?.focus();
  }, [loaded, failed]);

  useEffect(() => {
    if (!loaded || !held.current) return;
    held.current = false;
    // Not when the admin moved focus to another control meanwhile.
    if (document.activeElement !== document.body) return;
    const heading = panel.current?.querySelector<HTMLElement>("h2, h3");
    if (!heading) return;
    heading.tabIndex = -1;
    heading.focus();
  }, [loaded]);

  if (loaded) return <div ref={panel}>{children}</div>;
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
        ref={button}
        type="button"
        className="btn"
        aria-describedby={id}
        aria-disabled={retrying || undefined}
        onClick={() => {
          if (!retrying) onRetry();
        }}
      >
        {t("nav.retry")}
      </button>
    </div>
  );
}
