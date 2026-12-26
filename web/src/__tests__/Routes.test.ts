import { describe, expect, it } from "vitest";
import { pathToRoute, routeToPath } from "../lib/routes";

describe("Studio routes (M18-03 R4)", () => {
  it("gives each screen and settings panel its own path", () => {
    expect(routeToPath({ tab: "home" })).toBe("/");
    expect(routeToPath({ tab: "ideas" })).toBe("/ideias");
    expect(routeToPath({ tab: "settings", panel: "sources" })).toBe("/configuracoes/fontes");
    expect(routeToPath({ tab: "drafts", draftId: "abc" })).toBe("/rascunhos/abc");
  });

  it("reads a path back into a screen", () => {
    expect(pathToRoute("/configuracoes/fontes")).toEqual({ tab: "settings", panel: "sources" });
    expect(pathToRoute("/configuracoes/publicados")).toEqual({ tab: "settings", panel: "posts" });
    expect(pathToRoute("/rascunhos/abc")).toEqual({ tab: "drafts", draftId: "abc" });
    expect(pathToRoute("/execucoes/")).toEqual({ tab: "runs" });
  });

  it("sends unknown paths to Home", () => {
    expect(pathToRoute("/nope")).toEqual({ tab: "home" });
    expect(pathToRoute("/configuracoes/nope")).toEqual({ tab: "settings" });
  });
});
