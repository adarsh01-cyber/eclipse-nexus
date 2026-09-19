"use client";

import * as React from "react";
import type { Parcel } from "@/types/api";
import { RiskBadge } from "@/components/data/RiskBadge";
import { cn } from "@/components/ui/cn";

interface ParcelHeaderProps {
  parcel: Parcel;
}

/**
 * ParcelHeader — identity block at the top of the detail panel.
 */
export function ParcelHeader({ parcel }: ParcelHeaderProps) {
  const p = parcel;
  return (
    <div className="rounded-md border border-slate-200 bg-white p-3">
      <div className="flex items-start justify-between">
        <div className="min-w-0">
          <div className="text-base font-semibold text-slate-900">
            {p.parcel_id}
          </div>
          <div className="mt-0.5 text-xs text-slate-500">
            {p.owner_name ?? "Owner unknown"}
          </div>
        </div>
        <RiskBadge score={p.risk_score} />
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
        <Row label="Area">
          {p.area_ha != null ? `${p.area_ha.toFixed(2)} ha` : "N/A"}
        </Row>
        <Row label="Project ID">{p.project_id ?? "—"}</Row>
        <Row label="Encumbrance">{p.encumbrance ?? "None"}</Row>
        <Row label="Litigation">{p.litigation ?? "None"}</Row>
        <Row label="Award amount">
          {p.award_amount != null ? fmtINR(p.award_amount) : "N/A"}
        </Row>
        <Row label="Paid amount">
          {p.paid_amount != null ? fmtINR(p.paid_amount) : "N/A"}
        </Row>
      </dl>

      {p.ai_explanation ? (
        <div className="mt-3 rounded-sm bg-slate-50 p-2 text-xs text-slate-600">
          <div className="mb-0.5 text-[10px] uppercase tracking-wide text-slate-400">
            Explanation
          </div>
          {p.ai_explanation}
        </div>
      ) : null}

      {p.statutory_recommendation ? (
        <div
          className={cn(
            "mt-2 rounded-sm border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800",
          )}
        >
          <div className="mb-0.5 text-[10px] uppercase tracking-wide text-amber-600">
            Statutory recommendation
          </div>
          {p.statutory_recommendation}
        </div>
      ) : null}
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

const fmtINR = (n: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(n);
