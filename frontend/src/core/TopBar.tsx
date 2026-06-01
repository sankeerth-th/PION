import { AppLogo } from "../components/AppLogo";
import type { AppRoute } from "./routes";
import { routeByPath } from "./routes";

type Props = {
  currentPath: AppRoute;
};

export function TopBar({ currentPath }: Props) {
  const route = routeByPath(currentPath);
  return (
    <header className="surface-card max-w-full overflow-hidden rounded-2xl px-3 py-2.5 sm:px-4">
      <div className="flex min-w-0 items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-3">
          <AppLogo className="h-9 w-9 sm:h-10 sm:w-10" />
          <div className="min-w-0">
            <div className="text-lg font-semibold leading-6 tracking-tight text-slate-950">PION</div>
            <div className="truncate text-sm text-slate-500">{route.name}</div>
          </div>
        </div>
        <div className="hidden rounded-full border border-slate-200 bg-white/70 px-3 py-1 text-right text-xs font-medium text-slate-500 md:block">
          Warehouse Console
        </div>
      </div>
    </header>
  );
}
