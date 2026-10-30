"use client";

import { Badge, statusTone } from "@/components/ui/badge";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/lib/auth/auth-context";
import { formatTimestamp } from "@/lib/utils";

export default function ProfilePage() {
  const { user, status } = useAuth();

  if (status === "loading") {
    return (
      <div className="space-y-3 p-4">
        <PanelSkeleton rows={4} />
        <PanelSkeleton rows={3} />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="p-4">
        <ErrorState title="No profile" description="The auth endpoint returned no user." />
      </div>
    );
  }

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Account"
        title="Profile"
        description="Authoritative identity fields from GET /api/auth/me. Roles are informational; the backend enforces them."
      />

      <Panel>
        <PanelHeader
          title="Identity"
          description="The contract defines no profile-update endpoint."
        />
        <dl className="grid gap-0 divide-y divide-line/70 sm:grid-cols-2 sm:divide-y-0">
          {[
            ["Display name", user.displayName],
            ["Email", user.email],
            ["User id", user.id],
            ["Status", user.status],
            ["Roles", user.roles.join(" · ")],
            ["Registered", formatTimestamp(user.createdAt)],
            ["Last active", formatTimestamp(user.lastActiveAt)],
            ["Email verified", "Not exposed by the contract"],
          ].map(([label, value]) => (
            <div key={label} className="px-4 py-3">
              <dt className="text-[0.6875rem] uppercase tracking-wide text-faint">{label}</dt>
              <dd className="mt-1 break-all text-sm text-foreground">
                {label === "Status" ? (
                  <Badge tone={statusTone(user.status)}>{user.status}</Badge>
                ) : (
                  value
                )}
              </dd>
            </div>
          ))}
        </dl>
      </Panel>

      <Panel>
        <PanelHeader title="What you cannot do here" />
        <ul className="list-disc space-y-1.5 p-4 pl-8 text-xs leading-relaxed text-muted">
          <li>Change your email, password, or display name — no documented endpoint exists.</li>
          <li>Enable or disable two-factor authentication — not part of this contract.</li>
          <li>Delete the account — deletion requires its own audited design.</li>
          <li>Adjust balances or ledger entries — impossible by design, for everyone.</li>
        </ul>
      </Panel>
    </div>
  );
}
