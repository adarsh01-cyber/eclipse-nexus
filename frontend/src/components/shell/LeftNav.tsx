"use client";

import * as React from "react";
import { LayoutGrid, Map as MapIcon, ShieldAlert, Bell } from "lucide-react";
import { cn } from "@/components/ui/cn";

export type ActiveView = "overview" | "parcels" | "risk" | "alerts";

interface LeftNavProps {
  active: ActiveView;
  onChange: (view: ActiveView) => void;
}

interface NavItem {
  view: ActiveView;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { view: "overview", label: "Overview", icon: LayoutGrid },
  { view: "parcels", label: "Parcels", icon: MapIcon },
  { view: "risk", label: "Risk", icon: ShieldAlert },
  { view: "alerts", label: "Alerts", icon: Bell },
];

/**
 * LeftNav — 64px wide vertical nav, icon-only with tooltip on hover.
 */
export function LeftNav({ active, onChange }: LeftNavProps) {
  return (
    <nav
      className="flex h-full w-full flex-col items-stretch gap-1 py-3"
      aria-label="Primary navigation"
    >
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const isActive = active === item.view;
        return (
          <button
            key={item.view}
            type="button"
            onClick={() => onChange(item.view)}
            title={item.label}
            aria-label={item.label}
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "group relative mx-2 flex h-10 items-center justify-center rounded-md text-slate-600 transition-colors",
              isActive
                ? "bg-slate-900 text-white"
                : "hover:bg-slate-100 hover:text-slate-900",
            )}
          >
            <Icon className="h-4 w-4" />
            <span
              className={cn(
                "pointer-events-none absolute left-12 z-50 hidden whitespace-nowrap rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 shadow-sm group-hover:block",
              )}
            >
              {item.label}
            </span>
          </button>
        );
      })}
    </nav>
  );
}

export { NAV_ITEMS };
