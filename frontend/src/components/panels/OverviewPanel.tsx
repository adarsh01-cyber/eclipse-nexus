"use client";

import * as React from "react";
import { LayoutGrid } from "lucide-react";
import { useApi } from "@/hooks/useApi";
import { useUI } from "@/components/store/UIContext";
import { useRiskSummary } from "@/hooks/useRisk";
import type { Alert, Project } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Stat } from "@/components/ui/Stat";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";

/**
 * OverviewPanel — the default view when no parcel is selected.
 *
 * Layer 3: all aggregates now come from `GET /api/v1/parcels/stats`
 * (server-side SQL/PostGIS aggregation) rather than client-side loops
 * over the parcels array. The viewport-scoped stats are pushed into
 * `UIContext.viewportStats` by the shell; this panel reads them from
 * there.
 *
 * Projects + unack alerts are still fetched globally (they don't depend
 * on the viewport).
 */
export function OverviewPanel({
  onSelectView,
}: {
  onSelectView?: (v: "risk" | "alerts" | "parcels") => void;
}) {
  const ui = useUI();

  // Global fetches (not viewport-scoped).
  const projectsApi = useApi<Project[]>("/projects/", { limit: 1000 });
  const alertsApi = useApi<Alert[]>("/alerts/", {
    acknowledged: false,
    limit: 1000,
  });

  // Layer 4 — risk summary (viewport-scoped).
  const riskSummaryApi = useRiskSummary(ui.mapBbox, ui.selectedProjectId);

  // Server-computed stats (viewport-scoped).
  const stats = ui.viewportStats;
  const statsLoading = ui.statsLoading;
  const viewportError = ui.viewportError;

  const totalProjects = projectsApi.data?.length ?? null;
  const unackAlerts = alertsApi.data?.length ?? null;
  const totalParcels = stats?.total_parcels ?? null;

  // Acquisition progress — uses denormalized award_amount / paid_amount
  // sums from the server. We approximate the ratio from the area-based
  // stats the server provides (paid_area_ha / acquisition_area_ha).
  const acquisitionRatio = React.useMemo(() => {
    if (!stats || !stats.acquisition_area_ha || !stats.paid_area_ha) return 0;
    if (stats.acquisition_area_ha === 0) return 0;
    return stats.paid_area_ha / stats.acquisition_area_ha;
  }, [stats]);

  const loading = statsLoading && !stats;

  if (loading) {
    return <OverviewSkeleton />;
  }

  if (viewportError && !stats) {
    return (
      <ErrorState
        title="Cannot load overview"
        error={viewportError}
      />
    );
  }

  const fmtINR = (n: number) =>
    new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    }).format(n);

  const fmtHa = (n: number | null | undefined) =>
    n == null ? "N/A" : `${n.toFixed(2)} ha`;

  return (
    <div className="space-y-3 px-3 py-3">
      {/* Viewport indicator */}
      <div className="rounded-md border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-500">
        {stats?.bbox ? (
          <span>
            Showing stats for current map area
            {stats.project_id != null ? ` · project #${stats.project_id}` : ""}
          </span>
        ) : (
          <span>Stats will appear once the map reports its viewport.</span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Stat
          label="Projects"
          value={totalProjects ?? "N/A"}
          hint={totalProjects == null ? "no data" : undefined}
        />
        <Stat
          label="Parcels in view"
          value={totalParcels ?? "N/A"}
          hint={totalParcels == null ? "no data" : undefined}
        />
        <Stat
          label="Unack. alerts"
          value={unackAlerts ?? "N/A"}
          hint={
            unackAlerts != null && unackAlerts > 0
              ? "requires attention"
              : undefined
          }
        />
        <Stat
          label="Risk: Critical"
          value={stats?.risk_buckets?.critical?.count ?? 0}
          hint={
            (stats?.risk_buckets?.critical?.count ?? 0) > 0
              ? `${stats?.risk_buckets?.critical?.count} parcels`
              : "none"
          }
        />
      </div>

      {/* Area stats from server */}
      <Card>
        <CardHeader>
          <CardTitle>Area statistics</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
            <Row label="Total area">{fmtHa(stats?.total_area_ha)}</Row>
            <Row label="Acquisition area">
              {fmtHa(stats?.acquisition_area_ha)}
            </Row>
            <Row label="Paid area">{fmtHa(stats?.paid_area_ha)}</Row>
            <Row label="Disbursed %">
              {Math.round(acquisitionRatio * 100)}%
            </Row>
          </div>
        </CardContent>
      </Card>

      {/* Acquisition progress */}
      <Card>
        <CardHeader>
          <CardTitle>Acquisition progress</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            <ProgressBar value={acquisitionRatio} tone="emerald" />
            <div className="flex justify-between text-xs text-slate-500">
              <span>
                Paid area:{" "}
                <span className="font-medium text-slate-700">
                  {fmtHa(stats?.paid_area_ha)}
                </span>
              </span>
              <span>
                Acquired:{" "}
                <span className="font-medium text-slate-700">
                  {fmtHa(stats?.acquisition_area_ha)}
                </span>
              </span>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Risk distribution (server-side buckets) */}
      <Card>
        <CardHeader>
          <CardTitle>Risk distribution</CardTitle>
        </CardHeader>
        <CardContent>
          {totalParcels === 0 || totalParcels == null ? (
            <EmptyState
              title="No parcels in viewport"
              description="Pan or zoom to a region with parcels."
              icon={<LayoutGrid className="h-5 w-5" />}
            />
          ) : (
            <div className="space-y-2">
              <RiskRow
                label="Low"
                count={stats?.risk_buckets?.low?.count ?? 0}
                total={totalParcels}
                color="bg-emerald-500"
              />
              <RiskRow
                label="Medium"
                count={stats?.risk_buckets?.medium?.count ?? 0}
                total={totalParcels}
                color="bg-amber-500"
              />
              <RiskRow
                label="High"
                count={stats?.risk_buckets?.high?.count ?? 0}
                total={totalParcels}
                color="bg-orange-500"
              />
              <RiskRow
                label="Critical"
                count={stats?.risk_buckets?.critical?.count ?? 0}
                total={totalParcels}
                color="bg-red-500"
              />
            </div>
          )}
        </CardContent>
      </Card>

      {/* Layer 4 — Risk assessment summary (viewport-scoped) */}
      <Card>
        <CardHeader>
          <CardTitle>Risk assessment summary</CardTitle>
        </CardHeader>
        <CardContent>
          {riskSummaryApi.loading && !riskSummaryApi.data ? (
            <SkeletonLines count={2} />
          ) : riskSummaryApi.error && !riskSummaryApi.data ? (
            <EmptyState
              title="Cannot load risk summary"
              description={riskSummaryApi.error.message}
            />
          ) : !riskSummaryApi.data || riskSummaryApi.data.total_assessed === 0 ? (
            <EmptyState
              title="No assessments"
              description="Run risk assessments on parcels to see aggregated summary."
            />
          ) : (
            <div className="space-y-2">
              <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
                <div>
                  <dt className="text-[10px] uppercase tracking-wide text-slate-400">Total parcels</dt>
                  <dd className="font-medium tabular-nums text-slate-700">
                    {riskSummaryApi.data.total_parcels}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wide text-slate-400">Assessed</dt>
                  <dd className="font-medium tabular-nums text-slate-700">
                    {riskSummaryApi.data.total_assessed}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wide text-slate-400">Unassessed</dt>
                  <dd className="font-medium tabular-nums text-slate-500">
                    {riskSummaryApi.data.unassessed_parcels}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10px] uppercase tracking-wide text-slate-400">Active alerts</dt>
                  <dd className="font-medium tabular-nums text-amber-700">
                    {riskSummaryApi.data.active_alerts}
                  </dd>
                </div>
              </div>
              <div className="grid grid-cols-4 gap-1 text-xs">
                <div className="rounded-sm bg-emerald-50 px-1.5 py-1 text-center">
                  <div className="text-[10px] uppercase text-emerald-600">Low</div>
                  <div className="font-semibold tabular-nums text-emerald-700">
                    {riskSummaryApi.data.low}
                  </div>
                </div>
                <div className="rounded-sm bg-amber-50 px-1.5 py-1 text-center">
                  <div className="text-[10px] uppercase text-amber-600">Medium</div>
                  <div className="font-semibold tabular-nums text-amber-700">
                    {riskSummaryApi.data.medium}
                  </div>
                </div>
                <div className="rounded-sm bg-orange-50 px-1.5 py-1 text-center">
                  <div className="text-[10px] uppercase text-orange-600">High</div>
                  <div className="font-semibold tabular-nums text-orange-700">
                    {riskSummaryApi.data.high}
                  </div>
                </div>
                <div className="rounded-sm bg-red-50 px-1.5 py-1 text-center">
                  <div className="text-[10px] uppercase text-red-600">Critical</div>
                  <div className="font-semibold tabular-nums text-red-700">
                    {riskSummaryApi.data.critical}
                  </div>
                </div>
              </div>
              {riskSummaryApi.data.summary ? (
                <p className="text-[11px] leading-relaxed text-slate-600">
                  {riskSummaryApi.data.summary}
                </p>
              ) : null}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Projects */}
      <Card>
        <CardHeader>
          <CardTitle>Projects</CardTitle>
        </CardHeader>
        <CardContent>
          {!projectsApi.data || projectsApi.data.length === 0 ? (
            <EmptyState
              title="No projects"
              description="No acquisition projects have been registered."
              icon={<LayoutGrid className="h-5 w-5" />}
            />
          ) : (
            <div className="space-y-2">
              {projectsApi.data.map((proj) => (
                <div
                  key={proj.id}
                  className="rounded-md border border-slate-100 bg-slate-50/50 px-2.5 py-1.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="truncate text-xs font-medium text-slate-900">
                      {proj.name}
                    </span>
                    <span className="text-[10px] uppercase text-slate-500">
                      {proj.status}
                    </span>
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    Code: {proj.code}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-[10px] uppercase tracking-wide text-slate-400">
        {label}
      </dt>
      <dd className="text-slate-700">{children}</dd>
    </div>
  );
}

function RiskRow({
  label,
  count,
  total,
  color,
}: {
  label: string;
  count: number;
  total: number;
  color: string;
}) {
  const ratio = total > 0 ? count / total : 0;
  return (
    <div className="flex items-center gap-2">
      <span className="w-16 text-xs text-slate-600">{label}</span>
      <div className="flex-1">
        <ProgressBar value={ratio} tone="slate" />
      </div>
      <span className="w-8 text-right text-xs font-medium tabular-nums text-slate-700">
        {count}
      </span>
      <span className={"h-2.5 w-2.5 rounded-sm " + color} aria-hidden />
    </div>
  );
}

function OverviewSkeleton() {
  return (
    <div className="space-y-3 px-3 py-3">
      <div className="grid grid-cols-2 gap-2">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} height="4rem" />
        ))}
      </div>
      <Skeleton height="5rem" />
      <SkeletonLines count={3} />
      <Skeleton height="6rem" />
    </div>
  );
}
