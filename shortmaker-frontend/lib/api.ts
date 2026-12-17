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

interface UploadSession {
  upload_id: string;
  chunk_size: number;
  received: number;
  size: number;
}

async function readUploadStatus(uploadId: string): Promise<UploadSession> {
  return request<UploadSession>(`/api/uploads/${uploadId}`);
}

async function putUploadChunk(
  uploadId: string,
  offset: number,
  chunk: Blob,
): Promise<number> {
  let lastError: unknown = null;
  for (let attempt = 0; attempt < 12; attempt += 1) {
    try {
      const response = await fetch(
        `${API_URL}/api/uploads/${uploadId}?offset=${offset}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/octet-stream" },
          body: chunk,
          cache: "no-store",
        },
      );
      if (response.ok) {
        const payload = (await response.json()) as { received: number };
        return payload.received;
      }
      if (response.status === 409) {
        const status = await readUploadStatus(uploadId);
        return status.received;
      }
      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      const { message } = extractError(payload);
      throw new ApiError(message, response.status, payload);
    } catch (error) {
      lastError = error;
      if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
        throw error;
      }
      try {
        const status = await readUploadStatus(uploadId);
        if (status.received > offset) return status.received;
      } catch {
        // The status check failed too; retry the chunk.
      }
      await new Promise((resolve) =>
        setTimeout(resolve, Math.min(15000, 1000 * 2 ** attempt)),
      );
    }
  }
  if (lastError instanceof ApiError) throw lastError;
  throw new ApiError(
    "L'envoi de la vidéo a été interrompu. Vérifiez la connexion puis relancez la génération.",
    0,
  );
}

export async function createJob(
  input: CreateJobInput,
  onProgress?: (sent: number, total: number) => void,
): Promise<Job> {
  const session = await request<UploadSession>("/api/uploads", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      filename: input.file.name,
      size: input.file.size,
    }),
  });

  const chunkSize = session.chunk_size || 8 * 1024 * 1024;
  let offset = session.received;
  onProgress?.(offset, input.file.size);

  while (offset < input.file.size) {
    const end = Math.min(input.file.size, offset + chunkSize);
    const received = await putUploadChunk(
      session.upload_id,
      offset,
      input.file.slice(offset, end),
    );
    if (received <= offset) {
      throw new ApiError("L'envoi de la vidéo n'avance plus.", 0);
    }
    offset = received;
    onProgress?.(offset, input.file.size);
  }

  const form = new FormData();
  form.append("mode", input.mode);
  if (input.mode === "face" && input.profileId) {
    form.append("profile_id", input.profileId);
  }
  form.append("count", String(input.count));
  form.append("subtitle_style", input.subtitleStyle);
  form.append("quality", input.quality);
  const data = await request<{ job: Job }>(
    `/api/uploads/${session.upload_id}/complete`,
    { method: "POST", body: form },
  );
  return data.job;
}

export async function getJob(jobId: string): Promise<Job> {
  const data = await request<{ job: Job }>(`/api/jobs/${jobId}`);
  return data.job;
}
