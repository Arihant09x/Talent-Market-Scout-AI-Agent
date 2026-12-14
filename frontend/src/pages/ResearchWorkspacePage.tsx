import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Cpu,
  Download,
  FileText,
  Loader2,
  Plus,
  RotateCcw,
  X,
} from "lucide-react";
import {
  cancelResearchRun,
  exportResearchPdf,
  getResearchEvents,
  getResearchJobs,
  getResearchRun,
  resumeResearchRun,
  retryResearchRun,
} from "@/services/api";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/Tabs";
import { ErrorState } from "@/components/States";

const TERMINAL_STATUSES = new Set([
  "completed",
  "completed_limited",
  "insufficient_data",
  "failed",
  "cancelled",
]);

export function ResearchWorkspacePage() {
  const { researchId } = useParams<{ researchId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const prefersReducedMotion = useReducedMotion();

  const [expandedSteps, setExpandedSteps] = useState<Record<string, boolean>>({});
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [pdfDownloading, setPdfDownloading] = useState(false);

  const runQuery = useQuery({
    queryKey: ["research-run", researchId],
    queryFn: () => getResearchRun(researchId!),
    enabled: Boolean(researchId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (!status || TERMINAL_STATUSES.has(status)) return false;
      if (status === "pending_clarification" || status === "pending_plan_approval") return false;
      return 2500;
    },
  });

  const eventsQuery = useQuery({
    queryKey: ["research-events", researchId],
    queryFn: () => getResearchEvents(researchId!),
    enabled: Boolean(researchId),
    refetchInterval: () => {
      const status = runQuery.data?.status;
      if (!status || TERMINAL_STATUSES.has(status)) return false;
      if (status === "pending_clarification" || status === "pending_plan_approval") return false;
      return 2500;
    },
  });

  const jobsQuery = useQuery({
    queryKey: ["research-jobs", researchId],
    queryFn: () => getResearchJobs(researchId!),
    enabled: Boolean(
      researchId &&
        (runQuery.data?.status === "completed" || runQuery.data?.status === "completed_limited")
    ),
  });

  // HITL Pause 1: Clarification state
  const [clarifyRole, setClarifyRole] = useState("");
  const [clarifyLocation, setClarifyLocation] = useState("");
  const [clarifyCompLocation, setClarifyCompLocation] = useState("");
  const [clarifySeniority, setClarifySeniority] = useState("");
  const [clarifyCurrency, setClarifyCurrency] = useState("");
  const [clarifyError, setClarifyError] = useState<string | null>(null);

  // HITL Pause 2: Search Plan approval/edit state
  const [planEditing, setPlanEditing] = useState(false);
  const [planRole, setPlanRole] = useState("");
  const [planLocation, setPlanLocation] = useState("");
  const [planSeniority, setPlanSeniority] = useState("");
  const [planBreadth, setPlanBreadth] = useState<"narrow" | "standard" | "broad">("standard");
  const [planKeywords, setPlanKeywords] = useState("");
  const [planAltTitles, setPlanAltTitles] = useState<string[]>([]);
  const [newAltTitle, setNewAltTitle] = useState("");

  useEffect(() => {
    const run = runQuery.data;
    if (!run) return;
    if (run.role && !clarifyRole) setClarifyRole(run.role);
    if (run.location && !clarifyLocation) setClarifyLocation(run.location);
    if (run.comparison_location && !clarifyCompLocation) {
      setClarifyCompLocation(run.comparison_location);
    }
    if (run.search_plan) {
      setPlanRole(run.search_plan.target_role || run.role || "");
      setPlanLocation(run.search_plan.location || run.location || "");
      setPlanSeniority(run.search_plan.seniority || run.seniority || "unspecified");
      setPlanBreadth(run.search_plan.search_breadth || "standard");
      setPlanKeywords((run.search_plan.search_keywords || []).join(", "));
      setPlanAltTitles(run.search_plan.alternative_job_titles || []);
    }
  }, [runQuery.data]);

  const resumeMutation = useMutation({
    mutationFn: (resumeData: Record<string, unknown>) =>
      resumeResearchRun(researchId!, resumeData),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["research-run", researchId] });
      queryClient.invalidateQueries({ queryKey: ["research-events", researchId] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelResearchRun(researchId!),
    onSuccess: () => {
      setConfirmCancel(false);
      queryClient.invalidateQueries({ queryKey: ["research-run", researchId] });
      queryClient.invalidateQueries({ queryKey: ["research-events", researchId] });
      queryClient.invalidateQueries({ queryKey: ["research-runs"] });
    },
  });

  const retryMutation = useMutation({
    mutationFn: () => retryResearchRun(researchId!),
    onSuccess: (newRun) => {
      queryClient.invalidateQueries({ queryKey: ["research-runs"] });
      navigate(`/research/${newRun.id}`);
    },
  });

  const usageStats = useMemo(() => {
    const events = eventsQuery.data ?? [];
    const llmCalls = events.filter((e) => e.event_type.startsWith("llm_")).length;
    const jobApiCalls = events.filter((e) => e.event_type === "jobs_fetched").length;
    const totalLatencyMs = events.reduce((acc, e) => acc + (e.duration_ms || 0), 0);
    return { llmCalls, jobApiCalls, totalLatencyMs };
  }, [eventsQuery.data]);

  if (runQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-1/2" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (runQuery.isError) {
    return (
      <ErrorState
        title="Unable to load research workspace"
        message={runQuery.error.message}
        onRetry={() => runQuery.refetch()}
      />
    );
  }

  const run = runQuery.data!;
  const isCompleted = run.status === "completed" || run.status === "completed_limited";
  const isRunning = run.status === "running" || run.status === "pending";
  const isCancellable =
    isRunning || run.status === "pending_clarification" || run.status === "pending_plan_approval";
  const isRetryable =
    run.status === "failed" || run.status === "cancelled" || run.status === "insufficient_data";
  const questions = run.clarification_data?.questions ?? [];
  const retainedPostings = jobsQuery.data
    ? jobsQuery.data.length
    : Math.max(0, (run.postings_fetched || 0) - (run.duplicates_removed || 0));

  const elapsedSeconds = Math.max(
    1,
    Math.round(
      (new Date(run.updated_at).getTime() - new Date(run.created_at).getTime()) / 1000
    )
  );

  const handleDownloadPdf = async () => {
    if (!researchId) return;
    setPdfDownloading(true);
    try {
      const blob = await exportResearchPdf(researchId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `talent_market_brief_${researchId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } finally {
      setPdfDownloading(false);
    }
  };

  const handleClarificationSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setClarifyError(null);
    if (!clarifyRole.trim() || !clarifyLocation.trim()) {
      setClarifyError("Both Target Role and Primary Location are required to continue.");
      return;
    }
    resumeMutation.mutate({
      role: clarifyRole.trim(),
      location: clarifyLocation.trim(),
      comparison_location: clarifyCompLocation.trim() || undefined,
      seniority: clarifySeniority.trim() || undefined,
      currency: clarifyCurrency.trim().toUpperCase() || undefined,
    });
  };

  const handlePlanApprove = () => {
    const edits: Record<string, unknown> = planEditing
      ? {
          target_role: planRole.trim(),
          location: planLocation.trim(),
          seniority: planSeniority.trim(),
          search_breadth: planBreadth,
          search_keywords: planKeywords
            .split(",")
            .map((k) => k.trim())
            .filter(Boolean),
          alternative_job_titles: planAltTitles,
        }
      : {};
    resumeMutation.mutate({ approved: true, edits });
  };

  return (
    <div className="space-y-6">
      {/* Workspace Header (fixed wrapping & button spacing) */}
      <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              {run.role || "Talent Market Research"}
            </h1>
            <StatusBadge status={run.status} />
          </div>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{run.original_request}</p>
          <p className="mt-1 text-xs text-slate-400">
            Research ID: <code>{run.id}</code> · Thread ID: <code>{run.thread_id || "—"}</code>
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {isCancellable ? (
            !confirmCancel ? (
              <Button variant="outline" size="sm" onClick={() => setConfirmCancel(true)}>
                <Ban className="mr-1.5 h-3.5 w-3.5" />
                Cancel Run
              </Button>
            ) : (
              <div className="flex items-center gap-1.5">
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate()}
                >
                  Confirm Cancel
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setConfirmCancel(false)}>
                  Keep
                </Button>
              </div>
            )
          ) : null}

          {isRetryable ? (
            <Button
              variant="outline"
              size="sm"
              disabled={retryMutation.isPending}
              onClick={() => retryMutation.mutate()}
            >
              <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
              {retryMutation.isPending ? "Retrying..." : "Retry Research"}
            </Button>
          ) : null}

          {isCompleted ? (
            <>
              <Button
                variant="outline"
                size="sm"
                disabled={pdfDownloading}
                onClick={handleDownloadPdf}
              >
                <Download className="mr-1.5 h-3.5 w-3.5" />
                {pdfDownloading ? "Exporting..." : "Export PDF"}
              </Button>
              <Link to={`/research/${run.id}/report`}>
                <Button size="sm">
                  <FileText className="mr-1.5 h-3.5 w-3.5" />
                  Open Full Report
                </Button>
              </Link>
            </>
          ) : null}
        </div>
      </div>

      {/* Live Execution & Usage Transparency Grid */}
      <Card>
        <CardContent className="grid gap-4 pt-5 text-sm sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Location</p>
            <p className="font-medium text-slate-900 dark:text-slate-100">
              {run.location || "Pending"}
              {run.comparison_location ? ` vs. ${run.comparison_location}` : ""}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Active Step & Elapsed</p>
            <p className="font-medium text-slate-900 dark:text-slate-100">
              {run.current_step || "—"} ({elapsedSeconds}s)
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Postings Pipeline</p>
            <p className="font-medium text-slate-900 dark:text-slate-100">
              {run.postings_fetched} fetched · {retainedPostings} unique · {run.duplicates_removed}{" "}
              dupes
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">LLM Provider</p>
            <p className="flex items-center gap-1.5 font-medium text-slate-900 dark:text-slate-100">
              <Cpu className="h-3.5 w-3.5 text-slate-400" />
              {run.actual_provider_used
                ? `${run.actual_provider_used} (used)`
                : `${run.primary_provider || "gemini"} → ${run.fallback_provider || "groq"}`}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Measured Usage</p>
            <p className="font-medium text-slate-900 dark:text-slate-100">
              {usageStats.llmCalls} LLM · {usageStats.jobApiCalls} Job API · {run.retry_count}{" "}
              retries
            </p>
          </div>
        </CardContent>
      </Card>

      {/* Running / Completed / Failure Banners */}
      {isRunning ? (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-3 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900 dark:border-sky-800 dark:bg-sky-950/40 dark:text-sky-200"
        >
          <Loader2 className="h-4 w-4 animate-spin text-sky-600 dark:text-sky-400" />
          <span>
            Agent in progress (<strong>{run.current_step || "processing"}</strong>). Polling live
            events...
          </span>
        </div>
      ) : null}

      {isCompleted ? (
        <motion.div
          initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
        >
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            <span>
              Research completed in {elapsedSeconds}s · {retainedPostings} postings analyzed via{" "}
              {run.actual_provider_used || run.primary_provider || "gemini"}.
            </span>
          </div>
          <Link
            to={`/research/${run.id}/report`}
            className="text-xs font-semibold text-emerald-800 underline dark:text-emerald-300"
          >
            View Market Brief →
          </Link>
        </motion.div>
      ) : null}

      {run.status === "failed" || run.status === "insufficient_data" || run.status === "cancelled" ? (
        <div className="flex items-start gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
          <div>
            <p className="font-medium">
              {run.status === "insufficient_data"
                ? "Insufficient job postings found"
                : run.status === "cancelled"
                  ? "Research run cancelled"
                  : "Research run failed"}
            </p>
            <p className="mt-0.5 text-xs opacity-90">
              {run.error_message || "No fabricated report was generated."}
            </p>
          </div>
        </div>
      ) : null}

      {/* HITL PAUSE 1: CLARIFICATION */}
      <AnimatePresence>
        {run.status === "pending_clarification" ? (
          <motion.div
            initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0 }}
          >
            <Card className="border-amber-300 dark:border-amber-700">
              <CardHeader className="bg-amber-50/50 dark:bg-amber-950/30">
                <CardTitle>Clarification Needed</CardTitle>
                <CardDescription>
                  The LangGraph agent paused via <code>interrupt()</code> because key search
                  parameters were missing or broad. Answer below to resume on thread{" "}
                  <code>{run.thread_id}</code>.
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-5">
                {questions.length > 0 ? (
                  <ul className="mb-4 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
                    {questions.map((q, idx) => (
                      <li key={idx}>{q}</li>
                    ))}
                  </ul>
                ) : null}

                <form onSubmit={handleClarificationSubmit} className="space-y-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Specific Target Role *
                      </label>
                      <Input
                        value={clarifyRole}
                        onChange={(e) => setClarifyRole(e.target.value)}
                        placeholder="e.g. Python Backend Developer"
                        required
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Primary Location *
                      </label>
                      <Input
                        value={clarifyLocation}
                        onChange={(e) => setClarifyLocation(e.target.value)}
                        placeholder="e.g. Bengaluru, India"
                        required
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Seniority (optional)
                      </label>
                      <Input
                        value={clarifySeniority}
                        onChange={(e) => setClarifySeniority(e.target.value)}
                        placeholder="mid / senior"
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Salary Currency (optional)
                      </label>
                      <Input
                        value={clarifyCurrency}
                        onChange={(e) => setClarifyCurrency(e.target.value)}
                        placeholder="INR / GBP / USD"
                      />
                    </div>
                  </div>

                  {clarifyError ? <p className="text-xs text-rose-600">{clarifyError}</p> : null}
                  {resumeMutation.isError ? (
                    <p className="text-xs text-rose-600">{resumeMutation.error.message}</p>
                  ) : null}

                  <div className="flex justify-end">
                    <Button type="submit" disabled={resumeMutation.isPending}>
                      {resumeMutation.isPending ? "Resuming..." : "Submit Clarification & Resume"}
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          </motion.div>
        ) : null}
      </AnimatePresence>

      {/* HITL PAUSE 2: SEARCH PLAN APPROVAL */}
      <AnimatePresence>
        {run.status === "pending_plan_approval" && run.search_plan ? (
          <motion.div
            initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0 }}
          >
            <Card className="border-indigo-300 dark:border-indigo-700">
              <CardHeader className="bg-indigo-50/40 dark:bg-indigo-950/30">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle>Search Plan Approval</CardTitle>
                    <CardDescription>
                      Review or edit the search plan before the agent queries the Adzuna Jobs API.
                    </CardDescription>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setPlanEditing((prev) => !prev)}
                  >
                    {planEditing ? "Cancel Edits" : "Edit Plan"}
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-4 pt-5 text-sm">
                {!planEditing ? (
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Target Role</p>
                      <p className="font-medium text-slate-900 dark:text-slate-100">
                        {run.search_plan.target_role}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Location</p>
                      <p className="font-medium text-slate-900 dark:text-slate-100">
                        {run.search_plan.location}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Seniority & Work Mode
                      </p>
                      <p className="font-medium text-slate-900 dark:text-slate-100">
                        {run.search_plan.seniority} · {run.search_plan.work_mode}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">Search Keywords</p>
                      <p className="font-medium text-slate-900 dark:text-slate-100">
                        {(run.search_plan.search_keywords || []).join(", ")}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Alternative Titles
                      </p>
                      <p className="font-medium text-slate-900 dark:text-slate-100">
                        {(run.search_plan.alternative_job_titles || []).join(", ")}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Breadth / Date / Scope
                      </p>
                      <p className="font-medium text-slate-900 dark:text-slate-100">
                        {run.search_plan.search_breadth} · {run.search_plan.date_range} ·{" "}
                        {run.search_plan.planned_results || 50} max/loc
                      </p>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Target Role
                        </label>
                        <Input value={planRole} onChange={(e) => setPlanRole(e.target.value)} />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Location
                        </label>
                        <Input
                          value={planLocation}
                          onChange={(e) => setPlanLocation(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Seniority
                        </label>
                        <Input
                          value={planSeniority}
                          onChange={(e) => setPlanSeniority(e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Search Breadth
                        </label>
                        <Select
                          value={planBreadth}
                          onChange={(e) =>
                            setPlanBreadth(e.target.value as "narrow" | "standard" | "broad")
                          }
                        >
                          <option value="narrow">Narrow</option>
                          <option value="standard">Standard</option>
                          <option value="broad">Broad</option>
                        </Select>
                      </div>
                    </div>

                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Search Keywords (comma-separated)
                      </label>
                      <Input
                        value={planKeywords}
                        onChange={(e) => setPlanKeywords(e.target.value)}
                      />
                    </div>

                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Alternative Job Titles
                      </label>
                      <div className="mb-2 flex flex-wrap gap-2">
                        {planAltTitles.map((title) => (
                          <Badge key={title} tone="info" className="gap-1">
                            {title}
                            <button
                              type="button"
                              onClick={() =>
                                setPlanAltTitles((prev) => prev.filter((t) => t !== title))
                              }
                              aria-label={`Remove ${title}`}
                            >
                              <X className="h-3 w-3" />
                            </button>
                          </Badge>
                        ))}
                      </div>
                      <div className="flex gap-2">
                        <Input
                          value={newAltTitle}
                          onChange={(e) => setNewAltTitle(e.target.value)}
                          placeholder="Add alternative title"
                        />
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            if (
                              newAltTitle.trim() &&
                              !planAltTitles.includes(newAltTitle.trim())
                            ) {
                              setPlanAltTitles((prev) => [...prev, newAltTitle.trim()]);
                              setNewAltTitle("");
                            }
                          }}
                        >
                          <Plus className="h-4 w-4" />
                        </Button>
                      </div>
                    </div>
                  </div>
                )}

                {run.search_plan.assumptions?.length ? (
                  <div className="rounded-md bg-slate-50 p-3 text-xs text-slate-600 dark:bg-slate-950 dark:text-slate-400">
                    <p className="font-medium text-slate-700 dark:text-slate-300">Assumptions:</p>
                    <ul className="mt-1 list-disc pl-4">
                      {run.search_plan.assumptions.map((a, i) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {resumeMutation.isError ? (
                  <p className="text-xs text-rose-600">{resumeMutation.error.message}</p>
                ) : null}

                <div className="flex justify-end">
                  <Button onClick={handlePlanApprove} disabled={resumeMutation.isPending}>
                    <CheckCircle2 className="mr-2 h-4 w-4" />
                    {resumeMutation.isPending
                      ? "Resuming..."
                      : planEditing
                        ? "Save Edits & Approve Plan"
                        : "Approve & Run Search"}
                  </Button>
                </div>
              </CardContent>
            </Card>
          </motion.div>
        ) : null}
      </AnimatePresence>

      {/* Execution Timeline (from real research_events) */}
      <Card>
        <CardHeader>
          <CardTitle>AI Agent Execution Timeline</CardTitle>
          <CardDescription>
            Live sequence of verified backend events recorded in PostgreSQL (`research_events`).
          </CardDescription>
        </CardHeader>
        <CardContent>
          {eventsQuery.isLoading ? (
            <Skeleton className="h-32 w-full" />
          ) : eventsQuery.isError ? (
            <ErrorState
              message={eventsQuery.error.message}
              onRetry={() => eventsQuery.refetch()}
            />
          ) : !eventsQuery.data?.length ? (
            <p className="text-sm text-slate-500">No execution events recorded yet.</p>
          ) : (
            <ol className="space-y-3 border-l-2 border-slate-200 pl-5 dark:border-slate-700">
              {eventsQuery.data.map((ev, index) => {
                const isLast = index === eventsQuery.data!.length - 1;
                const isFail = ev.event_type.includes("failed");
                const isExpanded = Boolean(expandedSteps[ev.id]);
                const hasMeta =
                  ev.event_metadata && Object.keys(ev.event_metadata).length > 0;

                return (
                  <motion.li
                    key={ev.id}
                    initial={prefersReducedMotion ? false : { opacity: 0, x: -6 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ duration: 0.18 }}
                    className="relative text-sm"
                  >
                    <span
                      className={`absolute -left-[27px] top-1.5 flex h-3 w-3 items-center justify-center rounded-full border-2 border-white dark:border-slate-900 ${
                        isFail
                          ? "bg-rose-600"
                          : isLast && isRunning
                            ? "animate-pulse bg-sky-500"
                            : "bg-emerald-600"
                      }`}
                    />

                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          hasMeta &&
                          setExpandedSteps((prev) => ({ ...prev, [ev.id]: !prev[ev.id] }))
                        }
                        className="flex items-center gap-1.5 text-left font-medium text-slate-900 dark:text-slate-100"
                      >
                        {hasMeta ? (
                          isExpanded ? (
                            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                          ) : (
                            <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                          )
                        ) : null}
                        <span>{ev.message}</span>
                      </button>

                      <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                        {ev.provider ? <Badge tone="neutral">{ev.provider}</Badge> : null}
                        {ev.duration_ms != null ? <span>{ev.duration_ms}ms</span> : null}
                        <span className="flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {new Date(ev.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                    </div>

                    {ev.step_name ? (
                      <p className="mt-0.5 text-xs text-slate-400">Step: {ev.step_name}</p>
                    ) : null}

                    {isExpanded && hasMeta ? (
                      <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                        {Object.entries(ev.event_metadata!).map(([k, v]) => (
                          <span key={k} className="mr-4 inline-block">
                            <strong>{k}:</strong> {String(v)}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </motion.li>
                );
              })}
            </ol>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
