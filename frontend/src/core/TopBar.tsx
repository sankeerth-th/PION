import { AppLogo } from "../components/AppLogo";
import type { AppRoute } from "./routes";
import { routeByPath } from "./routes";

type Props = {
  currentPath: AppRoute;
};

export function TopBar({ currentPath }: Props) {
  const route = routeByPath(currentPath);
  return (
    <header className="glass-panel max-w-full overflow-hidden rounded-[1.65rem] px-4 py-4 sm:px-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex min-w-0 items-center gap-4">
          <AppLogo />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-normal text-slate-950 sm:text-3xl">PION Warehouse</h1>
              <span className="rounded-full border border-emerald-200 bg-emerald-50/90 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                Local-first
              </span>
            </div>
            <p className="mt-1 text-sm font-medium text-slate-600">{route.name}</p>
            <p className="mt-1 max-w-3xl text-sm leading-6 text-slate-600">
              Local warehouse tools for purchase-order checking, product lists, settings, and future poster creation.
            </p>
          </div>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-2 lg:justify-end">
          <span className="rounded-full border border-slate-200 bg-white/70 px-3 py-1.5 text-xs font-medium text-slate-600">
            Local app
          </span>
          <span className="rounded-full border border-blue-200 bg-blue-50/80 px-3 py-1.5 text-xs font-medium text-blue-700">
            Optional model advisory
          </span>
        </div>
      </div>
    </header>
  );
}
