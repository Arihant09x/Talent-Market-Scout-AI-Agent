import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import {
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  Info,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { exportResearchCsv, exportResearchPdf, getResearchReport, getResearchRun } from "@/services/api";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge, Tabs } from "@/components/ui/Tabs";
import { EmptyState, ErrorState } from "@/components/States";

export function ReportPage() {
  const { researchId } = useParams<{ researchId: string }>();
  const [activeTab, setActiveTab] = useState("structured");
  const [expandedEvidence, setExpandedEvidence] = useState<Record<string, boolean>>({});
  const [pdfDownloading, setPdfDownloading] = useState(false);
  const [csvDownloading, setCsvDownloading] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const runQuery = useQuery({
    queryKey: ["research-run", researchId],
    queryFn: () => getResearchRun(researchId!),
    enabled: Boolean(researchId),
  });

  const reportQuery = useQuery({
    queryKey: ["research-report", researchId],
    queryFn: () => getResearchReport(researchId!),
    enabled: Boolean(researchId),
    retry: false,
  });

  const handleExportPdf = async () => {
    if (!researchId) return;
    setExportError(null);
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
    } catch (err: unknown) {
      setExportError(err instanceof Error ? err.message : "Failed to export PDF.");
    } finally {
      setPdfDownloading(false);
    }
  };

  const handleExportCsv = async () => {
    if (!researchId) return;
    setExportError(null);
    setCsvDownloading(true);
    try {
      const blob = await exportResearchCsv(researchId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `talent_market_jobs_${researchId}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err: unknown) {
      setExportError(err instanceof Error ? err.message : "Failed to export CSV.");
    } finally {
      setCsvDownloading(false);
    }
  };

  if (runQuery.isLoading || reportQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-1/2" />
        <Skeleton className="h-36 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (runQuery.isError) {
    return (
      <ErrorState
        title="Could not load research run"
        message={runQuery.error.message}
        onRetry={() => runQuery.refetch()}
      />
    );
  }

  const run = runQuery.data!;
  const canExportPdf = run.status === "completed" || run.status === "completed_limited";

  if (reportQuery.isError || !reportQuery.data?.report_json) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold text-slate-900">
              {run.role || "Market Research Brief"}
            </h1>
            <p className="mt-1 text-sm text-slate-500">{run.original_request}</p>
          </div>
          <Link to={`/research/${run.id}`}>
            <Button variant="outline" size="sm">
              Back to Workspace
            </Button>
          </Link>
        </div>
        <EmptyState
          title="Market report not available yet"
          description={
            run.status === "failed" || run.status === "insufficient_data"
              ? run.error_message || "This run did not produce a report."
              : "Return to the workspace to monitor progress or complete any pending pauses."
          }
          action={
            <Link to={`/research/${run.id}`}>
              <Button size="sm">Open Workspace</Button>
            </Link>
          }
        />
      </div>
    );
  }

  const r = reportQuery.data.report_json;
  const outlookTone =
    r.hiring_outlook.classification === "Favourable"
      ? "success"
      : r.hiring_outlook.classification === "Competitive"
        ? "info"
        : "warning";

  const skillChartData = r.in_demand_skills.slice(0, 10).map((s) => ({
    skill: s.skill,
    count: s.count,
    percentage: s.percentage,
  }));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              {r.report_metadata.role || run.role || "Market Research Brief"}
            </h1>
            <StatusBadge status={run.status} />
            <Badge tone={outlookTone}>Outlook: {r.hiring_outlook.classification}</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {r.report_metadata.location || run.location} · Collected{" "}
            {r.data_source_and_collection_date.collected_at
              ? new Date(r.data_source_and_collection_date.collected_at).toLocaleDateString()
              : "N/A"}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link to={`/research/${run.id}`}>
            <Button variant="outline" size="sm">
              Workspace
            </Button>
          </Link>
          <Button
            variant="outline"
            size="sm"
            disabled={!canExportPdf || csvDownloading}
            onClick={handleExportCsv}
          >
            <Download className="mr-2 h-4 w-4" />
            {csvDownloading ? "Exporting..." : "Export CSV"}
          </Button>
          <Button
            size="sm"
            disabled={!canExportPdf || pdfDownloading}
            onClick={handleExportPdf}
          >
            <Download className="mr-2 h-4 w-4" />
            {pdfDownloading ? "Exporting..." : "Export PDF"}
          </Button>
        </div>
      </div>

      {exportError ? (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          {exportError}
        </div>
      ) : null}

      <Tabs
        tabs={[
          { id: "structured", label: "Structured Brief" },
          { id: "markdown", label: "Markdown Report" },
        ]}
        activeTab={activeTab}
        onChange={setActiveTab}
      />

      {activeTab === "markdown" ? (
        <Card>
          <CardContent className="pt-6">
            <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-800">
              {reportQuery.data.report_markdown || "Markdown not available."}
            </pre>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          {/* A. Report Overview */}
          <Card>
            <CardHeader>
              <CardTitle>Report Overview</CardTitle>
              <CardDescription>
                Original Question: {r.original_research_question}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm leading-relaxed text-slate-700">{r.executive_summary}</p>
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                <strong>Hiring Outlook ({r.hiring_outlook.classification}):</strong>{" "}
                {r.hiring_outlook.justification}
              </div>
              <div className="grid gap-4 text-xs sm:grid-cols-4">
                <div>
                  <p className="text-slate-500">Analyzed Postings</p>
                  <p className="text-sm font-semibold text-slate-900">
                    {r.confidence_and_sample_sizes.total_postings}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Salary Records</p>
                  <p className="text-sm font-semibold text-slate-900">
                    {r.confidence_and_sample_sizes.salary_disclosed}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Overall Confidence</p>
                  <p className="text-sm font-semibold capitalize text-slate-900">
                    {r.confidence_and_sample_sizes.confidence}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Source</p>
                  <p className="text-sm font-semibold uppercase text-slate-900">
                    {r.data_source_and_collection_date.provider || "adzuna"}
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* B. Job Demand */}
          <Card>
            <CardHeader>
              <CardTitle>Job-Posting Demand</CardTitle>
              <CardDescription>
                Total matching postings: {r.job_posting_demand.total_postings}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-6 md:grid-cols-2">
              <div>
                <p className="mb-2 text-xs font-semibold uppercase text-slate-500">
                  Seniority Breakdown
                </p>
                <div className="space-y-1.5 text-sm">
                  {Object.entries(r.seniority_and_work_mode_breakdowns.seniority || {}).map(
                    ([k, v]) => (
                      <div key={k} className="flex justify-between border-b border-slate-100 py-1">
                        <span className="capitalize text-slate-700">{k}</span>
                        <span className="font-medium text-slate-900">{v}</span>
                      </div>
                    )
                  )}
                </div>
              </div>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase text-slate-500">
                  Work-Mode Breakdown
                </p>
                <div className="space-y-1.5 text-sm">
                  {Object.entries(r.seniority_and_work_mode_breakdowns.work_mode || {}).map(
                    ([k, v]) => (
                      <div key={k} className="flex justify-between border-b border-slate-100 py-1">
                        <span className="capitalize text-slate-700">{k}</span>
                        <span className="font-medium text-slate-900">{v}</span>
                      </div>
                    )
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* C. Compensation */}
          <Card>
            <CardHeader>
              <CardTitle>Compensation & Salary Analysis</CardTitle>
              <CardDescription>
                Salary Disclosure Rate: {r.salary_disclosure_rate_percent}%
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-start gap-2 rounded-md border border-indigo-200 bg-indigo-50/50 p-3 text-xs text-indigo-900">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
                <span>
                  Advertised job-posting salary ranges are not guaranteed offers. Currencies and pay
                  periods are never mixed.
                </span>
              </div>

              {r.compensation_and_salary_methodology.currency_groups.length === 0 ? (
                <p className="text-sm text-slate-500">
                  No disclosed salary records were present in the retrieved postings.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-4">Currency / Period</th>
                        <th className="py-2 pr-4">Sample (Clean)</th>
                        <th className="py-2 pr-4">Outliers</th>
                        <th className="py-2 pr-4">Min</th>
                        <th className="py-2 pr-4">Middle 50% (P25–P75)</th>
                        <th className="py-2 pr-4">Median</th>
                        <th className="py-2">Max</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {r.compensation_and_salary_methodology.currency_groups.map((grp) => (
                        <tr key={`${grp.currency}-${grp.pay_period}`}>
                          <td className="py-2.5 pr-4 font-medium text-slate-900">
                            {grp.currency} ({grp.pay_period})
                          </td>
                          <td className="py-2.5 pr-4 text-slate-600">
                            {grp.sample_size} ({grp.clean_sample_size})
                          </td>
                          <td className="py-2.5 pr-4 text-slate-600">{grp.outlier_count}</td>
                          <td className="py-2.5 pr-4 text-slate-700">
                            {grp.min.toLocaleString()}
                          </td>
                          <td className="py-2.5 pr-4 text-slate-700">
                            {grp.p25.toLocaleString()} – {grp.p75.toLocaleString()}
                          </td>
                          <td className="py-2.5 pr-4 font-semibold text-indigo-700">
                            {grp.median.toLocaleString()}
                          </td>
                          <td className="py-2.5 text-slate-700">{grp.max.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <p className="text-xs text-slate-500">
                <strong>Methodology:</strong> {r.compensation_and_salary_methodology.methodology}
              </p>
            </CardContent>
          </Card>

          {/* D. In-Demand Skills */}
          <Card>
            <CardHeader>
              <CardTitle>In-Demand Skills</CardTitle>
              <CardDescription>
                Extracted from job titles and descriptions with synonym grouping
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {skillChartData.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={skillChartData} layout="vertical" margin={{ left: 24 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" allowDecimals={false} stroke="#64748b" fontSize={11} />
                      <YAxis
                        type="category"
                        dataKey="skill"
                        width={110}
                        stroke="#64748b"
                        fontSize={11}
                      />
                      <Tooltip />
                      <Bar dataKey="count" name="Postings" fill="#4f46e5" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-sm text-slate-500">No standardized skills matched.</p>
              )}

              {r.in_demand_skills.length > 0 ? (
                <div className="grid gap-2 sm:grid-cols-2">
                  {r.in_demand_skills.slice(0, 12).map((sk) => (
                    <div
                      key={sk.skill}
                      className="flex items-center justify-between rounded-md border border-slate-100 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-medium text-slate-900">{sk.skill}</span>
                        <span className="ml-2 text-slate-400">
                          [{sk.matched_variants.join(", ")}]
                        </span>
                      </div>
                      <span className="font-medium text-slate-700">
                        {sk.count} ({sk.percentage}%)
                      </span>
                    </div>
                  ))}
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* E. Top Employers */}
          <Card>
            <CardHeader>
              <CardTitle>Top Hiring Employers</CardTitle>
            </CardHeader>
            <CardContent>
              {r.top_employers.length === 0 ? (
                <p className="text-sm text-slate-500">No employer names disclosed.</p>
              ) : (
                <div className="divide-y divide-slate-100 text-sm">
                  {r.top_employers.map((emp) => (
                    <div key={emp.employer} className="flex items-center justify-between py-2.5">
                      <div>
                        <p className="font-medium text-slate-900">{emp.employer}</p>
                        <p className="text-xs text-slate-500">
                          {Object.entries(emp.titles)
                            .map(([t, c]) => `${t} (${c})`)
                            .join(", ")}
                        </p>
                      </div>
                      <Badge tone="neutral">{emp.posting_count} postings</Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Location Comparison (if present) */}
          {r.location_comparison ? (
            <Card>
              <CardHeader>
                <CardTitle>Location Comparison</CardTitle>
                <CardDescription>
                  {r.location_comparison.primary_location} vs.{" "}
                  {r.location_comparison.comparison_location}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-md border border-slate-200 p-3">
                    <p className="font-medium text-slate-900">
                      {r.location_comparison.primary_location}
                    </p>
                    <p className="text-xs text-slate-600">
                      Volume: {r.location_comparison.primary_volume} · Disclosure:{" "}
                      {r.location_comparison.primary_disclosure_rate}%
                    </p>
                  </div>
                  <div className="rounded-md border border-slate-200 p-3">
                    <p className="font-medium text-slate-900">
                      {r.location_comparison.comparison_location}
                    </p>
                    <p className="text-xs text-slate-600">
                      Volume: {r.location_comparison.comparison_volume} · Disclosure:{" "}
                      {r.location_comparison.comparison_disclosure_rate}%
                    </p>
                  </div>
                </div>
                <p className="text-xs text-slate-600">
                  {r.location_comparison.salary_comparison_note}
                </p>
                <p className="text-xs text-slate-500">{r.location_comparison.limitation}</p>
              </CardContent>
            </Card>
          ) : null}

          {/* F. Market Observations & Recommendations */}
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Market Observations</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
                  {r.market_observations.map((obs, idx) => (
                    <li key={idx}>{obs}</li>
                  ))}
                </ul>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Recommendations</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="list-disc space-y-2 pl-5 text-sm text-slate-700">
                  {r.recommendations.map((rec, idx) => (
                    <li key={idx}>{rec}</li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>

          {/* Evidence Viewer */}
          <Card>
            <CardHeader>
              <CardTitle>Evidence Viewer ({r.evidence_references.length})</CardTitle>
              <CardDescription>
                Every insight links directly to verified source job postings.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {r.evidence_references.map((ev) => {
                const isOpen = Boolean(expandedEvidence[ev.evidence_id]);
                return (
                  <div
                    key={ev.evidence_id}
                    className="rounded-md border border-slate-200 bg-white"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedEvidence((prev) => ({
                          ...prev,
                          [ev.evidence_id]: !prev[ev.evidence_id],
                        }))
                      }
                      className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm hover:bg-slate-50"
                    >
                      <div className="flex items-center gap-2.5">
                        {isOpen ? (
                          <ChevronDown className="h-4 w-4 text-slate-400" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-slate-400" />
                        )}
                        <Badge tone="info">{ev.evidence_id}</Badge>
                        <span className="font-medium text-slate-900">{ev.source_job_title}</span>
                        <span className="text-xs text-slate-500">at {ev.employer}</span>
                      </div>
                      <Badge tone="neutral">{ev.confidence_level}</Badge>
                    </button>

                    {isOpen ? (
                      <div className="border-t border-slate-100 bg-slate-50/60 px-4 py-3 text-xs text-slate-600 space-y-1.5">
                        <p>
                          <strong>Finding:</strong> {ev.finding}
                        </p>
                        <p>
                          <strong>Location:</strong> {ev.location} · <strong>Method:</strong>{" "}
                          {ev.method} (n={ev.sample_size})
                        </p>
                        <p>
                          <strong>Limitations:</strong> {ev.limitations}
                        </p>
                        {ev.source_url ? (
                          <a
                            href={ev.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-700"
                          >
                            View Original Posting
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* G. Methodology, Limitations & Provider Metadata */}
          <Card>
            <CardHeader>
              <CardTitle>Limitations & Technical Metadata</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-xs text-slate-600">
              <ul className="list-disc space-y-1 pl-5">
                {r.limitations_and_missing_data.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <p className="font-semibold text-slate-700">LLM Provider Metadata</p>
                <p className="mt-1">
                  Primary: {run.primary_provider || "gemini"} · Fallback:{" "}
                  {run.fallback_provider || "groq"} · Actual Used:{" "}
                  <strong>{r.llm_provider_metadata.provider_used || run.actual_provider_used || "—"}</strong>{" "}
                  ({r.llm_provider_metadata.model_used || "default"})
                  {r.llm_provider_metadata.used_fallback && r.llm_provider_metadata.fallback_reason
                    ? ` · Fallback reason: ${r.llm_provider_metadata.fallback_reason}`
                    : ""}
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
