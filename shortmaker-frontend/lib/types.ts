export type JobStatus = "queued" | "processing" | "completed" | "failed";
export type StageStatus = "pending" | "active" | "done" | "error";
export type TargetMode = "auto" | "face";
export type SubtitleStyle = "bold" | "minimal" | "neon" | "none";
export type Quality = "draft" | "standard" | "high";

export interface JobStage {
  id: string;
  label: string;
  status: StageStatus;
  weight: number;
}

export interface ShortClip {
  id: string;
  title: string;
  file: string;
  download: string;
  poster: string;
  duration: number;
  score: number;
  start: number;
  end: number;
  face_ratio: number;
  speech_ratio: number;
  width: number;
  height: number;
  stage: string;
}

export interface SpeakerStat {
  speaker: string;
  duration: number;
}

export interface JobResult {
  job_id: string;
  mode: TargetMode;
  video_folder_name: string;
  total_shorts_generated: number;
  shorts: ShortClip[];
  render_warnings?: string[];
  video: {
    duration: number;
    width: number;
    height: number;
    fps: number;
    size: number;
  };
  speakers: SpeakerStat[];
  target_speaker: string | null;
  speaker_affinity: Record<string, number>;
  profile: { id: string; name: string } | null;
  download_url: string;
}

export interface JobOptions {
  mode: TargetMode;
  profile_id: string | null;
  count: number;
  subtitle_style: SubtitleStyle;
  quality: Quality;
  format: string;
  source_duration?: number;
  source_width?: number;
  source_height?: number;
  source_size?: number;
}

export interface Job {
  id: string;
  filename: string;
  status: JobStatus;
  stage: string;
  progress: number;
  message: string;
  mode: TargetMode;
  options: JobOptions;
  error: string | null;
  created_at: string;
  updated_at: string;
  stages: JobStage[];
  result: JobResult | null;
}

export interface FaceProfile {
  id: string;
  name: string;
  created_at: string;
  photos_count: number;
  thumbnail: string | null;
}

export interface ProfileImageResult {
  index: number;
  ok: boolean;
  error?: string;
  face?: {
    x: number;
    y: number;
    width: number;
    height: number;
    score: number;
  };
  blur?: number;
  extra_faces?: number;
}

export interface SystemStatus {
  engine: {
    ready: boolean;
    models_present: boolean;
    error: string | null;
    threshold: number;
  };
  services: {
    ffmpeg: boolean;
    ffmpeg_version: string | null;
    groq: boolean;
    cloudflare: boolean;
    openrouter: boolean;
    gemini: boolean;
  };
  storage: {
    output_dir: string;
    free_bytes: number;
  };
  operational: boolean;
}

export interface StudioConfig {
  counts: number[];
  qualities: { id: Quality; label: string; width: number; height: number }[];
  subtitle_styles: { id: SubtitleStyle; label: string }[];
  format: string;
  max_upload_bytes?: number;
}

export interface VideoMetadata {
  duration: number;
  width: number;
  height: number;
}
