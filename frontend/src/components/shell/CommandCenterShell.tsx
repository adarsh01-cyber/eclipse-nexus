"use client";

import * as React from "react";
import { cn } from "@/components/ui/cn";

interface CommandCenterShellProps {
  topBar: React.ReactNode;
  leftNav: React.ReactNode;
  map: React.ReactNode;
  rightPanel: React.ReactNode;
  statusBar: React.ReactNode;
  /** Optional drawer for <1024px viewports. */
  drawer?: React.ReactNode;
  drawerOpen?: boolean;
  onDrawerClose?: () => void;
}

/**
 * CommandCenterShell — the persistent three-region layout.
 *
 * Layout grid (desktop ≥1024px):
 *   row 1 (56px)   : TopBar (col spans all)
 *   row 2 (1fr)    : LeftNav | Map | RightPanel
 *   row 3 (32px)   : StatusBar (col spans all)
 *
 * Below 1024px the RightPanel collapses into a drawer overlay.
 * Below 768px the Map goes full-screen and a hamburger is expected in the TopBar.
 */
export function CommandCenterShell({
  topBar,
  leftNav,
  map,
  rightPanel,
  statusBar,
  drawer,
  drawerOpen,
  onDrawerClose,
}: CommandCenterShellProps) {
  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-50 text-slate-900">
      {/* TopBar — fixed height 56px */}
      <header className="h-14 shrink-0 border-b border-slate-200 bg-white">
        {topBar}
      </header>

      {/* Middle — fills remaining vertical space */}
      <div className="flex min-h-0 flex-1">
        {/* LeftNav — fixed width 64px on md+ */}
        <nav className="hidden w-16 shrink-0 border-r border-slate-200 bg-white md:block">
          {leftNav}
        </nav>

        {/* Map — fills the remaining horizontal space */}
        <main className="relative min-w-0 flex-1">{map}</main>

        {/* RightPanel — fixed width 384px on lg+ */}
        <aside className="hidden w-96 shrink-0 overflow-y-auto border-l border-slate-200 bg-white lg:block">
          {rightPanel}
        </aside>
      </div>

      {/* StatusBar — fixed height 32px */}
      <footer className="h-8 shrink-0 border-t border-slate-200 bg-white">
        {statusBar}
      </footer>

      {/* Drawer overlay for <lg viewports */}
      {drawerOpen && drawer ? (
        <div
          className="fixed inset-0 z-40 lg:hidden"
          role="dialog"
          aria-modal="true"
        >
          <div
            className="absolute inset-0 bg-slate-900/40"
            onClick={onDrawerClose}
            aria-hidden
          />
          <div
            className={cn(
              "absolute right-0 top-0 h-full w-96 max-w-[85vw]",
              "border-l border-slate-200 bg-white shadow-xl",
            )}
          >
            {drawer}
          </div>
        </div>
      ) : null}
    </div>
  );
}
