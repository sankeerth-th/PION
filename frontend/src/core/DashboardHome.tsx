import { ModuleCard } from "./ModuleCard";
import type { AppRoute } from "./routes";
import { moduleRoutes } from "./routes";

type Props = {
  onNavigate: (path: AppRoute) => void;
};

export function DashboardHome({ onNavigate }: Props) {
  return (
    <div className="grid min-w-0 gap-5">
      <section className="surface-card rounded-2xl p-5">
        <div className="max-w-3xl">
          <h2 className="text-xl font-semibold text-slate-950">Warehouse Console</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            Open PO review, store settings, and upcoming warehouse tools.
          </p>
        </div>
      </section>
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {moduleRoutes
          .filter((route) => route.path !== "/")
          .map((route) => (
            <ModuleCard
              key={route.id}
              title={route.name}
              description={route.description}
              path={route.path}
              status={route.status}
              onNavigate={onNavigate}
            />
          ))}
      </section>
    </div>
  );
}
