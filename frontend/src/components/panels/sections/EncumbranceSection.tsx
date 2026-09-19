"use client";

import * as React from "react";
import { FileWarning } from "lucide-react";
import type { Encumbrance } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface EncumbranceSectionProps {
  encumbrances: Encumbrance[];
  loading: boolean;
}

const STATUS_VARIANT: Record<string, "neutral" | "warning" | "success"> = {
  active: "warning",
  released: "success",
};

const fmtINR = (n: number | null) =>
  n == null
    ? null
    : new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 0,
      }).format(n);

export function EncumbranceSection({
  encumbrances,
  loading,
}: EncumbranceSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Encumbrances</CardTitle>
      </CardHeader>
      <CardContent>
        {loading ? (
          <SkeletonLines count={2} />
        ) : encumbrances.length === 0 ? (
          <EmptyState
            title="No encumbrances"
            description="No charges (mortgage, lien, easement) recorded."
            icon={<FileWarning className="h-4 w-4" />}
          />
        ) : (
          <ul className="space-y-2">
            {encumbrances.map((e) => (
              <li
                key={e.id}
                className="rounded-md border border-slate-100 bg-slate-50/50 px-2.5 py-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-900">
                      {e.encumbrance_type}
                    </div>
                    {e.description ? (
                      <div className="mt-0.5 text-[11px] text-slate-600">
                        {e.description}
                      </div>
                    ) : null}
                    {fmtINR(e.amount) ? (
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        Amount: {fmtINR(e.amount)}
                      </div>
                    ) : null}
                  </div>
                  <Badge variant={STATUS_VARIANT[e.status] ?? "neutral"}>
                    {e.status}
                  </Badge>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
