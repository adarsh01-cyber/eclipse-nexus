"use client";

import * as React from "react";
import { ShieldCheck } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { ProgressBar } from "@/components/ui/ProgressBar";

interface RiskConfidenceProps {
  confidence: number; // 0.0 - 1.0
}

/**
 * RiskConfidence — displays the data-completeness confidence indicator.
 *
 * IMPORTANT: Confidence is NOT risk. A parcel can have high confidence
 * (all data present) and still be low risk. Conversely, low confidence
 * (missing data) does NOT mean high risk — it means we're less certain
 * about the risk score.
 */
export function RiskConfidence({ confidence }: RiskConfidenceProps) {
  const pct = Math.round(confidence * 100);
  const tone =
    confidence >= 0.8 ? "emerald" : confidence >= 0.5 ? "amber" : "red";
  const label =
    confidence >= 0.8
      ? "High data completeness"
      : confidence >= 0.5
        ? "Partial data — some findings have missing inputs"
        : "Low data completeness — risk score may be unreliable";

  return (
    <Card>
      <CardHeader>
        <CardTitle>Confidence</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-2">
          <ShieldCheck
            className={
              "h-4 w-4 " +
              (confidence >= 0.8
                ? "text-emerald-500"
                : confidence >= 0.5
                  ? "text-amber-500"
                  : "text-red-500")
            }
          />
          <div className="flex-1">
            <ProgressBar value={confidence} tone={tone} />
          </div>
          <span className="w-8 text-right text-xs font-medium tabular-nums text-slate-700">
            {pct}%
          </span>
        </div>
        <p className="mt-1.5 text-[11px] text-slate-500">{label}</p>
        <p className="mt-1 text-[10px] text-slate-400">
          Confidence measures data completeness, not risk level. Low
          confidence means some risk inputs were unavailable.
        </p>
      </CardContent>
    </Card>
  );
}
