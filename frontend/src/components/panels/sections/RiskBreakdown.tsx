"use client";

import * as React from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { DimensionResult, RiskFinding } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Badge } from "@/components/ui/Badge";
import { cn } from "@/components/ui/cn";

interface RiskBreakdownProps {
  dimensions: Record<string, DimensionResult>;
}

const DIMENSION_LABELS: Record<string, string> = {
  ownership: "Ownership",
  litigation: "Litigation",
  encumbrance: "Encumbrance",
  mutation: "Mutation / Title Chain",
  compensation: "Compensation",
  payment: "Payment",
  document: "Document / Verification",
  geospatial: "Geospatial",
  procedural: "Procedural / Action",
};

const SEVERITY_VARIANT: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical"
> = {
  info: "neutral",
  low: "low",
  medium: "medium",
  high: "high",
  critical: "critical",
};

/**
 * RiskBreakdown — displays all 9 risk dimensions with expandable findings.
 *
 * For each dimension:
 *   - name, score, weight, contribution, confidence
 *   - expandable list of findings (rule_id, severity, points, description, evidence)
 */
export function RiskBreakdown({ dimensions }: RiskBreakdownProps) {
  const dimensionKeys = Object.keys(dimensions).sort();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Risk breakdown — 9 dimensions</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-2">
          {dimensionKeys.map((key) => {
            const dim = dimensions[key];
            if (!dim) return null;
            return (
              <DimensionRow
                key={key}
                dimKey={key}
                dim={dim}
              />
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function DimensionRow({
  dimKey,
  dim,
}: {
  dimKey: string;
  dim: DimensionResult;
}) {
  const [expanded, setExpanded] = React.useState(false);
  const label = DIMENSION_LABELS[dimKey] ?? dimKey;
  const hasFindings = dim.findings.length > 0;
  const tone =
    dim.score >= 85
      ? "red"
      : dim.score >= 60
        ? "orange"
        : dim.score >= 30
          ? "amber"
          : "emerald";

  return (
    <div className="rounded-md border border-slate-100 bg-slate-50/50">
      <button
        type="button"
        onClick={() => hasFindings && setExpanded(!expanded)}
        className={cn(
          "flex w-full items-center gap-2 px-2.5 py-1.5 text-left",
          hasFindings && "hover:bg-slate-100 cursor-pointer",
        )}
        aria-expanded={expanded}
        aria-label={`${label} dimension — ${dim.score}/100`}
      >
        {hasFindings ? (
          expanded ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" />
          ) : (
            <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" />
          )
        ) : (
          <span className="w-3 shrink-0" />
        )}
        <span className="w-28 shrink-0 truncate text-xs font-medium text-slate-700">
          {label}
        </span>
        <div className="flex-1">
          <ProgressBar value={dim.score / 100} tone={tone} />
        </div>
        <span className="w-8 shrink-0 text-right text-xs font-semibold tabular-nums text-slate-800">
          {dim.score}
        </span>
        {hasFindings ? (
          <span className="w-6 shrink-0 text-right text-[10px] text-slate-400">
            {dim.findings.length}
          </span>
        ) : (
          <span className="w-6 shrink-0 text-[10px] text-emerald-500">✓</span>
        )}
      </button>
      {expanded && hasFindings ? (
        <div className="border-t border-slate-100 px-2.5 py-1.5">
          <div className="mb-1 flex items-center gap-3 text-[10px] text-slate-400">
            <span>
              Weight: {(dim.weight * 100).toFixed(0)}%
            </span>
            <span>
              Contribution: {dim.contribution.toFixed(1)}
            </span>
            <span>
              Confidence: {(dim.confidence * 100).toFixed(0)}%
            </span>
          </div>
          <ul className="space-y-1">
            {dim.findings.map((f, i) => (
              <FindingRow key={`${f.rule_id}-${i}`} finding={f} />
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function FindingRow({ finding }: { finding: RiskFinding }) {
  return (
    <li className="rounded-sm bg-white px-2 py-1">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="text-[10px] font-mono text-slate-400">
              {finding.rule_id}
            </span>
            <Badge variant={SEVERITY_VARIANT[finding.severity] ?? "neutral"}>
              {finding.severity}
            </Badge>
            <span
              className={cn(
                "text-[10px] font-medium tabular-nums",
                finding.points > 0
                  ? "text-red-600"
                  : "text-emerald-600",
              )}
            >
              {finding.points > 0 ? `+${finding.points}` : finding.points} pts
            </span>
          </div>
          <p className="mt-0.5 text-[11px] text-slate-600">
            {finding.description}
          </p>
          {finding.missing_data.length > 0 ? (
            <p className="mt-0.5 text-[10px] text-amber-600">
              Missing: {finding.missing_data.join(", ")}
            </p>
          ) : null}
        </div>
      </div>
    </li>
  );
}
