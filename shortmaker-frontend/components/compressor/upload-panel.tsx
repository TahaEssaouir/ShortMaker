"use client";

import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Download, FileVideo, Loader2, Pause, Play, Plus, RotateCcw, Upload, X } from "./icons";

import { MAX_FILE_BYTES, uploadLimitLabel } from "@/components/upload-zone";
import { Button, buttonVariants } from "./button";
import type { UploadProgress } from "@/hooks/use-compressor-upload";
import { api, type JobSnapshot } from "@/lib/compressor-api";
import { extensionOf, formatBytes, formatDuration, formatNumber, formatPercent } from "@/lib/compressor-format";

const ACCEPT = ".mp4,.mov,.mxf,.m4v,.mts,.m2ts,.avi,.mkv,.webm,video/*";
const FORMATS = ["MP4", "MOV", "MXF", "MTS", "M2TS", "MKV", "AVI"];

export interface FileInfo {
  name: string;
  size: number;
  type?: string;
}

export interface QueueEntry {
  key: string;
  file: FileInfo;
  upload: UploadProgress | undefined;
  ready: boolean;
  job: JobSnapshot | null;
  jobError: string | null;
}

interface UploadPanelProps {
  entries: QueueEntry[];
  selected: string | null;
  onAdd: (files: File[]) => void;
  onSelect: (key: string) => void;
  onRemove: (key: string) => void;
  onPause: (key: string) => void;
  onResume: (key: string) => void;
  maxFileBytes?: number;
}

function Status({ entry }: { entry: QueueEntry }) {
  const { upload, job, ready, jobError } = entry;
  if (job) {
    if (job.status === "completed" && job.result) {
      return (
        <span className="flex items-center gap-1.5 text-ok">
          <CheckCircle2 className="size-3.5" /> Terminé
          {job.result.reduction_percent > 0 ? ` · −${formatNumber(job.result.reduction_percent, 1)} %` : ""}
        </span>
      );
    }
    if (job.status === "queued") {
      return (
        <span className="flex items-center gap-1.5 text-warn">
          <Clock className="size-3.5" /> En attente de compression · n° {job.queue_position ?? 1}
        </span>
      );
    }
    return (
      <span className="flex items-center gap-1.5 text-ink">
        <Loader2 className="size-3.5 animate-spin text-accent-text" />
        {job.status === "verifying" ? "Vérification…" : `Compression · ${formatPercent(job.progress)}`}
      </span>
    );
  }
  if (jobError) {
    return (
      <span className="flex items-center gap-1.5 text-bad">
        <AlertTriangle className="size-3.5" /> Compression échouée
      </span>
    );
  }
  if (ready) return <span className="text-muted">Prête à compresser</span>;
  switch (upload?.phase) {
    case "waiting":
      return <span className="text-muted">En attente d&apos;envoi</span>;
    case "analyzing":
      return (
        <span className="flex items-center gap-1.5 text-muted">
          <Loader2 className="size-3.5 animate-spin text-accent-text" /> Analyse FFprobe…
        </span>
      );
    case "paused":
      return <span className="text-warn">Envoi en pause</span>;
    case "error":
      return (
        <span className="flex items-center gap-1.5 text-bad">
          <AlertTriangle className="size-3.5" /> Import impossible
        </span>
      );
    default:
      return <span className="text-muted">{upload?.resumed ? "Reprise de l'envoi" : "Envoi vers le serveur"}</span>;
  }
}

function QueueRow({
  entry,
  active,
  onSelect,
  onRemove,
  onPause,
  onResume,
}: { entry: QueueEntry; active: boolean } & Pick<UploadPanelProps, "onSelect" | "onRemove" | "onPause" | "onResume">) {
  const { key, file, upload, job, ready } = entry;
  const phase = upload?.phase;
  const pct = upload?.total ? (upload.sent / upload.total) * 100 : 0;
  const sending = !ready && (phase === "uploading" || phase === "paused");
  const encoding = job?.status === "encoding";
  const jobActive = job != null && job.status !== "completed";
  const result = job?.status === "completed" ? job.result : null;

  return (
    <li className={`rounded-2xl border transition-colors duration-200 ${active ? "border-accent/60 bg-accent/10" : "border-line bg-panel hover:border-ink/20"}`}>
      <div className="flex items-center gap-3 p-3 sm:gap-4 sm:p-4">
        <button
          type="button"
          onClick={() => onSelect(key)}
          aria-current={active ? "true" : undefined}
          className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 rounded-lg text-left sm:gap-4"
        >
          <span className="flex size-11 shrink-0 items-center justify-center rounded-xl border border-line bg-raised font-sans text-[10px] font-medium text-accent-text">
            {extensionOf(file.name)}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium" title={file.name}>
              {file.name}
            </span>
            <span className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs">
              <span className="font-sans text-muted tabular-nums">{formatBytes(file.size, 2)}</span>
              <Status entry={entry} />
            </span>
          </span>
        </button>
        <div className="flex shrink-0 items-center gap-1">
          {phase === "uploading" || phase === "waiting" ? (
            <Button variant="ghost" size="icon" onClick={() => onPause(key)} aria-label={`Mettre en pause ${file.name}`} className="text-muted">
              <Pause />
            </Button>
          ) : null}
          {phase === "paused" && (
            <Button variant="outline" size="icon" onClick={() => onResume(key)} aria-label={`Reprendre ${file.name}`}>
              <Play />
            </Button>
          )}
          {phase === "error" && (
            <Button variant="outline" size="icon" onClick={() => onResume(key)} aria-label={`Réessayer ${file.name}`}>
              <RotateCcw />
            </Button>
          )}
          {result && job && (
            <a
              href={api.downloadUrl(job.id)}
              download={result.download_name}
              aria-label={`Télécharger ${result.download_name}`}
              className={buttonVariants({ variant: "outline", size: "icon", className: "cursor-pointer" })}
            >
              <Download />
            </a>
          )}
          {!jobActive && (
            <Button variant="ghost" size="icon" onClick={() => onRemove(key)} aria-label={`Supprimer ${file.name}`} className="hover:!text-bad">
              <X />
            </Button>
          )}
        </div>
      </div>

      {(sending || encoding) && (
        <div className="border-t border-line px-3 py-3 sm:px-4">
          <div className="h-1.5 overflow-hidden rounded-full bg-raised-strong">
            <div
              className={`h-full rounded-full transition-[width] duration-300 ease-linear ${phase === "paused" ? "bg-muted" : "bg-accent"}`}
              style={{ width: `${encoding ? job.progress : pct}%` }}
            />
          </div>
          {sending && upload && (
            <p className="mt-2 font-sans text-xs text-muted tabular-nums">
              {formatPercent(pct)} · {formatBytes(upload.sent)} / {formatBytes(upload.total)}
              {phase === "uploading" && upload.bytesPerSecond ? ` · ${formatBytes(upload.bytesPerSecond)}/s` : ""}
              {phase === "uploading" && upload.eta != null ? ` · reste ${formatDuration(upload.eta)}` : ""}
            </p>
          )}
        </div>
      )}
      {!ready && upload?.error && <p className="border-t border-line px-3 py-2.5 text-xs text-bad sm:px-4">{upload.error}</p>}
    </li>
  );
}

export function UploadPanel({ entries, selected, onAdd, onSelect, onRemove, onPause, onResume, maxFileBytes = MAX_FILE_BYTES }: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const pick = () => inputRef.current?.click();
  const handleFiles = (files: FileList | null) => {
    const list = Array.from(files ?? []);
    if (list.length) onAdd(list);
  };
  const dropProps = {
    onDragOver: (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(true);
    },
    onDragLeave: (e: React.DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
    },
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      handleFiles(e.dataTransfer.files);
    },
  };

  const input = (
    <input
      ref={inputRef}
      type="file"
      accept={ACCEPT}
      multiple
      className="sr-only"
      tabIndex={-1}
      onChange={(e) => {
        handleFiles(e.target.files);
        e.target.value = "";
      }}
    />
  );

  if (!entries.length) {
    return (
      <div
        {...dropProps}
        className={`upload-stage group relative flex min-h-[360px] flex-col items-center justify-center gap-5 overflow-hidden rounded-2xl border px-5 py-10 text-center transition-all duration-300 sm:min-h-[400px] ${
          dragging ? "drop-glow border-accent/70" : "border-accent/30 hover:border-accent/60"
        }`}
      >
        {input}
        <div aria-hidden="true" className="clip-stack">
          <span className="clip-frame clip-back" />
          <span className="clip-frame clip-middle" />
          <span className="clip-frame clip-front">
            <FileVideo className="h-7 w-7" />
          </span>
        </div>
        <div className="space-y-2">
          <p className="font-display text-[22px] font-semibold tracking-[-0.02em] text-ink sm:text-2xl">
            {dragging ? "Relâchez pour importer" : "Déposez une ou plusieurs vidéos ici"}
          </p>
          <p className="mx-auto max-w-md text-sm leading-relaxed text-muted">
            Jusqu&apos;à {uploadLimitLabel(maxFileBytes)} par vidéo. Envoi par fragments avec reprise automatique.
          </p>
        </div>
        <Button onClick={pick}>
          <Upload />
          Sélectionner des vidéos
        </Button>
        <div className="flex flex-wrap justify-center gap-1.5">
          {FORMATS.map((format) => (
            <span key={format} className="rounded-md border border-line px-1.5 py-0.5 font-sans text-[10px] tracking-wide text-muted">
              {format}
            </span>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div {...dropProps} className="space-y-2.5">
      {input}
      <ul className="space-y-2.5">
        {entries.map((entry) => (
          <QueueRow
            key={entry.key}
            entry={entry}
            active={entry.key === selected}
            onSelect={onSelect}
            onRemove={onRemove}
            onPause={onPause}
            onResume={onResume}
          />
        ))}
      </ul>
      <button
        type="button"
        onClick={pick}
        className={`flex w-full cursor-pointer items-center justify-center gap-2 rounded-2xl border border-dashed px-4 py-3.5 text-sm transition-colors ${
          dragging ? "border-accent bg-accent/[0.06] text-ink" : "border-ink/15 text-muted hover:border-ink/25 hover:text-ink"
        }`}
      >
        <Plus className="size-4" />
        {dragging ? "Relâchez pour ajouter" : "Ajouter d'autres vidéos"}
      </button>
    </div>
  );
}
