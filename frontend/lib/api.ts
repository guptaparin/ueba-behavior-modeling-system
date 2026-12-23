// The browser calls FastAPI directly: a Next.js proxy can buffer the event stream.
export const API = "http://127.0.0.1:8000/api";

export interface RowError {
  line: number;
  error: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    /** 0 when the backend could not be reached at all. */
    readonly status: number,
    readonly rows: RowError[] = [],
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API + path, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new ApiError("The backend could not be reached.", 0);
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    if (typeof detail === "string") throw new ApiError(detail, response.status);
    throw new ApiError(
      detail?.message ?? `Request failed (${response.status}).`,
      response.status,
      detail?.errors ?? [],
    );
  }
  return response.json() as Promise<T>;
}

export function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return api<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}
