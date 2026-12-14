import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { Copy, RotateCcw, Trash2 } from "lucide-react";
import { deleteResearchRun, listResearchRuns, retryResearchRun } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Skeleton } from "@/components/ui/Skeleton";
import { Pagination, StatusBadge } from "@/components/ui/Tabs";
import { EmptyState, ErrorState } from "@/components/States";

const PAGE_SIZE = 10;

export function ResearchHistoryPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [roleFilter, setRoleFilter] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [dateFilter, setDateFilter] = useState<"all" | "7d" | "30d" | "90d">("all");
  const [sortOrder, setSortOrder] = useState<"desc" | "asc">("desc");
  const [page, setPage] = useState(1);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["research-runs", 100, 0],
    queryFn: () => listResearchRuns(100, 0),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteResearchRun(id),
    onSuccess: () => {
      setConfirmDeleteId(null);
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ["research-runs"] });
    },
    onError: (err: Error) => {
      setConfirmDeleteId(null);
      setActionError(err.message);
    },
  });

  const retryMutation = useMutation({
    mutationFn: (id: string) => retryResearchRun(id),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["research-runs"] });
      navigate(`/research/${created.id}`);
    },
    onError: (err: Error) => setActionError(err.message),
  });

  const filtered = useMemo(() => {
    const items = data?.items ?? [];
    const roleTerm = roleFilter.trim().toLowerCase();
    const locTerm = locationFilter.trim().toLowerCase();
    const now = Date.now();
    const windowDays =
      dateFilter === "7d" ? 7 : dateFilter === "30d" ? 30 : dateFilter === "90d" ? 90 : null;

    const matched = items.filter((run) => {
      if (statusFilter !== "all" && run.status !== statusFilter) return false;
      if (windowDays && now - new Date(run.created_at).getTime() > windowDays * 86_400_000) {
        return false;
      }
      if (roleTerm) {
        const hay = `${run.role || ""} ${run.original_request}`.toLowerCase();
        if (!hay.includes(roleTerm)) return false;
      }
      if (locTerm) {
        const hay = `${run.location || ""} ${run.comparison_location || ""}`.toLowerCase();
        if (!hay.includes(locTerm)) return false;
      }
      return true;
    });

    return [...matched].sort((a, b) => {
      const ta = new Date(a.created_at).getTime();
      const tb = new Date(b.created_at).getTime();
      return sortOrder === "desc" ? tb - ta : ta - tb;
    });
  }, [data, roleFilter, locationFilter, statusFilter, dateFilter, sortOrder]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageItems = filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Research History
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Search, resume, duplicate, retry, or inspect reports for your account.
          </p>
        </div>
        <Link to="/research/new">
          <Button size="sm">New Research</Button>
        </Link>
      </div>

      <Card>
        <CardContent className="grid gap-3 pt-5 sm:grid-cols-2 lg:grid-cols-5">
          <Input
            placeholder="Search by job role..."
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setPage(1);
            }}
          />
          <Input
            placeholder="Filter by location..."
            value={locationFilter}
            onChange={(e) => {
              setLocationFilter(e.target.value);
              setPage(1);
            }}
          />
          <Select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">All statuses</option>
            <option value="completed">Completed</option>
            <option value="completed_limited">Completed (limited)</option>
            <option value="pending_clarification">Pending clarification</option>
            <option value="pending_plan_approval">Pending plan approval</option>
            <option value="running">Running</option>
            <option value="cancelled">Cancelled</option>
            <option value="insufficient_data">Insufficient data</option>
            <option value="failed">Failed</option>
          </Select>
          <Select
            aria-label="Filter by date"
            value={dateFilter}
            onChange={(e) => {
              setDateFilter(e.target.value as "all" | "7d" | "30d" | "90d");
              setPage(1);
            }}
          >
            <option value="all">All dates</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="90d">Last 90 days</option>
          </Select>
          <Select
            aria-label="Sort order"
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value as "desc" | "asc")}
          >
            <option value="desc">Newest first</option>
            <option value="asc">Oldest first</option>
          </Select>
        </CardContent>
      </Card>

      {actionError ? (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          {actionError}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Saved Runs ({filtered.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <Skeleton className="h-40 w-full" />
          ) : isError ? (
            <ErrorState message={error.message} onRetry={() => refetch()} />
          ) : pageItems.length === 0 ? (
            <EmptyState
              title="No matching research runs"
              description="Adjust your filters or start a new talent market research run."
              action={
                <Link to="/research/new">
                  <Button size="sm">Start Research</Button>
                </Link>
              }
            />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800 dark:text-slate-400">
                    <tr>
                      <th className="py-2.5 pr-4 font-medium">Role / Request</th>
                      <th className="py-2.5 pr-4 font-medium">Location</th>
                      <th className="py-2.5 pr-4 font-medium">Date</th>
                      <th className="py-2.5 pr-4 font-medium">Postings</th>
                      <th className="py-2.5 pr-4 font-medium">Status</th>
                      <th className="py-2.5 text-right font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {pageItems.map((run) => {
                      const hasReport =
                        run.status === "completed" || run.status === "completed_limited";
                      const isPaused =
                        run.status === "pending_clarification" ||
                        run.status === "pending_plan_approval";
                      const isRetryable =
                        run.status === "failed" ||
                        run.status === "cancelled" ||
                        run.status === "insufficient_data";
                      const isRunning = run.status === "running";

                      return (
                        <tr key={run.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                          <td className="max-w-xs truncate py-3 pr-4 font-medium text-slate-900 dark:text-slate-100">
                            {run.role || run.original_request}
                          </td>
                          <td className="py-3 pr-4 text-slate-600 dark:text-slate-400">
                            {run.location || "—"}
                          </td>
                          <td className="py-3 pr-4 text-xs text-slate-500 dark:text-slate-400">
                            {new Date(run.created_at).toLocaleDateString()}
                          </td>
                          <td className="py-3 pr-4 text-slate-600 dark:text-slate-400">
                            {run.postings_fetched}
                          </td>
                          <td className="py-3 pr-4">
                            <StatusBadge status={run.status} />
                          </td>
                          <td className="py-3 text-right">
                            <div className="inline-flex items-center gap-2.5 text-xs font-medium">
                              <Link
                                to={`/research/${run.id}`}
                                className="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
                              >
                                {isPaused ? "Continue" : "Workspace"}
                              </Link>
                              {hasReport ? (
                                <Link
                                  to={`/research/${run.id}/report`}
                                  className="text-emerald-700 hover:text-emerald-800 dark:text-emerald-400"
                                >
                                  Report
                                </Link>
                              ) : null}
                              <Link
                                to={`/research/new?duplicate=${run.id}`}
                                title="Duplicate configuration"
                                className="text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
                              >
                                <Copy className="h-3.5 w-3.5" />
                              </Link>
                              {isRetryable ? (
                                <button
                                  type="button"
                                  title="Retry research"
                                  onClick={() => retryMutation.mutate(run.id)}
                                  className="text-amber-600 hover:text-amber-700 dark:text-amber-400"
                                >
                                  <RotateCcw className="h-3.5 w-3.5" />
                                </button>
                              ) : null}
                              {!isRunning ? (
                                confirmDeleteId === run.id ? (
                                  <span className="inline-flex items-center gap-1">
                                    <button
                                      type="button"
                                      onClick={() => deleteMutation.mutate(run.id)}
                                      className="text-rose-600 underline"
                                    >
                                      Confirm
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => setConfirmDeleteId(null)}
                                      className="text-slate-400"
                                    >
                                      Cancel
                                    </button>
                                  </span>
                                ) : (
                                  <button
                                    type="button"
                                    title="Delete research run"
                                    onClick={() => setConfirmDeleteId(run.id)}
                                    className="text-slate-400 hover:text-rose-600"
                                  >
                                    <Trash2 className="h-3.5 w-3.5" />
                                  </button>
                                )
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={currentPage}
                totalPages={totalPages}
                onPageChange={setPage}
              />
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
