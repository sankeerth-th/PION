import type { ReactNode } from "react";
import { SidebarNav } from "./SidebarNav";
import { TopBar } from "./TopBar";
import type { AppRoute } from "./routes";

type Props = {
  currentPath: AppRoute;
  onNavigate: (path: AppRoute) => void;
  children: ReactNode;
};

export function AppShell({ currentPath, onNavigate, children }: Props) {
  return (
    <main className="min-h-screen overflow-x-hidden">
      <div className="pointer-events-none fixed inset-x-0 top-0 -z-10 h-80 bg-[radial-gradient(circle_at_50%_0%,rgba(59,130,246,0.18),transparent_34rem)]" />
      <div className="grid w-full max-w-full gap-4 px-3 py-4 sm:px-4 lg:grid-cols-[4.75rem_minmax(0,1fr)] lg:px-5 lg:py-5 2xl:px-6">
        <SidebarNav currentPath={currentPath} onNavigate={onNavigate} />
        <div className="min-w-0 w-full max-w-7xl mx-auto">
          <div className="grid gap-5">
            <TopBar currentPath={currentPath} />
            {children}
          </div>
        </div>
      </div>
    </main>
  );
}
