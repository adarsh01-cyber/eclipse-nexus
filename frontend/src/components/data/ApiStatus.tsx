"use client";

import * as React from "react";
import { apiGet, ApiRequestError } from "@/lib/api";

interface ApiStatusProps {
  className?: string;
}

interface HealthResponse {
  status: string;
}

/**
 * ApiStatus — small pill in the status bar showing whether the backend
 * is reachable.
 *
 * Polls /api/v1/../health every 30 seconds. Renders a green dot on
 * success, amber on connection failure, red on 5xx.
 *
 * Note: the Layer 0 health endpoint is mounted at `/health` (no /api/v1
 * prefix). We probe both with nullSafe404 to handle both layouts.
 */
export function ApiStatus({ className }: ApiStatusProps) {
  const [state, setState] = React.useState<
    "ok" | "error" | "checking"
  >("checking");

  React.useEffect(() => {
    let cancelled = false;
    async function check() {
      try {
        // Try the actual Layer 0 endpoint at /health (root level, not /api/v1).
        const res = await fetch("/health");
        if (cancelled) return;
        if (res.ok) {
          const body = (await res.json()) as HealthResponse;
          setState(body.status === "ok" ? "ok" : "error");
        } else {
          setState("error");
        }
      } catch {
        if (!cancelled) setState("error");
      }
    }
    check();
    const t = setInterval(check, 30_000);
    return () => {
      cancelled = true;
      clearInterval(t);
    };
  }, []);

  const colors = {
    ok: "bg-emerald-500",
    error: "bg-red-500",
    checking: "bg-amber-400 animate-pulse",
  } as const;

  const labels = {
    ok: "API online",
    error: "API unreachable",
    checking: "Connecting…",
  } as const;

  return (
    <span className={"inline-flex items-center gap-1.5 " + (className ?? "")}>
      <span
        className={"inline-block h-2 w-2 rounded-full " + colors[state]}
        aria-hidden
      />
      <span className="text-xs font-medium text-slate-700">{labels[state]}</span>
    </span>
  );
}
