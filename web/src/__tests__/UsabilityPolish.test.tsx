import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { Megaphone, Palette } from "lucide-react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { ConnectAIDrawer } from "../components/ConnectAIDrawer";
import { SettingsDeck } from "../components/SettingsDeck";
import { withTransition } from "../lib/motion";
import { ContentIdeas, type ContentIdeaItem } from "../pages/ContentIdeas";
import { DraftQueue } from "../pages/DraftQueue";
import { DraftStudio, type StudioDraft } from "../pages/DraftStudio";
import { Home } from "../pages/Home";
import { OnboardingWizard } from "../pages/OnboardingWizard";
import { Runs } from "../pages/Runs";
import { ConnectedApps } from "../pages/settings/ConnectedApps";
import { SeoHealth, type AuditReport } from "../pages/SeoHealth";

afterEach(async () => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  await i18n.changeLanguage("en-US");
});

const lane = (name: string) => within(screen.getByRole("region", { name: new RegExp(`^${name}`) }));

const IDEAS: ContentIdeaItem[] = [
  {
    id: "i-1",
    title: "Lens coatings explained",
    summary: "Buyers ask which coating to pick.",
    primaryKeyword: "lens coatings",
    score: 86,
    funnelStage: "tofu",
    angle: "Plain buyer guide",
    sourceUrl: "https://example.com/coatings",
    publishedAt: "2026-12-01T00:00:00Z",
    verifiedDate: false,
    recommended: true,
    scores: {
      novelty: { score: 8, evidence: "No competitor covered it this month." },
      audience_fit: { score: 9, evidence: "Store owners ask this weekly." },
      brand_fit: { score: 7, evidence: "Matches the expert voice." },
      competitor_gap: { score: 6, evidence: "Two thin posts rank." },
      trend: { score: 5, evidence: "Searches are flat." },
      urgency: { score: 4, evidence: "Evergreen topic." },
    },
  },
  { id: "i-2", title: "Frame styling appointments", primaryKeyword: "", score: 70, funnelStage: "mofu", angle: "", recommended: true },
  { id: "i-3", title: "Optical glossary", primaryKeyword: "", score: 41, funnelStage: "tofu", angle: "" },
];

describe("A1 Desk", () => {
  const drafts = [
    { id: "d-1", title: "Frame trends 2027", status: "evaluating" },
    { id: "d-2", title: "Retail growth guide", status: "pass" },
    { id: "d-3", title: "Store margin playbook", status: "approved" },
    { id: "d-4", title: "Optical retail in Q3", status: "published" },
    { id: "d-5", title: "Declined piece", status: "declined" },
  ];
  const base = { pendingIdeasCount: 1, pendingDraftsCount: 1, monthlySpentUsd: 20, monthlyCapUsd: 25, onNavigate: () => {} };

  it("places ideas and drafts in pipeline lanes and acts from the card", () => {
    const onDecideIdea = vi.fn();
    const onOpenDraft = vi.fn();
    render(<Home {...base} ideas={IDEAS.slice(0, 1)} drafts={drafts} onDecideIdea={onDecideIdea} onOpenDraft={onOpenDraft} />);
    expect(lane("Ideas").getByText("Lens coatings explained")).toBeInTheDocument();
    expect(lane("Writing").getByText("Frame trends 2027")).toBeInTheDocument();
    expect(lane("Your review").getByText("Retail growth guide")).toBeInTheDocument();
    expect(lane("Ready").getByText("Store margin playbook")).toBeInTheDocument();
    expect(lane("Published").getByText("Optical retail in Q3")).toBeInTheDocument();
    expect(screen.queryByText("Declined piece")).toBeNull();

    fireEvent.click(lane("Ideas").getByRole("button", { name: "Approve" }));
    expect(onDecideIdea).toHaveBeenCalledWith("i-1", "approved");
    expect(screen.queryByText("Lens coatings explained")).toBeNull();

    fireEvent.click(lane("Your review").getByRole("button", { name: /Retail growth guide/ }));
    expect(onOpenDraft).toHaveBeenCalledWith("d-2");
  });

  it("shows a first-run card on an empty desk that starts a run", () => {
    const onStartRun = vi.fn();
    render(<Home {...base} ideas={[]} drafts={[]} canStartRun onStartRun={onStartRun} />);
    expect(screen.getByRole("heading", { name: "Start your first run" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Run now" }));
    expect(onStartRun).toHaveBeenCalled();
  });

  it("exposes the budget as a meter with aria-valuenow", () => {
    render(<Home {...base} />);
    expect(screen.getByRole("meter", { name: "Monthly AI & Research Budget" })).toHaveAttribute("aria-valuenow", "80");
  });
});

describe("A2 Faster Gate 1", () => {
  const setup = () => {
    const onDecide = vi.fn();
    const onBulkDecide = vi.fn();
    render(<ContentIdeas items={IDEAS} onDecide={onDecide} onBulkDecide={onBulkDecide} />);
    return { onDecide, onBulkDecide };
  };

  it("shows headline, summary, source, unverified date, and why-this-score breakdown", () => {
    setup();
    const card = screen.getByRole("article", { name: "Lens coatings explained" });
    expect(within(card).getByText("Buyers ask which coating to pick.")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /example\.com/ })).toHaveAttribute("href", "https://example.com/coatings");
    expect(within(card).getByText(/Date not verified/)).toBeInTheDocument();
    expect(within(card).getByText("Plain buyer guide")).toBeInTheDocument();
    expect(within(card).getByText("Keyword: lens coatings")).toBeInTheDocument();
    expect(within(card).getByText("Stage: tofu")).toBeInTheDocument();
    fireEvent.click(within(card).getByText("Why this score?"));
    const why = within(card).getByRole("list", { name: "Why this score?" });
    expect(within(why).getByText("Audience fit")).toBeInTheDocument();
    expect(within(why).getByText("9/10")).toBeInTheDocument();
    expect(within(why).getByText("Store owners ask this weekly.")).toBeInTheDocument();
  });

  it("approves every recommended idea in one click", () => {
    const { onBulkDecide } = setup();
    fireEvent.click(screen.getByRole("button", { name: "Approve recommended (2)" }));
    expect(onBulkDecide).toHaveBeenCalledWith(["i-1", "i-2"], "approved");
    expect(screen.queryByText("Lens coatings explained")).toBeNull();
    expect(screen.getByText("Optical glossary")).toBeInTheDocument();
  });

  it("bulk approves selected ideas", () => {
    const { onBulkDecide } = setup();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Optical glossary" }));
    fireEvent.click(screen.getByRole("button", { name: "Approve selected (1)" }));
    expect(onBulkDecide).toHaveBeenCalledWith(["i-3"], "approved");
  });

  it("triages with the keyboard: J/K move, A approves, S skips, fields ignore keys", () => {
    const { onDecide } = setup();
    const first = screen.getByRole("article", { name: "Lens coatings explained" });
    first.focus();
    fireEvent.keyDown(first, { key: "j" });
    const second = screen.getByRole("article", { name: "Frame styling appointments" });
    expect(document.activeElement).toBe(second);
    fireEvent.keyDown(second, { key: "k" });
    expect(document.activeElement).toBe(first);
    fireEvent.keyDown(screen.getByRole("checkbox", { name: "Select Lens coatings explained" }), { key: "a" });
    expect(onDecide).not.toHaveBeenCalled();
    fireEvent.keyDown(first, { key: "a" });
    expect(onDecide).toHaveBeenCalledWith("i-1", "approved");
    const third = screen.getByRole("article", { name: "Optical glossary" });
    fireEvent.keyDown(third, { key: "s" });
    expect(onDecide).toHaveBeenCalledWith("i-3", "rejected");
  });
});

const DRAFT: StudioDraft = {
  draft: {
    id: "d-1",
    revision: 0,
    status: "pass",
    title: "Retail growth guide",
    meta_description: "How stores grow margin.",
    slug: "retail-growth-guide",
    body_md:
      "# Retail growth guide\n\nThe market grew 8% in Q3. Stores **win** on *service*.\n\n- Coatings first\n- Styling second\n\n[Read the report](https://example.com/r) or [this](javascript:alert(1)).",
  },
  claims: [{ idx: 0, text: "The market grew 8% in Q3.", document_title: "Retail report", document_url: "https://example.com/r" }],
  checklist: {
    verdict: "pass",
    score: 91,
    checks: {},
    findings: [
      { criterion: "clarity_and_structure", severity: "minor", detail: "Tighten the intro." },
      { criterion: "brand_voice_alignment", severity: "minor", detail: "Warmer tone." },
    ],
  },
  publication: null,
  has_publisher: true,
};

describe("A3 Reading-first Draft Studio", () => {
  const handlers = () => ({
    onSave: vi.fn(),
    onCheck: vi.fn(),
    onApprove: vi.fn(),
    onPublish: vi.fn(),
    onAiPreview: vi.fn(),
    onAiAccept: vi.fn(),
  });

  it("renders lists, emphasis and safe links in reading mode", () => {
    render(<DraftStudio data={DRAFT} error={null} {...handlers()} />);
    const article = within(screen.getByRole("article"));
    expect(article.getByRole("list")).toHaveTextContent("Coatings first");
    expect(article.getByText("win").tagName).toBe("STRONG");
    expect(article.getByText("service").tagName).toBe("EM");
    expect(article.getByRole("link", { name: "Read the report" })).toHaveAttribute("href", "https://example.com/r");
    expect(article.queryByRole("link", { name: "this" })).toBeNull();
    expect(article.getByText(/or this\./)).toBeInTheDocument();
    expect(screen.getByRole("article").querySelector('a[href^="javascript"]')).toBeNull();
    expect(screen.getByText("1 min read")).toBeInTheDocument();
  });

  it("marks sourced claims inline with numbered links to the fact panel", () => {
    render(<DraftStudio data={DRAFT} error={null} {...handlers()} />);
    const article = within(screen.getByRole("article"));
    expect(article.getByText("The market grew 8% in Q3.").tagName).toBe("MARK");
    expect(article.getByRole("link", { name: "Source 1" })).toHaveAttribute("href", "#claim-1");
  });

  it("offers Approve & next when more drafts wait", () => {
    const onApproveNext = vi.fn();
    render(<DraftStudio data={DRAFT} error={null} {...handlers()} nextCount={2} onApproveNext={onApproveNext} />);
    fireEvent.click(screen.getByRole("button", { name: "Approve & next (2)" }));
    expect(onApproveNext).toHaveBeenCalled();
  });

  it("asks AI to fix all findings at once", () => {
    const h = handlers();
    render(<DraftStudio data={DRAFT} error={null} {...h} />);
    fireEvent.click(screen.getByRole("tab", { name: "Findings" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask AI to fix all" }));
    const ai = screen.getByRole("dialog", { name: "Send to AI" });
    expect(within(ai).getByLabelText("What should the AI do?")).toHaveValue("apply_findings");
    expect(within(ai).getByText("2 findings go with the prompt.")).toBeInTheDocument();
  });

  it("confirms Publish in a native dialog that cancel closes", () => {
    const h = handlers();
    render(<DraftStudio data={{ ...DRAFT, draft: { ...DRAFT.draft, status: "approved" } }} error={null} {...h} />);
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog.tagName).toBe("DIALOG");
    fireEvent(dialog, new Event("cancel"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(h.onPublish).not.toHaveBeenCalled();
  });
});

describe("A4 Site & SEO Health", () => {
  it("shows Top 3 fixes before the category meters", () => {
    const report: AuditReport = {
      url: "https://example.com",
      overall_score: 72,
      grade: "C",
      categories: { technical: { category: "technical", weight: 2, score: 60 }, content: { category: "content", weight: 1, score: 85 } },
      checks: [{ check: "title", category: "technical", status: "error", score: 0, detail: "", recommendation: "Add a page title." }],
    };
    render(<SeoHealth report={report} crawl={null} busy={false} error={null} onAudit={() => {}} onCrawl={() => {}} />);
    const fixes = screen.getByRole("list", { name: "Top 3 fixes" });
    const meters = screen.getAllByRole("meter");
    expect(meters).toHaveLength(2);
    expect(fixes.compareDocumentPosition(meters[0]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("A5 Connect AI", () => {
  const props = {
    workspaceSlug: "demo",
    onCreateToken: async () => "macy_pat_x",
    tokens: [],
    onRevokeToken: () => {},
    onClose: () => {},
  };

  it("shows three steps and a Copied message in Team mode", async () => {
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    render(<ConnectAIDrawer {...props} enabledCapabilities={["remote-mcp"]} mcpUrl="https://studio.example.com/mcp" />);
    expect(within(screen.getByRole("list", { name: "Steps" })).getAllByRole("listitem")).toHaveLength(3);
    await act(async () => fireEvent.click(screen.getAllByRole("button", { name: "Copy" })[0]));
    expect(writeText).toHaveBeenCalledWith("https://studio.example.com/mcp");
    expect(screen.getByRole("status")).toHaveTextContent("Copied");
  });

  it("shows the steps in pt-BR Solo mode", async () => {
    await i18n.changeLanguage("pt-BR");
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    render(<ConnectAIDrawer {...props} enabledCapabilities={[]} mcpUrl={null} />);
    expect(within(screen.getByRole("list", { name: "Passos" })).getAllByRole("listitem")).toHaveLength(3);
    await act(async () => fireEvent.click(screen.getAllByRole("button", { name: "Copiar" })[0]));
    expect(writeText).toHaveBeenCalledWith("macy mcp --transport stdio");
    expect(screen.getByRole("status")).toHaveTextContent("Copiado");
  });
});

describe("Empty screens point to the previous step (M18-04 Y7)", () => {
  it("links empty Ideas to Runs and empty Drafts to Ideas", () => {
    const onNavigate = vi.fn();
    const { unmount } = render(<ContentIdeas items={[]} onDecide={vi.fn()} onBulkDecide={vi.fn()} onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Go to Runs" }));
    expect(onNavigate).toHaveBeenLastCalledWith("runs");
    unmount();
    render(<DraftQueue items={[]} onOpen={vi.fn()} onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Go to Ideas" }));
    expect(onNavigate).toHaveBeenLastCalledWith("ideas");
  });
});

describe("Settings deck", () => {
  it("opens one settings form at a time from a tile", () => {
    function Deck() {
      const [open, setOpen] = useState<string | null>(null);
      return (
        <SettingsDeck
          open={open}
          onOpen={setOpen}
          panels={[
            { id: "campaign", title: "Campaign", summary: "2 articles a week", icon: Megaphone, content: <p>Campaign form</p> },
            { id: "brand", title: "Brand Voice", summary: "Brand voice set", icon: Palette, content: <p>Brand form</p> },
          ]}
        />
      );
    }
    render(<Deck />);
    expect(screen.queryByText("Campaign form")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /^Campaign/ }));
    expect(screen.getByText("Campaign form")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Brand Voice/ }));
    expect(screen.queryByText("Campaign form")).toBeNull();
    expect(screen.getByText("Brand form")).toBeInTheDocument();
  });
});

describe("Motion", () => {
  const stubMotion = (reduce: boolean) => {
    const start = vi.fn((cb: () => void) => {
      cb();
      return { updateCallbackDone: Promise.resolve() };
    });
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduce && q.includes("reduce") }));
    Object.defineProperty(document, "startViewTransition", { value: start, configurable: true });
    return start;
  };
  afterEach(() => {
    delete (document as { startViewTransition?: unknown }).startViewTransition;
  });

  it("uses a view transition when motion is allowed", () => {
    const start = stubMotion(false);
    const update = vi.fn();
    withTransition(update);
    expect(start).toHaveBeenCalled();
    expect(update).toHaveBeenCalled();
  });

  it("skips view transitions when reduced motion is on", () => {
    const start = stubMotion(true);
    const update = vi.fn();
    withTransition(update);
    expect(start).not.toHaveBeenCalled();
    expect(update).toHaveBeenCalled();
  });
});

describe("v0.6.0 release-check findings (#97)", () => {
  const apiPresets = [
    { name: "pocket_free", label: "Pocket Free (Zero-Key)", description: "Zero-key local stack.", ports: {} },
    { name: "pro_cloud", label: "Pro Cloud", description: "Full cloud API stack.", ports: {} },
  ];

  it("shows quick setup names from the Studio catalogue, not the API text", async () => {
    await i18n.changeLanguage("pt-BR");
    render(<OnboardingWizard capabilities={[]} presets={apiPresets} busy={false} error={null} onFinish={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("E-mail"), { target: { value: "dona@acme.example" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "WizardPass!2026" } });
    fireEvent.change(screen.getByLabelText("Nome do espaço de trabalho"), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: "Avançar" }));
    expect(screen.getByRole("option", { name: "Pocket Grátis (sem chaves)" })).toBeInTheDocument();
    expect(screen.queryByText("Zero-key local stack.")).toBeNull();
    expect(screen.getByText(/Sem chaves de API/)).toBeInTheDocument();
  });

  it("translates quick setups in Connected Apps too", async () => {
    await i18n.changeLanguage("pt-BR");
    render(
      <ConnectedApps items={[]} ports={{}} presets={apiPresets} results={{}} onApplyPreset={vi.fn()} onSave={vi.fn()} onTest={vi.fn()} parents={[]} onInherit={vi.fn()} onStopInheriting={vi.fn()} />,
    );
    expect(screen.getByRole("option", { name: "Pro na Nuvem" })).toBeInTheDocument();
  });

  it("refreshes the run list while a run is queued or running", () => {
    vi.useFakeTimers();
    const onRefresh = vi.fn();
    const run = { id: "r1", trigger: "manual", status: "queued", stage: null, cost_usd: 0, created_at: "2026-12-07T10:00:00Z" };
    const { rerender } = render(<Runs runs={[run]} canStart busy={false} error={null} onStart={vi.fn()} onRefresh={onRefresh} />);
    act(() => vi.advanceTimersByTime(5000));
    expect(onRefresh).toHaveBeenCalledTimes(1);
    rerender(<Runs runs={[{ ...run, status: "completed" }]} canStart busy={false} error={null} onStart={vi.fn()} onRefresh={onRefresh} />);
    act(() => vi.advanceTimersByTime(15000));
    expect(onRefresh).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });
});
