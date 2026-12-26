import { describe, expect, it } from "vitest";
import enUS from "../locales/en-US.json";
import ptBR from "../locales/pt-BR.json";

function flattenKeys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) => {
    const key = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      return flattenKeys(v as Record<string, unknown>, key);
    }
    expect(String(v).trim().length, `Empty translation for ${key}`).toBeGreaterThan(0);
    return [key];
  });
}

describe("i18n translation parity", () => {
  it("keeps identical non-empty keys across en-US and pt-BR", () => {
    const enKeys = flattenKeys(enUS).sort();
    const ptKeys = flattenKeys(ptBR).sort();
    expect(enKeys).toEqual(ptKeys);
  });
});

describe("Plain words and page language (M18-03 G3, G5)", () => {
  it("keeps internal jargon out of UI text", () => {
    for (const text of [JSON.stringify(enUS), JSON.stringify(ptBR)]) {
      expect(text).not.toMatch(/Gate 1|RBAC/);
    }
  });

  it("sets <html lang> to the UI language", async () => {
    const { default: i18n } = await import("../i18n");
    await i18n.changeLanguage("pt-BR");
    expect(document.documentElement.lang).toBe("pt-BR");
    await i18n.changeLanguage("en-US");
    expect(document.documentElement.lang).toBe("en-US");
  });
});
