import * as React from "react";
import { cn } from "@/components/ui/cn";

interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Width in CSS units (px, %, rem). Defaults to 100%. */
  width?: string | number;
  /** Height in CSS units. Defaults to 1rem. */
  height?: string | number;
}

/**
 * Skeleton — subtle loading placeholder.
 * Uses tailwindcss-animate's animate-in fade-in (150ms) per the architecture.
 */
export function Skeleton({
  width = "100%",
  height = "1rem",
  className,
  style,
  ...props
}: SkeletonProps) {
  return (
    <div
      className={cn(
        "animate-in fade-in rounded-sm bg-slate-200/80",
        className,
      )}
      style={{
        width,
        height,
        ...style,
      }}
      aria-hidden
      {...props}
    />
  );
}

/** Skeleton block of N lines for paragraph-shaped loading states. */
export function SkeletonLines({ count = 3 }: { count?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: count }).map((_, i) => (
        <Skeleton key={i} height="0.75rem" />
      ))}
    </div>
  );
}
