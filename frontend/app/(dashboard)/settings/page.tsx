"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { getConfig } from "@/lib/config/env";
import { useAuth } from "@/lib/auth/auth-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const { config } = getConfig();

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Preferences"
        title="Settings"
        description="There are no server-side preferences in the current contract. This page shows configuration and session control, not invented toggles."
      />

      <Panel>
        <PanelHeader
          title="Session"
          description="POST /api/auth/logout revokes the session server-side."
        />
        <div className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div>
            <p className="text-sm text-foreground">{user?.email}</p>
            <p className="mt-1 text-xs text-muted">
              Roles: {user?.roles.join(" · ")} · Status: {user?.status}
            </p>
          </div>
          <Button
            variant="danger"
            size="sm"
            disabled={pending}
            onClick={async () => {
              setPending(true);
              try {
                await logout();
                router.replace("/login");
              } catch {
                toast.error("Signed out locally; the server could not confirm revocation.");
                router.replace("/login");
              } finally {
                setPending(false);
              }
            }}
          >
            {pending ? "Signing out…" : "Sign out"}
          </Button>
        </div>
      </Panel>

      <Panel>
        <PanelHeader
          title="Data source"
          description="Public configuration; no secrets are present."
        />
        <dl className="divide-y divide-line/70">
          <div className="flex items-center justify-between gap-4 px-4 py-3">
            <dt className="text-xs text-muted">Mode</dt>
            <dd>
              <Badge tone={config?.isDemo ? "warning" : "positive"}>
                {config?.isDemo ? "DEMO fixtures" : "Live API"}
              </Badge>
            </dd>
          </div>
          <div className="flex items-center justify-between gap-4 px-4 py-3">
            <dt className="text-xs text-muted">API base URL</dt>
            <dd className="numeric text-xs text-foreground">{config?.apiBaseUrl ?? "—"}</dd>
          </div>
          <div className="flex items-center justify-between gap-4 px-4 py-3">
            <dt className="text-xs text-muted">Environment</dt>
            <dd className="text-xs text-foreground">{config?.environment ?? "unknown"}</dd>
          </div>
          <div className="flex items-center justify-between gap-4 px-4 py-3">
            <dt className="text-xs text-muted">Streaming</dt>
            <dd className="text-xs text-foreground">Polling (no streaming endpoint exists)</dd>
          </div>
        </dl>
      </Panel>

      <Panel>
        <PanelHeader title="Appearance" />
        <div className="p-4 text-xs leading-relaxed text-muted">
          Bitrex is dark-first by design. A light theme is not offered: trading interfaces rely on
          consistent contrast between positive and negative states, and a half-considered second
          theme would undermine that.
        </div>
      </Panel>

      <Panel>
        <PanelHeader title="Account security" />
        <div className="space-y-2 p-4 text-xs leading-relaxed text-muted">
          <p>
            Access tokens are held in memory only. The refresh cookie is HttpOnly and never readable
            by JavaScript. Signing out revokes the session on the server.
          </p>
          <p>
            Password change, email change, two-factor authentication, API keys, and account deletion
            have no endpoints in <code className="font-mono">docs/API.md</code>. They are
            intentionally absent rather than half-implemented.
          </p>
        </div>
      </Panel>
    </div>
  );
}
