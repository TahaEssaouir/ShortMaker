"use client";

import { useEffect, useMemo, useState } from "react";

import { mediaUrl } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatClock, formatPercent } from "@/lib/format";
import type { Job, JobStage } from "@/lib/types";
import {
  AlertTriangle,
  AudioLines,
  Check,
  Download,
  FolderDown,
  Loader,
  ScanFace,
  Scissors,
  Sparkles,
  Wifi,
  WifiOff,
  X,
} from "./icons";
import { Badge, Button, ProgressBar } from "./ui";

interface Group {
  id: string;
  label: string;
  detail: string;
  stages: string[];
  icon: typeof Sparkles;
  from: number;
  to: number;
}

const GROUPS: Group[] = [
  {
    id: "audio",
    label: "Extraction audio",
    detail: "Piste audio normalisée pour l'IA",
    stages: ["prepare", "audio"],
    icon: AudioLines,
    from: 0,
    to: 10,
  },
  {
    id: "analysis",
    label: "Transcription et analyse",
    detail: "Whisper, diarisation et détection des moments forts",
    stages: ["transcription", "analysis"],
    icon: Sparkles,
    from: 10,
    to: 45,
  },
  {
    id: "faces",
    label: "Détection du visage",
    detail: "Reconnaissance, suivi temporel et sélection des passages",
    stages: ["faces", "selection"],
    icon: ScanFace,
    from: 45,
    to: 70,
  },
  {
    id: "render",
    label: "Génération des Shorts",
    detail: "Recadrage 9:16 et rendu final",
    stages: ["render", "finalize"],
    icon: Scissors,
    from: 70,
    to: 100,
  },
];

function stageById(job: Job, id: string): JobStage | undefined {
  return job.stages.find((stage) => stage.id === id);
}

function groupStatus(
  job: Job,
  group: Group,
): "pending" | "active" | "done" | "error" {
  const stages = group.stages
    .map((id) => stageById(job, id))
    .filter((stage): stage is JobStage => Boolean(stage));
  if (stages.some((stage) => stage.status === "error")) return "error";
  if (stages.length > 0 && stages.every((stage) => stage.status === "done")) {
    return "done";
  }
  if (stages.some((stage) => stage.status === "active")) return "active";
  if (job.status === "failed" && group.stages.includes(job.stage)) return "error";
  return "pending";
}

function groupPercent(job: Job, group: Group, status: string): number {
  if (status === "done") return 100;
  if (status === "pending") return 0;
  const span = group.to - group.from;
  return Math.max(0, Math.min(100, ((job.progress - group.from) / span) * 100));
}

const QUALITY_LABELS: Record<string, string> = {
  draft: "Brouillon",
  standard: "Standard",
  high: "Haute qualité",
};

export function ProcessingTracker({
  job,
  live,
  onReset,
  onRetry,
}: {
  job: Job;
  live: boolean;
  onReset: () => void;
  onRetry: () => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  const terminal = job.status === "completed" || job.status === "failed";

  useEffect(() => {
    if (terminal) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [terminal]);

  const elapsed = useMemo(() => {
    const start = new Date(job.created_at).getTime();
    const end = terminal ? new Date(job.updated_at).getTime() : now;
    if (Number.isNaN(start) || Number.isNaN(end)) return 0;
    return Math.max(0, (end - start) / 1000);
  }, [job.created_at, job.updated_at, now, terminal]);

  const succeeded = job.status === "completed";
  const failed = job.status === "failed";

  return (
    <div className="glass panel-sheen animate-fade-up overflow-hidden rounded-2xl">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px hairline" />

      <div className="border-b border-white/[0.06] px-5 py-5 sm:px-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-center gap-3.5">
            <span
              className={cn(
                "relative grid h-11 w-11 shrink-0 place-items-center rounded-xl border",
                succeeded
                  ? "border-green-400/25 bg-green-500/10 text-green-300"
                  : failed
                    ? "border-red-400/25 bg-red-500/10 text-red-300"
                    : "border-purple-400/25 bg-purple-500/10 text-purple-300",
              )}
            >
              {!terminal ? (
                <span className="absolute inset-0 animate-pulse-ring rounded-xl" />
              ) : null}
              {succeeded ? (
                <Check className="h-5 w-5" />
              ) : failed ? (
                <AlertTriangle className="h-5 w-5" />
              ) : (
                <Sparkles className="h-5 w-5" />
              )}
            </span>
            <div className="min-w-0">
              <h3 className="font-display text-[17px] font-semibold tracking-tight text-ink">
                {succeeded
                  ? "Vos Shorts sont prêts"
                  : failed
                    ? "La génération a échoué"
                    : job.status === "queued"
                      ? "Génération en file d'attente"
                      : "Génération en cours"}
              </h3>
              <p className="mt-0.5 truncate text-[12.5px] text-muted">
                {job.filename} · {job.options.count} Short
                {job.options.count > 1 ? "s" : ""} ·{" "}
                {job.mode === "face" ? "Focus visage ciblé" : "Mode automatique"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Badge tone={live ? "success" : "neutral"} className="gap-1.5">
              {live ? (
                <Wifi className="h-3 w-3" />
              ) : (
                <WifiOff className="h-3 w-3" />
              )}
              {live ? "Temps réel" : "Suivi auto"}
            </Badge>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 font-mono text-[11px] text-muted">
              <Loader className={cn("h-3 w-3", terminal && "hidden")} />
              {formatClock(elapsed)}
            </span>
          </div>
        </div>

        <div className="mt-5 flex items-end justify-between gap-4">
          <div className="min-w-0">
            <p className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted">
              Progression globale
            </p>
            <p
              aria-live="polite"
              className="mt-1 text-[12.5px] leading-relaxed text-ink"
            >
              {job.message || "En attente de traitement…"}
            </p>
          </div>
          <p className="font-display text-2xl font-bold tabular-nums tracking-tight text-ink">
            {Math.round(job.progress)}
            <span className="ml-0.5 text-sm font-semibold text-muted">%</span>
          </p>
        </div>
        <ProgressBar
          value={job.progress}
          className="mt-3 h-2"
          animated={!terminal}
          label="Progression globale"
        />
      </div>

      <ol className="space-y-0 px-5 py-4 sm:px-6">
        {GROUPS.map((group, index) => {
          const status = groupStatus(job, group);
          const percent = groupPercent(job, group, status);
          const Icon = group.icon;
          const isLast = index === GROUPS.length - 1;
          return (
            <li
              key={group.id}
              aria-current={status === "active" ? "step" : undefined}
              className="relative flex gap-3.5 pb-5 last:pb-1"
            >
              {!isLast ? (
                <span
                  className={cn(
                    "absolute left-[15px] top-8 h-[calc(100%-1.5rem)] w-px",
                    status === "done" ? "bg-green-400/30" : "bg-white/[0.08]",
                  )}
                />
              ) : null}
              <span
                className={cn(
                  "relative z-10 mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full border text-[11px] font-semibold transition",
                  status === "done"
                    ? "border-green-400/30 bg-green-500/12 text-green-300"
                    : status === "active"
                      ? "border-purple-400/40 bg-purple-500/15 text-purple-200 shadow-[0_0_0_4px_rgba(168,85,247,0.08)]"
                      : status === "error"
                        ? "border-red-400/35 bg-red-500/12 text-red-300"
                        : "border-white/10 bg-white/[0.03] text-muted",
                )}
              >
                {status === "done" ? (
                  <Check className="h-4 w-4" />
                ) : status === "active" ? (
                  <Loader className="h-4 w-4" />
                ) : status === "error" ? (
                  <X className="h-4 w-4" />
                ) : (
                  index + 1
                )}
              </span>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                  <p
                    className={cn(
                      "flex items-center gap-2 text-[13.5px] font-medium",
                      status === "pending" ? "text-muted" : "text-ink",
                    )}
                  >
                    <Icon className="h-4 w-4 text-muted" />
                    {group.label}
                  </p>
                  <span
                    className={cn(
                      "font-mono text-[11px] tabular-nums",
                      status === "done"
                        ? "text-green-300/80"
                        : status === "active"
                          ? "text-purple-300"
                          : status === "error"
                            ? "text-red-300"
                            : "text-muted",
                    )}
                  >
                    {status === "pending" ? "En attente" : formatPercent(percent)}
                  </span>
                </div>
                <p className="mt-0.5 text-xs leading-relaxed text-muted">
                  {group.detail}
                </p>
                {status === "active" && job.message ? (
                  <div className="mt-2">
                    <ProgressBar
                      value={percent}
                      className="h-1"
                      animated
                      label={`Progression — ${group.label}`}
                    />
                  </div>
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>

      <div className="flex flex-wrap items-center gap-2 border-t border-white/[0.06] px-5 py-4 sm:px-6">
        <span className="rounded-md border border-white/[0.07] bg-white/[0.03] px-2 py-1 text-xs text-muted">
          {QUALITY_LABELS[job.options.quality] ?? job.options.quality}
        </span>
        <span className="rounded-md border border-white/[0.07] bg-white/[0.03] px-2 py-1 text-xs text-muted">
          9:16 · {job.mode === "face" ? "Focus visage" : "Auto"}
        </span>

        <div className="flex-1" />

        {succeeded ? (
          <>
            <Button size="sm" variant="ghost" onClick={onReset}>
              Nouvelle génération
            </Button>
            <a
              href={`#resultats`}
              className="inline-flex h-9 items-center gap-2 rounded-lg border border-white/10 bg-white/[0.05] px-3.5 text-[13px] font-medium text-ink transition hover:border-white/20 hover:bg-white/[0.08]"
            >
              <FolderDown className="h-4 w-4 text-purple-300" />
              Voir les Shorts
            </a>
            {job.result ? (
              <a
                href={mediaUrl(job.result.download_url)}
                className="btn-primary inline-flex h-9 items-center gap-2 rounded-lg border border-white/10 px-3.5 text-[13px] font-semibold text-canvas transition hover:brightness-110"
              >
                <Download className="h-4 w-4" />
                Tout télécharger
              </a>
            ) : null}
          </>
        ) : failed ? (
          <>
            <p className="w-full text-[12px] leading-relaxed text-red-300 sm:w-auto sm:max-w-md">
              {job.error ?? "Une erreur inattendue est survenue."}
            </p>
            <Button size="sm" variant="ghost" onClick={onReset}>
              Réinitialiser
            </Button>
            <Button size="sm" variant="primary" onClick={onRetry}>
              Réessayer
            </Button>
          </>
        ) : (
          <p className="text-[11px] text-muted">
            Vous pouvez laisser cet onglet ouvert : la progression est mise à
            jour automatiquement.
          </p>
        )}
      </div>
    </div>
  );
}
