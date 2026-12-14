import { Link } from "react-router-dom";
import { ArrowRight, BarChart3, CheckCircle2, FileText, GitCompare } from "lucide-react";
import { Button } from "@/components/ui/Button";

export function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <img
              src="/assets/logo-mark.svg"
              alt="Talent Market Scout logo"
              className="h-8 w-8 rounded-md"
            />
            <span className="text-sm font-semibold tracking-tight">Talent Market Scout</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login">
              <Button variant="ghost" size="sm">
                Sign in
              </Button>
            </Link>
            <Link to="/login">
              <Button size="sm">Get Started</Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <section className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
            Evidence-Backed Recruiting Intelligence
          </p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-100 sm:text-4xl">
            AI-powered talent intelligence for smarter hiring decisions.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-slate-600 dark:text-slate-400">
            Submit a target role and location. Talent Market Scout clarifies ambiguous briefs,
            prepares an editable search plan, analyzes live job postings, and produces a
            source-backed market brief in JSON, Markdown, CSV, and PDF.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/login">
              <Button size="lg">
                Launch Research Workspace
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </Link>
          </div>
        </section>

        <section className="mt-16 grid gap-6 md:grid-cols-3">
          <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <CheckCircle2 className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
            <h2 className="mt-3 text-base font-semibold">Human-in-the-Loop Control</h2>
            <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
              Review and edit search plans or answer clarification questions before any job board
              API calls run.
            </p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <BarChart3 className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
            <h2 className="mt-3 text-base font-semibold">Deterministic Compensation & Skills</h2>
            <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
              Currency-separated salary medians with IQR outlier flagging, skill synonym grouping,
              and top hiring employers.
            </p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400">
              <GitCompare className="h-5 w-5" />
              <FileText className="h-5 w-5" />
            </div>
            <h2 className="mt-3 text-base font-semibold">Location Comparison & Exports</h2>
            <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
              Compare two markets independently and export structured PDF briefs or raw job-posting
              CSVs with traceable evidence URLs.
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}
