"use client";

import { Badge, statusTone } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useEntitlements, usePlans, useSubscription } from "@/features/subscriptions/hooks";
import { formatTimestamp, titleCase } from "@/lib/utils";

export default function SubscriptionPage() {
  const plans = usePlans();
  const subscription = useSubscription();
  const entitlements = useEntitlements();

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Plan and features"
        title="Subscription"
        description="Entitlements are resolved by the backend. The free plan currently grants every implemented feature (ADR-0018). No billing exists in this contract."
        actions={<Badge tone="outline">No payment processing</Badge>}
      />

      <div className="grid gap-3 lg:grid-cols-2">
        <Panel>
          <PanelHeader
            title="Current subscription"
            description="GET /api/subscription"
            actions={
              subscription.data ? (
                <Badge tone={statusTone(subscription.data.status)}>
                  {subscription.data.status}
                </Badge>
              ) : null
            }
          />
          {subscription.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={3} />
            </div>
          ) : subscription.isError ? (
            <ErrorState
              compact
              error={subscription.error}
              description="The contract returns 404 when a subscription is missing — which should not happen after registration."
              onRetry={() => void subscription.refetch()}
            />
          ) : (
            <div className="space-y-3 p-4">
              <div>
                <p className="text-lg font-semibold">{subscription.data?.plan.name}</p>
                <p className="mt-1 text-xs text-muted">
                  {subscription.data?.plan.description ??
                    "No description was provided for this plan."}
                </p>
              </div>
              <dl className="grid grid-cols-2 gap-2 rounded border border-line bg-canvas p-3 text-xs">
                <div>
                  <dt className="text-faint">Plan code</dt>
                  <dd className="mt-0.5 text-foreground">{subscription.data?.plan.code}</dd>
                </div>
                <div>
                  <dt className="text-faint">Started</dt>
                  <dd className="mt-0.5 text-foreground">
                    {formatTimestamp(subscription.data?.startedAt)}
                  </dd>
                </div>
                <div>
                  <dt className="text-faint">Period end</dt>
                  <dd className="mt-0.5 text-foreground">
                    {subscription.data?.currentPeriodEnd
                      ? formatTimestamp(subscription.data.currentPeriodEnd)
                      : "No renewal date (free plan)"}
                  </dd>
                </div>
                <div>
                  <dt className="text-faint">Billing</dt>
                  <dd className="mt-0.5 text-foreground">Not part of this contract</dd>
                </div>
              </dl>
            </div>
          )}
        </Panel>

        <Panel>
          <PanelHeader title="Available plans" description="GET /api/plans" />
          {plans.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={3} />
            </div>
          ) : plans.isError ? (
            <ErrorState compact error={plans.error} onRetry={() => void plans.refetch()} />
          ) : (plans.data?.data.length ?? 0) === 0 ? (
            <EmptyState
              title="No plans returned"
              description="The API returned an empty catalogue."
            />
          ) : (
            <ul className="divide-y divide-line/70">
              {plans.data?.data.map((plan) => (
                <li key={plan.id} className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-sm font-medium text-foreground">{plan.name}</p>
                      <p className="mt-0.5 text-[0.6875rem] uppercase tracking-wide text-faint">
                        {plan.code}
                        {plan.isDefault ? " · default" : ""}
                      </p>
                    </div>
                    {plan.code === subscription.data?.plan.code ? (
                      <Badge tone="positive">Current plan</Badge>
                    ) : (
                      <Badge tone="neutral">Unavailable</Badge>
                    )}
                  </div>
                  {plan.description ? (
                    <p className="mt-2 text-xs text-muted">{plan.description}</p>
                  ) : null}
                  <ul className="mt-2 space-y-1 text-[0.6875rem] text-muted">
                    {plan.features.map((feature) => (
                      <li key={feature.featureKey} className="font-mono">
                        {feature.featureKey}
                        {feature.limitValue
                          ? ` · ${feature.limitValue} ${feature.limitUnit ?? ""}`
                          : ""}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
          <p className="border-t border-line px-4 py-2.5 text-[0.6875rem] text-faint">
            There is no checkout, no price, and no payment method: subscription billing is out of
            scope (ADR-0023).
          </p>
        </Panel>
      </div>

      <Panel>
        <PanelHeader
          title="Resolved entitlements"
          description="GET /api/entitlements — the backend still enforces every check."
        />
        {entitlements.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={4} />
          </div>
        ) : entitlements.isError ? (
          <ErrorState
            compact
            error={entitlements.error}
            onRetry={() => void entitlements.refetch()}
          />
        ) : (entitlements.data?.data.length ?? 0) === 0 ? (
          <EmptyState
            title="No entitlements"
            description="The API returned no resolved feature decisions."
          />
        ) : (
          <Table caption="Resolved feature entitlements">
            <TableHeader>
              <TableRow>
                <TableHead>Feature key</TableHead>
                <TableHead>Allowed</TableHead>
                <TableHead>Source</TableHead>
                <TableHead>Reason</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {entitlements.data?.data.map((entitlement) => (
                <TableRow key={entitlement.featureKey}>
                  <TableCell className="font-mono text-xs">{entitlement.featureKey}</TableCell>
                  <TableCell>
                    <Badge tone={entitlement.allowed ? "positive" : "negative"}>
                      {entitlement.allowed ? "Allowed" : "Denied"}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-xs text-muted">
                    {titleCase(entitlement.source)}
                  </TableCell>
                  <TableCell className="max-w-[28rem] truncate text-xs text-muted">
                    {entitlement.reason ?? "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Panel>
    </div>
  );
}
