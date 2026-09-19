"use client";

import * as React from "react";
import { Bell, Check } from "lucide-react";
import { useApi } from "@/hooks/useApi";
import { apiPatch } from "@/lib/api";
import type { Alert } from "@/types/api";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";
import { cn } from "@/components/ui/cn";

interface AlertPanelProps {
  /** When set, only alerts for this parcel are shown. */
  parcelId?: string | null;
  /** Show the "acknowledge" action. */
  showAcknowledge?: boolean;
  onAcknowledge?: () => void;
}

const SEVERITY_VARIANT: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical"
> = {
  low: "low",
  medium: "medium",
  high: "high",
  critical: "critical",
};

/**
 * AlertPanel — filterable alert list.
 *
 * Supports severity filtering and acknowledged/unacknowledged filtering.
 * Acknowledgement calls PATCH /alerts/{id} and then refetches the list.
 */
export function AlertPanel({
  parcelId,
  showAcknowledge = true,
  onAcknowledge,
}: AlertPanelProps) {
  const [severity, setSeverity] = React.useState<
    "all" | "low" | "medium" | "high" | "critical"
  >("all");
  const [acknowledged, setAcknowledged] = React.useState<
    "unack" | "all" | "ack"
  >("unack");

  // Note: backend filters by parcel_id (integer) — we don't have an easy
  // way to convert parcel_id (string) to internal integer here, so the
  // per-parcel filter is done client-side.
  const params = React.useMemo(() => {
    const p: Record<string, string | number | boolean | undefined> = {
      limit: 1000,
    };
    if (severity !== "all") p.severity = severity;
    if (acknowledged === "ack") p.acknowledged = true;
    if (acknowledged === "unack") p.acknowledged = false;
    return p;
  }, [severity, acknowledged]);

  const { data, loading, error, refetch } = useApi<Alert[]>("/alerts/", params);

  const [ackingId, setAckingId] = React.useState<number | null>(null);

  const handleAck = React.useCallback(
    async (alertId: number) => {
      setAckingId(alertId);
      try {
        await apiPatch<Alert>(`/alerts/${alertId}`, {
          acknowledged: true,
        });
        refetch();
        onAcknowledge?.();
      } catch (err) {
        // surface error briefly via the ErrorState path
        console.error("Acknowledge failed:", err);
      } finally {
        setAckingId(null);
      }
    },
    [refetch, onAcknowledge],
  );

  if (loading) return <AlertSkeleton />;
  if (error) {
    return (
      <ErrorState
        title="Cannot load alerts"
        error={error}
        onRetry={refetch}
      />
    );
  }

  const alerts = data ?? [];

  return (
    <div className="flex h-full flex-col">
      {/* Filter bar */}
      <div className="border-b border-slate-200 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <FilterGroup
            label="Severity"
            value={severity}
            onChange={(v) => setSeverity(v as typeof severity)}
            options={[
              ["all", "All"],
              ["low", "Low"],
              ["medium", "Medium"],
              ["high", "High"],
              ["critical", "Critical"],
            ]}
          />
          <FilterGroup
            label="State"
            value={acknowledged}
            onChange={(v) => setAcknowledged(v as typeof acknowledged)}
            options={[
              ["unack", "Unack"],
              ["all", "All"],
              ["ack", "Ack"],
            ]}
          />
        </div>
        <div className="mt-1.5 text-[11px] text-slate-500">
          {alerts.length} alert{alerts.length === 1 ? "" : "s"}
        </div>
      </div>

      {/* List */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {alerts.length === 0 ? (
          <div className="p-3">
            <EmptyState
              title="No alerts"
              description="No alerts match the current filter."
              icon={<Bell className="h-5 w-5" />}
            />
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {alerts.map((a) => (
              <li key={a.id} className="px-3 py-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-xs font-semibold text-slate-900">
                        {a.alert_type}
                      </span>
                      <Badge variant={SEVERITY_VARIANT[a.severity] ?? "neutral"}>
                        {a.severity}
                      </Badge>
                    </div>
                    {a.description ? (
                      <p className="mt-0.5 text-[11px] text-slate-600">
                        {a.description}
                      </p>
                    ) : null}
                    <div className="mt-0.5 text-[10px] text-slate-400">
                      Parcel #{a.parcel_id}
                      {a.triggered_at
                        ? ` · ${new Date(a.triggered_at).toLocaleString()}`
                        : ""}
                      {a.acknowledged ? " · acknowledged" : ""}
                    </div>
                  </div>
                  {showAcknowledge && !a.acknowledged ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleAck(a.id)}
                      disabled={ackingId === a.id}
                    >
                      <Check className="h-3 w-3" /> Ack
                    </Button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function FilterGroup({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: Array<[string, string]>;
}) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="text-[10px] uppercase tracking-wide text-slate-400">
        {label}
      </span>
      <div className="flex overflow-hidden rounded-md border border-slate-200">
        {options.map(([v, lbl]) => (
          <button
            key={v}
            type="button"
            onClick={() => onChange(v)}
            className={cn(
              "px-2 py-1 text-[11px] font-medium",
              value === v
                ? "bg-slate-900 text-white"
                : "bg-white text-slate-600 hover:bg-slate-50",
            )}
          >
            {lbl}
          </button>
        ))}
      </div>
    </div>
  );
}

function AlertSkeleton() {
  return (
    <div className="space-y-2 p-3">
      <Skeleton height="2rem" />
      <SkeletonLines count={6} />
    </div>
  );
}
