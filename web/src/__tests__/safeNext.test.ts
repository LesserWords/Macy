import { describe, expect, it } from "vitest";
import { safeNext } from "../lib/api";

describe("safeNext (H1-05)", () => {
  it("returns the OAuth consent path after sign-in", () => {
    expect(safeNext("?next=%2Foauth%2Fconsent%3Frequest_id%3Dabc")).toBe(
      "/oauth/consent?request_id=abc",
    );
  });

  it.each([
    "",
    "?next=https%3A%2F%2Fevil.example%2Foauth%2Fconsent",
    "?next=%2F%2Fevil.example%2Foauth%2Fconsent",
    "?next=%2Fstudio%2F",
    "?next=%2Foauth%2Fconsent%2F..%2F..%2Fx",
  ])("rejects %s", (search) => {
    expect(safeNext(search)).toBeNull();
  });
});
