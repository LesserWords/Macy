import { ArrowLeft, Megaphone, Newspaper, PaintBucket, Palette, Plug, Rss, Users, Webhook } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { AppShell, studioRole, type StudioTab } from "./components/AppShell";
import type { SlotEdits } from "./components/ImageSlots";
import { ConnectAIDrawer, type PersonalToken } from "./components/ConnectAIDrawer";
import { LoadGate } from "./components/LoadGate";
import { SettingsDeck, type SettingsPanel } from "./components/SettingsDeck";
import { SignIn } from "./components/SignIn";
import { ApiError, apiFetch, safeNext } from "./lib/api";
import { withTransition } from "./lib/motion";
import { PASSWORD_LENGTH } from "./lib/password";
import { pathToRoute, routeToPath } from "./lib/routes";
import { WORKSPACE_COLORS, rememberWorkspace, rememberedWorkspace, workspaceColor } from "./lib/workspaceColor";
import { ContentIdeas, type ContentIdeaItem, type DecisionExtra } from "./pages/ContentIdeas";
import type { DraftImport } from "./components/ImportDraft";
import { DraftQueue, PAGE, type DraftQueueItem } from "./pages/DraftQueue";
import type { BriefActionInput, BriefData, BriefPreview, BriefRunInput, BriefTabApi } from "./components/BriefPanel";
import { DraftStudio, type StudioDraft, type VerifyPreview, type VerifyResult } from "./pages/DraftStudio";
import type { AiProposal } from "./components/ProposalsInbox";
import type { AiAcceptMeta, AiActionInput, AiPreview, AiRunInput, AiRunResult, SlotAcceptMeta } from "./components/SendToAI";
import { Home } from "./pages/Home";
import { Join, type InviteInfo } from "./pages/Join";
import { OnboardingWizard, type OnboardingWizardProps, type SetupAnswers } from "./pages/OnboardingWizard";
import { Runs, type RunItem, type RunOptions } from "./pages/Runs";
import { SeoHealth, type AuditReport, type SiteReport } from "./pages/SeoHealth";
import { Settings, type SettingsProps } from "./pages/Settings";
import { BrandSettings, type BrandProfile } from "./pages/settings/BrandSettings";
import { CampaignSettings, type Campaign, type Estimate, type EstimateQuery } from "./pages/settings/CampaignSettings";
import { ConnectedApps, verifiedCount, type ConnectedAppsProps } from "./pages/settings/ConnectedApps";
import { PublishedPosts, type Publication, type SitemapImport } from "./pages/settings/PublishedPosts";
import { SourcesSettings, type Source, type SourceCheck } from "./pages/settings/SourcesSettings";
import { Webhooks, type WebhooksProps } from "./pages/settings/Webhooks";
import { WorkspaceColor } from "./pages/settings/WorkspaceColor";

interface AuthMeResponse {
  user: { user_id: string; email: string; ui_locale?: string };
  workspaces: Array<{ workspace_id: string; slug: string; name: string; role?: string; color?: string | null }>;
}

function saveLocale(locale: string): Promise<unknown> {
  // A failed save keeps the chosen language for this page only.
  return apiFetch("/api/v1/auth/me/locale", { method: "PUT", body: JSON.stringify({ ui_locale: locale }) }).catch(
    () => undefined,
  );
}

interface HomeResponse {
  workspace: { workspace_id: string; slug: string; name: string };
  status: {
    gate1_awaiting_count?: number;
    gate2_awaiting_count?: number;
    monthly_spend_usd?: number;
    monthly_cap_usd?: number;
  };
  enabled_capabilities: string[];
}

type SetupApps = Pick<ConnectedAppsProps, "items" | "ports" | "presets">;
const NO_APPS: SetupApps = { items: [], ports: {}, presets: [] };
type FailKey = "campaign" | "brand" | "apps" | "sources" | "posts" | "hooks" | "team" | "runs" | "capabilities";
// A successful write to one of these makes the value on screen out of date.
const WRITES: Array<[string, FailKey]> = [
  ["/admin/brand", "brand"],
  ["/admin/campaign", "campaign"],
  ["/admin/integrations", "apps"],
  ["/admin/sources", "sources"],
  ["/admin/publications", "posts"],
  ["/admin/webhooks", "hooks"],
  ["/admin/capabilities", "capabilities"],
  ["/admin/capabilities", "team"],
  ["/admin/invites", "team"],
  ["/admin/members", "team"],
];
// Shown as "saved, but did not reload"; a later successful reload drops it.
const NOT_RELOADED = "not-reloaded";
/** The answer of a publish: the stored publication, with `failed` and the reason when this call failed. */
type PublishAnswer = { status?: string; error?: string; destination?: string; url?: string | null; published_at?: string | null };
/** Approve can publish at once: its answer holds the publication (#366). */
type DecideAnswer = { publication?: PublishAnswer | null };
/**
 * True when `draft` holds a publication made after the failed call (#353). A re-publish that keeps the
 * date and the address is not seen: the answer has no value that changes on every success.
 */
const publishedSince = (draft: StudioDraft, failed: PublishAnswer) =>
  (draft.publications ?? []).some(
    (p) => p.status === "published" && p.destination === failed.destination && (p.published_at !== failed.published_at || p.url !== failed.url),
  );
/** A dropped network or a non-JSON answer must show too, not only the API's own errors. */
const asApiError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", err instanceof Error ? err.message : String(err), "");

type DraftRow = { id: string; status: string; payload?: { title?: string }; publication_mode?: string | null };

const toDraftCard = (row: DraftRow): DraftQueueItem => ({
  id: row.id,
  title: row.payload?.title ?? "",
  status: row.status === "published" && row.publication_mode === "draft" ? "sent_draft" : row.status,
});

export function App() {
  const { t, i18n } = useTranslation();
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [home, setHome] = useState<HomeResponse | null>(null);
  const [wsId, setWsId] = useState<string | null>(null);
  const [tokens, setTokens] = useState<PersonalToken[]>([]);
  const [tokensFailed, setTokensFailed] = useState(false);
  // The workspace with a feature switch on its way: the next switch is built from its answer.
  const [savingSwitch, setSavingSwitch] = useState<string | null>(null);
  const [ideas, setIdeas] = useState<ContentIdeaItem[]>([]);
  const [initialRoute] = useState(() => pathToRoute(window.location.pathname));
  // Connect AI is a modal over the current screen, not a screen (M18-04 Y1); its old path opens it over Home.
  const [connectOpen, setConnectOpen] = useState(initialRoute.tab === "connect_ai");
  const [tab, setTab] = useState<StudioTab>(initialRoute.tab === "connect_ai" ? "home" : initialRoute.tab);
  const [panel, setPanel] = useState<string | null>(initialRoute.panel ?? null);
  const [pendingDraft, setPendingDraft] = useState<string | null>(initialRoute.draftId ?? null);
  const [drafts, setDrafts] = useState<DraftQueueItem[]>([]);
  // What the loaded pages do not hold: all drafts, per status, and the first of each status below.
  const [queue, setQueue] = useState<{ total?: number; counts?: Record<string, number>; heads?: DraftQueueItem[] }>({});
  const draftLimit = useRef(PAGE);
  // Only the newest list read counts, also after leaving a workspace and coming back.
  const draftRead = useRef(0);
  const [showingMore, setShowingMore] = useState<{ busy?: boolean; failed?: boolean }>({});
  const [studio, setStudio] = useState<StudioDraft | null>(null);
  const [studioError, setStudioError] = useState<ApiError | null>(null);
  // Per draft, so the reason of a failed publish outlives leaving the draft or a click on its tab.
  const [publishErrors, setPublishErrors] = useState<Record<string, PublishAnswer | undefined>>({});
  // Set while the draft that a brief wrote is not on screen; `draft` is the one that stayed.
  const [writtenNotice, setWrittenNotice] = useState<{ draft: string; text: string } | null>(null);
  // Why the draft the person asked for did not open; actions on the open draft use `studioError`.
  const [openError, setOpenError] = useState<string | null>(null);
  // Pending requests per draft id that reload the draft; a counter, so overlapping requests work.
  const [working, setWorking] = useState<Record<string, number>>({});
  const [proposals, setProposals] = useState<AiProposal[]>([]);
  const [importError, setImportError] = useState<string | null>(null);
  const [google, setGoogle] = useState(false);
  const [mcpUrl, setMcpUrl] = useState<string | null>(null);
  const [audit, setAudit] = useState<AuditReport | null>(null);
  const [auditBusy, setAuditBusy] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [crawl, setCrawl] = useState<SiteReport | null>(null);
  const [runs, setRuns] = useState<RunItem[] | undefined>(undefined);
  // An empty list is shown only once it has loaded.
  const [listed, setListed] = useState<{ drafts?: boolean; ideas?: boolean }>({});
  // Per workspace, so coming back while a run request is pending cannot start a second run.
  const [runsBusy, setRunsBusy] = useState<Record<string, boolean>>({});
  const [runsError, setRunsError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [admin, setAdmin] = useState<Pick<SettingsProps, "available" | "members" | "invites"> | undefined>(undefined);
  const [inviteToken, setInviteToken] = useState(() => new URLSearchParams(window.location.search).get("invite"));
  const [invite, setInvite] = useState<InviteInfo | null>(null);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joinPasswordRefused, setJoinPasswordRefused] = useState(false);
  // Undefined until this workspace's campaign has loaded: the form must not show another state first.
  const [campaign, setCampaign] = useState<Campaign | null | undefined>(undefined);
  // A failed flag only shows while the value is still unloaded: a failed reload keeps loaded values.
  const [failed, setFailed] = useState<Partial<Record<FailKey, boolean>>>({});
  const [panelRetrying, setPanelRetrying] = useState<Partial<Record<FailKey | "checklist", boolean>>>({});
  // Values a successful write changed: if their reload fails, the old value must not stay on screen.
  const outdated = useRef(new Set<FailKey>());
  // Counts the successful writes per value: a read that started before a write must not replace the value.
  const writes = useRef<Partial<Record<FailKey, number>>>({});
  // A ref does not render: this shows that a write made a value out of date.
  const [, setWritten] = useState(0);
  const [brand, setBrand] = useState<BrandProfile | null | undefined>(undefined);
  const [sources, setSources] = useState<Source[] | undefined>(undefined);
  const [publications, setPublications] = useState<{ items: Publication[]; total: number; live: number } | undefined>(undefined);
  const [lastImport, setLastImport] = useState<SitemapImport | null>(null);
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [ideasError, setIdeasError] = useState<string | null>(null);
  const [apps, setApps] = useState<SetupApps | undefined>(undefined);
  const forget: Partial<Record<FailKey, () => void>> = {
    posts: () => setPublications(undefined),
    campaign: () => setCampaign(undefined),
    brand: () => setBrand(undefined),
    apps: () => setApps(undefined),
    sources: () => setSources(undefined),
  };
  const [appResults, setAppResults] = useState<ConnectedAppsProps["results"]>({});
  const [hooks, setHooks] = useState<Pick<WebhooksProps, "subscriptions" | "deliveries"> | undefined>(undefined);
  // Shown once, so kept for the workspace that made it until its admin leaves Settings with its panel open.
  const [oneTime, setOneTime] = useState<Record<string, { invite?: string; secret?: string }>>({});
  const [setup, setSetup] = useState<Pick<OnboardingWizardProps, "capabilities" | "presets"> | null>(null);
  const [setupBusy, setSetupBusy] = useState(false);
  // The open workspace. A response or failure for another one never settles, so its loader stops
  // there and no tab shows another workspace's data (#274).
  const current = useRef<string | null>(null);
  const tabCapabilities = useRef(["core-compliance"]);
  const [openFailed, setOpenFailed] = useState(false);
  // Counts every open, so Try again reloads the open screen and an older failure is ignored.
  const openCount = useRef(0);
  const [opened, setOpened] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const stale = (workspaceId: string) => current.current !== workspaceId;
  // The history listener is set once, so it reaches the latest leaveSettings through this.
  const leaving = useRef<() => void>(() => {});
  // True while Draft Studio holds unsaved text; leaving the draft then asks first (#305).
  const unsaved = useRef(false);
  // The draft on screen: a reload that ends after the person left it must not replace the screen.
  const openId = useRef<string | null>(null);
  const opens = useRef(0);
  openId.current = studio?.draft.id ?? null;
  const confirmLeave = useRef<() => boolean>(() => true);
  // Unsaved image slot text: a save that changes the draft status remounts the studio, and this carries it over.
  const slotEdits = useRef<{ id: string; edits: SlotEdits }>({ id: "", edits: {} });
  confirmLeave.current = () => {
    const leave = !unsaved.current || window.confirm(t("studio.leaveUnsaved"));
    if (leave) slotEdits.current = { id: "", edits: {} };
    return leave;
  };
  const lastPath = useRef(window.location.pathname);
  async function fetchFor<T>(workspaceId: string, path: string): Promise<T> {
    try {
      const value = await apiFetch<T>(path);
      if (!stale(workspaceId)) return value;
    } catch (err) {
      if (!stale(workspaceId)) throw err;
    }
    return new Promise<T>(() => {});
  }

  /** Loads one value and records its failure; a read that a newer write overtook is dropped. */
  const loadInto = async <T,>(key: FailKey, load: () => Promise<T>, set: (value: T) => void) => {
    const before = writes.current[key] ?? 0;
    const overtaken = () => (writes.current[key] ?? 0) !== before;
    try {
      const value = await load();
      if (overtaken()) return;
      set(value);
      outdated.current.delete(key);
      setFailed((prev) => ({ ...prev, [key]: false }));
    } catch (err) {
      if (!overtaken()) {
        if (outdated.current.has(key)) forget[key]?.();
        setFailed((prev) => ({ ...prev, [key]: true }));
      }
      throw err;
    }
  };

  /** Whatever the capabilities: its creator decides drafts, also with the editorial pipeline off (#353). */
  const loadCampaign = (workspaceId: string) =>
    loadInto<Campaign | null | undefined>(
      "campaign",
      () => fetchFor<{ campaign: Campaign | null }>(workspaceId, `/api/v1/campaign?workspace_id=${workspaceId}`).then((r) => r.campaign ?? null),
      setCampaign,
    );

  /** Campaign, sources, posts, brand, and apps: Settings edits them and the Home checklist reads them. */
  const loadSetup = async (workspaceId: string, editorial: boolean) => {
    const q = `workspace_id=${workspaceId}`;
    const get = <T,>(path: string) => fetchFor<T>(workspaceId, `${path}?${q}`);
    // One failure must not hide the other values.
    const results = await Promise.allSettled([
      loadCampaign(workspaceId),
      loadInto<Source[] | undefined>("sources", () => (editorial ? get<{ items: Source[] }>("/api/v1/sources").then((r) => r.items) : Promise.resolve(undefined)), setSources),
      loadInto(
        "posts",
        () => (editorial ? get<{ items: Publication[]; total: number; live: number }>("/api/v1/publications") : Promise.resolve({ items: [], total: 0, live: 0 })),
        setPublications,
      ),
      loadInto("brand", () => get<{ brand: { payload: BrandProfile } | null }>("/api/v1/brand").then((r) => r.brand?.payload ?? null), setBrand),
      loadInto("apps", () => get<SetupApps>("/api/v1/integrations"), setApps),
    ]);
    const bad = results.find((r): r is PromiseRejectedResult => r.status === "rejected");
    if (bad) throw bad.reason;
  };

  const loadSettings = async (workspaceId: string) => {
    const q = `workspace_id=${workspaceId}`;
    const get = <T,>(path: string) => fetchFor<T>(workspaceId, `${path}?${q}`);
    const toggles = writes.current.capabilities ?? 0;
    const caps = await get<{ available_capabilities: SettingsProps["available"]; enabled_capabilities: string[] }>(
      "/api/v1/capabilities",
    ).catch((err: unknown) => {
      // Without it no panel could load: each shows its failure, not an endless loading line.
      setFailed((prev) => ({ ...prev, campaign: true, brand: true, apps: true, sources: true, posts: true, hooks: true, team: true }));
      throw err;
    });
    // A toggle saved meanwhile has its own load: this older answer must not undo any of it.
    if ((writes.current.capabilities ?? 0) !== toggles) return;
    outdated.current.delete("capabilities");
    setHome((prev) => prev && { ...prev, enabled_capabilities: caps.enabled_capabilities });
    const team = caps.enabled_capabilities.includes("team-collab");
    // One failure must not stop the other loads.
    const results = await Promise.allSettled([
      loadSetup(workspaceId, caps.enabled_capabilities.includes("editorial-pipeline")),
      loadInto(
        "hooks",
        async () => ({
          subscriptions: (await get<{ items: WebhooksProps["subscriptions"] }>("/api/v1/webhooks")).items,
          deliveries: (await get<{ items: WebhooksProps["deliveries"] }>("/api/v1/webhooks/deliveries")).items,
        }),
        setHooks,
      ),
      loadInto(
        "team",
        async () => ({
          available: caps.available_capabilities,
          members: (await get<{ items: SettingsProps["members"] }>("/api/v1/members")).items,
          invites: team ? (await get<{ items: SettingsProps["invites"] }>("/api/v1/admin/invites")).items : [],
        }),
        setAdmin,
      ),
    ]);
    const bad = results.find((r): r is PromiseRejectedResult => r.status === "rejected");
    if (bad) throw bad.reason;
    // Only once nothing written is still unread: an older load can finish after a newer one failed.
    if (outdated.current.size === 0) setSettingsError((prev) => (prev === NOT_RELOADED ? null : prev));
  };

  const loadRuns = (workspaceId: string) =>
    loadInto("runs", async () => (await fetchFor<{ items: RunItem[] }>(workspaceId, `/api/v1/runs?workspace_id=${workspaceId}`)).items, setRuns);

  const loadTokens = async (workspaceId: string) => {
    const res = await fetchFor<{ items: PersonalToken[] }>(workspaceId, `/api/v1/mcp/tokens?workspace_id=${workspaceId}`);
    setTokens(res.items);
    setTokensFailed(false);
  };
  const reloadTokens = (workspaceId: string) => loadTokens(workspaceId).catch(() => setTokensFailed(true));

  const loadDrafts = async (workspaceId: string) => {
    // A reload asks for every page already shown.
    const limit = draftLimit.current;
    const read = ++draftRead.current;
    let data: { items: DraftRow[]; heads?: DraftRow[]; total?: number; counts?: Record<string, number> };
    try {
      data = await fetchFor(workspaceId, `/api/v1/drafts?workspace_id=${workspaceId}${limit > PAGE ? `&limit=${limit}` : ""}`);
    } catch (err) {
      if (read !== draftRead.current) return;
      setShowingMore((prev) => (prev.busy ? { failed: true } : prev));
      throw err;
    }
    if (read !== draftRead.current) return;
    setShowingMore({});
    setDrafts(data.items.map(toDraftCard));
    setQueue({ total: data.total, counts: data.counts, heads: data.heads?.map(toDraftCard) });
    setListed((prev) => ({ ...prev, drafts: true }));
  };

  const loadWorkspace = async (workspaceId: string) => {
    const toggles = writes.current.capabilities ?? 0;
    const homeData = await fetchFor<HomeResponse>(workspaceId, `/api/v1/home?workspace_id=${workspaceId}`);
    // A switch saved since this read started: its list is newer than this answer's.
    setHome((prev) =>
      prev && (writes.current.capabilities ?? 0) !== toggles
        ? { ...homeData, enabled_capabilities: prev.enabled_capabilities }
        : homeData,
    );
    void (homeData.enabled_capabilities.includes("editorial-pipeline") ? loadSetup(workspaceId, true) : loadCampaign(workspaceId)).catch(() => undefined);
    if (homeData.enabled_capabilities.includes("remote-mcp")) await loadTokens(workspaceId);
    else setTokens([]);
    await loadDrafts(workspaceId);
    // ADR-042: the API refuses Gate 1 reads when editorial-pipeline is off.
    const ideaData = homeData.enabled_capabilities.includes("editorial-pipeline")
      ? await fetchFor<{ items: Array<Record<string, unknown>> }>(workspaceId,
          `/api/v1/ideas?workspace_id=${workspaceId}`,
        )
      : { items: [] };
    setIdeas(
      ideaData.items.map((item) => ({
        id: String(item.id ?? ""),
        title: String(item.title || item.angle || item.primary_keyword || "Content Idea"),
        primaryKeyword: String(item.primary_keyword ?? ""),
        score: Number(item.total ?? 0),
        funnelStage: String(item.funnel_stage ?? "tofu"),
        angle: String(item.angle ?? ""),
        summary: String(item.summary ?? ""),
        sourceUrl: /^https?:\/\//.test(String(item.original_url ?? "")) ? String(item.original_url) : undefined,
        publishedAt: (item.published_at as string | null | undefined) ?? null,
        verifiedDate: Boolean(item.is_verified_date),
        recommended: Boolean(item.is_recommended),
        scores: item.scores as ContentIdeaItem["scores"],
        runId: item.run_id ? String(item.run_id) : undefined,
      })),
    );
    setListed((prev) => ({ ...prev, ideas: true }));
    setOpenFailed(false);
  };

  // After an action that worked: a failed list read is the page's failure, not the action's.
  const reloadLists = (workspaceId: string) => {
    // Not on a workspace that was left and opened again: that open loads its own lists.
    const attempt = openCount.current;
    return loadWorkspace(workspaceId).catch(() => {
      if (attempt === openCount.current) setOpenFailed(true);
    });
  };

  const openWorkspace = async (workspaceId: string) => {
    current.current = workspaceId;
    rememberWorkspace(workspaceId);
    setWsId(workspaceId);
    setHome(null);
    setOpenFailed(false);
    setRetrying(false);
    const attempt = ++openCount.current;
    setOpened(attempt);
    for (const clear of [setIdeasError, setRunsError, setAuditError, setSettingsError, setImportError, setError])
      clear(null);
    setStudioError(null);
    setIdeas([]);
    setDrafts([]);
    setQueue({});
    draftLimit.current = PAGE;
    draftRead.current += 1;
    setShowingMore({});
    setListed({});
    setProposals([]);
    setCampaign(undefined);
    setFailed({});
    setPanelRetrying({});
    outdated.current.clear();
    setSources(undefined);
    setBrand(undefined);
    setApps(undefined);
    setAppResults({});
    setPublications(undefined);
    setLastImport(null);
    setAdmin(undefined);
    setHooks(undefined);
    setRuns(undefined);
    setAuditBusy(false);
    setTokens([]);
    setTokensFailed(false);
    await loadWorkspace(workspaceId).catch(() => {
      if (attempt === openCount.current) setOpenFailed(true);
    });
  };

  useEffect(() => {
    if (pendingDraft) return;
    const draftId = tab === "drafts" ? studio?.draft.id : undefined;
    const path = routeToPath({ tab, panel: panel ?? undefined, draftId });
    if (path !== window.location.pathname) window.history.pushState(null, "", path);
    lastPath.current = path;
  }, [tab, panel, studio, pendingDraft]);

  useEffect(() => {
    const onPop = () => {
      if (!confirmLeave.current()) return window.history.pushState(null, "", lastPath.current);
      const route = pathToRoute(window.location.pathname);
      if (route.tab !== "settings") leaving.current();
      setConnectOpen(route.tab === "connect_ai");
      setTab(route.tab === "connect_ai" ? "home" : route.tab);
      setPanel(route.panel ?? null);
      opens.current += 1;
      setStudio(null);
      setRunsError(null);
      setPendingDraft(route.draftId ?? null);
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  // Leaving for another tab or workspace drops an open that has not answered. Declared before the
  // effect that opens a deep link, so that open counts as the newer one. A layout effect: a plain one
  // can run after the first click on the new screen and would drop the draft it opened (#343).
  useLayoutEffect(() => {
    opens.current += 1;
    setOpenError(null);
  }, [tab, wsId]);

  useEffect(() => {
    if (!wsId) return;
    if (tab === "settings") void loadSettings(wsId).catch(() => undefined);
    if (tab === "runs") void loadRuns(wsId).catch(() => undefined);
  }, [wsId, tab, opened]);

  // A draft error belongs to the screen it happened on.
  useEffect(() => {
    if (!studio) setStudioError(null);
  }, [studio]);

  useEffect(() => {
    if (wsId && pendingDraft) void openDraft(wsId, pendingDraft).finally(() => setPendingDraft(null));
  }, [wsId, pendingDraft]);

  useEffect(() => {
    apiFetch<{ mcp_url: string | null }>("/api/v1/mcp/connect")
      .then((c) => setMcpUrl(c.mcp_url))
      .catch(() => setMcpUrl(null));
    apiFetch<{ google: boolean }>("/api/v1/auth/providers")
      .then((p) => setGoogle(p.google))
      .catch(() => setGoogle(false));
    apiFetch<AuthMeResponse>("/api/v1/auth/me")
      .then((data) => {
        const next = safeNext(window.location.search);
        if (next) return window.location.assign(next);
        setMe(data);
        if (data.user.ui_locale) void i18n.changeLanguage(data.user.ui_locale);
        const chosen = rememberedWorkspace(data.workspaces);
        if (chosen) void openWorkspace(chosen.workspace_id);
      })
      .catch(() => {
        setMe(null);
        apiFetch<{ needed: boolean } & Pick<OnboardingWizardProps, "capabilities" | "presets">>("/api/v1/auth/setup")
          .then((s) => setSetup(s.needed ? s : null))
          .catch(() => setSetup(null));
      });
    if (inviteToken)
      apiFetch<InviteInfo>("/api/v1/auth/invite", { method: "POST", body: JSON.stringify({ token: inviteToken }) })
        .then(setInvite)
        .catch((err: unknown) => setJoinError(err instanceof Error ? err.message : String(err)));
  }, []);

  function accountError(err: unknown) {
    if (err instanceof ApiError && err.code === "PASSWORD_LENGTH") return t("auth.passwordRefused", PASSWORD_LENGTH);
    return err instanceof Error ? err.message : String(err);
  }

  if (inviteToken) {
    return (
      <Join
        invite={invite}
        error={joinError}
        passwordRefused={joinPasswordRefused}
        google={google}
        token={inviteToken}
        signedInEmail={me?.user.email ?? null}
        onRetype={() => {
          setJoinError(null);
          setJoinPasswordRefused(false);
        }}
        onAccept={async (password) => {
          setJoinError(null);
          setJoinPasswordRefused(false);
          try {
            const res = await apiFetch<{ workspace_id: string }>("/api/v1/auth/invite/accept", {
              method: "POST",
              body: JSON.stringify({ token: inviteToken, password }),
            });
            window.history.replaceState(null, "", window.location.pathname);
            setInviteToken(null);
            await saveLocale(i18n.language);
            setMe(await apiFetch<AuthMeResponse>("/api/v1/auth/me"));
            await openWorkspace(res.workspace_id);
          } catch (err) {
            // PERMISSION_DENIED: a wrong password, an account without a local password, or a locked sign-in.
            const unconfirmed = err instanceof ApiError && err.code === "PERMISSION_DENIED";
            setJoinError(unconfirmed ? t("join.passwordUnconfirmed") : accountError(err));
            setJoinPasswordRefused(unconfirmed || (err instanceof ApiError && err.code === "PASSWORD_LENGTH"));
          }
        }}
      />
    );
  }

  async function finishSetup(answers: SetupAnswers) {
    setSetupBusy(true);
    setError(null);
    try {
      const res = await apiFetch<{ workspace_id: string; seed_error?: string }>("/api/v1/auth/setup", {
        method: "POST",
        body: JSON.stringify(answers),
      });
      setSetup(null);
      await saveLocale(i18n.language);
      setMe(await apiFetch<AuthMeResponse>("/api/v1/auth/me"));
      await openWorkspace(res.workspace_id);
      if (res.seed_error) {
        setSettingsError(t("wizard.seedFailed", { error: res.seed_error }));
        setTab("settings");
        await loadSettings(res.workspace_id);
      }
    } catch (err) {
      setError(accountError(err));
    } finally {
      setSetupBusy(false);
    }
  }

  if (!me && setup) {
    return <OnboardingWizard {...setup} busy={setupBusy} error={error} onFinish={(a) => void finishSetup(a)} />;
  }

  if (!me) {
    return (
      <SignIn
        google={google}
        search={window.location.search}
        error={error}
        onLogin={async (email, password) => {
          setError(null);
          try {
            const res = await apiFetch<AuthMeResponse>("/api/v1/auth/login", {
              method: "POST",
              body: JSON.stringify({ email, password }),
            });
            const next = safeNext(window.location.search);
            if (next) return window.location.assign(next);
            setMe(res);
            if (res.user.ui_locale) void i18n.changeLanguage(res.user.ui_locale);
            const chosen = rememberedWorkspace(res.workspaces);
            if (chosen) await openWorkspace(chosen.workspace_id);
          } catch (err) {
            setError(err instanceof Error ? err.message : "Login failed");
          }
        }}
      />
    );
  }

  const ws = me.workspaces.find((w) => w.workspace_id === wsId) ?? me.workspaces[0];
  // ADR-046: workspaces this member administers can lend their apps to this one.
  const appParents = me.workspaces.filter((w) => w.workspace_id !== ws?.workspace_id && studioRole(w.role) === "admin");

  async function track<T>(draftId: string, work: () => Promise<T>): Promise<T> {
    setWorking((prev) => ({ ...prev, [draftId]: (prev[draftId] ?? 0) + 1 }));
    try {
      return await work();
    } finally {
      setWorking((prev) => ({ ...prev, [draftId]: (prev[draftId] ?? 1) - 1 }));
    }
  }

  /**
   * `from` names the draft whose request ends here (a reload, or the draft that follows it). It does
   * nothing once that draft left the screen, keeps the current tab, and always settles: `fetchFor`
   * never does after a workspace switch, which would leave the draft locked. `onKept` runs
   * when the current draft stays: with the reason of a failed read, or without one for unsaved text.
   */
  async function openDraft(workspaceId: string, draftId: string, from?: string, onKept?: (error?: string) => void) {
    // An open the person asked for applies only while it is the newest one (a slow first answer loses).
    const seq = from === undefined ? ++opens.current : 0;
    const gone = () => stale(workspaceId) || (from === undefined ? seq !== opens.current : openId.current !== from);
    const get = <T,>(path: string) => (from === undefined ? fetchFor<T>(workspaceId, path) : apiFetch<T>(path));
    if (!gone()) {
      setStudioError(null);
      if (from === undefined) setOpenError(null);
    }
    try {
      const data = await get<StudioDraft>(`/api/v1/drafts/${draftId}?workspace_id=${workspaceId}`);
      // The inbox is optional: a failed load leaves the draft usable.
      const inbox = await get<{ proposals: AiProposal[] }>(
        `/api/v1/drafts/${draftId}/ai-proposals?workspace_id=${workspaceId}`,
      ).catch(() => null);
      if (gone()) return;
      // The draft card morphs into the studio title (shared view-transition name). Awaited, so the
      // fields stay read-only until the new draft is on screen.
      await withTransition(() => {
        // The transition runs later: the workspace may have changed by then.
        if (stale(workspaceId) || gone()) return;
        // Another draft never replaces text typed meanwhile.
        if (unsaved.current && draftId !== openId.current) return onKept?.();
        if (draftId !== openId.current) setWrittenNotice(null);
        setProposals(inbox?.proposals ?? []);
        setStudio(data);
        if (from === undefined) setTab("drafts");
      });
    } catch (err) {
      if (gone()) return;
      if (from === undefined) setOpenError(asApiError(err).message);
      else if (onKept) onKept(asApiError(err).message);
      else setStudioError(asApiError(err));
    }
  }

  async function importDraft(workspaceId: string, draft: DraftImport) {
    setImportError(null);
    const from = { draft: openId.current, path: window.location.pathname, opens: opens.current };
    try {
      const res = await apiFetch<{ draft_id: string }>("/api/v1/drafts/import", {
        method: "POST",
        body: JSON.stringify({ workspace_id: workspaceId, ...draft }),
      });
      await reloadLists(workspaceId);
      // An import takes a while: the person may be on another draft or tab by now.
      if (openId.current !== from.draft || window.location.pathname !== from.path || opens.current !== from.opens) return;
      await openDraft(workspaceId, res.draft_id);
    } catch (err) {
      if (!stale(workspaceId)) setImportError(err instanceof Error ? err.message : String(err));
    }
  }

  /** Brief panel calls (M18-06 S9): the plain-language error shows in the panel, not the page banner. */
  function briefApi(workspaceId: string, draftId: string): BriefTabApi | undefined {
    const brief = studio?.brief;
    if (!brief || !home?.enabled_capabilities.includes("editorial-pipeline")) return undefined;
    const post = async <T,>(path: string, body: Record<string, unknown>) => {
      try {
        return await apiFetch<T>(path, { method: "POST", body: JSON.stringify({ workspace_id: workspaceId, ...body }) });
      } catch (err) {
        throw err instanceof ApiError ? new Error(err.message) : err;
      }
    };
    return {
      load: () => apiFetch<BriefData>(`/api/v1/ideas/${brief.opportunity_id}/brief?workspace_id=${workspaceId}`),
      preview: (id: string, action: BriefActionInput) => post<BriefPreview>(`/api/v1/briefs/${id}/ai-actions/preview`, { ...action }),
      run: (id: string, action: BriefRunInput) =>
        track(draftId, async () => {
          await post(`/api/v1/briefs/${id}/ai-actions`, { ...action, target: "integrated" });
          await openDraft(workspaceId, draftId, draftId);
        }),
      writePreview: (id: string) => post<BriefPreview>(`/api/v1/briefs/${id}/write`, { preview: true }),
      write: async (id: string, confirm: boolean) => {
        let notice: string | undefined;
        setWrittenNotice(null);
        await track(draftId, async () => {
          const res = await post<{ draft: { id: string } }>(`/api/v1/briefs/${id}/write`, { confirm_unknown_cost: confirm });
          await openDraft(workspaceId, res.draft.id, draftId, (error) => {
            notice = error === undefined ? t("studio.writtenUnsaved") : t("studio.writtenNotOpened", { error });
          });
        });
        if (notice) setWrittenNotice({ draft: draftId, text: notice });
        // Not awaited: the write is done, and the list load shows its own failure.
        void reloadLists(workspaceId);
      },
      notice: writtenNotice?.draft === draftId ? writtenNotice.text : undefined,
    };
  }

  function studioActions(workspaceId: string, draftId: string) {
    // An error that ends after the person left this draft is not shown anywhere else.
    const fail = (err: unknown) => {
      if (!stale(workspaceId) && openId.current === draftId) setStudioError(asApiError(err));
    };
    const run = (path: string, method: string, extra: Record<string, unknown> = {}, rethrow = false) => async () => {
      setStudioError(null);
      if (path === "/publish") setPublishErrors((prev) => ({ ...prev, [draftId]: undefined }));
      let published = true;
      try {
        await track(draftId, async () => {
          const res = await apiFetch<(PublishAnswer & DecideAnswer) | undefined>(`/api/v1/drafts/${draftId}${path}`, {
            method,
            body: JSON.stringify({ workspace_id: workspaceId, ...extra }),
          });
          await openDraft(workspaceId, draftId, draftId);
          // A failed publish answers 200, and only this answer carries the publisher's reason.
          const answer = path === "/decide" ? res?.publication : path === "/publish" ? res : undefined;
          if (answer?.status === "failed") {
            published = false;
            setPublishErrors((prev) => ({ ...prev, [draftId]: answer }));
          }
        });
        // Outside the lock: the list load never settles after a workspace switch.
        await reloadLists(workspaceId);
        return published;
      } catch (err) {
        fail(err);
        if (rethrow) throw err;
        return false;
      }
    };
    const verify = async <T,>(preview: boolean): Promise<T> => {
      setStudioError(null);
      try {
        return await apiFetch<T>(`/api/v1/drafts/${draftId}/verify-claims`, {
          method: "POST",
          body: JSON.stringify({ workspace_id: workspaceId, preview }),
        });
      } catch (err) {
        fail(err);
        throw err;
      }
    };
    const save = (changes: Record<string, string>) => run("", "PATCH", changes)();
    // The dialog shows the reason itself: the page banner sits behind its backdrop.
    const saveFromDialog = (changes: Record<string, string>, meta?: AiAcceptMeta) => run("", "PATCH", { ...changes, ...meta }, true)();
    const waiting = drafts.filter((d) => d.status === "pass" && d.id !== draftId);
    return {
      onUnsavedChange: (value: boolean) => {
        unsaved.current = value;
      },
      readOnlyReason: studioRole(ws?.role) === "viewer" ? t("studio.readOnly") : undefined,
      onDecline: (note: string) => void run("/decide", "POST", { decision: "declined", note })(),
      onPreviewVerify: () => verify<VerifyPreview>(true),
      onVerify: () => verify<VerifyResult>(false),
      onAiPreview: async (action: AiActionInput) => {
        setStudioError(null);
        try {
          return await apiFetch<AiPreview>(`/api/v1/drafts/${draftId}/ai-actions/preview`, {
            method: "POST",
            body: JSON.stringify({ workspace_id: workspaceId, ...action }),
          });
        } catch (err) {
          fail(err);
          throw err;
        }
      },
      onAiRun: async (action: AiRunInput) => {
        setStudioError(null);
        try {
          return await apiFetch<AiRunResult>(`/api/v1/drafts/${draftId}/ai-actions`, {
            method: "POST",
            body: JSON.stringify({ workspace_id: workspaceId, ...action }),
          });
        } catch (err) {
          fail(err);
          throw err;
        }
      },
      briefApi: briefApi(workspaceId, draftId),
      // Waiting drafts below the loaded pages count too.
      nextCount: Math.max(waiting.length, (queue.counts?.pass ?? 0) - (studio?.draft.status === "pass" ? 1 : 0)),
      onApproveNext: () =>
        // A failed publish keeps the person on the draft that needs them.
        void run("/decide", "POST", { decision: "approved" })().then((ok) => {
          if (ok && waiting[0]) void openDraft(workspaceId, waiting[0].id, draftId);
        }),
      onSave: save,
      onAiAccept: saveFromDialog,
      onSlotSave: (slotId: string, changes: Record<string, string>) =>
        run(`/image-slots/${encodeURIComponent(slotId)}`, "PUT", changes)(),
      onAiSlotAccept: (slotId: string, prompt: string, meta: SlotAcceptMeta) =>
        run(`/image-slots/${encodeURIComponent(slotId)}`, "PUT", { prompt, ...meta }, true)(),
      proposals,
      onProposalAccept: (id: string, confirmStale: boolean) =>
        void run(`/ai-proposals/${id}/accept`, "POST", { confirm_stale: confirmStale })(),
      onProposalDiscard: (id: string) =>
        void (async () => {
          setStudioError(null);
          try {
            await apiFetch(`/api/v1/drafts/${draftId}/ai-proposals/${id}/discard`, {
              method: "POST",
              body: JSON.stringify({ workspace_id: workspaceId }),
            });
            const inbox = await fetchFor<{ proposals: AiProposal[] }>(
              workspaceId,
              `/api/v1/drafts/${draftId}/ai-proposals?workspace_id=${workspaceId}`,
            );
            if (openId.current === draftId) setProposals(inbox.proposals);
          } catch (err) {
            fail(err);
          }
        })(),
      onCheck: (quick: boolean) => void run("/check", "POST", { deterministic_only: quick })(),
      onApprove: () => void run("/decide", "POST", { decision: "approved" })(),
      onPublish: (mode?: "draft" | "live") => void run("/publish", "POST", { mode })(),
    };
  }
  const role = studioRole(ws?.role);

  function settingsActions(workspaceId: string) {
    const q = `?workspace_id=${workspaceId}`;
    const run = async (path: string, method: string, body?: Record<string, unknown>, done?: (res: { invite?: { token: string }; secret?: string; enabled_capabilities?: string[] }) => void) => {
      setSettingsError(null);
      let mine: Array<[FailKey, number]> = [];
      let saved = false;
      try {
        const res = await apiFetch<
          { invite?: { token: string }; secret?: string; enabled_capabilities?: string[]; items?: SourceCheck[] } & Partial<SitemapImport>
        >(path, {
          method,
          body: body ? JSON.stringify({ workspace_id: workspaceId, ...body }) : undefined,
        });
        // Before the reloads: they never finish once another workspace is open.
        done?.(res);
        saved = true;
        if (!stale(workspaceId)) {
          mine = WRITES.filter(([part]) => path.includes(part)).map(([, key]) => {
            const count = (writes.current[key] ?? 0) + 1;
            writes.current[key] = count;
            outdated.current.add(key);
            return [key, count];
          });
          setWritten((n) => n + 1);
        }
        await loadWorkspace(workspaceId);
        await loadSettings(workspaceId);
        return res;
      } catch (err) {
        if (!stale(workspaceId)) {
          const message = err instanceof Error ? err.message : String(err);
          // A newer write to the same value reports its own reload.
          // Nor is a value that a later reload has already read out of date.
          const newest = mine.filter(([key, count]) => writes.current[key] === count && outdated.current.has(key));
          if (!saved || mine.length === 0 || newest.length > 0) setSettingsError(saved ? NOT_RELOADED : message);
          // A value this call wrote and could not read again must not stay on screen.
          for (const [key] of newest) {
            forget[key]?.();
            setFailed((prev) => ({ ...prev, [key]: true }));
          }
        }
        return null;
      }
    };
    const keep = (value: { invite?: string; secret?: string }) =>
      setOneTime((prev) => ({ ...prev, [workspaceId]: { ...prev[workspaceId], ...value } }));
    return {
      onSetCapabilities: (enabled: string[]) => {
        let answered = false;
        const settle = () => setSavingSwitch((prev) => (prev === workspaceId ? null : prev));
        setSavingSwitch(workspaceId);
        // The next switch is built from this list: apply it now, even if the reload fails.
        return run("/api/v1/admin/capabilities", "PUT", { enabled_capabilities: enabled }, (res) => {
          answered = true;
          settle();
          if (!stale(workspaceId))
            setHome((prev) => prev && { ...prev, enabled_capabilities: res.enabled_capabilities ?? enabled });
        }).then(() => {
          // A refused save: nothing is on its way any more.
          if (!answered) settle();
          return answered;
        });
      },
      onInvite: (email: string, role: string) =>
        void run("/api/v1/admin/invites", "POST", { email, role }, (res) => {
          if (res.invite) keep({ invite: `${window.location.origin}/?invite=${res.invite.token}` });
        }),
      onRevokeInvite: (id: string) => void run(`/api/v1/admin/invites/${id}${q}`, "DELETE"),
      onSetRole: (userId: string, role: string) =>
        void run(`/api/v1/admin/members/${userId}/role`, "PUT", { role }),
      onRemoveMember: (userId: string) => void run(`/api/v1/admin/members/${userId}${q}`, "DELETE"),
      onSaveCampaign: (payload: Record<string, unknown>) => void run("/api/v1/admin/campaign", "PUT", payload),
      onEstimateCampaign: async (query: EstimateQuery) => {
        const params = new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)]));
        return apiFetch<Estimate>(`/api/v1/campaign/estimate${q}&${params}`);
      },
      onSaveSource: (payload: Record<string, unknown>) => void run("/api/v1/admin/sources", "POST", payload),
      onVerifySources: async () =>
        (await run("/api/v1/admin/sources/verify", "POST", {}))?.items ?? null,
      onToggleSource: (id: string, enabled: boolean) =>
        void run(`/api/v1/admin/sources/${id}/enabled`, "PUT", { enabled }),
      onSaveBrand: (profile: BrandProfile) => void run("/api/v1/admin/brand", "PUT", { profile }),
      onImportYaml: (yamlText: string) => void run("/api/v1/admin/brand/yaml", "POST", { yaml_text: yamlText }),
      onExportYaml: async () => (await apiFetch<{ yaml: string }>(`/api/v1/brand/yaml${q}`)).yaml,
      onApplyPreset: (name: string) => {
        setAppResults({});
        void run("/api/v1/admin/integrations/preset", "POST", { preset_name: name });
      },
      onSaveApp: (port: string, plugin: string, settings: Record<string, unknown>, secrets: Record<string, string>) => {
        setAppResults({});
        void run(`/api/v1/admin/integrations/${port}`, "PUT", { plugin, settings, secrets });
      },
      onInheritApps: (parentWorkspaceId: string, replaceOwn: boolean) => {
        setAppResults({});
        void run("/api/v1/admin/integrations/inherit", "POST", { parent_workspace_id: parentWorkspaceId, replace_own: replaceOwn });
      },
      onStopInheriting: (port: string) => {
        setAppResults({});
        void run("/api/v1/admin/integrations/inherit/clear", "POST", { port });
      },
      onCreateHook: (url: string, eventTypes: string[]) =>
        void run("/api/v1/admin/webhooks", "POST", { url, event_types: eventTypes }, (res) => {
          if (res.secret) keep({ secret: res.secret });
        }),
      onImportSitemap: (url: string, fetchTitles: boolean) => {
        setLastImport(null);
        void run("/api/v1/admin/publications/import-sitemap", "POST", { url, fetch_titles: fetchTitles }).then((res) => {
          if (res?.total !== undefined) setLastImport(res as SitemapImport);
        });
      },
      onDeleteHook: (id: string) => void run(`/api/v1/admin/webhooks/${id}${q}`, "DELETE"),
      onResendHook: (subscriptionId: string, eventId: string) =>
        void run(`/api/v1/admin/webhooks/${subscriptionId}/deliveries/${eventId}/resend`, "POST", {}),
      onTestApp: async (port: string) => {
        const res = await apiFetch<{ ok: boolean; message?: string }>(`/api/v1/admin/integrations/${port}/test`, {
          method: "POST",
          body: JSON.stringify({ workspace_id: workspaceId }),
        }).catch((err: unknown) => ({ ok: false, message: err instanceof Error ? err.message : String(err) }));
        if (stale(workspaceId)) return;
        setAppResults((prev) => ({ ...prev, [port]: { ...res, at: new Date().toISOString() } }));
      },
      onSaveColor: async (color: string | null): Promise<boolean> => {
        try {
          const res = await apiFetch<{ color: string | null }>("/api/v1/admin/workspace-color", {
            method: "PUT",
            body: JSON.stringify({ workspace_id: workspaceId, color }),
          });
          setMe((prev) =>
            prev
              ? {
                  ...prev,
                  workspaces: prev.workspaces.map((w) =>
                    w.workspace_id === workspaceId ? { ...w, color: res.color } : w,
                  ),
                }
              : prev,
          );
          return true;
        } catch {
          return false;
        }
      },
    };
  }

  if (home) tabCapabilities.current = home.enabled_capabilities;
  const actions = ws ? settingsActions(ws.workspace_id) : null;
  const caps = home?.enabled_capabilities ?? [];
  const editorial = caps.includes("editorial-pipeline");
  // A restored path may name a screen this member cannot see; show Home instead.
  const hidden =
    (tab === "settings" && role !== "admin") ||
    (home !== null && (((tab === "ideas" || tab === "runs") && !editorial) || (tab === "seo" && !caps.includes("seo-audit"))));
  const shown: StudioTab = hidden ? "home" : tab;

  // Resolves false when the call failed: the card is shown again and the error is shown.
  async function sendIdeaDecisions(workspaceId: string, send: () => Promise<unknown>): Promise<boolean> {
    setIdeasError(null);
    let ok = true;
    try {
      await send();
    } catch (err) {
      ok = false;
      if (!stale(workspaceId)) setIdeasError(err instanceof Error ? err.message : String(err));
    }
    // A reload that fails (network down) must not hide the failed decision.
    await (ok ? reloadLists(workspaceId) : loadWorkspace(workspaceId).catch(() => undefined));
    return ok;
  }
  async function decideIdeas(ids: string[], decision: "approved" | "rejected", extra?: DecisionExtra) {
    if (!ws) return true;
    const body = { workspace_id: ws.workspace_id, decision, note: extra?.note, brief_options: extra?.briefOptions };
    return sendIdeaDecisions(ws.workspace_id, async () => {
      for (const id of ids) {
        await apiFetch(`/api/v1/ideas/${id}/decide`, { method: "POST", body: JSON.stringify(body) });
      }
    });
  }
  const decideIdea = (id: string, decision: "approved" | "rejected", extra?: DecisionExtra) =>
    decideIdeas([id], decision, extra);
  async function rejectRestIdeas(runId: string, ids: string[]) {
    if (!ws) return true;
    const body = { workspace_id: ws.workspace_id, run_id: runId, opportunity_ids: ids };
    return sendIdeaDecisions(ws.workspace_id, () =>
      apiFetch("/api/v1/ideas/reject-rest", { method: "POST", body: JSON.stringify(body) }),
    );
  }
  const ideasAlert = ideasError && (
    <p role="alert" className="mb-3 rounded-lg bg-strike-soft px-4 py-3 text-strike">
      {ideasError}
    </p>
  );
  // Gate 1 and Gate 2 human gates (ADR-013, ADR-037): admins and editors with team-collab, else only the campaign creator.
  // Until the campaign loads, its creator is unknown: do not offer what the server may refuse.
  const campaignUnknown = !caps.includes("team-collab") && role === "admin" && campaign === undefined;
  const canDecide = caps.includes("team-collab")
    ? role !== "viewer"
    : role === "admin" && !campaignUnknown && (!campaign?.created_by || campaign.created_by === me?.user.user_id);
  const decideReason = (readOnly: string) =>
    canDecide
      ? undefined
      : !campaignUnknown
        ? readOnly
        : failed.campaign
          ? t("settings.campaign.loadFailed", { name: ws?.name ?? "" })
          : t("desk.ready.loading");
  const ideasReadOnlyReason = decideReason(t("ideas.readOnly"));
  // The page banner retries it; on Home with no ideas the first-run list says it instead.
  const partFailed =
    openFailed || (campaignUnknown && Boolean(failed.campaign) && (ideas.length > 0 || (shown === "drafts" && studio !== null)));

  function settingsPanels(a: NonNullable<typeof actions>): SettingsPanel[] {
    const gate = (id: FailKey, loaded: boolean, message: string, children: ReactNode) => (
      <LoadGate
        key={`${id}-gate-${ws.workspace_id}`}
        loaded={loaded}
        failed={Boolean(failed[id])}
        retrying={Boolean(panelRetrying[id])}
        name={ws.name}
        message={message}
        onRetry={() => {
          setPanelRetrying((prev) => ({ ...prev, [id]: true }));
          loadSettings(ws.workspace_id)
            .catch(() => undefined)
            .finally(() => setPanelRetrying((prev) => ({ ...prev, [id]: false })));
        }}
      >
        {children}
      </LoadGate>
    );
    const panels: Array<SettingsPanel | false> = [
      editorial && {
        id: "campaign",
        title: t("settings.campaign.title"),
        summary: campaign ? t("settings.campaignSummary", { count: campaign.articles_per_week }) : "",
        icon: Megaphone,
        content: gate(
          "campaign",
          campaign !== undefined,
          t("settings.campaign.loadFailed", { name: ws.name }),
          <CampaignSettings
            key={`campaign-${ws.workspace_id}-${JSON.stringify(campaign)}`}
            workspaceId={ws.workspace_id}
            campaign={campaign ?? null}
            onSave={a.onSaveCampaign}
            onEstimate={a.onEstimateCampaign}
          />,
        ),
      },
      editorial && {
        id: "sources",
        title: t("settings.sources.title"),
        summary: sources ? t("settings.sourcesSummary", { count: sources.length }) : "",
        icon: Rss,
        content: gate(
          "sources",
          sources !== undefined,
          t("settings.sources.loadFailed", { name: ws.name }),
          <SourcesSettings sources={sources ?? []} reloading={outdated.current.has("sources")} onSave={a.onSaveSource} onToggle={a.onToggleSource} onVerify={a.onVerifySources} />,
        ),
      },
      editorial && {
        id: "posts",
        title: t("posts.title"),
        summary: publications ? t("settings.postsSummary", { count: publications.live }) : "",
        icon: Newspaper,
        content: gate(
          "posts",
          publications !== undefined,
          t("posts.loadFailed", { name: ws.name }),
          <PublishedPosts items={publications?.items ?? []} lastImport={lastImport} onImport={a.onImportSitemap} />,
        ),
      },
      {
        id: "brand",
        title: t("settings.brand.title"),
        summary: brand === undefined ? "" : brand ? t("settings.brandSet") : t("settings.brandUnset"),
        icon: Palette,
        content: gate(
          "brand",
          brand !== undefined,
          t("settings.brand.loadFailed", { name: ws.name }),
          <BrandSettings
            key={`brand-${JSON.stringify(brand)}`}
            brand={brand ?? null}
            onSave={a.onSaveBrand}
            onExportYaml={a.onExportYaml}
            onImportYaml={a.onImportYaml}
          />,
        ),
      },
      {
        id: "apps",
        title: t("apps.title"),
        summary: apps ? t("settings.appsSummary", { ok: verifiedCount(apps.items, appResults), count: apps.items.length }) : "",
        icon: Plug,
        content: gate(
          "apps",
          apps !== undefined,
          t("apps.loadFailed", { name: ws.name }),
          <ConnectedApps
            {...(apps ?? NO_APPS)}
            results={appResults}
            onApplyPreset={a.onApplyPreset}
            onSave={a.onSaveApp}
            onTest={(port) => void a.onTestApp(port)}
            parents={appParents}
            onInherit={a.onInheritApps}
            onStopInheriting={a.onStopInheriting}
          />,
        ),
      },
      {
        id: "hooks",
        title: t("hooks.title"),
        summary: hooks ? t("settings.hooksSummary", { count: hooks.subscriptions.length }) : "",
        icon: Webhook,
        content: gate(
          "hooks",
          hooks !== undefined,
          t("hooks.loadFailed", { name: ws.name }),
          <Webhooks
            {...(hooks ?? { subscriptions: [], deliveries: [] })}
            newSecret={oneTime[ws.workspace_id]?.secret ?? null}
            onCreate={a.onCreateHook}
            onDelete={a.onDeleteHook}
            onResend={a.onResendHook}
            onDismissSecret={() => setOneTime((prev) => ({ ...prev, [ws.workspace_id]: { ...prev[ws.workspace_id], secret: undefined } }))}
          />,
        ),
      },
      ws
        ? {
            id: "color",
            title: t("settings.color.title"),
            summary: (() => {
              if (!ws.color) return t("settings.color.default");
              const preset = WORKSPACE_COLORS.find((c) => c.hex === ws.color?.toLowerCase());
              return preset ? t(`settings.color.names.${preset.id}`) : t("settings.color.customShort");
            })(),
            icon: PaintBucket,
            content: (
              <WorkspaceColor
                key={ws.workspace_id}
                color={ws.color ?? null}
                fallback={workspaceColor({ workspace_id: ws.workspace_id })}
                onSave={a.onSaveColor}
              />
            ),
          }
        : false,
      {
        id: "features",
        title: t("settings.features"),
        summary: t("settings.featuresOn", { count: caps.length }),
        icon: Users,
        content: gate(
          "team",
          admin !== undefined,
          t("settings.teamLoadFailed", { name: ws.name }),
          <Settings
            {...(admin ?? { available: [], members: [], invites: [] })}
            enabled={caps}
            saving={savingSwitch === ws!.workspace_id}
            inviteLink={oneTime[ws!.workspace_id]?.invite ?? null}
            currentUserId={me!.user.user_id}
            {...a}
          />,
        ),
      },
    ];
    return panels.filter((p): p is SettingsPanel => Boolean(p));
  }

  async function runCheck<T>(path: string, url: string, options: Record<string, unknown>, set: (value: T) => void) {
    if (!ws) return;
    const workspaceId = ws.workspace_id;
    setAuditBusy(true);
    setAuditError(null);
    try {
      const result = await apiFetch<T>(path, { method: "POST", body: JSON.stringify({ workspace_id: workspaceId, url, ...options }) });
      if (stale(workspaceId)) return;
      set(result);
    } catch (err) {
      if (stale(workspaceId)) return;
      setAuditError(err instanceof Error ? err.message : String(err));
    } finally {
      if (!stale(workspaceId)) setAuditBusy(false);
    }
  }

  async function runAction(workspaceId: string, path: string, body: Record<string, unknown>) {
    setRunsBusy((prev) => ({ ...prev, [workspaceId]: true }));
    setRunsError(null);
    try {
      try {
        await apiFetch(path, { method: "POST", body: JSON.stringify({ workspace_id: workspaceId, ...body }) });
      } catch (err) {
        if (!stale(workspaceId)) setRunsError(t("desk.runFailed", { error: asApiError(err).message }));
        return;
      }
      if (stale(workspaceId)) return;
      // A poll that started before the run must not replace the list that holds it.
      writes.current.runs = (writes.current.runs ?? 0) + 1;
      // The run is queued: a failed read is the list's failure, not the run's.
      // Not loadRuns: it never settles after a switch, and Run now would stay busy.
      try {
        const { items } = await apiFetch<{ items: RunItem[] }>(`/api/v1/runs?workspace_id=${workspaceId}`);
        if (!stale(workspaceId)) {
          setRuns(items);
          setFailed((prev) => ({ ...prev, runs: false }));
        }
      } catch {
        if (stale(workspaceId)) return;
        setRuns(undefined);
        setFailed((prev) => ({ ...prev, runs: true }));
      }
    } finally {
      setRunsBusy((prev) => ({ ...prev, [workspaceId]: false }));
    }
  }
  const startRun = (workspaceId: string, options?: RunOptions) => runAction(workspaceId, "/api/v1/runs", { ...options });

  /** Leaving Settings forgets the one-time value on screen: the one whose panel is open. */
  const leaveSettings = () => {
    const onScreen = panel === "hooks" ? "secret" : panel === "features" ? "invite" : null;
    if (shown === "settings" && home && ws && onScreen)
      setOneTime((prev) => ({ ...prev, [ws.workspace_id]: { ...prev[ws.workspace_id], [onScreen]: undefined } }));
  };
  leaving.current = leaveSettings;

  // The desk is open: load again without resetting it, so unsaved edits stay.
  const retryOpen = (workspaceId: string, done?: () => void) => {
    if (retrying) return;
    setRetrying(true);
    void loadWorkspace(workspaceId)
      .then(done, () => undefined)
      .finally(() => setRetrying(false));
  };
  const listGate = (id: string, loaded: boolean, message: string, children: ReactNode) =>
    ws && (
      <LoadGate
        key={`${id}-gate-${ws.workspace_id}`}
        loaded={loaded}
        failed={openFailed}
        retrying={retrying}
        name={ws.name}
        message={message}
        onRetry={() => retryOpen(ws.workspace_id)}
      >
        {children}
      </LoadGate>
    );
  const alertLine = (message: string | null | undefined) =>
    message ? (
      <p role="alert" className="mb-3 rounded-lg bg-strike-soft px-4 py-3 text-strike">
        {message}
      </p>
    ) : null;
  const failedPublish = studio ? publishErrors[studio.draft.id] : undefined;
  const draftAlert = alertLine(openError ? t("desk.draftFailed", { error: openError }) : null);

  return (
    <AppShell
      workspaceName={ws?.name ?? "Workspace"}
      role={role}
      workspaces={me.workspaces}
      activeWorkspaceId={ws?.workspace_id}
      onSwitchWorkspace={(id) => {
        if (!confirmLeave.current()) return;
        opens.current += 1;
        leaveSettings();
        setPendingDraft(null);
        setTab("home");
        setStudio(null);
        setAudit(null);
        setCrawl(null);
        void openWorkspace(id);
      }}
      enabledCapabilities={home?.enabled_capabilities ?? tabCapabilities.current}
      activeTab={connectOpen ? "connect_ai" : shown}
      counts={{ ideas: home?.status.gate1_awaiting_count ?? 0, drafts: home?.status.gate2_awaiting_count ?? 0 }}
      onSelectTab={(next) => {
        if (next === "connect_ai") return setConnectOpen(true);
        // The tab already open keeps the draft, so there is nothing to ask about.
        if (next !== shown && !confirmLeave.current()) return;
        setConnectOpen(false);
        setIdeasError(null);
        setRunsError(null);
        // A click on the open tab keeps what its screen says.
        if (next !== shown) setStudioError(null);
        withTransition(() => setTab(next));
        leaveSettings();
      }}
      onChangeLocale={(next) => {
        void i18n.changeLanguage(next);
        void saveLocale(next);
      }}
    >
      {connectOpen && ws && (
        <ConnectAIDrawer
          enabledCapabilities={home?.enabled_capabilities ?? []}
          mcpUrl={mcpUrl}
          workspaceSlug={ws.slug}
          onClose={() => setConnectOpen(false)}
          onCreateToken={async (name) => {
            const res = await apiFetch<{ token: { token: string } }>("/api/v1/mcp/tokens", {
              method: "POST",
              body: JSON.stringify({ workspace_id: ws.workspace_id, name }),
            });
            // The token is shown once: a failed list read must not lose it.
            void reloadTokens(ws.workspace_id);
            return res.token.token;
          }}
          tokens={tokens}
          listFailed={tokensFailed}
          onReloadTokens={() => void reloadTokens(ws.workspace_id)}
          onRevokeToken={async (tokenId) => {
            await apiFetch(`/api/v1/mcp/tokens/${tokenId}?workspace_id=${ws.workspace_id}`, { method: "DELETE" });
            await reloadTokens(ws.workspace_id);
          }}
        />
      )}
      {ws && partFailed && (
        <div role="alert" className="mb-3 flex flex-wrap items-center gap-3 rounded-lg bg-strike-soft px-4 py-3 text-strike">
          <p>{t(retrying ? "nav.opening" : home ? "nav.partFailed" : "nav.openFailed", { name: ws.name })}</p>
          <button
            type="button"
            className="btn"
            aria-disabled={retrying || undefined}
            onClick={(event) => {
              // The button goes away once loading works, so keyboard focus moves to the open tab.
              const button = event.currentTarget;
              const focusTab = () =>
                document.querySelector<HTMLElement>('nav [aria-current="true"], nav [aria-current="page"]')?.focus();
              if (!home) {
                focusTab();
                void openWorkspace(ws.workspace_id);
              } else {
                retryOpen(ws.workspace_id, () => {
                  // Not when the user moved on while it ran.
                  if ([button, document.body].includes(document.activeElement as HTMLElement)) focusTab();
                });
              }
            }}
          >
            {t("nav.retry")}
          </button>
        </div>
      )}
      {ws && openFailed && !home ? null : ws && !home ? (
        // The delay keeps a quick switch from flashing this line.
        <p role="status" className="settle text-on-surface-muted" style={{ "--i": 8 } as CSSProperties}>
          {t("nav.opening", { name: ws.name })}
        </p>
      ) : shown === "settings" && actions && home ? (
        <>
          {alertLine(settingsError === NOT_RELOADED ? t("settings.savedNotReloaded", { name: ws?.name ?? "" }) : settingsError)}
          <SettingsDeck panels={settingsPanels(actions)} open={panel} onOpen={setPanel} />
        </>
      ) : shown === "runs" && ws ? (
        <LoadGate
          key={`runs-gate-${ws.workspace_id}`}
          loaded={runs !== undefined}
          failed={Boolean(failed.runs)}
          retrying={Boolean(panelRetrying.runs)}
          name={ws.name}
          message={t("runs.loadFailed", { name: ws.name })}
          onRetry={() => {
            setPanelRetrying((prev) => ({ ...prev, runs: true }));
            void loadRuns(ws.workspace_id)
              .catch(() => undefined)
              .finally(() => setPanelRetrying((prev) => ({ ...prev, runs: false })));
          }}
        >
          <Runs
            runs={runs ?? []}
            canStart={role !== "viewer"}
            stale={Boolean(failed.runs)}
            busy={Boolean(runsBusy[ws.workspace_id])}
            error={runsError}
            onStart={(options) => void startRun(ws.workspace_id, options)}
            onRerun={(runId, stage) => void runAction(ws.workspace_id, `/api/v1/runs/${runId}/rerun`, { stage })}
            onRefresh={() => void loadRuns(ws.workspace_id).catch(() => undefined)}
          />
        </LoadGate>
      ) : shown === "seo" && ws ? (
        <SeoHealth
          report={audit}
          crawl={crawl}
          busy={auditBusy}
          error={auditError}
          onAudit={(url, options) => void runCheck<AuditReport>("/api/v1/audits/url", url, options, setAudit)}
          onCrawl={(url, options) => void runCheck<SiteReport>("/api/v1/audits/crawl", url, options, setCrawl)}
        />
      ) : shown === "drafts" && ws ? (
        studio ? (
          <div className="space-y-3">
            <button type="button" onClick={() => {
              if (!confirmLeave.current()) return;
              opens.current += 1;
              void withTransition(() => setStudio(null));
            }} className="btn">
              <ArrowLeft aria-hidden size={14} />
              {t("studio.back")}
            </button>
            <DraftStudio
              key={`${studio.draft.id}-${studio.draft.status}-${studio.draft.revision}`}
              data={studio}
              error={
                studioError ??
                (failedPublish && !publishedSince(studio, failedPublish)
                  ? new ApiError(200, "PUBLISH_FAILED", t("desk.publishFailed", { error: failedPublish.error ?? "" }), "")
                  : null)
              }
              initialSlotEdits={slotEdits.current.id === studio.draft.id ? slotEdits.current.edits : undefined}
              onSlotEdits={(edits) => {
                slotEdits.current = { id: studio.draft.id, edits };
              }}
              busy={(working[studio.draft.id] ?? 0) > 0}
              decideReadOnlyReason={decideReason(t("studio.decideReadOnly"))}
              {...studioActions(ws.workspace_id, studio.draft.id)}
            />
          </div>
        ) : (
          <>
            {draftAlert}
            {listGate(
              "drafts",
              Boolean(listed.drafts),
              t("desk.draftsLoadFailed", { name: ws.name }),
              <DraftQueue
                items={drafts}
                total={queue.total}
                loadingMore={showingMore.busy}
                moreFailed={showingMore.failed}
                onMore={() => {
                  setShowingMore({ busy: true });
                  draftLimit.current = drafts.length + PAGE;
                  // The failure is said next to the button.
                  void loadDrafts(ws.workspace_id).catch(() => undefined);
                }}
                onOpen={(id) => void openDraft(ws.workspace_id, id)}
                onNavigate={editorial ? (next) => withTransition(() => setTab(next)) : undefined}
                importer={{
                  canImport: role !== "viewer",
                  onImport: (draft) => importDraft(ws.workspace_id, draft),
                  error: importError,
                }}
              />,
            )}
          </>
        )
      ) : shown === "ideas" ? (
        <>
          {ideasAlert}
          {listGate(
            "ideas",
            Boolean(listed.ideas),
            t("desk.ideasLoadFailed", { name: ws?.name ?? "" }),
            <ContentIdeas
              items={ideas}
              onDecide={decideIdea}
              onBulkDecide={(ids, decision) => decideIdeas(ids, decision)}
              onRejectRest={rejectRestIdeas}
              readOnlyReason={ideasReadOnlyReason}
              onNavigate={(next) => withTransition(() => setTab(next))}
            />,
          )}
        </>
      ) : (
        <>
          {ideasAlert}
          {draftAlert}
          {alertLine(runsError)}
          <Home
            unloaded={{
              ideas: listed.ideas ? undefined : openFailed ? t("desk.ideasLoadFailed", { name: ws?.name ?? "" }) : t("desk.ready.loading"),
              drafts: listed.drafts ? undefined : openFailed ? t("desk.draftsLoadFailed", { name: ws?.name ?? "" }) : t("desk.ready.loading"),
            }}
            pendingIdeasCount={home?.status.gate1_awaiting_count ?? 0}
            pendingDraftsCount={home?.status.gate2_awaiting_count ?? 0}
            monthlySpentUsd={Number(home?.status.monthly_spend_usd ?? 0)}
            monthlyCapUsd={Number(home?.status.monthly_cap_usd ?? 25)}
            onNavigate={(next) => withTransition(() => setTab(next))}
            ideas={ideas}
            ideasReadOnlyReason={ideasReadOnlyReason}
            drafts={[...drafts, ...(queue.heads ?? [])]}
            counts={queue.counts}
            showIdeas={home ? editorial : true}
            onDecideIdea={(id, decision) => decideIdea(id, decision)}
            onOpenDraft={(id) => ws && void openDraft(ws.workspace_id, id)}
            canStartRun={editorial && role !== "viewer"}
            onStartRun={() => ws && void startRun(ws.workspace_id)}
            readiness={{
              sources: sources?.length,
              brand: brand === undefined ? undefined : Boolean(brand),
              appsVerified: verifiedCount(apps?.items ?? [], appResults),
              appsTotal: apps?.items.length,
              // The API sends money as a decimal string. Undefined: the campaign has not loaded.
              runCapUsd: campaign === undefined ? undefined : campaign?.run_cap_usd != null ? Number(campaign.run_cap_usd) : null,
              published: publications?.live,
              failed: {
                sources: failed.sources ? t("settings.sources.loadFailed", { name: ws?.name ?? "" }) : undefined,
                brand: failed.brand ? t("settings.brand.loadFailed", { name: ws?.name ?? "" }) : undefined,
                apps: failed.apps ? t("apps.loadFailed", { name: ws?.name ?? "" }) : undefined,
                posts: failed.posts ? t("posts.loadFailed", { name: ws?.name ?? "" }) : undefined,
                campaign: failed.campaign ? t("settings.campaign.loadFailed", { name: ws?.name ?? "" }) : undefined,
              },
              busy: panelRetrying.checklist && ws ? t("nav.opening", { name: ws.name }) : undefined,
              onRetry: () => {
                if (!ws) return;
                setPanelRetrying((prev) => ({ ...prev, checklist: true }));
                void loadSetup(ws.workspace_id, editorial)
                  .catch(() => undefined)
                  .finally(() => setPanelRetrying((prev) => ({ ...prev, checklist: false })));
              },
            }}
            onOpenSettings={
              role === "admin"
                ? (next) =>
                    withTransition(() => {
                      setPanel(next);
                      setTab("settings");
                    })
                : undefined
            }
          />
        </>
      )}
    </AppShell>
  );
}
