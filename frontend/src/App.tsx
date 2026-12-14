import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { ThemeProvider } from "@/hooks/useTheme";
import { AppShell } from "@/layouts/AppShell";
import { LoadingState } from "@/components/States";
import { LandingPage } from "@/pages/LandingPage";
import { AuthPage } from "@/pages/AuthPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { NewResearchPage } from "@/pages/NewResearchPage";
import { ResearchWorkspacePage } from "@/pages/ResearchWorkspacePage";
import { ResearchHistoryPage } from "@/pages/ResearchHistoryPage";
import { CompareLocationsPage } from "@/pages/CompareLocationsPage";
import { PreferencesPage } from "@/pages/PreferencesPage";
import { ReportPage } from "@/pages/ReportPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      refetchOnWindowFocus: false,
    },
  },
});

function RouteMetaManager() {
  const { pathname } = useLocation();

  useEffect(() => {
    const isPublicLanding = pathname === "/";
    let robotsMeta = document.querySelector<HTMLMetaElement>('meta[name="robots"]');
    if (!robotsMeta) {
      robotsMeta = document.createElement("meta");
      robotsMeta.name = "robots";
      document.head.appendChild(robotsMeta);
    }
    robotsMeta.content = isPublicLanding ? "index, follow" : "noindex, nofollow";

    const titles: Record<string, string> = {
      "/": "Talent Market Scout | AI-Powered Talent Market Intelligence",
      "/login": "Sign In | Talent Market Scout",
      "/dashboard": "Dashboard | Talent Market Scout",
      "/research/new": "New Research | Talent Market Scout",
      "/history": "Research History | Talent Market Scout",
      "/compare": "Compare Locations | Talent Market Scout",
      "/preferences": "Preferences | Talent Market Scout",
    };
    document.title = titles[pathname] || "Research Workspace | Talent Market Scout";
  }, [pathname]);

  return null;
}

function AppRoutes() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6 dark:bg-slate-950">
        <div className="w-full max-w-sm">
          <LoadingState message="Checking session..." />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        <RouteMetaManager />
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<AuthPage />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </>
    );
  }

  return (
    <>
      <RouteMetaManager />
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/login" element={<Navigate to="/dashboard" replace />} />
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/research/new" element={<NewResearchPage />} />
          <Route path="/research/:researchId" element={<ResearchWorkspacePage />} />
          <Route path="/research/:researchId/report" element={<ReportPage />} />
          <Route path="/history" element={<ResearchHistoryPage />} />
          <Route path="/compare" element={<CompareLocationsPage />} />
          <Route path="/preferences" element={<PreferencesPage />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Routes>
    </>
  );
}

export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

export default App;
