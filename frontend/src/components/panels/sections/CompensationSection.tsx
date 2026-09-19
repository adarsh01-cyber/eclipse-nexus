"use client";

import * as React from "react";
import { Banknote } from "lucide-react";
import type { Award, Payment } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";
import { ProgressBar } from "@/components/ui/ProgressBar";

interface CompensationSectionProps {
  awards: Award[];
  payments: Payment[];
  loading: boolean;
}

const fmtINR = (n: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(n);

export function CompensationSection({
  awards,
  payments,
  loading,
}: CompensationSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Compensation</CardTitle>
      </CardHeader>
      <CardContent>
        {loading ? (
          <SkeletonLines count={3} />
        ) : awards.length === 0 ? (
          <EmptyState
            title="No awards"
            description="No acquisition awards issued for this parcel yet."
            icon={<Banknote className="h-4 w-4" />}
          />
        ) : (
          <div className="space-y-3">
            {awards.map((a) => {
              const awardPayments = payments.filter((p) => p.award_id === a.id);
              const totalPaid = awardPayments.reduce(
                (sum, p) => sum + p.amount,
                0,
              );
              const ratio = a.award_amount > 0 ? totalPaid / a.award_amount : 0;
              return (
                <div
                  key={a.id}
                  className="rounded-md border border-slate-100 bg-slate-50/50 p-2.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-slate-900">
                        {a.award_number}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        Awarded: {fmtINR(a.award_amount)}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        Date: {new Date(a.award_date).toLocaleDateString()}
                      </div>
                    </div>
                    <Badge variant="info">{a.status}</Badge>
                  </div>

                  <div className="mt-2">
                    <ProgressBar value={ratio} tone="emerald" />
                    <div className="mt-1 flex justify-between text-[10px] text-slate-500">
                      <span>
                        Paid:{" "}
                        <span className="font-medium text-slate-700">
                          {fmtINR(totalPaid)}
                        </span>
                      </span>
                      <span>{Math.round(ratio * 100)}%</span>
                    </div>
                  </div>

                  {awardPayments.length > 0 ? (
                    <ul className="mt-2 space-y-1">
                      {awardPayments.map((p) => (
                        <li
                          key={p.id}
                          className="flex items-center justify-between rounded-sm bg-white px-2 py-1 text-[11px]"
                        >
                          <span className="truncate text-slate-700">
                            {p.payment_ref}
                          </span>
                          <span className="ml-2 font-medium tabular-nums text-slate-700">
                            {fmtINR(p.amount)}
                          </span>
                          <Badge
                            variant={
                              p.status === "completed" ? "success" : "warning"
                            }
                            className="ml-2"
                          >
                            {p.status}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
