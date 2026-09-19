"use client";

import * as React from "react";
import { Badge } from "@/components/ui/Badge";
import { riskLevelFromScore, type RiskLevel } from "@/types/api";

interface RiskBadgeProps {
  score: number | null | undefined;
  className?: string;
}

const LEVEL_VARIANT: Record<
  Exclude<RiskLevel, "unknown">,
  "low" | "medium" | "high" | "critical"
> = {
  low: "low",
  medium: "medium",
  high: "high",
  critical: "critical",
};

const LEVEL_LABEL: Record<RiskLevel, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
  critical: "Critical",
  unknown: "Unknown",
};

/**
 * RiskBadge — renders a coloured pill based on a numeric risk score.
 * Uses the same thresholds as the map (0-29/30-59/60-84/85-100).
 */
export function RiskBadge({ score, className }: RiskBadgeProps) {
  if (score == null) {
    return <Badge variant="neutral" className={className}>Unknown</Badge>;
  }
  const level = riskLevelFromScore(score);
  if (level === "unknown") {
    return <Badge variant="neutral" className={className}>Unknown</Badge>;
  }
  return (
    <Badge variant={LEVEL_VARIANT[level]} className={className}>
      {LEVEL_LABEL[level]} ({score})
    </Badge>
  );
}
