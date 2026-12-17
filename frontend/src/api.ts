export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(
  /\/$/,
  "",
);
const defaultLegacyAppUrl = import.meta.env.PROD
  ? "https://internship-placement-tracker.onrender.com"
  : "http://127.0.0.1:8000";
export const legacyAppUrl = (
  import.meta.env.VITE_LEGACY_APP_URL ||
  apiBaseUrl ||
  defaultLegacyAppUrl
).replace(/\/$/, "");

type FieldError = { message: string };
type ApiErrorBody = {
  detail?: string;
  errors?: Record<string, FieldError[]>;
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function getCsrfToken(): Promise<string> {
  const response = await fetch(`${apiBaseUrl}/api/auth/csrf/`, {
    credentials: "include",
  });
  if (!response.ok) {
    throw new ApiError("Could not start a secure session. Please try again.", response.status);
  }
  const result = (await response.json()) as { csrfToken: string };
  return result.csrfToken;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
    headers.set("X-CSRFToken", await getCsrfToken());
  }
  if (
    init.body !== undefined &&
    !(init.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    credentials: "include",
    headers,
  });
  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const errorBody = body as ApiErrorBody | null;
    const fieldMessages = Object.values(errorBody?.errors ?? {})
      .flat()
      .map((item) => item.message);
    const message =
      errorBody?.detail ??
      fieldMessages.join(" ") ??
      `Request failed (${response.status}).`;
    throw new ApiError(message, response.status);
  }
  return body as T;
}
