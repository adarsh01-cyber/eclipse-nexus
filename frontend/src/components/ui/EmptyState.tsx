import * as React from "react";
import { cn } from "@/components/ui/cn";

interface EmptyStateProps extends React.HTMLAttributes<HTMLDivElement> {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  action?: React.ReactNode;
}

/**
 * EmptyState — placeholder shown when a query resolves to no rows.
 * Real-data principle: never fake rows; show this instead.
 */
export function EmptyState({
  title,
  description,
  icon,
  action,
  className,
  ...props
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-md border border-dashed border-slate-200 bg-slate-50/50 px-4 py-6 text-center",
        className,
      )}
      {...props}
    >
      {icon ? <div className="mb-2 text-slate-400">{icon}</div> : null}
      <div className="text-sm font-medium text-slate-700">{title}</div>
      {description ? (
        <p className="mt-1 max-w-xs text-xs text-slate-500">{description}</p>
      ) : null}
      {action ? <div className="mt-3">{action}</div> : null}
    </div>
  );
}
