import * as React from "react";
import { cn } from "@/components/ui/cn";

interface StatProps extends React.HTMLAttributes<HTMLDivElement> {
  label: string;
  value: React.ReactNode;
  /** Optional small caption rendered under the value. */
  hint?: React.ReactNode;
}

/**
 * Stat — a single KPI tile with a label, large value, and optional hint.
 * Used in the Overview panel.
 */
export function Stat({ label, value, hint, className, ...props }: StatProps) {
  return (
    <div
      className={cn(
        "rounded-md border border-slate-200 bg-white px-3 py-2.5",
        className,
      )}
      {...props}
    >
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">
        {label}
      </div>
      <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
        {value}
      </div>
      {hint ? (
        <div className="mt-0.5 text-xs text-slate-500">{hint}</div>
      ) : null}
    </div>
  );
}
