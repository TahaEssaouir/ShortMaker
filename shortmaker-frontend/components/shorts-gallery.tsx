"use client";

import { mediaUrl } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatClock, formatDate, formatDuration, scoreLabel } from "@/lib/format";
import type { Job, ShortClip } from "@/lib/types";
import {
  AlertTriangle,
  ChevronDown,
  Clock,
  Download,
  Film,
  FolderDown,
  Play,
  RefreshCw,
  Sparkles,
  UploadCloud,
  X,
  Zap,
} from "./icons";
import { Badge, Button } from "./ui";

function scoreTone(score: number): string {
  if (score >= 8.5) {
    return "border-green-400/25 bg-green-500/15 text-ok";
  }
  if (score >= 7) {
    return "border-accent/30 bg-accent/20 text-accent-text";
  }
  return "border-line bg-black/50 text-zinc-200";
}

function hasSourcePosition(clip: ShortClip): boolean {
  return (
    Number.isFinite(clip.start) &&
    Number.isFinite(clip.end) &&
    clip.end > clip.start
  );
}

function SourcePosition({
  clip,
  sourceDuration,
}: {
  clip: ShortClip;
  sourceDuration?: number;
}) {
  if (!hasSourcePosition(clip)) return null;

  const total =
    sourceDuration && Number.isFinite(sourceDuration) && sourceDuration > 0
      ? sourceDuration
      : null;
  const left = total ? Math.min(100, Math.max(0, (clip.start / total) * 100)) : 0;
  const width = total
    ? Math.min(100 - left, Math.max(2, ((clip.end - clip.start) / total) * 100))
    : 0;
  const range = `${formatClock(clip.start)} → ${formatClock(clip.end)}`;

  return (
    <div className="rounded-lg border border-line bg-raised px-2.5 py-2">
      <p className="flex items-center gap-1.5 text-[11px] font-medium text-muted">
        <Clock className="h-3 w-3 text-accent-text" />
        Dans la vidéo importée
      </p>
      <p className="mt-1 font-mono text-[12px] text-ink">
        {range}
        {total ? (
          <span className="text-muted"> · sur {formatClock(total)}</span>
        ) : null}
      </p>
      {total ? (
        <div
          className="relative mt-2 h-1.5 overflow-hidden rounded-full bg-raised-strong"
          role="img"
          aria-label={`Ce Short se trouve de ${formatClock(clip.start)} à ${formatClock(clip.end)} dans la vidéo importée, d’une durée de ${formatClock(total)}.`}
        >
          <span
            className="absolute inset-y-0 rounded-full bg-accent"
            style={{ left: `${left}%`, width: `${width}%` }}
          />
        </div>
      ) : null}
    </div>
  );
}

function ShortCard({
  clip,
  index,
  sourceDuration,
}: {
  clip: ShortClip;
  index: number;
  sourceDuration?: number;
}) {
  return (
    <article
      className="group animate-fade-up overflow-hidden rounded-2xl border border-line bg-raised transition-all duration-300 hover:-translate-y-0.5 hover:border-line "
      style={{ animationDelay: `${index * 60}ms` }}
    >
      <div className="relative aspect-[9/16] overflow-hidden bg-black">
        <video
          src={mediaUrl(clip.file)}
          poster={mediaUrl(clip.poster)}
          controls
          preload="metadata"
          playsInline
          className="h-full w-full bg-black object-contain"
        />
        <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between p-2.5">
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-2 py-1 text-[10px] font-semibold backdrop-blur-md",
              scoreTone(clip.score),
            )}
          >
            <Zap className="h-2.5 w-2.5" />
            {clip.score.toFixed(1)}
          </span>
          <span className="rounded-full border border-line bg-black/55 px-2 py-1 font-mono text-[10px] text-zinc-200 backdrop-blur-md">
            {formatDuration(clip.duration)}
          </span>
        </div>
        <div className="pointer-events-none absolute bottom-12 left-2.5 flex items-center gap-1.5 rounded-full border border-green-400/20 bg-black/55 px-2 py-1 text-[9.5px] font-medium text-ok backdrop-blur-md">
          <span className="h-1.5 w-1.5 rounded-full bg-green-400" />
          Prêt · 9:16
        </div>
      </div>

      <div className="space-y-2.5 p-3.5">
        <h3
          className="line-clamp-2 min-h-[2.4em] text-[13px] font-semibold leading-snug text-ink"
          title={clip.title}
        >
          {clip.title}
        </h3>
        <SourcePosition clip={clip} sourceDuration={sourceDuration} />
        <div className="flex items-center justify-between gap-2 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" />
            {scoreLabel(clip.score)}
          </span>
          <span className="font-mono">
            {clip.width} × {clip.height}
          </span>
        </div>
        <div className="flex items-center gap-2 pt-0.5">
          <a
            href={mediaUrl(clip.download)}
            className="inline-flex h-9 flex-1 items-center justify-center gap-2 rounded-lg border border-line bg-raised text-[12px] font-medium text-ink transition hover:border-accent/30 hover:bg-raised-strong"
          >
            <Download className="h-3.5 w-3.5 text-accent-text" />
            Télécharger
          </a>
          <a
            href={mediaUrl(clip.file)}
            target="_blank"
            rel="noreferrer"
            className="grid h-9 w-9 place-items-center rounded-lg border border-line text-muted transition hover:border-line hover:text-ink"
            aria-label="Ouvrir le Short dans un nouvel onglet"
          >
            <Play className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>
    </article>
  );
}

function SkeletonCard({ index }: { index: number }) {
  return (
    <div
      className="animate-fade-up overflow-hidden rounded-2xl border border-line bg-raised"
      style={{ animationDelay: `${index * 60}ms` }}
    >
      <div className="relative aspect-[9/16] overflow-hidden bg-raised">
        <div className="animate-shimmer absolute inset-0 bg-[linear-gradient(100deg,transparent,rgba(255,255,255,0.06),transparent)] bg-[length:200%_100%]" />
        <div className="absolute inset-0 grid place-items-center">
          <div className="flex flex-col items-center gap-3 text-muted">
            <span className="relative grid h-12 w-12 place-items-center rounded-full border border-line bg-raised">
              <Sparkles className="h-5 w-5 animate-pulse text-accent-text" />
            </span>
            <span className="text-[11px]">Rendu en cours…</span>
          </div>
        </div>
        <div className="absolute inset-x-2.5 top-2.5 flex justify-between">
          <span className="h-5 w-12 animate-pulse rounded-full bg-raised-strong" />
          <span className="h-5 w-10 animate-pulse rounded-full bg-raised-strong" />
        </div>
      </div>
      <div className="space-y-2 p-3.5">
        <div className="h-3 w-4/5 animate-pulse rounded bg-raised-strong" />
        <div className="h-3 w-2/3 animate-pulse rounded bg-raised" />
        <div className="h-9 animate-pulse rounded-lg bg-raised" />
      </div>
    </div>
  );
}

export function ShortsGallery({
  history,
  displayJob,
  selectedJobId,
  onSelectJob,
  processingJob,
  onRetry,
  onStart,
  onClose,
}: {
  history: Job[];
  displayJob: Job | null;
  selectedJobId: string | null;
  onSelectJob: (jobId: string) => void;
  processingJob: Job | null;
  onRetry: () => void;
  onStart: () => void;
  onClose: () => void;
}) {
  const result = displayJob?.result ?? null;
  const clips = result?.shorts ?? [];
  const failed = displayJob?.status === "failed";
  const processing = Boolean(processingJob);
  const skeletonCount = processingJob?.options.count ?? 3;

  return (
    <section id="resultats" className="scroll-mt-24 pt-2">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-accent-text">
            <Sparkles className="h-3.5 w-3.5" />
            Résultats
          </p>
          <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-xl font-bold tracking-[-0.025em] text-ink sm:text-[22px]">
              Vos Shorts générés
            </h2>
            {clips.length > 0 ? (
              <Badge tone="accent">{clips.length} Shorts</Badge>
            ) : null}
            {result?.mode === "face" ? (
              <Badge tone="neutral" className="gap-1.5">
                <Film className="h-3 w-3" />
                Focus visage
              </Badge>
            ) : null}
          </div>
          <p className="mt-1.5 max-w-xl text-[12.5px] leading-relaxed text-muted">
            Chaque Short est recadré en 9:16 et indique à quel moment il a été
            pris dans la vidéo importée. Téléchargez-les individuellement ou en
            archive ZIP.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {history.length > 1 ? (
            <label className="relative inline-flex items-center">
              <span className="sr-only">Choisir une génération</span>
              <select
                value={selectedJobId ?? ""}
                onChange={(event) => onSelectJob(event.target.value)}
                className="h-9 max-w-[280px] appearance-none truncate rounded-lg border border-line bg-raised pl-3 pr-8 text-[12px] text-ink transition hover:border-line focus:border-accent/50 focus:outline-none"
              >
                {history.map((job) => (
                  <option key={job.id} value={job.id} className="bg-zinc-900">
                    {formatDate(job.created_at)} ·{" "}
                    {job.result?.total_shorts_generated ?? 0} Shorts ·{" "}
                    {job.filename}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2.5 h-3.5 w-3.5 text-muted" />
            </label>
          ) : null}

          {result ? (
            <>
              <a
                href={mediaUrl(result.download_url)}
                className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-raised px-3.5 text-[12.5px] font-medium text-ink transition hover:border-accent/30 hover:bg-raised-strong"
              >
                <FolderDown className="h-4 w-4 text-accent-text" />
                Tout télécharger
              </a>
              <button
                type="button"
                onClick={onClose}
                className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-raised px-3.5 text-[12.5px] font-medium text-ink transition hover:border-red-400/25 hover:bg-red-500/[0.08] hover:text-bad"
              >
                <X className="h-4 w-4" />
                Fermer
              </button>
            </>
          ) : null}
        </div>
      </div>

      {processing && clips.length === 0 ? (
        <>
          <div className="mb-4 flex items-center gap-2 rounded-xl border border-accent/25 bg-accent/10 px-4 py-3 text-[12px] text-muted">
            <RefreshCw className="h-3.5 w-3.5 animate-spin-slow" />
            {processingJob
              ? `${processingJob.options.count} Shorts en préparation — ${processingJob.message}`
              : "Génération en cours…"}
          </div>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: skeletonCount }).map((_, index) => (
              <SkeletonCard key={index} index={index} />
            ))}
          </div>
        </>
      ) : failed ? (
        <div className="glass flex flex-col items-start gap-4 rounded-2xl border-red-400/15 p-6 sm:flex-row sm:items-center">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-red-400/25 bg-red-500/10 text-bad">
            <AlertTriangle className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-display text-[15px] font-semibold text-ink">
              Aucun Short n&apos;a pu être généré
            </p>
            <p className="mt-1 text-[12.5px] leading-relaxed text-muted">
              {displayJob?.error ??
                "Une erreur est survenue pendant le pipeline. Vérifiez le fichier et réessayez."}
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            icon={<RefreshCw />}
            onClick={onRetry}
          >
            Réessayer
          </Button>
        </div>
      ) : clips.length > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 xl:grid-cols-4">
          {clips.map((clip, index) => (
            <ShortCard
              key={clip.id}
              clip={clip}
              index={index}
              sourceDuration={result?.video.duration ?? displayJob?.options.source_duration}
            />
          ))}
        </div>
      ) : (
        <div className="panel-sheen relative overflow-hidden rounded-2xl border border-dashed border-line bg-raised px-6 py-12 text-center">
          <div className="pointer-events-none absolute inset-0 grid-lines opacity-50" />
          <span className="relative z-10 mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-line bg-gradient-to-br from-accent/20 to-accent/10 text-accent-text">
            <Film className="h-6 w-6" />
          </span>
          <h3 className="relative z-10 mt-4 font-display text-[17px] font-semibold text-ink">
            Votre galerie est vide
          </h3>
          <p className="relative z-10 mx-auto mt-1.5 max-w-md text-[12.5px] leading-relaxed text-muted">
            Importez une vidéo longue, choisissez vos réglages et lancez votre
            première génération. Vos Shorts apparaîtront ici, prêts à publier.
          </p>
          <Button
            variant="secondary"
            size="sm"
            className="relative z-10 mt-4"
            icon={<UploadCloud />}
            onClick={onStart}
          >
            Importer une vidéo
          </Button>
          <p className="relative z-10 mt-2 text-xs text-muted">
            {history.length > 0
              ? "Sélectionnez une génération précédente dans le menu ci-dessus."
              : "Les archives restent disponibles dans le dossier output_shorts."}
          </p>
        </div>
      )}
    </section>
  );
}
