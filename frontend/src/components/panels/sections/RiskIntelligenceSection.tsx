"use client";

import * as React from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { useRiskLatest, useAssessRisk } from "@/hooks/useRisk";
import type { RiskAssessmentSnapshot } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { RiskBadge } from "@/components/data/RiskBadge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";
import { RiskBreakdown } from "@/components/panels/sections/RiskBreakdown";
import { RiskConfidence } from "@/components/panels/sections/RiskConfidence";

interface RiskIntelligenceSectionProps {
  parcelId: string;
  /** Called after a successful assessment so the parent can refresh parcel data. */
  onAssessed?: () => void;
}

/**
 * RiskIntelligenceSection — the full risk intelligence panel for a parcel.
 *
 * Shows:
 *   1. Overall risk score + level + confidence + timestamp
 *   2. "Run Risk Assessment" button (POST /risk/assess)
 *   3. RiskBreakdown (9 dimensions with expandable findings)
 *   4. RiskConfidence (data completeness indicator)
 *
 * Uses GET /risk/latest for read-only display on load. Does NOT
 * automatically create a new assessment — the user must click the button.
 * After a successful assessment, calls `onAssessed` so the parent can
 * refresh parcel data (which syncs the map's risk_score coloring).
 */
export function RiskIntelligenceSection({ parcelId, onAssessed }: RiskIntelligenceSectionProps) {
  const { data: latest, loading, error, refetch } = useRiskLatest(parcelId);
  const { assess, loading: assessing, error: assessError } = useAssessRisk();

  const handleAssess = React.useCallback(async () => {
    const result = await assess(parcelId);
    if (result) {
      refetch();
      onAssessed?.();
    }
  }, [assess, parcelId, refetch, onAssessed]);

  if (loading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Risk intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <SkeletonLines count={3} />
        </CardContent>
      </Card>
    );
  }

  // 404 = no assessment exists yet
  const noAssessment =
    error != null && error.status === 404;

  if (noAssessment) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Risk intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <EmptyState
            title="No risk assessment available"
            description="Run a deterministic risk assessment to evaluate this parcel across 9 risk dimensions."
            icon={<ShieldAlert className="h-5 w-5" />}
            action={
              <Button
                size="sm"
                variant="primary"
                onClick={handleAssess}
                disabled={assessing}
              >
                <RefreshCw className={"h-3 w-3 " + (assessing ? "animate-spin" : "")} />
                {assessing ? "Assessing…" : "Run Risk Assessment"}
              </Button>
            }
          />
          {assessError ? (
            <div className="mt-2">
              <ErrorState title="Assessment failed" error={assessError} />
            </div>
          ) : null}
        </CardContent>
      </Card>
    );
  }

  if (error && !noAssessment) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Risk intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <ErrorState
            title="Cannot load risk assessment"
            error={error}
            onRetry={refetch}
          />
        </CardContent>
      </Card>
    );
  }

  if (!latest) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Risk intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <Skeleton height="3rem" />
        </CardContent>
      </Card>
    );
  }

  return (
    <>
      {/* Overall risk summary */}
      <Card>
        <CardHeader>
          <CardTitle>Risk intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-2xl font-bold tabular-nums text-slate-900">
                  {latest.overall_score}
                </span>
                <span className="text-xs text-slate-400">/ 100</span>
                <RiskBadge score={latest.overall_score} />
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                Assessed:{" "}
                {latest.assessed_at
                  ? new Date(latest.assessed_at).toLocaleString()
                  : "—"}
              </div>
              <div className="text-[10px] text-slate-400">
                Assessment ID: {latest.risk_assessment_id}
              </div>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={handleAssess}
              disabled={assessing}
            >
              <RefreshCw className={"h-3 w-3 " + (assessing ? "animate-spin" : "")} />
              {assessing ? "Assessing…" : "Re-assess"}
            </Button>
          </div>
          {assessError ? (
            <div className="mt-2">
              <ErrorState title="Assessment failed" error={assessError} />
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Confidence indicator */}
      <RiskConfidence confidence={latest.confidence} />

      {/* Dimension breakdown */}
      <RiskBreakdown dimensions={latest.dimensions} />
    </>
  );
}
