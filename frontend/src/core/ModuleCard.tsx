import type { AppRoute, ModuleStatus } from "./routes";

type Props = {
  title: string;
  description: string;
  path: AppRoute;
  status: ModuleStatus;
  onNavigate: (path: AppRoute) => void;
};

export function ModuleCard({ title, description, path, status, onNavigate }: Props) {
  const disabled = status === "future";
  const statusLabel = status === "available" ? "Available" : status === "scaffold" ? "Scaffold" : "Future";

  return (
    <button
      type="button"
      disabled={disabled}
      onClick={() => onNavigate(path)}
      className="surface-card hover-lift min-h-40 rounded-2xl p-5 text-left disabled:cursor-not-allowed disabled:opacity-60"
    >
      <div className="flex items-start justify-between gap-4">
        <h3 className="text-lg font-semibold text-slate-950">{title}</h3>
        <span
          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
            status === "available" ? "bg-emerald-50 text-emerald-700" : "bg-blue-50 text-blue-700"
          }`}
        >
          {statusLabel}
        </span>
      </div>
      <p className="mt-3 text-sm leading-6 text-slate-600">{description}</p>
    </button>
  );
}
