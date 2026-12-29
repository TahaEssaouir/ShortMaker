"use client";

import { useRef, useState } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { Check, Download, RotateCcw, Upload, X } from "./icons";

import { FrameCompare } from "./frame-compare";
import { Button, buttonVariants } from "./button";
import { api, type CompressionResult, type VideoAnalysis } from "@/lib/compressor-api";
import { formatBytes, formatDuration, formatFps, formatNumber } from "@/lib/compressor-format";

gsap.registerPlugin(useGSAP);

function SizeComparison({ result }: { result: CompressionResult }) {
  const root = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState<number | null>(null);
  const ratio = Math.max(result.final_size / result.original_size, 0.004);
  const grew = result.final_size > result.original_size;
  const target = Math.abs(result.reduction_percent);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const state = { value: 0 };
        const timing = { duration: 1, delay: 0.15, ease: "power3.out" };
        setShown(0);
        gsap.to(state, {
          ...timing,
          value: target,
          onUpdate: () => setShown(state.value),
          onComplete: () => setShown(null),
        });
        gsap.from(".compressed-bar", { ...timing, width: "100%" });
        return () => setShown(null);
      });
      return () => mm.revert();
    },
    { scope: root, dependencies: [target] },
  );

  return (
    <div ref={root}>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <p className="text-sm text-muted">{grew ? "Le fichier a grossi" : "Réduction de taille"}</p>
          <p className="font-display text-6xl font-medium tracking-tight tabular-nums sm:text-7xl">
            {grew ? "+" : "−"}
            <span>{formatNumber(shown ?? target, 1)}</span>
            <span className="ml-1 text-3xl text-muted">%</span>
          </p>
        </div>
        <p className="pb-2 text-right text-sm text-muted">
          <span className="font-sans text-lg text-ok tabular-nums">{formatBytes(result.saved_bytes)}</span>
          <br />
          d&apos;espace libéré
        </p>
      </div>

      <div className="mt-6 space-y-3">
        <div>
          <div className="mb-1.5 flex justify-between font-sans text-xs text-muted tabular-nums">
            <span>Original</span>
            <span>{formatBytes(result.original_size, 2)}</span>
          </div>
          <div className="h-3 rounded-full bg-ink/25" />
        </div>
        <div>
          <div className="mb-1.5 flex justify-between font-sans text-xs tabular-nums">
            <span className="text-accent-text">Compressé</span>
            <span>{formatBytes(result.final_size, 2)}</span>
          </div>
          <div className="relative h-3 overflow-hidden rounded-full bg-raised-strong">
            <div className="compressed-bar h-full rounded-full bg-accent" style={{ width: `${Math.min(ratio, 1) * 100}%` }} />
          </div>
        </div>
      </div>
    </div>
  );
}

const LEVEL_STYLE = {
  excellent: "text-ok border-ok/30 bg-ok/[0.06]",
  good: "text-ok border-ok/25 bg-ok/[0.04]",
  fair: "text-warn border-warn/30 bg-warn/[0.06]",
  poor: "text-bad border-bad/30 bg-bad/[0.06]",
} as const;

function QualityCard({ result }: { result: CompressionResult }) {
  const q = result.quality;
  const style = q.verdict_level ? LEVEL_STYLE[q.verdict_level] : "text-muted border-line bg-raised";
  return (
    <div className="rounded-2xl border border-line bg-panel p-5">
      <h3 className="text-[13px] font-medium">Qualité mesurée</h3>
      <div className="mt-4 grid grid-cols-3 gap-4">
        <div>
          <div className="text-[11px] tracking-wide text-muted uppercase">VMAF moyen</div>
          <div className="mt-1 font-sans text-2xl tabular-nums">{q.vmaf_mean != null ? formatNumber(q.vmaf_mean, 1) : "—"}</div>
        </div>
        <div>
          <div className="text-[11px] tracking-wide text-muted uppercase">VMAF min.</div>
          <div className="mt-1 font-sans text-2xl tabular-nums">{q.vmaf_min != null ? formatNumber(q.vmaf_min, 1) : "—"}</div>
        </div>
        <div>
          <div className="text-[11px] tracking-wide text-muted uppercase">SSIM</div>
          <div className="mt-1 font-sans text-2xl tabular-nums">{q.ssim_mean != null ? formatNumber(q.ssim_mean, 4) : "—"}</div>
        </div>
      </div>
      {q.verdict && <p className={`mt-4 rounded-lg border px-3 py-2 text-sm ${style}`}>{q.verdict}</p>}
      {q.error && <p className="mt-2 text-sm text-warn">{q.error}</p>}
      <p className="mt-3 text-xs text-pretty text-muted">
        {q.mode === "off"
          ? "Aucune mesure objective n'a été effectuée."
          : `Mesuré sur ${formatNumber(q.measured_seconds, 0)} s ${q.mode === "full" ? "(vidéo entière)" : `réparties en ${q.samples.length} segment(s)`}. ${
              q.vmaf_mean != null
                ? "VMAF ≥ 95 : différence très rarement perceptible."
                : "VMAF n'est pas disponible sur ce serveur : la mesure repose sur le SSIM (1 = image identique)."
            } Un score reste un indicateur : validez avec la comparaison visuelle.`}
      </p>
    </div>
  );
}

function ChecksCard({ result }: { result: CompressionResult }) {
  return (
    <div className="rounded-2xl border border-line bg-panel p-5">
      <h3 className="text-[13px] font-medium">Vérifications du fichier</h3>
      <ul className="mt-3 space-y-2">
        {result.checks.map((check) => (
          <li key={check.label} className="flex items-start gap-2.5 text-sm">
            <span
              className={`mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-full ${
                check.ok ? "bg-ok/15 text-ok" : "bg-bad/15 text-bad"
              }`}
            >
              {check.ok ? <Check className="size-3" strokeWidth={3} /> : <X className="size-3" strokeWidth={3} />}
            </span>
            <span className="min-w-0">
              <span className="font-medium">{check.label}</span>
              <span className="text-muted"> — {check.detail}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface ResultsPanelProps {
  jobId: string;
  result: CompressionResult;
  analysis: VideoAnalysis;
  onRetry: () => void;
  onNewVideo: () => void;
  newVideoLabel?: string;
}

export function ResultsPanel({ jobId, result, analysis, onRetry, onNewVideo, newVideoLabel = "Nouvelle vidéo" }: ResultsPanelProps) {
  const [downloadStarted, setDownloadStarted] = useState(result.downloaded);
  const stats = [
    { label: "Taille originale", value: formatBytes(result.original_size, 2) },
    { label: "Taille finale", value: formatBytes(result.final_size, 2) },
    { label: "Espace économisé", value: formatBytes(result.saved_bytes, 2) },
    { label: "Réduction", value: `${formatNumber(result.reduction_percent, 1)} %` },
    { label: "Codec final", value: result.codec, sub: result.encoder_label },
    { label: "Résolution", value: `${result.width}×${result.height}`, sub: `${formatFps(result.fps)} i/s · ${result.pix_fmt}` },
    { label: "Durée de compression", value: formatDuration(result.encode_seconds), sub: `+ ${formatDuration(result.verify_seconds)} de vérification` },
    { label: "Conteneur", value: result.container, sub: result.download_name },
  ];

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-line bg-panel p-5 sm:p-7">
        <SizeComparison result={result} />

        <div className="mt-7 flex flex-col gap-3 border-t border-line pt-6 sm:flex-row sm:flex-wrap sm:items-center">
          <a
            href={api.downloadUrl(jobId)}
            download={result.download_name}
            onClick={() => setDownloadStarted(true)}
            className={buttonVariants({ size: "lg" })}
          >
            <Download />
            Télécharger la vidéo
          </a>
          <Button variant="outline" size="lg" onClick={onRetry}>
            <RotateCcw />
            Recompresser avec un autre profil
          </Button>
          <Button variant="ghost" size="lg" className="sm:ml-auto" onClick={onNewVideo}>
            <Upload />
            {newVideoLabel}
          </Button>
        </div>
        {downloadStarted && (
          <p className="mt-3 text-sm text-muted">
            Téléchargement lancé ({formatBytes(result.final_size)}). Une fois transféré, le fichier compressé est supprimé du serveur après 30 minutes ; l&apos;original reste disponible pour un autre essai jusqu&apos;à expiration de la session.
          </p>
        )}
      </div>

      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-line bg-line lg:grid-cols-4">
        {stats.map((stat) => (
          <div key={stat.label} className="bg-panel px-4 py-3.5">
            <dt className="text-[11px] font-medium tracking-wide text-muted uppercase">{stat.label}</dt>
            <dd className="mt-1.5 font-sans text-[15px] font-medium tabular-nums">{stat.value}</dd>
            {stat.sub && <dd className="mt-0.5 truncate text-xs text-muted" title={stat.sub}>{stat.sub}</dd>}
          </div>
        ))}
      </dl>

      <div className="grid gap-5 lg:grid-cols-2">
        <QualityCard result={result} />
        <ChecksCard result={result} />
      </div>

      {result.quality.samples.length > 0 && (
        <div className="rounded-2xl border border-line bg-panel p-5">
          <h3 className="mb-3 text-[13px] font-medium">Comparaison visuelle</h3>
          <FrameCompare jobId={jobId} samples={result.quality.samples} width={result.width} height={result.height} hdr={analysis.hdr.is_hdr} />
        </div>
      )}
    </div>
  );
}
