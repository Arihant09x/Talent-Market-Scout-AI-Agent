import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Cpu, Database } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchHealth, listResearchRuns } from "@/services/api";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Select } from "@/components/ui/Select";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/Tabs";
import { EmptyState, ErrorState } from "@/components/States";

type DateWindow = "7d" | "30d" | "90d" | "all";

export function DashboardPage() {
  const [dateWindow, setDateWindow] = useState<DateWindow>("all");

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const researchQuery = useQuery({
    queryKey: ["research-runs", 100, 0],
    queryFn: () => listResearchRuns(100, 0),
  });

  const stats = useMemo(() => {
    const rawItems = researchQuery.data?.items ?? [];
    const now = Date.now();
    const windowDays =
      dateWindow === "7d" ? 7 : dateWindow === "30d" ? 30 : dateWindow === "90d" ? 90 : null;

    const items = windowDays
      ? rawItems.filter(
        (r) => now - new Date(r.created_at).getTime() <= windowDays * 86_400_000
      )
      : rawItems;

    const counts = {
      total: items.length,
      completed: 0,
      running: 0,
      pendingApprovals: 0,
      failed: 0,
      totalPostings: 0,
    };

    const byDate: Record<string, number> = {};
    const byStatus: Record<string, number> = {};
    const byRole: Record<string, number> = {};

    for (const run of items) {
      byStatus[run.status] = (byStatus[run.status] ?? 0) + 1;
      const day = new Date(run.created_at).toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
      });
      byDate[day] = (byDate[day] ?? 0) + 1;
      counts.totalPostings += run.postings_fetched || 0;

      if (run.role) {
        byRole[run.role] = (byRole[run.role] ?? 0) + 1;
      }

      if (run.status === "completed" || run.status === "completed_limited") counts.completed += 1;
      else if (run.status === "running" || run.status === "pending") counts.running += 1;
      else if (run.status === "pending_clarification" || run.status === "pending_plan_approval") {
        counts.pendingApprovals += 1;
      } else if (run.status === "failed" || run.status === "insufficient_data") {
        counts.failed += 1;
      }
    }

    const avgPostings =
      counts.total > 0 ? Math.round((counts.totalPostings / counts.total) * 10) / 10 : 0;

    const statusChart = Object.entries(byStatus).map(([status, count]) => ({
      status: status.replace(/_/g, " "),
      count,
    }));

    const activityChart = Object.entries(byDate)
      .slice(-7)
      .map(([date, count]) => ({ date, count }));

    const topRoles = Object.entries(byRole)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5);

    const recentCompleted = items
      .filter((r) => r.status === "completed" || r.status === "completed_limited")
      .slice(0, 5);

    return {
      items,
      counts,
      avgPostings,
      statusChart,
      activityChart,
      topRoles,
      recentCompleted,
    };
  }, [researchQuery.data, dateWindow]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Database-backed overview of your talent market research runs and system readiness.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="w-36">
            <Select
              aria-label="Filter dashboard by date range"
              value={dateWindow}
              onChange={(e) => setDateWindow(e.target.value as DateWindow)}
            >
              <option value="all">All time</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="90d">Last 90 days</option>
            </Select>
          </div>
          <Link to="/research/new">
            <Button>
              New Research
              <ArrowRight className="ml-2 h-4 w-4" />
            </Button>
          </Link>
        </div>
      </div>

      {researchQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </div>
      ) : researchQuery.isError ? (
        <ErrorState
          title="Could not load research metrics"
          message={researchQuery.error.message}
          onRetry={() => researchQuery.refetch()}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  Total Research Runs
                </p>
                <p className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">
                  {stats.counts.total}
                </p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  {stats.counts.running} running
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-5">
                <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  Completed Reports
                </p>
                <p className="mt-1 text-2xl font-semibold text-emerald-700 dark:text-emerald-400">
                  {stats.counts.completed}
                </p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  {stats.counts.failed} failed / insufficient
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-5">
                <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  Pending Approvals
                </p>
                <p className="mt-1 text-2xl font-semibold text-indigo-700 dark:text-indigo-400">
                  {stats.counts.pendingApprovals}
                </p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Clarification or plan review
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-5">
                <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  Postings Analyzed
                </p>
                <p className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">
                  {stats.counts.totalPostings}
                </p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Avg {stats.avgPostings} per research
                </p>
              </CardContent>
            </Card>
          </div>

          {stats.statusChart.length > 0 ? (
            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Research Status Distribution</CardTitle>
                  <CardDescription>Breakdown across filtered research runs</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={stats.statusChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                        <XAxis dataKey="status" stroke="#64748b" fontSize={11} />
                        <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Research Activity</CardTitle>
                  <CardDescription>Runs created by date</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={stats.activityChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" opacity={0.4} />
                        <XAxis dataKey="date" stroke="#64748b" fontSize={11} />
                        <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#6366f1" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : null}
        </>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-3">
        <Card className="h-fit lg:col-span-2">
          <CardHeader>
            <CardTitle>Recent Research Activity</CardTitle>
            <CardDescription>
              Open any run to watch live execution, answer clarifications, or view its report.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {researchQuery.isLoading ? (
              <Skeleton className="h-32 w-full" />
            ) : stats.items.length === 0 ? (
              <EmptyState
                title="No research runs in this window"
                description="Start your first labour market research study to see live job analysis."
                action={
                  <Link to="/research/new">
                    <Button size="sm">Create Research Run</Button>
                  </Link>
                }
              />
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {stats.items.slice(0, 6).map((run) => (
                  <div key={run.id} className="flex items-center justify-between gap-3 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                        {run.role || run.original_request}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        {run.location || "Location pending"} ·{" "}
                        {new Date(run.created_at).toLocaleDateString()}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-3">
                      <StatusBadge status={run.status} />
                      <Link
                        to={`/research/${run.id}`}
                        className="text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
                      >
                        Workspace
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>System Health</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {healthQuery.isLoading ? (
                <Skeleton className="h-20 w-full" />
              ) : healthQuery.isError ? (
                <p className="text-rose-600">Backend unreachable.</p>
              ) : healthQuery.data ? (
                <>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-400">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      API
                    </span>
                    <Badge tone="success">{healthQuery.data.status}</Badge>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-400">
                      <Database className="h-3.5 w-3.5 text-slate-500" />
                      Database
                    </span>
                    <Badge tone={healthQuery.data.database.status === "ok" ? "success" : "warning"}>
                      {healthQuery.data.database.status}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-400">
                      <Cpu className="h-3.5 w-3.5 text-slate-500" />
                      Primary ({healthQuery.data.llm.primary_provider})
                    </span>
                    <Badge tone={healthQuery.data.llm.primary_configured ? "success" : "neutral"}>
                      {healthQuery.data.llm.primary_configured ? "Ready" : "Missing"}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-600 dark:text-slate-400">
                      Fallback ({healthQuery.data.llm.fallback_provider})
                    </span>
                    <Badge tone={healthQuery.data.llm.fallback_configured ? "success" : "neutral"}>
                      {healthQuery.data.llm.fallback_configured ? "Ready" : "Missing"}
                    </Badge>
                  </div>
                </>
              ) : null}
            </CardContent>
          </Card>

          {stats.recentCompleted.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>Recently Completed Reports</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {stats.recentCompleted.map((r) => (
                  <Link
                    key={r.id}
                    to={`/research/${r.id}/report`}
                    className="flex items-center justify-between rounded-md py-1 hover:text-indigo-600 dark:hover:text-indigo-400"
                  >
                    <span className="truncate font-medium text-slate-700 dark:text-slate-200">
                      {r.role || r.original_request}
                    </span>
                    <span className="shrink-0 text-slate-400">{r.postings_fetched} jobs</span>
                  </Link>
                ))}
              </CardContent>
            </Card>
          ) : null}

          {stats.topRoles.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>Frequently Researched Roles</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {stats.topRoles.map(([role, count]) => (
                  <div key={role} className="flex items-center justify-between">
                    <span className="truncate text-slate-700 dark:text-slate-300">{role}</span>
                    <Badge tone="neutral">{count}</Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  );
}
