import type { AppRoute } from "./routes";
import { moduleRoutes } from "./routes";

type Props = {
  currentPath: AppRoute;
  onNavigate: (path: AppRoute) => void;
};

export function SidebarNav({ currentPath, onNavigate }: Props) {
  return (
    <aside className="surface-card rounded-2xl p-2 lg:sticky lg:top-5 lg:h-[calc(100vh-2.5rem)] lg:w-[4.5rem] lg:shrink-0">
      <div className="hidden justify-center py-2 lg:flex">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200 bg-white text-sm font-black tracking-tight text-slate-950 shadow-sm">
          PW
        </div>
      </div>
      <nav className="flex justify-between gap-1 overflow-x-auto lg:mt-3 lg:flex-col lg:items-center lg:justify-start lg:gap-2 lg:overflow-visible" aria-label="Primary modules">
        {moduleRoutes.map((route) => {
          const active = currentPath === route.path;
          return (
            <button
              key={route.id}
              type="button"
              onClick={() => onNavigate(route.path)}
              title={route.shortName}
              aria-label={route.name}
              className={`group relative flex min-h-11 min-w-11 shrink-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-xl px-2 py-1.5 transition sm:min-w-16 lg:h-12 lg:w-12 lg:flex-none lg:px-0 lg:py-0 ${
                active
                  ? "bg-slate-950 text-white shadow-sm"
                  : "text-slate-500 hover:bg-slate-100 hover:text-slate-950"
              }`}
            >
              {active && <span className="absolute left-1 top-1/2 hidden h-6 w-1 -translate-y-1/2 rounded-full bg-white lg:block" />}
              <RouteIcon id={route.id} />
              <span className="sr-only">{route.name}</span>
              <span className="hidden max-w-14 truncate text-[10px] font-semibold leading-3 sm:block lg:hidden">
                {route.shortName}
              </span>
            </button>
          );
        })}
      </nav>
    </aside>
  );
}

function RouteIcon({ id }: { id: string }) {
  const common = "h-5 w-5";
  if (id === "home") {
    return (
      <svg className={common} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1v-9.5Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      </svg>
    );
  }
  if (id === "pion") {
    return (
      <svg className={common} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M7 3h7l4 4v14H7V3Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
        <path d="M14 3v5h5M9.5 12h5M9.5 16h4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
    );
  }
  if (id === "posters") {
    return (
      <svg className={common} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M5 5h14v14H5V5Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
        <path d="m7.5 16 3.2-3.2 2.3 2.3 2.1-2.1 1.4 1.4M8.5 8.5h3" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  if (id === "settings") {
    return (
      <svg className={common} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M12 8.2a3.8 3.8 0 1 0 0 7.6 3.8 3.8 0 0 0 0-7.6Z" stroke="currentColor" strokeWidth="1.8" />
        <path d="M18.2 13.1a6.7 6.7 0 0 0 0-2.2l2-1.5-2-3.4-2.4 1a7.4 7.4 0 0 0-1.9-1.1L13.6 3h-4l-.3 2.9A7.4 7.4 0 0 0 7.4 7L5 6 3 9.4l2 1.5a6.7 6.7 0 0 0 0 2.2l-2 1.5L5 18l2.4-1a7.4 7.4 0 0 0 1.9 1.1l.3 2.9h4l.3-2.9a7.4 7.4 0 0 0 1.9-1.1l2.4 1 2-3.4-2-1.5Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      </svg>
    );
  }
  return (
    <svg className={common} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M7 8h10M7 12h10M7 16h6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}
