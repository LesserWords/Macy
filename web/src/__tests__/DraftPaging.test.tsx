import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";
import { deferred, down, json, stubApp, studioDraft, WORKSPACE } from "../test/appStub";

const flush = () => act(() => new Promise((resolve) => setTimeout(resolve, 20)));
const item = (n: number, status = "pass") => ({ id: `d-${n}`, status, payload: { title: `Draft ${n}` } });
const many = (n: number, status = "pass") => Array.from({ length: n }, (_, i) => item(i + 1, status));

let listed: string[] = [];

/** A list API that pages like the server: `limit` (50 by default), `total`, `counts`, `heads`. */
function serve(all: ReturnType<typeof item>[], more: { total?: number; counts?: Record<string, number>; heads?: ReturnType<typeof item>[] } = {}) {
  return (path: string) => {
    if (path.startsWith("/api/v1/drafts?")) {
      listed.push(path);
      const limit = Number(new URL(path, "http://local").searchParams.get("limit") ?? 50);
      return json({ items: all.slice(0, limit), total: all.length, counts: { pass: all.length }, heads: [], ...more });
    }
    if (path.startsWith("/api/v1/drafts/") && !path.includes("/ai-proposals")) return json(studioDraft());
    return undefined;
  };
}

async function open(tab?: "Drafts") {
  render(<App />);
  await screen.findByRole("navigation", { name: "Main navigation" });
  await flush();
  if (tab) {
    fireEvent.click(within(screen.getByRole("navigation", { name: "Main navigation" })).getByRole("button", { name: tab }));
    await flush();
  }
}

const cards = () => screen.queryAllByRole("button", { name: /^Draft \d+/ });

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
  sessionStorage.clear();
  listed = [];
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("The draft list is fetched a page at a time (#324)", () => {
  it("fetches the second page only on Show more", async () => {
    stubApp({ on: serve(many(60)) });
    await open("Drafts");

    expect(cards()).toHaveLength(50);
    expect(listed.filter((p) => p.includes("limit="))).toEqual([]);

    fireEvent.click(screen.getByRole("button", { name: "Show more" }));
    await flush();

    expect(cards()).toHaveLength(60);
    expect(listed.filter((p) => p.includes("limit="))).toEqual(["/api/v1/drafts?workspace_id=ws-1&limit=100"]);
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });

  it("keeps the loaded pages when an action reloads the list", async () => {
    stubApp({ on: serve(many(60)) });
    await open("Drafts");
    fireEvent.click(screen.getByRole("button", { name: "Show more" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: /^Draft 55(?!\d)/ }));
    await flush();

    listed = [];
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await flush();
    fireEvent.click(screen.getByRole("button", { name: "Back to drafts" }));
    await flush();

    expect(listed).toEqual(["/api/v1/drafts?workspace_id=ws-1&limit=100"]);
    expect(cards()).toHaveLength(60);
  });

  it("counts the waiting drafts below the page", async () => {
    stubApp({ on: serve(many(2), { total: 60, counts: { pass: 60 } }) });
    await open("Drafts");
    fireEvent.click(screen.getByRole("button", { name: /^Draft 1(?!\d)/ }));
    await flush();

    expect(screen.getByRole("button", { name: "Approve & next (59)" })).toBeInTheDocument();
  });

  it("shows each Home lane with its full count and its first cards", async () => {
    const heads = [item(101, "published"), item(102, "published")];
    stubApp({ on: serve(many(2), { total: 72, counts: { pass: 2, published: 70 }, heads }) });
    await open();

    const published = within(screen.getByRole("region", { name: /^Published/ }));
    expect(published.getByText("70")).toBeInTheDocument();
    expect(published.getByText("Draft 101")).toBeInTheDocument();
    expect(published.getByRole("button", { name: /65/ })).toBeInTheDocument();
  });
});

/** A server of 120 drafts whose next `limit=` reads are answered by `answers`, in order. */
function serveMore(...answers: Array<Response | Promise<Response>>) {
  const page = serve(many(120));
  return (path: string) => {
    if (path.startsWith("/api/v1/drafts?") && path.includes("limit=") && answers.length > 0) {
      listed.push(path);
      return answers.shift();
    }
    return page(path);
  };
}

const showMore = () => screen.getByRole("button", { name: "Show more" });

describe("Show more says what happens (#324)", () => {
  it("says that it failed next to the button, until a later try works", async () => {
    stubApp({ on: serveMore(down()) });
    await open("Drafts");

    fireEvent.click(showMore());
    await flush();

    expect(screen.getByText("More drafts did not load. Try again.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();

    fireEvent.click(showMore());
    await flush();

    expect(cards()).toHaveLength(100);
    expect(screen.queryByText("More drafts did not load. Try again.")).toBeNull();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("asks once while it loads and then moves focus to the first new card", async () => {
    const answer = deferred();
    stubApp({ on: serveMore(answer.promise) });
    await open("Drafts");

    showMore().focus();
    fireEvent.click(showMore());
    await flush();
    fireEvent.click(showMore());
    await flush();

    expect(showMore()).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText("Loading more drafts…")).toHaveAttribute("role", "status");
    expect(listed.filter((p) => p.includes("limit="))).toHaveLength(1);

    answer.release(json({ items: many(100), total: 120, counts: { pass: 120 }, heads: [] }));
    await flush();

    expect(document.activeElement).toBe(screen.getByRole("button", { name: /^Draft 51(?!\d)/ }));
    expect(showMore()).not.toHaveAttribute("aria-disabled");
    expect(screen.queryByText("Loading more drafts…")).toBeNull();
  });

  it("asks the next workspace for its first page and drops a late answer", async () => {
    const workspaces = [WORKSPACE, { ...WORKSPACE, workspace_id: "ws-2", slug: "beta", name: "Beta Shop" }];
    const late = deferred();
    const page = serveMore(late.promise);
    stubApp({
      on: (path) => {
        if (path.startsWith("/api/v1/auth/me")) return json({ user: { user_id: "u-1", email: "a@example.test" }, workspaces });
        if (path.startsWith("/api/v1/home")) {
          const workspace = workspaces.find((w) => path.endsWith(w.workspace_id));
          return json({ workspace, status: {}, enabled_capabilities: ["editorial-pipeline"] });
        }
        return page(path);
      },
    });
    await open("Drafts");
    fireEvent.click(showMore());
    await flush();
    const switchTo = async (name: RegExp) => {
      fireEvent.click(within(screen.getByRole("navigation", { name: "Workspace" })).getByRole("button", { name }));
      await flush();
    };

    listed = [];
    await switchTo(/Beta Shop/);
    await switchTo(/Acme/);
    late.release(json({ items: many(100), total: 120, counts: { pass: 120 }, heads: [] }));
    await flush();

    expect(listed).toEqual(["/api/v1/drafts?workspace_id=ws-2", "/api/v1/drafts?workspace_id=ws-1"]);
    fireEvent.click(within(screen.getByRole("navigation", { name: "Main navigation" })).getByRole("button", { name: /^Drafts/ }));
    await flush();
    expect(cards()).toHaveLength(50);
  });
});

describe("The published posts counts hold only live posts (#323)", () => {
  const publications = { items: [], total: 2, live: 1 };

  it("says one published post on the Home checklist and the Settings card", async () => {
    stubApp({
      on: (path) => {
        if (path.startsWith("/api/v1/publications")) return json(publications);
        if (path.startsWith("/api/v1/home"))
          return json({ workspace: WORKSPACE, status: {}, enabled_capabilities: ["editorial-pipeline"] });
        return undefined;
      },
    });
    await open();

    expect(screen.getByText("1 published post")).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("navigation", { name: "Main navigation" })).getByRole("button", { name: "Settings" }));
    await flush();
    expect(within(screen.getByRole("button", { name: /^Published posts/ })).getByText("1 published post")).toBeInTheDocument();
  });
});
