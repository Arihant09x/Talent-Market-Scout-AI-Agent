import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Link, useNavigate } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { createComparisonRun, getResearchReport, listResearchRuns } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { StatusBadge } from "@/components/ui/Tabs";

const compareSchema = z.object({
  role: z.string().min(2, "Enter a target role."),
  location: z.string().min(2, "Enter Location A."),
  comparison_location: z.string().min(2, "Enter Location B."),
  seniority: z.string().optional(),
  work_mode: z.string().optional(),
  date_range: z.string().optional(),
  currency: z.string().max(10).optional(),
});

type CompareFormValues = z.infer<typeof compareSchema>;

export function CompareLocationsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<CompareFormValues>({
    resolver: zodResolver(compareSchema),
    defaultValues: {
      date_range: "30d",
    },
  });

  const historyQuery = useQuery({
    queryKey: ["research-runs", 50, 0],
    queryFn: () => listResearchRuns(50, 0),
  });

  const latestComparisonRun = historyQuery.data?.items.find(
    (r) => r.comparison_location && (r.status === "completed" || r.status === "completed_limited")
  );

  const latestReportQuery = useQuery({
    queryKey: ["research-report", latestComparisonRun?.id],
    queryFn: () => getResearchReport(latestComparisonRun!.id),
    enabled: Boolean(latestComparisonRun?.id),
  });

  const mutation = useMutation({
    mutationFn: (values: CompareFormValues) =>
      createComparisonRun({
        role: values.role.trim(),
        location: values.location.trim(),
        comparison_location: values.comparison_location.trim(),
        seniority: values.seniority?.trim() || undefined,
        work_mode: values.work_mode?.trim() || undefined,
        date_range: values.date_range?.trim() || "30d",
        currency: values.currency?.trim().toUpperCase() || undefined,
      }),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["research-runs"] });
      navigate(`/research/${created.id}`);
    },
  });

  const comparison = latestReportQuery.data?.report_json?.location_comparison;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Compare Locations</h1>
        <p className="mt-1 text-sm text-slate-500">
          Run independent Adzuna searches for two locations using equivalent role and seniority
          parameters. Currencies are never mixed.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Launch Two-Location Comparison</CardTitle>
          <CardDescription>
            Submits to <code>POST /api/v1/research/compare</code> and opens the live workspace.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit((values) => mutation.mutate(values))} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Target Role *
                </label>
                <Input placeholder="Python Backend Developer" {...register("role")} />
                {errors.role ? (
                  <p className="mt-1 text-xs text-rose-600">{errors.role.message}</p>
                ) : null}
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Location A *
                </label>
                <Input placeholder="Bengaluru, India" {...register("location")} />
                {errors.location ? (
                  <p className="mt-1 text-xs text-rose-600">{errors.location.message}</p>
                ) : null}
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Location B *
                </label>
                <Input placeholder="Hyderabad, India" {...register("comparison_location")} />
                {errors.comparison_location ? (
                  <p className="mt-1 text-xs text-rose-600">
                    {errors.comparison_location.message}
                  </p>
                ) : null}
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Seniority</label>
                <Select {...register("seniority")}>
                  <option value="">Any</option>
                  <option value="junior">Junior</option>
                  <option value="mid">Mid-level</option>
                  <option value="senior">Senior</option>
                </Select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Work Mode</label>
                <Select {...register("work_mode")}>
                  <option value="">Any</option>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="onsite">Onsite</option>
                </Select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Date Range</label>
                <Select {...register("date_range")}>
                  <option value="30d">30 days</option>
                  <option value="60d">60 days</option>
                  <option value="90d">90 days</option>
                </Select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Currency</label>
                <Input placeholder="Optional (INR/GBP)" {...register("currency")} />
              </div>
            </div>

            {mutation.isError ? (
              <p className="text-xs text-rose-600">{mutation.error.message}</p>
            ) : null}

            <div className="flex justify-end">
              <Button type="submit" disabled={mutation.isPending}>
                {mutation.isPending ? "Creating comparison..." : "Compare Locations"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {comparison && latestComparisonRun ? (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>
                  Latest Comparison: {comparison.primary_location} vs.{" "}
                  {comparison.comparison_location}
                </CardTitle>
                <CardDescription>{comparison.salary_comparison_note}</CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={latestComparisonRun.status} />
                <Link
                  to={`/research/${latestComparisonRun.id}/report`}
                  className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                >
                  Full Report
                </Link>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={[
                    {
                      metric: "Posting Volume",
                      locationA: comparison.primary_volume,
                      locationB: comparison.comparison_volume,
                    },
                    {
                      metric: "Salary Disclosure (%)",
                      locationA: comparison.primary_disclosure_rate,
                      locationB: comparison.comparison_disclosure_rate,
                    },
                  ]}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="metric" stroke="#64748b" fontSize={12} />
                  <YAxis stroke="#64748b" fontSize={12} />
                  <Tooltip />
                  <Bar
                    dataKey="locationA"
                    name={comparison.primary_location}
                    fill="#4f46e5"
                    radius={[4, 4, 0, 0]}
                  />
                  <Bar
                    dataKey="locationB"
                    name={comparison.comparison_location}
                    fill="#94a3b8"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs text-slate-500">{comparison.limitation}</p>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
