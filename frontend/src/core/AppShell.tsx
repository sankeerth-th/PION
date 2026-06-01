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
    <main className="min-h-screen overflow-hidden">
      <div className="pointer-events-none fixed inset-x-0 top-0 -z-10 h-80 bg-[radial-gradient(circle_at_50%_0%,rgba(59,130,246,0.18),transparent_34rem)]" />
      <div className="mx-auto flex max-w-[98rem] flex-col gap-5 px-4 py-5 sm:px-6 lg:flex-row lg:px-8 lg:py-5">
        <SidebarNav currentPath={currentPath} onNavigate={onNavigate} />
        <div className="min-w-0 flex-1">
          <div className="grid gap-5">
            <TopBar currentPath={currentPath} />
            {children}
          </div>
        </div>
      </div>
    </main>
  );
}
