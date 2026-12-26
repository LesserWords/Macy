import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { cronToSchedule, scheduleToCron, STRATEGY_PRESETS } from "../lib/schedule";
import { BrandSettings } from "../pages/settings/BrandSettings";
import { CampaignSettings } from "../pages/settings/CampaignSettings";

describe("Friendly schedule and strategy presets", () => {
  it("maps Every Monday at 9:00 AM to cron and back", () => {
    expect(scheduleToCron({ days: [1], time: "09:00" })).toBe("0 9 * * 1");
    expect(scheduleToCron({ days: [5, 1, 3], time: "08:30" })).toBe("30 8 * * 1,3,5");
    expect(cronToSchedule("0 9 * * 1")).toEqual({ days: [1], time: "09:00" });
    expect(cronToSchedule("*/15 * * * *")).toBeNull();
  });

  it("keeps every strategy preset at 100 points", () => {
    expect(Object.keys(STRATEGY_PRESETS)).toEqual(["growth_seo", "thought_leadership", "product_led"]);
    for (const weights of Object.values(STRATEGY_PRESETS)) {
      expect(Object.values(weights).reduce((a, b) => a + b, 0)).toBe(100);
    }
  });

  it("saves the picked days, time, and strategy", () => {
    const onSave = vi.fn();
    render(<CampaignSettings workspaceId="ws-1" campaign={null} onSave={onSave} />);
    fireEvent.click(screen.getByRole("checkbox", { name: "Monday" }));
    fireEvent.change(screen.getByLabelText("Time"), { target: { value: "09:00" } });
    fireEvent.change(screen.getByLabelText("Strategy"), { target: { value: "growth_seo" } });
    expect(screen.getByText("Every Monday at 09:00")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        schedule_cron: "0 9 * * 1",
        config: expect.objectContaining({ scoring_weights: STRATEGY_PRESETS.growth_seo }),
      }),
    );
  });
});

describe("Disabled Save explains why (M18-04 Y5)", () => {
  it("asks for a day, then says when there is nothing to save", () => {
    sessionStorage.clear();
    const { unmount } = render(<CampaignSettings workspaceId="ws-1" campaign={null} onSave={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Save campaign" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save campaign" })).toHaveAccessibleDescription("Pick at least one day.");
    unmount();
    const saved = {
      id: "c-1",
      name: "Main",
      locale: "en-US",
      market: "US",
      articles_per_week: 2,
      schedule_cron: "0 9 * * 1",
      monthly_cap_usd: 25,
      run_cap_usd: 5,
      config: null,
    };
    render(<CampaignSettings workspaceId="ws-1" campaign={saved} onSave={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Save campaign" })).toHaveAccessibleDescription("Nothing to save.");
    fireEvent.click(screen.getByRole("checkbox", { name: "Tuesday" }));
    expect(screen.getByRole("button", { name: "Save campaign" })).toBeEnabled();
  });
});

describe("Unsaved campaign changes (M18-03 R1)", () => {
  it("keeps a ticked day after the form closes and warns until saved", () => {
    sessionStorage.clear();
    const first = render(<CampaignSettings workspaceId="ws-1" campaign={null} onSave={vi.fn()} />);
    expect(screen.queryByText("Unsaved changes")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Monday" }));
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    first.unmount();

    render(<CampaignSettings workspaceId="ws-1" campaign={null} onSave={vi.fn()} />);
    expect(screen.getByRole("checkbox", { name: "Monday" })).toBeChecked();
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
    expect(sessionStorage.length).toBe(0);
  });
});

describe("Brand Voice", () => {
  it("adds and removes banned-word chips and saves", () => {
    const onSave = vi.fn();
    render(
      <BrandSettings
        brand={{ voice: "Warm", positioning: "Helpful", prohibited_phrases: ["cheapest"] }}
        onSave={onSave}
        onExportYaml={vi.fn()}
        onImportYaml={vi.fn()}
      />,
    );
    const input = screen.getByLabelText("Add a banned word");
    fireEvent.change(input, { target: { value: "guaranteed" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.click(screen.getByRole("button", { name: "Remove cheapest" }));
    fireEvent.click(screen.getByRole("button", { name: "Save brand" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({ voice: "Warm", positioning: "Helpful", prohibited_phrases: ["guaranteed"] }),
    );
  });

  it("saves brand name, reader, domain, claims and CTA rules (M18-06 S16)", () => {
    const onSave = vi.fn();
    render(
      <BrandSettings
        brand={{ voice: "Warm", positioning: "Helpful", brand_name: "Old Name", cta_rules: ["Old rule"] }}
        onSave={onSave}
        onExportYaml={vi.fn()}
        onImportYaml={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Brand name")).toHaveValue("Old Name");
    fireEvent.change(screen.getByLabelText("Brand name"), { target: { value: "  " } });
    fireEvent.change(screen.getByLabelText("Target reader"), { target: { value: "Shop owners" } });
    fireEvent.change(screen.getByLabelText("Website domain"), { target: { value: "shop.example.com" } });
    fireEvent.change(screen.getByLabelText("Claims never to make (one per line)"), {
      target: { value: "Best in the world\n\n Cures everything " },
    });
    fireEvent.change(screen.getByLabelText("Call-to-action rules (one per line)"), {
      target: { value: "One CTA per post" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save brand" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        brand_name: null,
        target_persona: "Shop owners",
        canonical_domain: "shop.example.com",
        prohibited_claims: ["Best in the world", "Cures everything"],
        cta_rules: ["One CTA per post"],
      }),
    );
  });

  it("keeps YAML import and export under Advanced", async () => {
    const onImportYaml = vi.fn();
    const onExportYaml = vi.fn().mockResolvedValue("voice: Warm\n");
    render(<BrandSettings brand={null} onSave={vi.fn()} onExportYaml={onExportYaml} onImportYaml={onImportYaml} />);
    fireEvent.click(screen.getByText("Advanced"));
    fireEvent.click(screen.getByRole("button", { name: "Export YAML" }));
    expect(await screen.findByDisplayValue("voice: Warm")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Brand YAML"), { target: { value: "voice: Calm\n" } });
    fireEvent.click(screen.getByRole("button", { name: "Import YAML" }));
    expect(onImportYaml).toHaveBeenCalledWith("voice: Calm\n");
  });
});

describe("Campaign research settings and monthly estimate (M18-06 S11)", () => {
  const saved = {
    id: "c-2",
    name: "Main",
    locale: "en-US",
    market: "US",
    articles_per_week: 2,
    schedule_cron: "0 9 * * 1",
    monthly_cap_usd: 25,
    run_cap_usd: 5,
    config: { scoring_weights: STRATEGY_PRESETS.growth_seo },
  };

  it("shows the estimate for 3 articles, 20 themes and deep research", async () => {
    sessionStorage.clear();
    const onEstimate = vi.fn().mockResolvedValue({ estimate_usd: "58.50", cost_tracked: true });
    render(<CampaignSettings workspaceId="ws-1" campaign={saved} onSave={vi.fn()} onEstimate={onEstimate} />);
    expect(screen.getByLabelText("Articles per week")).toHaveAttribute("max", "20");
    fireEvent.change(screen.getByLabelText("Articles per week"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Candidate themes per run"), { target: { value: "20" } });
    fireEvent.click(screen.getByRole("radio", { name: "Deep" }));
    expect(await screen.findByText("Estimated monthly cost: $58.50 (rough guide at fixed rates)")).toBeInTheDocument();
    // The saved monthly cap is US$ 25, so runs would stop mid-month.
    expect(screen.getByText("Above your monthly cap of $25.00. Runs stop when the cap is reached.")).toBeInTheDocument();
    expect(screen.queryByText(/Cost not tracked/)).toBeNull();
    expect(onEstimate).toHaveBeenLastCalledWith({
      articles_per_week: 3,
      candidate_themes_count: 20,
      research_depth: "deep",
      image_briefs: true,
    });
    // Image briefs add to the writer's tokens, so turning them off re-estimates.
    fireEvent.click(screen.getByLabelText("Suggest images in briefs"));
    expect(onEstimate).toHaveBeenLastCalledWith(expect.objectContaining({ image_briefs: false }));
  });

  it("saves locale, market, research and advanced keys", async () => {
    sessionStorage.clear();
    const onSave = vi.fn();
    const onEstimate = vi.fn().mockResolvedValue({ estimate_usd: "12.00", cost_tracked: false });
    render(<CampaignSettings workspaceId="ws-1" campaign={saved} onSave={onSave} onEstimate={onEstimate} />);
    expect(await screen.findByText(/^Cost not tracked/)).toBeInTheDocument();
    expect(screen.queryByText(/Above your monthly cap/)).toBeNull();
    // Nothing in engine/ reads pillars or goal yet, so the form does not offer them.
    expect(screen.queryByLabelText(/Pillars/)).toBeNull();
    expect(screen.queryByLabelText("Goal")).toBeNull();
    fireEvent.change(screen.getByLabelText("Content language"), { target: { value: "pt-BR" } });
    fireEvent.change(screen.getByLabelText("Market"), { target: { value: "br" } });
    fireEvent.change(screen.getByLabelText("Candidate themes per run"), { target: { value: "12" } });
    fireEvent.click(screen.getByRole("radio", { name: "Shallow" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Widen the lookback window when few themes are found" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Suggest images in briefs" }));
    fireEvent.click(screen.getByText("Advanced"));
    fireEvent.change(screen.getByLabelText("Max items per source"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("CTA intensity BOFU"), { target: { value: "medium" } });
    fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        locale: "pt-BR",
        market: "BR",
        config: expect.objectContaining({
          scoring_weights: STRATEGY_PRESETS.growth_seo,
          candidate_themes_count: 12,
          research_depth: "shallow",
          auto_widen_window: false,
          image_briefs: false,
          max_per_source: 4,
          cta_intensity_limits: { TOFU: "low", MOFU: "medium", BOFU: "medium" },
        }),
      }),
    );
  });
  it("keeps stored pillars and goal when saving", () => {
    sessionStorage.clear();
    const onSave = vi.fn();
    const stored = { ...saved, config: { ...saved.config, pillars: ["pricing"], goal: "conversion" } };
    render(<CampaignSettings workspaceId="ws-1" campaign={stored} onSave={onSave} />);
    fireEvent.change(screen.getByLabelText("Candidate themes per run"), { target: { value: "15" } });
    fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        config: expect.objectContaining({ pillars: ["pricing"], goal: "conversion", candidate_themes_count: 15 }),
      }),
    );
  });
});
