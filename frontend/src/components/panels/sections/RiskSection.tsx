"use client";

import * as React from "react";
import { ShieldAlert } from "lucide-react";
import type { RiskAssessment } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { RiskBadge } from "@/components/data/RiskBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface RiskSectionProps {
  risk: RiskAssessment[];
  loading: boolean;
}

export function RiskSection({ risk, loading }: RiskSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Risk assessments</CardTitle>
      </CardHeader>
      <CardContent>
        {loading ? (
          <SkeletonLines count={2} />
        ) : risk.length === 0 ? (
          <EmptyState
            title="No risk assessments"
            description="No risk snapshots have been recorded for this parcel."
            icon={<ShieldAlert className="h-4 w-4" />}
          />
        ) : (
          <ul className="space-y-2">
            {risk.map((r) => (
              <li
                key={r.id}
                className="rounded-md border border-slate-100 bg-slate-50/50 px-2.5 py-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-700">
                      Score: {r.risk_score}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {r.risk_level ?? "—"}
                    </div>
                    {r.assessed_at ? (
                      <div className="mt-0.5 text-[10px] text-slate-400">
                        {new Date(r.assessed_at).toLocaleString()}
                      </div>
                    ) : null}
                  </div>
                  <RiskBadge score={r.risk_score} />
                </div>
                {r.explanation ? (
                  <p className="mt-1 text-[11px] text-slate-600">
                    {r.explanation}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
