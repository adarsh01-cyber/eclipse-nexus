"use client";

import * as React from "react";
import { ClipboardList } from "lucide-react";
import type { OfficerAction } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface ActionsSectionProps {
  actions: OfficerAction[];
  loading: boolean;
}

const ACTION_TYPE_VARIANT: Record<
  string,
  "neutral" | "info" | "warning" | "success"
> = {
  inspection: "info",
  notice: "warning",
  decision: "neutral",
  forward: "neutral",
};

export function ActionsSection({ actions, loading }: ActionsSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Officer actions</CardTitle>
      </CardHeader>
      <CardContent>
        {loading ? (
          <SkeletonLines count={3} />
        ) : actions.length === 0 ? (
          <EmptyState
            title="No actions recorded"
            description="No officer actions have been logged for this parcel."
            icon={<ClipboardList className="h-4 w-4" />}
          />
        ) : (
          <ol className="relative space-y-2 border-l border-slate-200 pl-3">
            {actions.map((a) => (
              <li key={a.id} className="relative">
                <span
                  className="absolute -left-[1.15rem] top-1 h-2 w-2 rounded-full bg-slate-400"
                  aria-hidden
                />
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-900">
                      {a.officer_name}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {a.officer_designation ?? "—"}
                    </div>
                    {a.action_date ? (
                      <div className="mt-0.5 text-[10px] text-slate-400">
                        {new Date(a.action_date).toLocaleString()}
                      </div>
                    ) : null}
                  </div>
                  <Badge variant={ACTION_TYPE_VARIANT[a.action_type] ?? "neutral"}>
                    {a.action_type}
                  </Badge>
                </div>
                {a.action_details ? (
                  <p className="mt-1 text-[11px] text-slate-600">
                    {a.action_details}
                  </p>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
