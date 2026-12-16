import type { VideoMetadata } from "./types";

export interface VideoInspection extends VideoMetadata {
  thumbnail: string | null;
}

function waitForEvent(
  target: HTMLVideoElement,
  event: string,
  timeout = 12000,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = window.setTimeout(() => {
      cleanup();
      reject(new Error(`Timeout pendant le chargement de la vidéo (${event}).`));
    }, timeout);
    const onEvent = () => {
      cleanup();
      resolve();
    };
    const onError = () => {
      cleanup();
      reject(new Error("Impossible de lire cette vidéo."));
    };
    const cleanup = () => {
      window.clearTimeout(timer);
      target.removeEventListener(event, onEvent);
      target.removeEventListener("error", onError);
    };
    target.addEventListener(event, onEvent, { once: true });
    target.addEventListener("error", onError, { once: true });
  });
}

export async function inspectVideo(file: File): Promise<VideoInspection> {
  const url = URL.createObjectURL(file);
  const video = document.createElement("video");
  video.preload = "auto";
  video.muted = true;
  video.playsInline = true;
  video.src = url;
  video.crossOrigin = "anonymous";

  try {
    await waitForEvent(video, "loadedmetadata");
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    const width = video.videoWidth;
    const height = video.videoHeight;

    if (!duration || !width || !height) {
      throw new Error("Métadonnées vidéo illisibles.");
    }

    let thumbnail: string | null = null;
    try {
      const at = Math.min(Math.max(0.2, duration * 0.08), 2);
      video.currentTime = at;
      await waitForEvent(video, "seeked", 8000);
      const canvas = document.createElement("canvas");
      const targetWidth = 640;
      canvas.width = targetWidth;
      canvas.height = Math.round((height / width) * targetWidth);
      const context = canvas.getContext("2d");
      if (context) {
        context.drawImage(video, 0, 0, canvas.width, canvas.height);
        thumbnail = canvas.toDataURL("image/jpeg", 0.82);
      }
    } catch {
      thumbnail = null;
    }

    return { duration, width, height, thumbnail };
  } finally {
    video.removeAttribute("src");
    video.load();
    URL.revokeObjectURL(url);
  }
}
