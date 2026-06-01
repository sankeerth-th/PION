import type { AppRoute } from "./routes";
import { moduleRoutes } from "./routes";

type Props = {
  currentPath: AppRoute;
  onNavigate: (path: AppRoute) => void;
};

export function SidebarNav({ currentPath, onNavigate }: Props) {
  return (
    <aside className="glass-panel rounded-[1.65rem] p-3 lg:sticky lg:top-5 lg:h-[calc(100vh-2.5rem)] lg:w-72 lg:shrink-0">
      <div className="px-3 py-3">
        <div className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">PION Warehouse</div>
        <div className="mt-1 text-lg font-semibold text-slate-950">Local platform</div>
      </div>
      <nav className="mt-2 flex gap-2 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
        {moduleRoutes.map((route) => {
          const active = currentPath === route.path;
          return (
            <button
              key={route.id}
              type="button"
              onClick={() => onNavigate(route.path)}
              className={`min-w-fit rounded-2xl px-3 py-3 text-left text-sm transition lg:min-w-0 ${
                active
                  ? "bg-slate-950 text-white shadow-sm"
                  : "text-slate-600 hover:bg-white/72 hover:text-slate-950"
              }`}
            >
              <span className="block font-semibold">{route.shortName}</span>
              <span className={`mt-1 hidden text-xs leading-5 lg:block ${active ? "text-white/72" : "text-slate-500"}`}>
                {route.description}
              </span>
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
