"use client";

import { useEffect, useRef } from "react";

import { cn } from "@/lib/cn";
import { formatBytes, formatDuration } from "@/lib/format";
import type { VideoMetadata } from "@/lib/types";
import { Check, Clock, Film, Maximize, RefreshCw, Trash2 } from "./icons";
import { Badge, Button } from "./ui";

export function VideoPreview({
  file,
  thumbnail,
  metadata,
  onRemove,
  onReplace,
  disabled,
}: {
  file: File;
  thumbnail: string | null;
  metadata: VideoMetadata | null;
  onRemove: () => void;
  onReplace: (file: File) => void;
  disabled?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    const next = URL.createObjectURL(file);
    const video = videoRef.current;
    if (video) {
      video.src = next;
      video.load();
    }
    return () => {
      if (video) {
        video.removeAttribute("src");
        video.load();
      }
      URL.revokeObjectURL(next);
    };
  }, [file]);

  return (
    <div className="glass panel-sheen animate-fade-up relative overflow-hidden rounded-2xl">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px hairline" />
      <div className="space-y-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="grid h-8 w-8 place-items-center rounded-lg border border-green-400/20 bg-green-500/10 text-green-300">
              <Check className="h-4 w-4" />
            </span>
            <div>
              <p className="text-[13px] font-semibold text-ink">
                Vidéo importée
              </p>
              <p className="text-[11px] text-muted">
                Prête pour l&apos;analyse du studio
              </p>
            </div>
          </div>
          <Badge tone="success" className="gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-green-400" />
            Prête
          </Badge>
        </div>

        <div className="relative overflow-hidden rounded-xl border border-white/10 bg-black">
          <video
            ref={videoRef}
            poster={thumbnail ?? undefined}
            controls
            preload="metadata"
            playsInline
            className="aspect-video max-h-[360px] w-full bg-black object-contain"
          />
          <div className="pointer-events-none absolute left-3 top-3 flex items-center gap-1.5 rounded-full border border-white/10 bg-black/55 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-200 backdrop-blur-md">
            <Film className="h-3 w-3 text-purple-300" />
            Aperçu source
          </div>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-start">
          <div className="min-w-0 flex-1">
            <p
              className="truncate text-sm font-medium text-ink"
              title={file.name}
            >
              {file.name}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted">
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-muted" />
                {metadata ? formatDuration(metadata.duration) : "Analyse…"}
              </span>
              <span className="h-3 w-px bg-white/10" />
              <span>{formatBytes(file.size)}</span>
              <span className="h-3 w-px bg-white/10" />
              <span className="inline-flex items-center gap-1.5">
                <Maximize className="h-3.5 w-3.5 text-muted" />
                {metadata
                  ? `${metadata.width} × ${metadata.height}`
                  : "Résolution…"}
              </span>
              <span className="h-3 w-px bg-white/10" />
              <span className="uppercase">
                {file.name.split(".").pop() ?? "vidéo"}
              </span>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <input
              ref={inputRef}
              type="file"
              accept="video/mp4,video/quicktime,video/x-matroska,video/webm,.mp4,.mov,.m4v,.mkv,.webm"
              className="sr-only"
              disabled={disabled}
              onChange={(event) => {
                const next = event.target.files?.[0];
                if (next) onReplace(next);
                event.target.value = "";
              }}
            />
            <Button
              size="sm"
              variant="secondary"
              icon={<RefreshCw />}
              disabled={disabled}
              onClick={() => inputRef.current?.click()}
            >
              Remplacer
            </Button>
            <Button
              size="sm"
              variant="danger"
              disabled={disabled}
              onClick={onRemove}
              aria-label="Supprimer la vidéo"
              className={cn("px-3")}
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
