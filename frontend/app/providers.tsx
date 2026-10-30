"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { Toaster } from "sonner";

import { AuthProvider } from "@/lib/auth/auth-context";
import { getConfig } from "@/lib/config/env";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ConfigurationScreen } from "@/components/layout/configuration-screen";
import { DemoBanner } from "@/components/layout/demo-banner";

function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Errors are rendered, not retried silently. 401/403 are never retried by the client.
        retry: (failureCount, error) => {
          const status =
            typeof error === "object" && error !== null && "status" in error
              ? Number((error as { status: unknown }).status)
              : 0;
          if (status >= 400 && status < 500) return false;
          return failureCount < 1;
        },
        staleTime: 10_000,
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  });
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(createQueryClient);
  const { config, error } = getConfig();

  if (!config) {
    return <ConfigurationScreen message={error ?? "Invalid configuration."} />;
  }

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <TooltipProvider delayDuration={200}>
          {config.isDemo ? <DemoBanner /> : null}
          {children}
          <Toaster
            theme="dark"
            position="bottom-right"
            toastOptions={{
              style: {
                background: "#10141b",
                border: "1px solid #1b212b",
                color: "#e9edf4",
              },
            }}
          />
        </TooltipProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}
