/** Weekdays (0 = Sunday) and a 24h "HH:MM" time, as admins pick them in Settings. */
export interface Schedule {
  days: number[];
  time: string;
}

export function scheduleToCron({ days, time }: Schedule): string {
  const [hour, minute] = time.split(":").map(Number);
  return `${minute} ${hour} * * ${[...days].sort((a, b) => a - b).join(",")}`;
}

/** Only the weekday-and-time shape maps back; anything else is a custom schedule (null). */
export function cronToSchedule(cron: string): Schedule | null {
  const m = /^(\d{1,2}) (\d{1,2}) \* \* ([0-6](?:,[0-6])*)$/.exec(cron.trim());
  if (!m) return null;
  return { days: m[3].split(",").map(Number), time: `${m[2].padStart(2, "0")}:${m[1].padStart(2, "0")}` };
}

/** Scoring weights per strategy; each sums to 100 (services.save_campaign re-checks). */
export const STRATEGY_PRESETS = {
  growth_seo: { novelty: 15, audience_fit: 20, brand_fit: 15, competitor_gap: 25, trend: 15, urgency: 10 },
  thought_leadership: { novelty: 35, audience_fit: 20, brand_fit: 25, competitor_gap: 5, trend: 10, urgency: 5 },
  product_led: { novelty: 10, audience_fit: 30, brand_fit: 30, competitor_gap: 15, trend: 5, urgency: 10 },
};
export type StrategyPreset = keyof typeof STRATEGY_PRESETS;
