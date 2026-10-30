"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import { ApiError, isApiError } from "@/lib/api/errors";
import type { LoginRequest, RegisterRequest, User } from "@/types/contract";

export type AuthStatus = "loading" | "authenticated" | "anonymous" | "blocked";

interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  isAdmin: boolean;
  login(request: LoginRequest): Promise<User>;
  register(request: RegisterRequest): Promise<User>;
  logout(): Promise<void>;
  retry: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<User | null>(null);
  const [bootstrapNonce, setBootstrapNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      setStatus("loading");
      try {
        // Refresh cookie → access token → authoritative user. One attempt, never a loop.
        const session = await api.auth.refresh();
        if (cancelled) return;
        setUser(session.user);
        setStatus("authenticated");
      } catch (error) {
        if (cancelled) return;
        setUser(null);
        if (isApiError(error) && error.code === "ACCOUNT_BLOCKED") {
          setStatus("blocked");
          return;
        }
        setStatus("anonymous");
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [bootstrapNonce]);

  const login = useCallback(
    async (request: LoginRequest) => {
      const session = await api.auth.login(request);
      setUser(session.user);
      setStatus("authenticated");
      queryClient.clear();
      return session.user;
    },
    [queryClient],
  );

  const register = useCallback(async (request: RegisterRequest) => {
    const result = await api.auth.register(request);
    return result.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.auth.logout();
    } catch (error) {
      // The local session is unusable either way; report the server failure to the caller.
      if (!isApiError(error) || error.status >= 500 || error.code === "NETWORK_ERROR") {
        throw error;
      }
    } finally {
      setUser(null);
      setStatus("anonymous");
      queryClient.clear();
    }
  }, [queryClient]);

  const retry = useCallback(() => setBootstrapNonce((value) => value + 1), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      isAdmin: user?.roles.includes("ADMIN") ?? false,
      login,
      register,
      logout,
      retry,
    }),
    [status, user, login, register, logout, retry],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}

export function toAuthErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Something went wrong. Try again.";
}
