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
    render(<CampaignSettings campaign={null} onSave={onSave} />);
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
    const { unmount } = render(<CampaignSettings campaign={null} onSave={vi.fn()} />);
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
    render(<CampaignSettings campaign={saved} onSave={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Save campaign" })).toHaveAccessibleDescription("Nothing to save.");
    fireEvent.click(screen.getByRole("checkbox", { name: "Tuesday" }));
    expect(screen.getByRole("button", { name: "Save campaign" })).toBeEnabled();
  });
});

describe("Unsaved campaign changes (M18-03 R1)", () => {
  it("keeps a ticked day after the form closes and warns until saved", () => {
    sessionStorage.clear();
    const first = render(<CampaignSettings campaign={null} onSave={vi.fn()} />);
    expect(screen.queryByText("Unsaved changes")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Monday" }));
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    first.unmount();

    render(<CampaignSettings campaign={null} onSave={vi.fn()} />);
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
