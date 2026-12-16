"use client";

import Link from "next/link";
import { useState } from "react";

import { API_URL } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatBytes } from "@/lib/format";
import type { SystemStatus } from "@/lib/types";
import {
  Check,
  ChevronDown,
  Cpu,
  LogoMark,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  X,
} from "./icons";
import { Badge, Button, Modal } from "./ui";

function StatusPill({
  status,
  loading,
  offline,
  onClick,
}: {
  status: SystemStatus | null;
  loading: boolean;
  offline: boolean;
  onClick: () => void;
}) {
  const operational = status?.operational ?? false;
  const label = loading
    ? "Connexion au moteur…"
    : offline
      ? "Moteur IA hors ligne"
      : operational
        ? "Moteur IA opérationnel"
        : "Configuration requise";

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "group inline-flex min-h-11 items-center gap-2.5 rounded-full border py-1.5 pl-2.5 pr-3.5 text-[12px] font-medium transition",
        loading
          ? "border-white/10 bg-white/[0.04] text-muted"
          : offline
            ? "border-red-400/20 bg-red-500/[0.08] text-red-200 hover:bg-red-500/[0.13]"
            : operational
              ? "border-green-400/20 bg-green-500/[0.08] text-green-200 hover:bg-green-500/[0.13]"
              : "border-amber-400/20 bg-amber-500/[0.08] text-amber-200 hover:bg-amber-500/[0.13]",
      )}
      aria-label={label}
    >
      <span className="relative flex h-2 w-2">
        {operational && !loading && !offline ? (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-green-400 opacity-60" />
        ) : null}
        <span
          className={cn(
            "relative inline-flex h-2 w-2 rounded-full",
            loading
              ? "bg-zinc-500"
              : offline
                ? "bg-red-400"
                : operational
                  ? "bg-green-400"
                  : "bg-amber-400",
          )}
        />
      </span>
      <span className="sr-only sm:not-sr-only">{label}</span>
      <Cpu className="h-4 w-4 sm:hidden" />
      <ChevronDown className="h-3 w-3 opacity-50 transition group-hover:opacity-80" />
    </button>
  );
}

function ServiceRow({
  label,
  detail,
  ok,
  pending,
}: {
  label: string;
  detail: string;
  ok: boolean;
  pending?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-xl border border-white/[0.055] bg-white/[0.02] px-4 py-3.5">
      <div className="min-w-0">
        <p className="text-sm font-medium text-ink">{label}</p>
        <p className="mt-0.5 truncate text-xs text-muted">{detail}</p>
      </div>
      <Badge
        tone={pending ? "warning" : ok ? "success" : "danger"}
        className="shrink-0"
      >
        {pending ? (
          "À la demande"
        ) : ok ? (
          <>
            <Check className="h-3 w-3" /> Prêt
          </>
        ) : (
          <>
            <X className="h-3 w-3" /> Indisponible
          </>
        )}
      </Badge>
    </div>
  );
}

export function Header({
  status,
  loading,
  offline = false,
  onRefresh,
}: {
  status: SystemStatus | null;
  loading: boolean;
  offline?: boolean;
  onRefresh: () => Promise<void>;
}) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const refreshServices = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-white/[0.055] bg-canvas/72 backdrop-blur-2xl">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center gap-3 px-4 sm:px-8 lg:px-10">
          <Link href="/" className="group flex items-center gap-3">
            <LogoMark className="h-9 w-9 shrink-0 rounded-[11px] shadow-[0_10px_30px_-10px_rgba(168,85,247,0.8)] transition group-hover:shadow-[0_12px_36px_-8px_rgba(168,85,247,0.9)]" />
            <span className="flex flex-col leading-none">
              <span className="font-display text-[15px] font-bold tracking-[-0.03em] text-ink">
                ShortMaker <span className="text-purple-300">IA</span>
              </span>
              <span className="mt-1 text-[10px] font-medium uppercase tracking-[0.22em] text-muted">
                Studio de création
              </span>
            </span>
          </Link>

          <div className="ml-2 hidden items-center gap-1.5 rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted lg:inline-flex">
            <Sparkles className="h-3 w-3 text-purple-300" />
            v2.0
          </div>

          <nav aria-label="Navigation du studio" className="ml-auto mr-2 hidden items-center gap-5 text-sm text-muted md:flex">
            <a href="#workspace" className="hover:text-ink">Espace de travail</a>
            <a href="#resultats" className="hover:text-ink">Résultats</a>
          </nav>
          <div className="flex-1 md:hidden" />

          <StatusPill
            status={status}
            loading={loading}
            offline={offline}
            onClick={() => setSettingsOpen(true)}
          />
        </div>
      </header>

      <Modal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        title="Paramètres du studio"
        description="État des services qui alimentent votre pipeline de création."
        size="md"
        footer={
          <>
            <Button
              variant="ghost"
              onClick={() => {
                setSettingsOpen(false);
                onRefresh();
              }}
            >
              Fermer
            </Button>
            <Button
              variant="secondary"
              onClick={refreshServices}
              loading={refreshing}
              icon={<RefreshCw />}
            >
              {refreshing ? "Actualisation en cours…" : "Actualiser l’état"}
            </Button>
          </>
        }
      >
        <div className="space-y-2.5">
          <ServiceRow
            label="Analyse sémantique"
            detail="OpenRouter → Gemini — détection des moments forts"
            ok={
              (status?.services.openrouter || status?.services.gemini) ?? false
            }
          />
          <ServiceRow
            label="Transcription"
            detail="Groq Whisper → Cloudflare — transcription et diarisation"
            ok={(status?.services.groq || status?.services.cloudflare) ?? false}
          />
          <ServiceRow
            label="Rendu vidéo"
            detail={
              status?.services.ffmpeg_version ??
              "FFmpeg — recadrage dynamique"
            }
            ok={status?.services.ffmpeg ?? false}
          />
          <ServiceRow
            label="Reconnaissance faciale"
            detail="YuNet + SFace — profils Target Speaker"
            ok={status?.engine.ready ?? false}
            pending={
              !status?.engine.ready && (status?.engine.models_present ?? false)
            }
          />
        </div>

        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-white/[0.055] bg-white/[0.02] p-4">
            <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.14em] text-muted">
              <Cpu className="h-3.5 w-3.5" /> Stockage disponible
            </p>
            <p className="mt-2 font-display text-lg font-semibold text-ink">
              {status ? formatBytes(status.storage.free_bytes) : "—"}
            </p>
            <p className="mt-1 truncate text-[11px] text-muted">
              {status?.storage.output_dir ?? "Dossier de sortie inconnu"}
            </p>
          </div>
          <div className="rounded-xl border border-white/[0.055] bg-white/[0.02] p-4">
            <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.14em] text-muted">
              <ShieldCheck className="h-3.5 w-3.5" /> Seuil de reconnaissance
            </p>
            <p className="mt-2 font-display text-lg font-semibold text-ink">
              {status ? status.engine.threshold.toFixed(3) : "—"}
            </p>
            <p className="mt-1 text-[11px] text-muted">
              Similarité cosinus SFace
            </p>
          </div>
        </div>

        <div className="mt-4 rounded-xl border border-white/[0.055] bg-white/[0.02] px-4 py-3">
          <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted">
            Point d&apos;accès API
          </p>
          <p className="mt-1 break-all font-mono text-[12px] text-ink">
            {API_URL}
          </p>
        </div>

        {status?.engine.error ? (
          <p className="mt-4 rounded-xl border border-amber-400/20 bg-amber-500/[0.07] px-4 py-3 text-xs leading-relaxed text-amber-200">
            {status.engine.error}
          </p>
        ) : null}
      </Modal>
    </>
  );
}
