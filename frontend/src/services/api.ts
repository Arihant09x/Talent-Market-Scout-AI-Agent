import axios, { AxiosError } from "axios";
import type {
  ApiErrorPayload,
  HealthResponse,
  JobPosting,
  MarketReport,
  ResearchComparePayload,
  ResearchCreatePayload,
  ResearchEvent,
  ResearchListResponse,
  ResearchRun,
  TokenResponse,
  UserPreferences,
  UserPreferencesUpdatePayload,
  UserProfile,
} from "@/types/api";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const TOKEN_STORAGE_KEY = "tms_access_token";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 25_000,
  headers: {
    "Content-Type": "application/json",
  },
});

let onUnauthorizedCallback: (() => void) | null = null;

export function registerUnauthorizedHandler(cb: () => void): void {
  onUnauthorizedCallback = cb;
}

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorPayload>) => {
    if (error.code === "ECONNABORTED") {
      return Promise.reject(new ApiError("Request timed out. Please try again.", 408, "timeout"));
    }
    if (!error.response) {
      return Promise.reject(
        new ApiError(
          "Unable to reach the backend server. Check that FastAPI is running.",
          0,
          "network_error"
        )
      );
    }

    const status = error.response.status;
    const data = error.response.data;
    let message = data?.error?.message || "An unexpected server error occurred.";
    const code = data?.error?.code || `http_${status}`;

    if (typeof data?.detail === "string") {
      message = data.detail;
    } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
      message = data.detail.map((d) => d.msg || "Validation error").join("; ");
    }

    if (status === 401) {
      setStoredToken(null);
      if (onUnauthorizedCallback) {
        onUnauthorizedCallback();
      }
      message = message || "Your session has expired. Please sign in again.";
    } else if (status === 429) {
      message = "Rate limit exceeded. Please wait briefly before retrying.";
    }

    return Promise.reject(new ApiError(message, status, code));
  }
);

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>("/health");
  return data;
}

export async function registerUser(email: string, password: string): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>("/api/v1/auth/register", {
    email,
    password,
  });
  return data;
}

export async function loginUser(email: string, password: string): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>("/api/v1/auth/login", {
    email,
    password,
  });
  return data;
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  const { data } = await apiClient.get<UserProfile>("/api/v1/auth/me");
  return data;
}

export async function listResearchRuns(limit = 50, offset = 0): Promise<ResearchListResponse> {
  const { data } = await apiClient.get<ResearchListResponse>("/api/v1/research", {
    params: { limit, offset },
  });
  return data;
}

export async function createResearchRun(payload: ResearchCreatePayload): Promise<ResearchRun> {
  const { data } = await apiClient.post<ResearchRun>("/api/v1/research", payload);
  return data;
}

export async function createComparisonRun(payload: ResearchComparePayload): Promise<ResearchRun> {
  const { data } = await apiClient.post<ResearchRun>("/api/v1/research/compare", payload);
  return data;
}

export async function getResearchRun(researchId: string): Promise<ResearchRun> {
  const { data } = await apiClient.get<ResearchRun>(`/api/v1/research/${researchId}`);
  return data;
}

export async function resumeResearchRun(
  researchId: string,
  resumeData: Record<string, unknown>
): Promise<ResearchRun> {
  const { data } = await apiClient.post<ResearchRun>(`/api/v1/research/${researchId}/resume`, {
    resume_data: resumeData,
  });
  return data;
}

export async function getResearchReport(researchId: string): Promise<MarketReport> {
  const { data } = await apiClient.get<MarketReport>(`/api/v1/research/${researchId}/report`);
  return data;
}

export async function getResearchJobs(researchId: string, limit = 100): Promise<JobPosting[]> {
  const { data } = await apiClient.get<JobPosting[]>(`/api/v1/research/${researchId}/jobs`, {
    params: { limit },
  });
  return data;
}

export async function getResearchEvents(researchId: string): Promise<ResearchEvent[]> {
  const { data } = await apiClient.get<ResearchEvent[]>(`/api/v1/research/${researchId}/events`);
  return data;
}

export async function exportResearchPdf(researchId: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(`/api/v1/research/${researchId}/export/pdf`, {
    responseType: "blob",
  });
  return data;
}

export async function exportResearchCsv(researchId: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(`/api/v1/research/${researchId}/export/csv`, {
    responseType: "blob",
  });
  return data;
}

export async function cancelResearchRun(researchId: string): Promise<ResearchRun> {
  const { data } = await apiClient.post<ResearchRun>(`/api/v1/research/${researchId}/cancel`);
  return data;
}

export async function retryResearchRun(researchId: string): Promise<ResearchRun> {
  const { data } = await apiClient.post<ResearchRun>(`/api/v1/research/${researchId}/retry`);
  return data;
}

export async function deleteResearchRun(researchId: string): Promise<void> {
  await apiClient.delete(`/api/v1/research/${researchId}`);
}

export async function getPreferences(): Promise<UserPreferences> {
  const { data } = await apiClient.get<UserPreferences>("/api/v1/preferences");
  return data;
}

export async function updatePreferences(
  payload: UserPreferencesUpdatePayload
): Promise<UserPreferences> {
  const { data } = await apiClient.put<UserPreferences>("/api/v1/preferences", payload);
  return data;
}

export async function deletePreferences(): Promise<void> {
  await apiClient.delete("/api/v1/preferences");
}
