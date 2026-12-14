import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { createResearchRun, getPreferences, getResearchRun, updatePreferences } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input, Textarea } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";

const researchSchema = z.object({
  original_request: z
    .string()
    .min(5, "Describe the role and market you want to research (at least 5 characters)."),
  role: z.string().optional(),
  alternative_titles_csv: z.string().optional(),
  location: z.string().optional(),
  comparison_location: z.string().optional(),
  seniority: z.string().optional(),
  work_mode: z.string().optional(),
  employment_type: z.string().optional(),
  currency: z.string().max(10).optional(),
  date_range: z.string().optional(),
  search_breadth: z.enum(["narrow", "standard", "broad"]).optional(),
  required_skills_csv: z.string().optional(),
});

type ResearchFormValues = z.infer<typeof researchSchema>;

interface ResearchTemplate {
  name: string;
  role: string;
  alternative_titles_csv: string;
  seniority: string;
  required_skills_csv: string;
  original_request: string;
}

const BUILTIN_TEMPLATES: ResearchTemplate[] = [
  {
    name: "Backend Engineer",
    role: "Python Backend Developer",
    alternative_titles_csv: "Backend Engineer, FastAPI Developer",
    seniority: "mid",
    required_skills_csv: "Python, PostgreSQL, Docker",
    original_request: "Research mid-level Python Backend Developers including salary bands, skills, and top employers.",
  },
  {
    name: "Junior Full Stack Developer",
    role: "Junior Full Stack Developer",
    alternative_titles_csv: "Full Stack Engineer, Junior Software Developer",
    seniority: "junior",
    required_skills_csv: "React, TypeScript, Node.js, SQL",
    original_request: "Research entry-to-junior Full Stack Developer demand, skills, and advertised compensation.",
  },
  {
    name: "Frontend Developer",
    role: "Frontend Developer",
    alternative_titles_csv: "React Developer, UI Engineer",
    seniority: "mid",
    required_skills_csv: "React, TypeScript, Tailwind CSS",
    original_request: "Research Frontend Developer hiring demand, React/TypeScript prevalence, and employers.",
  },
  {
    name: "AI/ML Engineer",
    role: "AI ML Engineer",
    alternative_titles_csv: "Machine Learning Engineer, Applied AI Engineer",
    seniority: "senior",
    required_skills_csv: "Python, PyTorch, LangChain, AWS",
    original_request: "Research AI/ML Engineer demand, compensation benchmarks, and required production skills.",
  },
  {
    name: "DevOps Engineer",
    role: "DevOps Engineer",
    alternative_titles_csv: "Site Reliability Engineer, Platform Engineer",
    seniority: "senior",
    required_skills_csv: "Kubernetes, Terraform, AWS, CI/CD",
    original_request: "Research DevOps and Platform Engineer market demand, cloud skills, and employers.",
  },
];

export function NewResearchPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const duplicateId = searchParams.get("duplicate");
  const queryClient = useQueryClient();

  const prefsQuery = useQuery({
    queryKey: ["preferences"],
    queryFn: getPreferences,
  });

  const duplicateQuery = useQuery({
    queryKey: ["research-run", duplicateId],
    queryFn: () => getResearchRun(duplicateId!),
    enabled: Boolean(duplicateId),
  });

  const {
    register,
    handleSubmit,
    setValue,
    getValues,
    watch,
    formState: { errors },
  } = useForm<ResearchFormValues>({
    resolver: zodResolver(researchSchema),
    defaultValues: {
      date_range: "30d",
      employment_type: "full_time",
      search_breadth: "standard",
    },
  });

  // Pre-fill from duplicate run if ?duplicate=<id> is provided
  useEffect(() => {
    const dup = duplicateQuery.data;
    if (!dup) return;
    setValue("original_request", dup.original_request);
    if (dup.role) setValue("role", dup.role);
    if (dup.location) setValue("location", dup.location);
    if (dup.comparison_location) setValue("comparison_location", dup.comparison_location);
    if (dup.seniority) setValue("seniority", dup.seniority);
    if (dup.work_mode) setValue("work_mode", dup.work_mode);
    if (dup.currency) setValue("currency", dup.currency);
    if (dup.date_range) setValue("date_range", dup.date_range);
    if (dup.search_plan?.alternative_job_titles?.length) {
      setValue("alternative_titles_csv", dup.search_plan.alternative_job_titles.join(", "));
    }
  }, [duplicateQuery.data, setValue]);

  // Pre-fill saved preferences only as defaults when fields are empty
  useEffect(() => {
    if (duplicateId) return;
    const prefs = prefsQuery.data;
    if (!prefs) return;
    if (!getValues("location") && prefs.preferred_locations.length > 0) {
      setValue("location", prefs.preferred_locations[0]);
    }
    if (!getValues("currency") && prefs.preferred_currency) {
      setValue("currency", prefs.preferred_currency);
    }
    if (!getValues("seniority") && prefs.preferred_seniority) {
      setValue("seniority", prefs.preferred_seniority);
    }
    if (!getValues("work_mode") && prefs.preferred_work_mode) {
      setValue("work_mode", prefs.preferred_work_mode);
    }
  }, [prefsQuery.data, duplicateId, getValues, setValue]);

  const savedTemplates =
    ((prefsQuery.data?.other_preferences?.templates as ResearchTemplate[] | undefined) ?? []);

  const applyTemplate = (tpl: ResearchTemplate) => {
    setValue("role", tpl.role);
    setValue("alternative_titles_csv", tpl.alternative_titles_csv);
    setValue("seniority", tpl.seniority);
    setValue("required_skills_csv", tpl.required_skills_csv);
    setValue("original_request", tpl.original_request);
  };

  const saveTemplateMutation = useMutation({
    mutationFn: async () => {
      const v = getValues();
      const prefs = prefsQuery.data;
      if (!prefs || !v.role?.trim()) return;
      const newTpl: ResearchTemplate = {
        name: v.role.trim(),
        role: v.role.trim(),
        alternative_titles_csv: v.alternative_titles_csv || "",
        seniority: v.seniority || "",
        required_skills_csv: v.required_skills_csv || "",
        original_request: v.original_request || `Research ${v.role.trim()} market.`,
      };
      const updatedTemplates = [
        ...savedTemplates.filter((t) => t.name !== newTpl.name),
        newTpl,
      ];
      return updatePreferences({
        preferred_locations: prefs.preferred_locations,
        preferred_currency: prefs.preferred_currency,
        preferred_seniority: prefs.preferred_seniority,
        preferred_work_mode: prefs.preferred_work_mode,
        preferred_job_titles: prefs.preferred_job_titles,
        skill_alias_preferences: prefs.skill_alias_preferences,
        other_preferences: {
          ...prefs.other_preferences,
          templates: updatedTemplates,
        },
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["preferences"] }),
  });

  const mutation = useMutation({
    mutationFn: (values: ResearchFormValues) => {
      const skillsSuffix = values.required_skills_csv?.trim()
        ? ` Focus skills: ${values.required_skills_csv.trim()}.`
        : "";
      return createResearchRun({
        original_request: `${values.original_request.trim()}${skillsSuffix}`,
        role: values.role?.trim() || undefined,
        alternative_job_titles: values.alternative_titles_csv
          ? values.alternative_titles_csv
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : undefined,
        location: values.location?.trim() || undefined,
        comparison_location: values.comparison_location?.trim() || undefined,
        seniority: values.seniority?.trim() || undefined,
        work_mode: values.work_mode?.trim() || undefined,
        employment_type: values.employment_type?.trim() || undefined,
        currency: values.currency?.trim().toUpperCase() || undefined,
        date_range: values.date_range?.trim() || undefined,
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["research-runs"] });
      navigate(`/research/${created.id}`);
    },
  });

  const watchedRole = watch("role");
  const watchedLoc = watch("location");
  const watchedComp = watch("comparison_location");
  const watchedBreadth = watch("search_breadth") || "standard";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
          New Research
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Configure your talent market study. Ambiguous prompts automatically pause for
          clarification before calling Adzuna.
        </p>
      </div>

      {/* Reusable Research Templates */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            Quick Research Templates
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {[...BUILTIN_TEMPLATES, ...savedTemplates].map((tpl) => (
            <Button
              key={tpl.name}
              type="button"
              variant="outline"
              size="sm"
              onClick={() => applyTemplate(tpl)}
            >
              {tpl.name}
            </Button>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Research Parameters</CardTitle>
          <CardDescription>
            Saved preferences pre-fill defaults; explicit entries override them.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit((values) => mutation.mutate(values))} className="space-y-6">
            <div>
              <label
                htmlFor="original_request"
                className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Research Question / Instructions *
              </label>
              <Textarea
                id="original_request"
                placeholder="e.g. Research the market for mid-level Python backend developers in Bengaluru, India, for the latest 90-day period. Include salary ranges in INR, skills, and top employers."
                {...register("original_request")}
              />
              {errors.original_request ? (
                <p className="mt-1 text-xs text-rose-600">{errors.original_request.message}</p>
              ) : null}
            </div>

            <div className="space-y-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Role & Location
              </p>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="role" className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Target Job Role
                  </label>
                  <Input id="role" placeholder="Python Backend Developer" {...register("role")} />
                </div>
                <div>
                  <label
                    htmlFor="alternative_titles_csv"
                    className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
                  >
                    Alternative Job Titles (comma-separated)
                  </label>
                  <Input
                    id="alternative_titles_csv"
                    placeholder="Backend Engineer, FastAPI Developer"
                    {...register("alternative_titles_csv")}
                  />
                </div>
                <div>
                  <label htmlFor="location" className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Primary Location
                  </label>
                  <Input id="location" placeholder="Bengaluru, India" {...register("location")} />
                </div>
                <div>
                  <label
                    htmlFor="comparison_location"
                    className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
                  >
                    Comparison Location (optional)
                  </label>
                  <Input
                    id="comparison_location"
                    placeholder="Hyderabad, India"
                    {...register("comparison_location")}
                  />
                </div>
              </div>
            </div>

            <div className="space-y-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Filters & Search Scope
              </p>
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="seniority" className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Seniority
                  </label>
                  <Select id="seniority" {...register("seniority")}>
                    <option value="">Any / Infer</option>
                    <option value="junior">Junior</option>
                    <option value="mid">Mid-level</option>
                    <option value="senior">Senior</option>
                    <option value="lead">Lead</option>
                    <option value="staff+">Staff+</option>
                  </Select>
                </div>
                <div>
                  <label htmlFor="work_mode" className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Work Mode
                  </label>
                  <Select id="work_mode" {...register("work_mode")}>
                    <option value="">Any</option>
                    <option value="remote">Remote</option>
                    <option value="hybrid">Hybrid</option>
                    <option value="onsite">Onsite</option>
                  </Select>
                </div>
                <div>
                  <label
                    htmlFor="employment_type"
                    className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
                  >
                    Employment Type
                  </label>
                  <Select id="employment_type" {...register("employment_type")}>
                    <option value="full_time">Full-time</option>
                    <option value="contract">Contract</option>
                    <option value="part_time">Part-time</option>
                  </Select>
                </div>
                <div>
                  <label htmlFor="currency" className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Salary Currency
                  </label>
                  <Input id="currency" placeholder="INR / GBP / USD" {...register("currency")} />
                </div>
                <div>
                  <label htmlFor="date_range" className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Date Range
                  </label>
                  <Select id="date_range" {...register("date_range")}>
                    <option value="7d">Last 7 days</option>
                    <option value="30d">Last 30 days</option>
                    <option value="60d">Last 60 days</option>
                    <option value="90d">Last 90 days</option>
                  </Select>
                </div>
                <div>
                  <label
                    htmlFor="search_breadth"
                    className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
                  >
                    Search Breadth
                  </label>
                  <Select id="search_breadth" {...register("search_breadth")}>
                    <option value="narrow">Narrow</option>
                    <option value="standard">Standard (up to 50/loc)</option>
                    <option value="broad">Broad (up to 100/loc)</option>
                  </Select>
                </div>
              </div>

              <div>
                <label
                  htmlFor="required_skills_csv"
                  className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Required Skills (optional, comma-separated)
                </label>
                <Input
                  id="required_skills_csv"
                  placeholder="Python, PostgreSQL, Docker, AWS"
                  {...register("required_skills_csv")}
                />
              </div>
            </div>

            {/* Pre-submission Summary */}
            <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <strong className="text-slate-800 dark:text-slate-200">Estimated Search Scope:</strong>{" "}
              {watchedRole || "Clarified by agent"} in {watchedLoc || "clarified location"}
              {watchedComp ? ` vs. ${watchedComp}` : ""} · Breadth: {watchedBreadth}
            </div>

            {mutation.isError ? (
              <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {mutation.error.message}
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={!watchedRole?.trim() || saveTemplateMutation.isPending}
                onClick={() => saveTemplateMutation.mutate()}
              >
                {saveTemplateMutation.isPending ? "Saving template..." : "Save as Template"}
              </Button>

              <Button type="submit" disabled={mutation.isPending}>
                {mutation.isPending ? "Starting research..." : "Start Market Research"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
