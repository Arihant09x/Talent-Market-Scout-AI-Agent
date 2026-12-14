import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { deletePreferences, getPreferences, updatePreferences } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Skeleton } from "@/components/ui/Skeleton";
import { ErrorState } from "@/components/States";

const preferencesSchema = z.object({
  preferred_locations_csv: z.string(),
  preferred_job_titles_csv: z.string(),
  preferred_currency: z.string().max(10).optional(),
  preferred_seniority: z.string().max(50).optional(),
  preferred_work_mode: z.string().max(50).optional(),
  preferred_report_style: z.string().max(50).optional(),
  skill_aliases_text: z.string().optional(),
});

type PreferencesFormValues = z.infer<typeof preferencesSchema>;

export function PreferencesPage() {
  const queryClient = useQueryClient();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["preferences"],
    queryFn: getPreferences,
  });

  const { register, handleSubmit, reset } = useForm<PreferencesFormValues>({
    resolver: zodResolver(preferencesSchema),
    defaultValues: {
      preferred_locations_csv: "",
      preferred_job_titles_csv: "",
      preferred_currency: "",
      preferred_seniority: "",
      preferred_work_mode: "",
      preferred_report_style: "executive",
      skill_aliases_text: "",
    },
  });

  useEffect(() => {
    if (data) {
      const aliasText = Object.entries(data.skill_alias_preferences || {})
        .map(([alias, canonical]) => `${alias}=${canonical}`)
        .join(", ");
      reset({
        preferred_locations_csv: data.preferred_locations.join(", "),
        preferred_job_titles_csv: data.preferred_job_titles.join(", "),
        preferred_currency: data.preferred_currency ?? "",
        preferred_seniority: data.preferred_seniority ?? "",
        preferred_work_mode: data.preferred_work_mode ?? "",
        preferred_report_style:
          (data.other_preferences?.preferred_report_style as string) || "executive",
        skill_aliases_text: aliasText,
      });
    }
  }, [data, reset]);

  const saveMutation = useMutation({
    mutationFn: (values: PreferencesFormValues) => {
      const aliases: Record<string, string> = {};
      if (values.skill_aliases_text) {
        for (const pair of values.skill_aliases_text.split(",")) {
          const [k, v] = pair.split("=").map((s) => s.trim());
          if (k && v) aliases[k.toLowerCase()] = v;
        }
      }
      return updatePreferences({
        preferred_locations: values.preferred_locations_csv
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        preferred_job_titles: values.preferred_job_titles_csv
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        preferred_currency: values.preferred_currency?.trim().toUpperCase() || null,
        preferred_seniority: values.preferred_seniority?.trim() || null,
        preferred_work_mode: values.preferred_work_mode?.trim() || null,
        skill_alias_preferences: aliases,
        other_preferences: {
          ...(data?.other_preferences ?? {}),
          preferred_report_style: values.preferred_report_style || "executive",
        },
      });
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["preferences"], updated);
      setStatusMessage("Preferences saved to PostgreSQL and LangGraph Store.");
    },
  });

  const clearMutation = useMutation({
    mutationFn: deletePreferences,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["preferences"] });
      reset({
        preferred_locations_csv: "",
        preferred_job_titles_csv: "",
        preferred_currency: "",
        preferred_seniority: "",
        preferred_work_mode: "",
        preferred_report_style: "executive",
        skill_aliases_text: "",
      });
      setStatusMessage("Preferences cleared.");
    },
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;
  if (isError) return <ErrorState message={error.message} onRetry={() => refetch()} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Preferences</h1>
        <p className="mt-1 text-sm text-slate-500">
          Long-term recruiting defaults scoped to your account. Used as suggestions only—explicit
          request instructions always override them.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Default Research Settings</CardTitle>
          <CardDescription>
            Synced between PostgreSQL (`user_preferences`) and LangGraph `PostgresStore`.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={handleSubmit((values) => {
              setStatusMessage(null);
              saveMutation.mutate(values);
            })}
            className="space-y-4"
          >
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Preferred Locations (comma-separated)
              </label>
              <Input
                placeholder="Bengaluru, India, London, UK"
                {...register("preferred_locations_csv")}
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Preferred Job Roles (comma-separated)
              </label>
              <Input
                placeholder="Python Backend Developer, Platform Engineer"
                {...register("preferred_job_titles_csv")}
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Currency</label>
                <Input placeholder="INR / GBP / USD" {...register("preferred_currency")} />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Seniority</label>
                <Select {...register("preferred_seniority")}>
                  <option value="">None</option>
                  <option value="junior">Junior</option>
                  <option value="mid">Mid-level</option>
                  <option value="senior">Senior</option>
                  <option value="lead">Lead</option>
                </Select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Work Mode</label>
                <Select {...register("preferred_work_mode")}>
                  <option value="">None</option>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="onsite">Onsite</option>
                </Select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Report Style
                </label>
                <Select {...register("preferred_report_style")}>
                  <option value="executive">Executive Brief</option>
                  <option value="detailed">Detailed Analyst</option>
                </Select>
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Skill Synonym Preferences (alias=Canonical, comma-separated)
              </label>
              <Input
                placeholder="k8s=Kubernetes, py=Python"
                {...register("skill_aliases_text")}
              />
            </div>

            {statusMessage ? (
              <p className="text-xs font-medium text-emerald-700">{statusMessage}</p>
            ) : null}
            {saveMutation.isError ? (
              <p className="text-xs text-rose-600">{saveMutation.error.message}</p>
            ) : null}

            <div className="flex justify-between pt-2">
              <Button
                type="button"
                variant="outline"
                disabled={clearMutation.isPending}
                onClick={() => {
                  setStatusMessage(null);
                  clearMutation.mutate();
                }}
              >
                {clearMutation.isPending ? "Clearing..." : "Clear Preferences"}
              </Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Saving..." : "Save Preferences"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
