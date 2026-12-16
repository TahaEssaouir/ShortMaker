import type {
  FaceProfile,
  Job,
  ProfileImageResult,
  StudioConfig,
  SubtitleStyle,
  SystemStatus,
  Quality,
  TargetMode,
} from "./types";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  detail: unknown;
  images?: ProfileImageResult[];

  constructor(
    message: string,
    status: number,
    detail?: unknown,
    images?: ProfileImageResult[],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.images = images;
  }
}

function extractError(payload: unknown): {
  message: string;
  images?: ProfileImageResult[];
} {
  if (typeof payload === "string") return { message: payload };
  if (payload && typeof payload === "object") {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") return { message: detail };
    if (Array.isArray(detail)) {
      const message = detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : String(item),
        )
        .join(" · ");
      return { message: message || "Requête invalide." };
    }
    if (detail && typeof detail === "object") {
      const record = detail as { message?: unknown; images?: unknown };
      return {
        message:
          typeof record.message === "string"
            ? record.message
            : "Requête invalide.",
        images: Array.isArray(record.images)
          ? (record.images as ProfileImageResult[])
          : undefined,
      };
    }
  }
  return { message: "Une erreur inattendue est survenue." };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "Le serveur ShortMaker est injoignable. Vérifiez que le backend FastAPI est démarré sur le port 8000.",
      0,
    );
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const { message, images } = extractError(payload);
    throw new ApiError(message, response.status, payload, images);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function mediaUrl(path: string | null | undefined): string {
  if (!path) return "";
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

export function socketUrl(jobId: string): string {
  const base = API_URL.replace(/^http/i, (value) =>
    value.toLowerCase() === "https" ? "wss" : "ws",
  );
  return `${base}/api/ws/jobs/${jobId}`;
}

export async function getSystemStatus(): Promise<SystemStatus> {
  return request<SystemStatus>("/api/system/status");
}

export async function getStudioConfig(): Promise<StudioConfig> {
  return request<StudioConfig>("/api/system/config");
}

export async function listProfiles(): Promise<FaceProfile[]> {
  const data = await request<{ profiles: FaceProfile[] }>("/api/faces/profiles");
  return data.profiles;
}

export async function createProfile(
  name: string,
  photos: File[],
): Promise<{ profile: FaceProfile; images: ProfileImageResult[] }> {
  const form = new FormData();
  form.append("name", name);
  for (const photo of photos) {
    form.append("photos", photo, photo.name);
  }
  return request<{ profile: FaceProfile; images: ProfileImageResult[] }>(
    "/api/faces/profiles",
    { method: "POST", body: form },
  );
}

export async function deleteProfile(profileId: string): Promise<void> {
  await request(`/api/faces/profiles/${profileId}`, { method: "DELETE" });
}

export interface CreateJobInput {
  file: File;
  mode: TargetMode;
  profileId: string | null;
  count: number;
  subtitleStyle: SubtitleStyle;
  quality: Quality;
}

export async function createJob(input: CreateJobInput): Promise<Job> {
  const form = new FormData();
  form.append("file", input.file, input.file.name);
  form.append("mode", input.mode);
  if (input.mode === "face" && input.profileId) {
    form.append("profile_id", input.profileId);
  }
  form.append("count", String(input.count));
  form.append("subtitle_style", input.subtitleStyle);
  form.append("quality", input.quality);
  const data = await request<{ job: Job }>("/api/jobs", {
    method: "POST",
    body: form,
  });
  return data.job;
}

export async function getJob(jobId: string): Promise<Job> {
  const data = await request<{ job: Job }>(`/api/jobs/${jobId}`);
  return data.job;
}
