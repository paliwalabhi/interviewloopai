import { describe, expect, it } from "vitest";

import { pickFrom, withPick } from "./url";

describe("pickFrom", () => {
  it("reads the chosen role and level from the address", () => {
    expect(pickFrom("?role=data-analyst&level=mid")).toEqual({
      role: "data-analyst",
      level: "mid",
    });
  });

  it("reads a role with no level yet", () => {
    expect(pickFrom("?role=data-analyst")).toEqual({ role: "data-analyst", level: null });
  });

  it("reads the choice of the interviews that no role names", () => {
    expect(pickFrom("?role=_other").role).toBe("_other");
  });

  it.each(["Data Analyst", "../x", "1st", "", "a".repeat(65)])(
    "ignores a role id that cannot be one: %j",
    (role) => {
      expect(pickFrom(`?${new URLSearchParams({ role, level: "mid" }).toString()}`)).toEqual({
        role: null,
        level: null,
      });
    },
  );

  it("ignores a level the app does not know", () => {
    expect(pickFrom("?role=data-analyst&level=staff")).toEqual({
      role: "data-analyst",
      level: null,
    });
  });

  it("ignores a level with no role", () => {
    expect(pickFrom("?level=mid")).toEqual({ role: null, level: null });
  });
});

describe("withPick", () => {
  const href = "http://127.0.0.1:4173/?view=history#top";

  it("puts the role and level in the address, in place of anything else there", () => {
    expect(withPick(href, { role: "data-analyst", level: "senior" })).toBe(
      "http://127.0.0.1:4173/?role=data-analyst&level=senior",
    );
  });

  it("leaves the level out until it is chosen", () => {
    expect(withPick(href, { role: "data-analyst", level: null })).toBe(
      "http://127.0.0.1:4173/?role=data-analyst",
    );
  });

  it("is the bare first page with no role", () => {
    expect(withPick(href, { role: null, level: "mid" })).toBe("http://127.0.0.1:4173/");
  });
});
