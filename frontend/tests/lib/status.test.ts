import { describe, expect, it } from "vitest";

import { statusTone } from "@/components/ui/badge";

describe("status tone mapping", () => {
  it("maps documented statuses to tones", () => {
    expect(statusTone("ACTIVE")).toBe("positive");
    expect(statusTone("FILLED")).toBe("positive");
    expect(statusTone("PENDING_TRIGGER")).toBe("warning");
    expect(statusTone("BLOCKED")).toBe("negative");
    expect(statusTone("REJECTED")).toBe("negative");
    expect(statusTone("CLOSED")).toBe("info");
  });

  it("never renders an unknown enum as success", () => {
    expect(statusTone("SOME_FUTURE_STATE")).toBe("neutral");
    expect(statusTone("")).toBe("neutral");
  });
});
