export type AppRoute = "/" | "/pion" | "/posters" | "/settings" | "/settings/ai";

export type ModuleStatus = "available" | "scaffold" | "future";

export type ModuleRoute = {
  id: string;
  path: AppRoute;
  name: string;
  shortName: string;
  description: string;
  status: ModuleStatus;
};

export const moduleRoutes: ModuleRoute[] = [
  {
    id: "home",
    path: "/",
    name: "Dashboard / Home",
    shortName: "Home",
    description: "Open warehouse tools and check local app readiness.",
    status: "available"
  },
  {
    id: "pion",
    path: "/pion",
    name: "PION — PO vs Invoice Checker",
    shortName: "PION",
    description: "Compare purchase orders and invoices with deterministic math.",
    status: "available"
  },
  {
    id: "posters",
    path: "/posters",
    name: "Image Creation / Poster Studio",
    shortName: "Posters",
    description: "Create warehouse posters, new-arrival graphics, and product promo images.",
    status: "available"
  },
  {
    id: "settings",
    path: "/settings",
    name: "Store Settings",
    shortName: "Warehouse",
    description: "Manage store profiles and brand assets.",
    status: "scaffold"
  },
  {
    id: "ai-settings",
    path: "/settings/ai",
    name: "AI Provider Settings",
    shortName: "AI Settings",
    description: "Configure local Ollama and review server-side image provider status.",
    status: "scaffold"
  }
];

export function routeFromPath(pathname: string): AppRoute {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return moduleRoutes.some((route) => route.path === normalized) ? (normalized as AppRoute) : "/";
}

export function routeByPath(path: AppRoute): ModuleRoute {
  return moduleRoutes.find((route) => route.path === path) ?? moduleRoutes[0];
}
