import { flushSync } from "react-dom";

/** Runs a state update inside a View Transition so named cards morph to their new place. */
export function withTransition(update: () => void) {
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  if (!document.startViewTransition || reduce) return update();
  document.startViewTransition(() => flushSync(update));
}

/** A valid, unique view-transition-name for one card. */
export const cardName = (kind: string, id: string) => ({
  viewTransitionName: `${kind}-${id.replace(/[^a-zA-Z0-9_-]/g, "")}`,
});
