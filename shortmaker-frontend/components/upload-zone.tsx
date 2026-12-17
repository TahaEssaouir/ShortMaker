"use client";

import { useRef, useState } from "react";

import { cn } from "@/lib/cn";
import { formatBytes } from "@/lib/format";
import { Film, ImagePlus, ShieldCheck, Sparkles, UploadCloud } from "./icons";

export const MAX_FILE_BYTES = 10 * 1024 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".mp4", ".mov", ".m4v", ".mkv", ".webm"];

export function uploadLimitLabel(bytes: number): string {
  const gigabytes = bytes / 1024 ** 3;
  if (Number.isInteger(gigabytes)) return `${gigabytes} Go`;
  return formatBytes(bytes);
}

export function validateVideoFile(
  file: File,
  maxBytes: number = MAX_FILE_BYTES,
): string | null {
  const extension = `.${file.name.split(".").pop()?.toLowerCase() ?? ""}`;
  if (!ACCEPTED_EXTENSIONS.includes(extension)) {
    return "Format non supporté. Importez un fichier MP4, MOV, MKV ou WebM.";
  }
  if (file.size > maxBytes) {
    return `Fichier trop volumineux (${formatBytes(file.size)}). La limite est de ${uploadLimitLabel(maxBytes)}.`;
  }
  if (file.size === 0) {
    return "Ce fichier est vide.";
  }
  return null;
}

export function UploadZone({
  onFile,
  onError,
  disabled,
  maxFileBytes = MAX_FILE_BYTES,
}: {
  onFile: (file: File) => void;
  onError: (message: string) => void;
  disabled?: boolean;
  maxFileBytes?: number;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);

  const accept = (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    const error = validateVideoFile(file, maxFileBytes);
    if (error) {
      onError(error);
      return;
    }
    onFile(file);
  };

  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-label="Importer une vidéo"
      aria-disabled={disabled}
      onClick={() => {
        if (!disabled) inputRef.current?.click();
      }}
      onKeyDown={(event) => {
        if (disabled) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          inputRef.current?.click();
        }
      }}
      onDragEnter={(event) => {
        event.preventDefault();
        dragDepth.current += 1;
        if (!disabled) setDragging(true);
      }}
      onDragOver={(event) => {
        event.preventDefault();
        event.dataTransfer.dropEffect = "copy";
      }}
      onDragLeave={(event) => {
        event.preventDefault();
        dragDepth.current = Math.max(0, dragDepth.current - 1);
        if (dragDepth.current === 0) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        dragDepth.current = 0;
        setDragging(false);
        if (!disabled) accept(event.dataTransfer.files);
      }}
      className={cn(
        "upload-stage group relative flex min-h-[360px] cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border px-5 py-10 text-center transition-all duration-300 sm:min-h-[420px]",
        dragging
          ? "drop-glow border-accent/70 bg-accent/15"
          : "border-accent/30 hover:border-accent/60",
        disabled && "cursor-not-allowed opacity-60",
      )}
    >
      <input
        ref={inputRef}
        type="file"
        accept="video/mp4,video/quicktime,video/x-matroska,video/webm,.mp4,.mov,.m4v,.mkv,.webm"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        disabled={disabled}
        onChange={(event) => {
          accept(event.target.files);
          event.target.value = "";
        }}
      />

      <div aria-hidden="true" className="clip-stack">
        <span className="clip-frame clip-back" />
        <span className="clip-frame clip-middle" />
        <span className="clip-frame clip-front"><Film className="h-7 w-7" /></span>
      </div>

      <h2 className="relative z-10 mt-7 font-display text-[22px] font-semibold tracking-[-0.02em] text-ink sm:text-2xl">
        {dragging ? "Déposez votre vidéo" : "Glissez votre vidéo longue ici"}
      </h2>
      <p className="relative z-10 mt-2 max-w-md text-sm leading-relaxed text-muted">
        Podcasts, interviews, conférences, formations — ShortMaker identifie les
        meilleurs moments et les transforme en Shorts verticaux.
      </p>

      <span className="btn-primary relative z-10 mt-6 inline-flex h-11 items-center gap-2.5 rounded-xl px-5 text-sm font-semibold text-accent-ink transition group-hover:brightness-110">
        <UploadCloud className="h-4 w-4" />
        Sélectionner une vidéo
      </span>

      <div className="relative z-10 mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="h-3.5 w-3.5 text-muted" />
          Traitement sécurisé
        </span>
        <span className="inline-flex items-center gap-1.5">
          <ImagePlus className="h-3.5 w-3.5 text-muted" />
          Export 1080 × 1920
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Sparkles className="h-3.5 w-3.5 text-muted" />
          Recadrage centré
        </span>
      </div>

      <p className="relative z-10 mt-4 text-[11px] text-muted">
        MP4, MOV, MKV, WebM · jusqu&apos;à {uploadLimitLabel(maxFileBytes)}
      </p>
    </div>
  );
}
