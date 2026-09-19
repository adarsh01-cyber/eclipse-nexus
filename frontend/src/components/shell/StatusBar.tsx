"use client";

import * as React from "react";
import { cn } from "@/components/ui/cn";

interface StatusBarProps {
  children: React.ReactNode;
}

/**
 * StatusBar — 32px bottom strip with live counts / server status.
 * Contents are composed by the parent.
 */
export function StatusBar({ children }: StatusBarProps) {
  return (
    <div
      className={cn(
        "flex h-full w-full items-center justify-between gap-4 px-3",
        "text-xs text-slate-600",
      )}
    >
      {children}
    </div>
  );
}

interface StatusItemProps extends React.HTMLAttributes<HTMLDivElement> {
  label: string;
  value: React.ReactNode;
  tone?: "neutral" | "ok" | "warn" | "danger";
}

export function StatusItem({
  label,
  value,
  tone = "neutral",
  className,
  ...props
}: StatusItemProps) {
  const toneClass = {
    neutral: "text-slate-700",
    ok: "text-emerald-700",
    warn: "text-amber-700",
    danger: "text-red-700",
  }[tone];
  return (
    <div className={cn("flex items-center gap-1.5", className)} {...props}>
      <span className="text-slate-400">{label}:</span>
      <span className={cn("font-medium tabular-nums", toneClass)}>{value}</span>
    </div>
  );
}
