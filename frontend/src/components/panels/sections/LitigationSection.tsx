"use client";

import * as React from "react";
import { Gavel } from "lucide-react";
import type { LitigationCase } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface LitigationSectionProps {
  litigation: LitigationCase[];
  loading: boolean;
}

const STATUS_VARIANT: Record<
  string,
  "neutral" | "info" | "warning" | "danger" | "success"
> = {
  pending: "warning",
  disposed: "success",
  withdrawn: "neutral",
  dismissed: "success",
  active: "warning",
};

export function LitigationSection({ litigation, loading }: LitigationSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Litigation</CardTitle>
      </CardHeader>
      <CardContent>
        {loading ? (
          <SkeletonLines count={2} />
        ) : litigation.length === 0 ? (
          <EmptyState
            title="No litigation"
            description="No court cases are recorded against this parcel."
            icon={<Gavel className="h-4 w-4" />}
          />
        ) : (
          <ul className="space-y-2">
            {litigation.map((c) => (
              <li
                key={c.id}
                className="rounded-md border border-slate-100 bg-slate-50/50 px-2.5 py-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-900">
                      {c.case_number}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {c.court_name ?? "Court unknown"}
                    </div>
                    {c.filed_date ? (
                      <div className="mt-0.5 text-[10px] text-slate-400">
                        Filed: {new Date(c.filed_date).toLocaleDateString()}
                      </div>
                    ) : null}
                  </div>
                  <Badge variant={STATUS_VARIANT[c.status] ?? "neutral"}>
                    {c.status}
                  </Badge>
                </div>
                {c.summary ? (
                  <p className="mt-1 text-[11px] text-slate-600">{c.summary}</p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
