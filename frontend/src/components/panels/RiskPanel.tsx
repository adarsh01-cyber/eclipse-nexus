"use client";

import * as React from "react";
import { ShieldAlert } from "lucide-react";
import { useUI } from "@/components/store/UIContext";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { RiskBadge } from "@/components/data/RiskBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";

interface RiskPanelProps {
  selectedParcelId: string | null;
  onSelect: (parcelId: string) => void;
}

const BUCKETS = [
  {
    level: "critical" as const,
    label: "Critical (85–100)",
    color: "bg-red-500",
    min: 85,
  },
  {
    level: "high" as const,
    label: "High (60–84)",
    color: "bg-orange-500",
    min: 60,
  },
  {
    level: "medium" as const,
    label: "Medium (30–59)",
    color: "bg-amber-500",
    min: 30,
  },
  {
    level: "low" as const,
    label: "Low (0–29)",
    color: "bg-emerald-500",
    min: 0,
  },
];

/**
 * RiskPanel — risk distribution for the current viewport.
 *
 * Layer 3: the distribution counts come from `UIContext.viewportStats`
 * (server-side aggregation via `GET /api/v1/parcels/stats`). The
 * highest-risk list comes from `UIContext.viewportParcels` (already
 * filtered to the viewport by `useParcelsInBbox`).
 *
 * No client-side looping over all parcels in the database.
 */
export function RiskPanel({ selectedParcelId, onSelect }: RiskPanelProps) {
  const ui = useUI();
  const data = ui.viewportParcels;
  const stats = ui.viewportStats;
  const loading = ui.viewportLoading;
  const error = ui.viewportError;

  const sorted = React.useMemo(() => {
    if (!data) return [];
    return [...data]
      .filter((p) => p.risk_score != null)
      .sort((a, b) => (b.risk_score ?? 0) - (a.risk_score ?? 0));
  }, [data]);

  const total = stats?.total_parcels ?? 0;

  if (loading && !data) return <RiskSkeleton />;
  if (error && !data) {
    return (
      <ErrorState
        title="Cannot load risk data"
        error={error}
      />
    );
  }
  if (!data || data.length === 0 || !stats) {
    return (
      <div className="px-3 py-3">
        <EmptyState
          title="No risk data in viewport"
          description="Pan or zoom the map to a region with parcels."
          icon={<ShieldAlert className="h-5 w-5" />}
        />
      </div>
    );
  }

  return (
    <div className="space-y-3 px-3 py-3">
      {/* Risk distribution (server-side buckets) */}
      <Card>
        <CardHeader>
          <CardTitle>Risk distribution</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            {BUCKETS.map((b) => {
              const count = stats.risk_buckets?.[b.level]?.count ?? 0;
              const ratio = total > 0 ? count / total : 0;
              return (
                <div key={b.level} className="flex items-center gap-2">
                  <span className="w-28 text-xs text-slate-600">{b.label}</span>
                  <div className="flex-1">
                    <ProgressBar value={ratio} tone="slate" />
                  </div>
                  <span className="w-8 text-right text-xs font-medium tabular-nums text-slate-700">
                    {count}
                  </span>
                  <span
                    className={"h-2.5 w-2.5 rounded-sm " + b.color}
                    aria-hidden
                  />
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Highest-risk parcels in viewport */}
      <Card>
        <CardHeader>
          <CardTitle>Highest-risk parcels (viewport)</CardTitle>
        </CardHeader>
        <CardContent>
          {sorted.length === 0 ? (
            <EmptyState
              title="No scored parcels"
              description="Parcels will appear here once they have a risk_score."
            />
          ) : (
            <ul className="divide-y divide-slate-100">
              {sorted.slice(0, 20).map((p) => {
                const isSelected = p.parcel_id === selectedParcelId;
                return (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => onSelect(p.parcel_id)}
                      className={
                        "flex w-full items-center justify-between gap-2 px-1 py-1.5 text-left hover:bg-slate-50 " +
                        (isSelected ? "bg-sky-50" : "")
                      }
                    >
                      <div className="min-w-0">
                        <div className="truncate text-xs font-medium text-slate-900">
                          {p.parcel_id}
                        </div>
                        <div className="truncate text-[11px] text-slate-500">
                          {p.owner_name ?? "Owner unknown"}
                        </div>
                      </div>
                      <RiskBadge score={p.risk_score} />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function RiskSkeleton() {
  return (
    <div className="space-y-3 px-3 py-3">
      <Skeleton height="6rem" />
      <SkeletonLines count={5} />
    </div>
  );
}
