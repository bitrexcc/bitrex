import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createHttpApi } from "@/lib/api/http-adapter";
import { ApiError } from "@/lib/api/errors";
import { resetConfigForTests } from "@/lib/config/env";
import { clearAccessToken, getAccessToken, setAccessToken } from "@/lib/auth/token-store";
import type { AuthSession, User } from "@/types/contract";

const fetchMock = vi.fn();

const USER: User = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  email: "trader@example.com",
  displayName: "Trader",
  status: "ACTIVE",
  roles: ["USER"],
  createdAt: "2026-10-30T12:00:00.000Z",
  lastActiveAt: null,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function session(token: string): AuthSession {
  return { accessToken: token, expiresIn: 900, tokenType: "Bearer", user: USER };
}

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://api.test/api");
  vi.stubEnv("NEXT_PUBLIC_DATA_MODE", "api");
  resetConfigForTests();
  clearAccessToken();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConfigForTests();
  clearAccessToken();
});

describe("HTTP adapter", () => {
  it("sends login to the documented path and keeps the token in memory", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(session("access-1")));
    const api = createHttpApi();

    const result = await api.auth.login({ email: "trader@example.com", password: "password" });

    expect(result.user.email).toBe("trader@example.com");
    expect(getAccessToken()).toBe("access-1");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://api.test/api/auth/login");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
  });

  it("attaches the bearer token to authenticated requests", async () => {
    setAccessToken("access-2");
    fetchMock.mockResolvedValueOnce(jsonResponse({ user: USER }));
    const api = createHttpApi();

    await api.auth.me();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer access-2");
  });

  it("maps a documented error envelope onto ApiError", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        {
          error: {
            code: "INSUFFICIENT_MARGIN",
            message: "Insufficient free margin for this order.",
            details: [{ field: "quantity", issue: "requires 250.00" }],
            requestId: "req-1",
            timestamp: "2026-10-30T12:00:00.000Z",
          },
        },
        422,
      ),
    );
    const api = createHttpApi();

    const error = await api.orders
      .create(
        {
          clientOrderId: "ord-1",
          instrumentId: "11111111-1111-4111-8111-111111111111",
          type: "LIMIT",
          side: "BUY",
          quantity: "0.1",
          price: "60000",
        },
        "idem-key-12345678",
      )
      .catch((cause: unknown) => cause);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "INSUFFICIENT_MARGIN",
      requestId: "req-1",
      details: [{ field: "quantity", issue: "requires 250.00" }],
    });
  });

  it("refreshes once on 401 and replays the original request", async () => {
    setAccessToken("expired-token");
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse(
          {
            error: {
              code: "TOKEN_EXPIRED",
              message: "Access token expired.",
              requestId: "req-2",
              timestamp: "2026-10-30T12:00:00.000Z",
            },
          },
          401,
        ),
      )
      .mockResolvedValueOnce(jsonResponse(session("access-2")))
      .mockResolvedValueOnce(jsonResponse({ user: USER }));

    const api = createHttpApi();
    const result = await api.auth.me();

    expect(result.user.id).toBe(USER.id);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const [refreshUrl] = fetchMock.mock.calls[1] as [string];
    expect(refreshUrl).toBe("http://api.test/api/auth/refresh");
    const [, retryInit] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(new Headers(retryInit.headers).get("Authorization")).toBe("Bearer access-2");
    expect(getAccessToken()).toBe("access-2");
  });

  it("surfaces a network failure instead of fabricating success", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("connection refused"));
    const api = createHttpApi();

    const error = await api.market.status().catch((cause: unknown) => cause);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("NETWORK_ERROR");
    expect((error as ApiError).status).toBe(0);
  });

  it("rejects a non-JSON body as INVALID_RESPONSE", async () => {
    fetchMock.mockResolvedValueOnce(new Response("<html>oops</html>", { status: 200 }));
    const api = createHttpApi();

    await expect(api.market.status()).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });
});
