import { expect, test } from "@playwright/test";

const MOCK_USER = {
  id: "user-1",
  email: "recruiter@example.com",
  created_at: "2026-12-13T00:00:00Z",
  updated_at: "2026-12-13T00:00:00Z",
};

const MOCK_REPORT_JSON = {
  report_metadata: {
    research_id: "res-1",
    thread_id: "thread-1",
    role: "Python Backend Developer",
    location: "Bengaluru, India",
    limited_sample: false,
  },
  original_research_question: "Research Python Backend Developer in Bengaluru, India",
  executive_summary: "Strong demand for Python Backend Developers in Bengaluru.",
  hiring_outlook: {
    classification: "Competitive",
    justification: "Steady demand across SaaS employers with 45% salary disclosure.",
  },
  research_scope_and_assumptions: { location: "Bengaluru, India" },
  job_posting_demand: { total_postings: 12 },
  compensation_and_salary_methodology: {
    total_postings: 12,
    disclosed_count: 5,
    disclosure_rate_percent: 41.7,
    currency_groups: [
      {
        currency: "INR",
        pay_period: "annual",
        sample_size: 5,
        clean_sample_size: 5,
        outlier_count: 0,
        outlier_values: [],
        min: 1200000,
        p25: 1400000,
        median: 1650000,
        p75: 2000000,
        max: 2400000,
      },
    ],
    methodology: "Advertised midpoints grouped by currency and pay period.",
  },
  salary_disclosure_rate_percent: 41.7,
  in_demand_skills: [
    { skill: "Python", count: 12, percentage: 100, matched_variants: ["Python"] },
    { skill: "PostgreSQL", count: 8, percentage: 66.7, matched_variants: ["Postgres"] },
  ],
  top_employers: [{ employer: "Acme Tech", posting_count: 3, titles: { "Python Dev": 3 } }],
  seniority_and_work_mode_breakdowns: {
    seniority: { mid: 8, senior: 4 },
    work_mode: { hybrid: 7, remote: 5 },
  },
  location_comparison: null,
  market_observations: ["PostgreSQL and FastAPI appear frequently."],
  recommendations: ["Target mid-level engineers with hybrid flexibility."],
  confidence_and_sample_sizes: { total_postings: 12, salary_disclosed: 5, confidence: "medium" },
  evidence_references: [
    {
      evidence_id: "EV-001",
      finding: "Active Python posting at Acme Tech",
      source_job_title: "Python Backend Developer",
      employer: "Acme Tech",
      location: "Bengaluru, India",
      source_url: "https://example.com/job/1",
      supporting_values: {},
      method: "Adzuna",
      sample_size: 12,
      confidence_level: "medium",
      limitations: "Public postings only.",
    },
  ],
  limitations_and_missing_data: ["Advertised ranges are not guaranteed offers."],
  data_source_and_collection_date: { provider: "adzuna", collected_at: "2026-12-13T00:00:00Z" },
  llm_provider_metadata: { provider_used: "gemini", model_used: "gemini-2.5-flash", used_fallback: false },
};

test.describe("Talent Market Scout UI", () => {
  test("public landing page renders and redirects unauthenticated dashboard access to /login", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /AI-powered talent intelligence/i })).toBeVisible();
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "index, follow");

    await page.route("**/api/v1/auth/login", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ access_token: "tok-123", token_type: "bearer", user: MOCK_USER }),
      });
    });
    await page.route("**/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          status: "ok",
          environment: "test",
          database: { status: "ok", detail: "connected" },
          llm: {
            primary_provider: "gemini",
            primary_model: "gemini-2.5-flash",
            primary_configured: true,
            fallback_provider: "groq",
            fallback_model: "llama-3.3-70b-versatile",
            fallback_configured: true,
          },
        }),
      });
    });
    await page.route("**/api/v1/research**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [], total: 0 }),
      });
    });

    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex, nofollow");

    await page.getByPlaceholder("recruiter@company.com").fill("recruiter@example.com");
    await page.getByPlaceholder("At least 8 characters").fill("StrongPass123!");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  });

  test("full research flow: form validation, clarification, plan edit/approval, report, evidence & PDF", async ({
    page,
  }) => {
    await page.addInitScript(() => localStorage.setItem("tms_access_token", "tok-123"));

    let runStatus = "pending_clarification";
    await page.route("**/api/v1/auth/me", (r) => r.fulfill({ status: 200, json: MOCK_USER }));
    await page.route("**/api/v1/preferences", (r) =>
      r.fulfill({
        status: 200,
        json: {
          id: "p1",
          user_id: "user-1",
          preferred_locations: ["Bengaluru, India"],
          preferred_currency: "INR",
          preferred_seniority: "mid",
          preferred_work_mode: "hybrid",
          preferred_job_titles: [],
          skill_alias_preferences: {},
          other_preferences: {},
          created_at: "2026-12-13T00:00:00Z",
          updated_at: "2026-12-13T00:00:00Z",
        },
      })
    );
    await page.route("**/api/v1/research", async (route) => {
      if (route.request().method() === "POST") {
        await route.fulfill({
          status: 201,
          json: {
            id: "res-1",
            user_id: "user-1",
            original_request: "Find developers",
            status: "pending",
            current_step: "queued",
            thread_id: "thread-1",
            retry_count: 0,
            postings_fetched: 0,
            duplicates_removed: 0,
            created_at: "2026-12-13T00:00:00Z",
            updated_at: "2026-12-13T00:00:00Z",
          },
        });
      } else {
        await route.fulfill({ status: 200, json: { items: [], total: 0 } });
      }
    });
    await page.route("**/api/v1/research/res-1", (r) =>
      r.fulfill({
        status: 200,
        json: {
          id: "res-1",
          user_id: "user-1",
          original_request: "Find developers",
          status: runStatus,
          current_step: runStatus,
          thread_id: "thread-1",
          role: "Python Backend Developer",
          location: "Bengaluru, India",
          clarification_data: { questions: ["Which specific job role?"] },
          search_plan: {
            target_role: "Python Backend Developer",
            alternative_job_titles: ["Python Backend Developer"],
            location: "Bengaluru, India",
            seniority: "mid",
            work_mode: "hybrid",
            search_keywords: ["Python Backend Developer"],
            date_range: "30d",
            currency: "INR",
            search_breadth: "standard",
            assumptions: ["Advertised ranges only."],
          },
          postings_fetched: 12,
          duplicates_removed: 0,
          retry_count: 0,
          primary_provider: "gemini",
          fallback_provider: "groq",
          actual_provider_used: "gemini",
          created_at: "2026-12-13T00:00:00Z",
          updated_at: "2026-12-13T00:00:00Z",
        },
      })
    );
    await page.route("**/api/v1/research/res-1/events", (r) =>
      r.fulfill({
        status: 200,
        json: [
          {
            id: "ev-1",
            research_id: "res-1",
            event_type: "clarification_prepared",
            step_name: "prepare_clarification",
            message: "Prepared 1 clarification question(s).",
            created_at: "2026-12-13T00:00:00Z",
          },
        ],
      })
    );
    await page.route("**/api/v1/research/res-1/jobs", (r) => r.fulfill({ status: 200, json: [] }));
    await page.route("**/api/v1/research/res-1/resume", async (route) => {
      runStatus = runStatus === "pending_clarification" ? "pending_plan_approval" : "completed";
      await route.fulfill({ status: 202, json: { id: "res-1", status: "running" } });
    });
    await page.route("**/api/v1/research/res-1/report", (r) =>
      r.fulfill({
        status: 200,
        json: {
          id: "rep-1",
          research_id: "res-1",
          report_json: MOCK_REPORT_JSON,
          report_markdown: "# Talent Market Brief\nStrong demand.",
          created_at: "2026-12-13T00:00:00Z",
        },
      })
    );
    await page.route("**/api/v1/research/res-1/export/pdf", (r) =>
      r.fulfill({ status: 200, contentType: "application/pdf", body: "%PDF-1.4 fake" })
    );

    // 1. New Research validation
    await page.goto("/research/new");
    await page.getByRole("button", { name: "Start Market Research" }).click();
    await expect(page.getByText(/at least 5 characters/i)).toBeVisible();

    await page.getByLabel(/Research Question/i).fill("Find developers");
    await page.getByRole("button", { name: "Start Market Research" }).click();

    // 2. Clarification pause
    await expect(page.getByText("Clarification Needed")).toBeVisible();
    await page.getByRole("button", { name: "Submit Clarification & Resume" }).click();

    // 3. Search Plan approval + edit
    await expect(page.getByText("Search Plan Approval")).toBeVisible();
    await page.getByRole("button", { name: "Edit Plan" }).click();
    await page.getByRole("button", { name: "Save Edits & Approve Plan" }).click();

    // 4. Open Full Report + Evidence + PDF/CSV + Dark Mode Toggle
    await expect(page.getByRole("button", { name: "Open Full Report" })).toBeVisible();
    await page.getByRole("button", { name: "Open Full Report" }).click();
    await expect(page.getByText("Report Overview")).toBeVisible();
    await expect(page.getByRole("button", { name: "Export CSV" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Export PDF" })).toBeVisible();
    await expect(page.getByText("EV-001")).toBeVisible();
    await page.getByText("EV-001").click();
    await expect(page.getByText("View Original Posting")).toBeVisible();

    await page.getByRole("button", { name: "Switch to dark mode" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
  });

  test("mobile navigation drawer opens and navigates", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.addInitScript(() => localStorage.setItem("tms_access_token", "tok-123"));
    await page.route("**/api/v1/auth/me", (r) => r.fulfill({ status: 200, json: MOCK_USER }));
    await page.route("**/health", (r) =>
      r.fulfill({
        status: 200,
        json: {
          status: "ok",
          environment: "test",
          database: { status: "ok", detail: "connected" },
          llm: {
            primary_provider: "gemini",
            primary_model: "gemini-2.5-flash",
            primary_configured: true,
            fallback_provider: "groq",
            fallback_model: "llama-3.3-70b-versatile",
            fallback_configured: true,
          },
        },
      })
    );
    await page.route("**/api/v1/research**", (r) =>
      r.fulfill({ status: 200, json: { items: [], total: 0 } })
    );

    await page.goto("/dashboard");
    await page.getByRole("button", { name: "Open navigation" }).click();
    await page.getByRole("link", { name: "Research History" }).click();
    await expect(page).toHaveURL(/\/history/);
  });
});
