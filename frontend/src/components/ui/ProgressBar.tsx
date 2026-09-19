import * as React from "react";
import { cn } from "@/components/ui/cn";

interface ProgressBarProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Fraction complete, 0..1. Values outside this range are clamped. */
  value: number;
  /** Optional accessible label. */
  label?: string;
  /** Bar color variant — defaults to slate. */
  tone?: "slate" | "emerald" | "amber" | "orange" | "red" | "sky";
}

const TONES: Record<NonNullable<ProgressBarProps["tone"]>, string> = {
  slate: "bg-slate-700",
  emerald: "bg-emerald-500",
  amber: "bg-amber-500",
  orange: "bg-orange-500",
  red: "bg-red-500",
  sky: "bg-sky-500",
};

/**
 * ProgressBar — simple, accessible 1px-bordered bar.
 * No animation — the bar snaps to its value to honor "no unnecessary
 * animations".
 */
export function ProgressBar({
  value,
  label,
  tone = "slate",
  className,
  ...props
}: ProgressBarProps) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div
      className={cn(
        "h-2 w-full overflow-hidden rounded-sm border border-slate-200 bg-slate-100",
        className,
      )}
      role="progressbar"
      aria-valuenow={Math.round(pct)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
      {...props}
    >
      <div
        className={cn("h-full transition-[width] duration-150", TONES[tone])}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}
