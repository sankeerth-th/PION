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
    name: "Home",
    shortName: "Home",
    description: "Open warehouse tools.",
    status: "available"
  },
  {
    id: "pion",
    path: "/pion",
    name: "PO & Invoice Review",
    shortName: "PION",
    description: "Review purchase orders against invoices.",
    status: "available"
  },
  {
    id: "posters",
    path: "/posters",
    name: "Image Studio",
    shortName: "Posters",
    description: "Prepare store graphics and product promos.",
    status: "scaffold"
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
    name: "Settings",
    shortName: "Settings",
    description: "Manage app preferences.",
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
