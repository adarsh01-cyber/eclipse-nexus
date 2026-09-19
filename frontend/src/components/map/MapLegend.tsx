"use client";

import * as React from "react";

interface MapLegendProps {
  className?: string;
}

interface LegendRow {
  label: string;
  color: string;
}

const ROWS: LegendRow[] = [
  { label: "Low (0–29)", color: "#10b981" },
  { label: "Medium (30–59)", color: "#f59e0b" },
  { label: "High (60–84)", color: "#f97316" },
  { label: "Critical (85–100)", color: "#ef4444" },
];

/**
 * MapLegend — small floating legend overlay in the bottom-left of the map.
 */
export function MapLegend({ className }: MapLegendProps) {
  return (
    <div
      className={
        "absolute bottom-3 left-3 z-10 rounded-md border border-slate-200 bg-white/95 px-2.5 py-2 text-xs shadow-sm " +
        (className ?? "")
      }
    >
      <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
        Risk
      </div>
      <div className="space-y-1">
        {ROWS.map((row) => (
          <div key={row.label} className="flex items-center gap-2">
            <span
              className="inline-block h-2.5 w-2.5 rounded-sm"
              style={{ backgroundColor: row.color }}
              aria-hidden
            />
            <span className="text-slate-700">{row.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
