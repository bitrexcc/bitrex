import { beforeEach, describe, expect, it } from "vitest";

import { createMockApi } from "@/lib/api/mock/adapter";
import { DEMO_CREDENTIALS } from "@/lib/api/mock/fixtures";
import { ApiError } from "@/lib/api/errors";

const TRADER = DEMO_CREDENTIALS.trader;
const ADMIN = DEMO_CREDENTIALS.admin;

beforeEach(() => {
  window.sessionStorage.clear();
});

describe("mock adapter (demo only)", () => {
  it("rejects bad credentials with the documented code", async () => {
    const api = createMockApi();
    await expect(
      api.auth.login({ email: TRADER.email, password: "wrong-password" }),
    ).rejects.toMatchObject({ code: "INVALID_CREDENTIALS" });
  });

  it("authenticates the demo trader and refuses admin endpoints", async () => {
    const api = createMockApi();
    const session = await api.auth.login(TRADER);

    expect(session.user.roles).toEqual(["USER"]);
    expect(session.accessToken).not.toContain(".");

    const error = await api.admin.users({}).catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("ADMIN_REQUIRED");
  });

  it("authorises the demo admin and audits a flag change", async () => {
    const api = createMockApi();
    await api.auth.login(ADMIN);

    const flags = await api.admin.featureFlags();
    const target = flags.data[0];
    expect(target).toBeDefined();
    const previous = target?.enabled ?? false;

    const updated = await api.admin.updateFeatureFlag(
      target?.key ?? "",
      { enabled: !previous, reason: "Coverage test for audited flag change" },
      "test-idempotency-key",
    );
    expect(updated.enabled).toBe(!previous);

    const actions = await api.admin.actions({});
    expect(actions.data[0]?.action).toBe("feature_flag.update");
  });

  it("pages with an opaque cursor and stops at the end", async () => {
    const api = createMockApi();
    await api.auth.login(ADMIN);

    const first = await api.admin.events({ limit: 5 });
    expect(first.data).toHaveLength(5);
    expect(first.pagination.hasMore).toBe(true);
    expect(first.pagination.nextCursor).toBeTruthy();

    const second = await api.admin.events({
      limit: 5,
      cursor: first.pagination.nextCursor ?? undefined,
    });
    expect(second.data).toHaveLength(5);
    expect(second.data[0]?.sequence).not.toBe(first.data[0]?.sequence);
  });

  it("creates, lists and cancels a demo order, then refuses a second cancel", async () => {
    const api = createMockApi();
    await api.auth.login(TRADER);

    const instruments = await api.market.instruments();
    const instrument = instruments.data[0];
    expect(instrument).toBeDefined();

    const order = await api.orders.create(
      {
        clientOrderId: `test-${Date.now()}`,
        instrumentId: instrument?.id ?? "",
        type: "LIMIT",
        side: "BUY",
        quantity: "0.001",
        price: "60000.00",
        leverage: 5,
      },
      "idem-key-12345678",
    );
    expect(order.status).toBe("OPEN");

    const list = await api.orders.list({ status: ["OPEN"] });
    expect(list.data.some((row) => row.id === order.id)).toBe(true);

    const canceled = await api.orders.cancel(order.id);
    expect(canceled.status).toBe("CANCELED");

    await expect(api.orders.cancel(order.id)).rejects.toMatchObject({
      code: "ORDER_NOT_CANCELABLE",
    });
  });

  it("closes a demo position and returns the closing order, position and fill", async () => {
    const api = createMockApi();
    await api.auth.login(TRADER);

    const positions = await api.positions.list();
    const position = positions.data[0];
    expect(position).toBeDefined();

    const result = await api.positions.close(
      position?.id ?? "",
      { reason: "Coverage test" },
      "idem-key-close-1",
    );

    expect(result.position.status).toBe("CLOSED");
    expect(result.order.reduceOnly).toBe(true);
    expect(result.fill?.positionId).toBe(position?.id);

    await expect(
      api.positions.close(position?.id ?? "", { reason: null }, "idem-key-close-2"),
    ).rejects.toMatchObject({ code: "POSITION_NOT_OPEN" });
  });

  it("fails closed when no demo session exists", async () => {
    const api = createMockApi();
    await expect(api.account.balance()).rejects.toMatchObject({ code: "UNAUTHENTICATED" });
    await expect(api.auth.refresh()).rejects.toMatchObject({ code: "INVALID_TOKEN" });
  });
});
