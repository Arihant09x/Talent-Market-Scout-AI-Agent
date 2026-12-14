import { useMemo, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  GitCompare,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PlusCircle,
  SlidersHorizontal,
  Sun,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/hooks/useAuth";
import { useTheme } from "@/hooks/useTheme";
import { listResearchRuns } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/Tabs";

const navItems = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/research/new", label: "New Research", icon: PlusCircle },
  { to: "/history", label: "Research History", icon: History },
  { to: "/compare", label: "Compare Locations", icon: GitCompare },
  { to: "/preferences", label: "Preferences", icon: SlidersHorizontal },
];

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const runsQuery = useQuery({
    queryKey: ["research-runs", 20, 0],
    queryFn: () => listResearchRuns(20, 0),
    enabled: Boolean(user),
  });

  const notifications = useMemo(() => {
    const items = runsQuery.data?.items ?? [];
    return items
      .filter((r) =>
        [
          "pending_clarification",
          "pending_plan_approval",
          "completed",
          "completed_limited",
          "failed",
        ].includes(r.status)
      )
      .slice(0, 6);
  }, [runsQuery.data]);

  const attentionCount = useMemo(
    () =>
      notifications.filter(
        (n) => n.status === "pending_clarification" || n.status === "pending_plan_approval"
      ).length,
    [notifications]
  );

  const renderLinks = (onNavigate?: () => void, isCollapsed = false) => (
    <nav className="space-y-1 px-2.5 py-4" aria-label="Main navigation">
      {navItems.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={onNavigate}
            title={isCollapsed ? item.label : undefined}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isCollapsed && "justify-center px-2",
                isActive
                  ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            {!isCollapsed ? <span>{item.label}</span> : null}
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 lg:flex">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "relative hidden shrink-0 flex-col border-r border-slate-200 bg-white transition-all duration-150 dark:border-slate-800 dark:bg-slate-900 lg:sticky lg:top-0 lg:flex lg:h-screen",
          collapsed ? "w-16" : "w-64"
        )}
      >
        <div
          className={cn(
            "flex h-16 items-center border-b border-slate-200 dark:border-slate-800",
            collapsed ? "justify-center px-0" : "px-3.5"
          )}
        >
          <div
            className={cn(
              "flex shrink-0 items-center overflow-hidden",
              collapsed ? "gap-0" : "gap-2.5"
            )}
          >
            <img
              src="/assets/logo-mark.svg"
              alt="Talent Market Scout logo"
              className="h-8 w-8 shrink-0 rounded-md object-contain"
            />
            {!collapsed ? (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Talent Market Scout
                </p>
                <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                  Talent Intelligence
                </p>
              </div>
            ) : null}
          </div>
        </div>

        {/* Toggle button centered on the sidebar right border */}
        <button
          type="button"
          onClick={() => setCollapsed((c) => !c)}
          className="absolute -right-3 top-5 z-10 flex h-6 w-6 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-500 shadow-sm transition-colors hover:bg-slate-100 hover:text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
        </button>


        <div className="flex-1 overflow-hidden">{renderLinks(undefined, collapsed)}</div>

        <div className="border-t border-slate-200 p-3 dark:border-slate-800">
          {user ? (
            <div
              className={cn(
                "flex items-center gap-2",
                collapsed ? "justify-center" : "justify-between"
              )}
            >
              {!collapsed ? (
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-slate-900 dark:text-slate-100">
                    {user.email}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Signed in</p>
                </div>
              ) : null}
              <Button variant="ghost" size="sm" onClick={logout} title="Sign out" aria-label="Sign out">
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          ) : null}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 dark:border-slate-800 dark:bg-slate-900 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 lg:hidden">
              <img src="/assets/logo-mark.svg" alt="" className="h-8 w-8 shrink-0 rounded-md object-contain" />
              <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Talent Market Scout
              </span>
            </div>
            <span className="hidden text-xs text-slate-500 dark:text-slate-400 lg:inline">
              AI-powered talent intelligence for smarter hiring decisions
            </span>
          </div>

          <div className="relative flex items-center gap-2">
            {/* In-App Notifications */}
            <button
              type="button"
              onClick={() => setNotifOpen((o) => !o)}
              className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {attentionCount > 0 ? (
                <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-amber-500" />
              ) : null}
            </button>

            {notifOpen ? (
              <div className="absolute right-0 top-11 z-50 w-80 rounded-lg border border-slate-200 bg-white p-3 shadow-lg dark:border-slate-700 dark:bg-slate-900">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                    Recent Research Alerts
                  </span>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    className="text-xs text-slate-400 hover:text-slate-600"
                  >
                    Close
                  </button>
                </div>
                {notifications.length === 0 ? (
                  <p className="py-3 text-center text-xs text-slate-500">No recent alerts.</p>
                ) : (
                  <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                    {notifications.map((n) => (
                      <li key={n.id} className="py-2">
                        <NavLink
                          to={`/research/${n.id}`}
                          onClick={() => setNotifOpen(false)}
                          className="flex items-center justify-between gap-2 text-xs hover:opacity-80"
                        >
                          <span className="truncate font-medium text-slate-800 dark:text-slate-200">
                            {n.role || n.original_request}
                          </span>
                          <StatusBadge status={n.status} />
                        </NavLink>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : null}

            {/* Dark Mode Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-md p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Light mode" : "Dark mode"}
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        {/* Mobile Drawer */}
        {mobileOpen ? (
          <div className="fixed inset-0 z-40 flex lg:hidden">
            <div
              className="fixed inset-0 bg-slate-900/40"
              onClick={() => setMobileOpen(false)}
            />
            <div className="relative z-50 flex w-64 flex-col bg-white shadow-xl dark:bg-slate-900">
              <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <img src="/assets/logo-mark.svg" alt="" className="h-8 w-8 shrink-0 rounded-md object-contain" />
                  <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Talent Market Scout
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  className="rounded-md p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                  aria-label="Close navigation"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto">
                {renderLinks(() => setMobileOpen(false), false)}
              </div>
              {user ? (
                <div className="border-t border-slate-200 p-4 dark:border-slate-800">
                  <p className="truncate text-xs font-medium text-slate-900 dark:text-slate-100">
                    {user.email}
                  </p>
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-2 w-full"
                    onClick={() => {
                      setMobileOpen(false);
                      logout();
                    }}
                  >
                    <LogOut className="mr-2 h-3.5 w-3.5" />
                    Sign out
                  </Button>
                </div>
              ) : null}
            </div>
          </div>
        ) : null}

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
