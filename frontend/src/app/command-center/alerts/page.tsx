"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Bell } from "lucide-react";
import { MapProvider } from "@/components/map/MapProvider";
import { UIProvider, useUI } from "@/components/store/UIContext";
import { Button } from "@/components/ui/Button";
import { AlertPanel } from "@/components/panels/AlertPanel";
import { ApiStatus } from "@/components/data/ApiStatus";
import { useApi } from "@/hooks/useApi";
import type { Alert } from "@/types/api";

/**
 * /command-center/alerts — full-page Alert Center.
 *
 * Same shell layout as the main Command Center (top bar, left nav, map,
 * status bar) but the right panel is always the AlertPanel and the left
 * nav highlights "alerts".
 */
export default function AlertsPage() {
  return (
    <UIProvider>
      <MapProvider>
        <AlertsShell />
      </MapProvider>
    </UIProvider>
  );
}

function AlertsShell() {
  const router = useRouter();
  const ui = useUI();
  const unackAlertsApi = useApi<Alert[]>("/alerts/", {
    acknowledged: false,
    limit: 1000,
  });

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-50 text-slate-900">
      {/* TopBar */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-3">
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => router.push("/command-center")}>
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </Button>
          <div className="mx-2 h-6 w-px bg-slate-200" />
          <div className="flex items-center gap-1.5">
            <Bell className="h-4 w-4 text-slate-700" />
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-900">
              Alert Center
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <span>{unackAlertsApi.data?.length ?? 0} unacknowledged</span>
        </div>
      </header>

      {/* Body — single panel view, no map */}
      <div className="flex min-h-0 flex-1">
        <main className="flex min-w-0 flex-1 flex-col">
          <AlertPanel
            onAcknowledge={() => {
              unackAlertsApi.refetch();
              ui.setActiveView("alerts");
            }}
          />
        </main>
      </div>

      {/* Status bar */}
      <footer className="flex h-8 shrink-0 items-center justify-between border-t border-slate-200 bg-white px-3 text-xs text-slate-600">
        <span>{unackAlertsApi.data?.length ?? 0} unacknowledged alerts</span>
        <ApiStatus />
      </footer>
    </div>
  );
}
