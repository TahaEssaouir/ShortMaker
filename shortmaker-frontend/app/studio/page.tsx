"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FaceFocusPanel } from "@/components/face-focus-panel";
import { Header } from "@/components/header";
import {
  AlertTriangle,
  ArrowRight,
  Film,
  ScanFace,
  Scissors,
  Sparkles,
  UploadCloud,
  Zap,
} from "@/components/icons";
import { ProcessingTracker } from "@/components/processing-tracker";
import { SettingsPanel } from "@/components/settings-panel";
import { ShortsGallery } from "@/components/shorts-gallery";
import { StudioMotion } from "@/components/studio-motion";
import { ToastViewport, useToasts } from "@/components/toast";
import { MAX_FILE_BYTES, UploadZone, validateVideoFile } from "@/components/upload-zone";
import { VideoPreview } from "@/components/video-preview";
import { Badge } from "@/components/ui";
import { useJobProgress } from "@/hooks/use-job-progress";
import { useProfiles } from "@/hooks/use-profiles";
import { useSystemStatus } from "@/hooks/use-system-status";
import {
  ApiError,
  createJob as createGenerationJob,
  getStudioConfig,
  mediaUrl,
} from "@/lib/api";
import type {
  Job,
  Quality,
  TargetMode,
  VideoMetadata,
} from "@/lib/types";
import { inspectVideo } from "@/lib/video";

const STEPS = [
  { label: "Importer", icon: UploadCloud, target: "workspace" },
  { label: "Cibler", icon: ScanFace, target: "ciblage" },
  { label: "Générer", icon: Scissors, target: "generation" },
];

const GALLERY_STORAGE_KEY = "shortmaker.gallery.v1";

function loadStoredJobs(): Job[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.sessionStorage.getItem(GALLERY_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return (parsed as Job[]).filter(
      (item) => item && item.status === "completed" && item.result,
    );
  } catch {
    return [];
  }
}

function saveStoredJobs(jobs: Job[]) {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(GALLERY_STORAGE_KEY, JSON.stringify(jobs));
}

function clearStoredJobs() {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(GALLERY_STORAGE_KEY);
}

export default function Home() {
  const {
    status,
    error: statusError,
    loading: statusLoading,
    refresh: refreshStatus,
  } = useSystemStatus();
  const {
    profiles,
    loading: profilesLoading,
    refresh: refreshProfiles,
    remove: removeProfile,
    deletingId,
  } = useProfiles();
  const { items: toasts, push, dismiss } = useToasts();

  const [maxFileBytes, setMaxFileBytes] = useState(MAX_FILE_BYTES);
  const [file, setFile] = useState<File | null>(null);
  const [thumbnail, setThumbnail] = useState<string | null>(null);
  const [metadata, setMetadata] = useState<VideoMetadata | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const inspectToken = useRef(0);

  const [mode, setMode] = useState<TargetMode>("auto");
  const [selectedProfileId, setSelectedProfileId] = useState<string | null>(
    null,
  );
  const [count, setCount] = useState(5);
  const [quality, setQuality] = useState<Quality>("standard");

  const [jobId, setJobId] = useState<string | null>(null);
  const { job, error: jobError, live } = useJobProgress(jobId);
  const [launching, setLaunching] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [history, setHistory] = useState<Job[]>([]);
  const [selectedHistoryId, setSelectedHistoryId] = useState<string | null>(
    null,
  );
  const handledJob = useRef<string | null>(null);

  const refreshHistory = useCallback(async () => {
    const completed = loadStoredJobs();
    setHistory(completed);
    setSelectedHistoryId((current) => {
      if (current && completed.some((item) => item.id === current)) return current;
      return completed[0]?.id ?? null;
    });
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refreshHistory();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [refreshHistory]);

  useEffect(() => {
    if (!job) return;
    if (job.status !== "completed" && job.status !== "failed") return;
    const key = `${job.id}:${job.status}`;
    const terminalJob = job;

    const timer = window.setTimeout(() => {
      if (handledJob.current === key) return;
      handledJob.current = key;
      if (terminalJob.status === "completed") {
        const total =
          terminalJob.result?.total_shorts_generated ??
          terminalJob.options.count;
        setHistory((current) => {
          const next = [
            terminalJob,
            ...current.filter((item) => item.id !== terminalJob.id),
          ].slice(0, 20);
          saveStoredJobs(next);
          return next;
        });
        setSelectedHistoryId(terminalJob.id);
        push(
          "success",
          "Vos Shorts sont prêts",
          `${total} Short${total > 1 ? "s" : ""} généré${
            total > 1 ? "s" : ""
          } et prêt${total > 1 ? "s" : ""} à publier.`,
        );
      } else {
        push(
          "error",
          "Génération interrompue",
          terminalJob.error ?? "Consultez le détail de l'étape en échec.",
        );
      }
    }, 0);

    return () => window.clearTimeout(timer);
  }, [job, push, refreshHistory]);

  const activeProfile = useMemo(
    () => profiles.find((profile) => profile.id === selectedProfileId) ?? null,
    [profiles, selectedProfileId],
  );
  const activeProfileId = activeProfile?.id ?? null;

  const processingJob = useMemo(
    () =>
      job && (job.status === "queued" || job.status === "processing")
        ? job
        : null,
    [job],
  );

  const selectedArchive = useMemo(
    () =>
      history.find((item) => item.id === selectedHistoryId) ??
      history[0] ??
      null,
    [history, selectedHistoryId],
  );

  const displayJob = useMemo(() => {
    if (processingJob) return null;
    if (selectedArchive) return selectedArchive;
    if (job) return job;
    return null;
  }, [job, processingJob, selectedArchive]);

  const locked = launching || Boolean(processingJob);

  const disabledReason = useMemo(() => {
    if (launching) {
      return uploadProgress === null
        ? "Import et préparation de la vidéo…"
        : `Envoi de la vidéo… ${uploadProgress} %`;
    }
    if (processingJob) return "Une génération est déjà en cours.";
    if (!file) return "Ajoutez une vidéo pour démarrer.";
    if (inspecting) return "Lecture des métadonnées de la vidéo…";
    if (mode === "face" && !activeProfileId) {
      return "Sélectionnez un profil Target Speaker.";
    }
    if (statusError) {
      return "Backend injoignable — démarrez le serveur FastAPI.";
    }
    if (status && !status.operational) {
      return "Moteur IA incomplet — vérifiez les services.";
    }
    return null;
  }, [
    file,
    inspecting,
    activeProfileId,
    launching,
    uploadProgress,
    mode,
    processingJob,
    status,
    statusError,
  ]);

  const canGenerate = disabledReason === null;
  const currentStep = !file || inspecting ? "workspace" : mode === "face" && !activeProfileId ? "ciblage" : "generation";

  useEffect(() => {
    let cancelled = false;
    getStudioConfig()
      .then((config) => {
        if (cancelled) return;
        const serverLimit = config.max_upload_bytes;
        if (typeof serverLimit === "number" && serverLimit > 0) {
          setMaxFileBytes(Math.min(MAX_FILE_BYTES, serverLimit));
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const handleVideo = async (next: File) => {
    const error = validateVideoFile(next, maxFileBytes);
    if (error) {
      push("error", "Fichier non valide", error);
      return;
    }

    if (job && job.status === "completed") {
      setSelectedHistoryId(job.id);
    }
    setJobId(null);
    handledJob.current = null;
    setFile(next);
    setThumbnail(null);
    setMetadata(null);
    setInspecting(true);
    const token = ++inspectToken.current;

    try {
      const inspection = await inspectVideo(next);
      if (inspectToken.current !== token) return;
      setThumbnail(inspection.thumbnail);
      setMetadata({
        duration: inspection.duration,
        width: inspection.width,
        height: inspection.height,
      });
      if (inspection.duration < 5) {
        push(
          "info",
          "Vidéo très courte",
          "La durée minimale recommandée est de 5 secondes. L'analyse peut être limitée.",
        );
      }
    } catch {
      if (inspectToken.current !== token) return;
      push(
        "info",
        "Aperçu indisponible",
        "Le navigateur ne décode pas cette vidéo, mais le studio peut tout de même l'analyser.",
      );
    } finally {
      if (inspectToken.current === token) setInspecting(false);
    }
  };

  const handleRemove = () => {
    inspectToken.current += 1;
    setFile(null);
    setThumbnail(null);
    setMetadata(null);
    setInspecting(false);
    setJobId(null);
    handledJob.current = null;
  };

  const startWorkspace = () => {
    document
      .getElementById("workspace")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleGenerate = async () => {
    if (launching) return;
    if (!file) {
      startWorkspace();
      return;
    }
    if (mode === "face" && !activeProfileId) {
      push(
        "error",
        "Profil requis",
        "Sélectionnez ou créez un profil Target Speaker avant de générer.",
      );
      return;
    }
    if (status && !status.operational) {
      push(
        "error",
        "Moteur IA incomplet",
        "Un service requis est indisponible. Vérifiez le détail affiché en haut de page puis redémarrez le backend.",
      );
      return;
    }

    setLaunching(true);
    setUploadProgress(0);
    try {
      const created = await createGenerationJob(
        {
          file,
          mode,
          profileId: activeProfileId,
          count,
          subtitleStyle: "none",
          quality,
        },
        (sent, total) => {
          setUploadProgress(total > 0 ? Math.round((sent / total) * 100) : 100);
        },
      );
      setSelectedHistoryId(null);
      handledJob.current = null;
      setJobId(created.id);
      push(
        "info",
        "Génération lancée",
        `${file.name} · ${count} Short${count > 1 ? "s" : ""} · 9:16`,
      );
    } catch (cause) {
      const message =
        cause instanceof ApiError
          ? cause.message
          : cause instanceof Error
            ? cause.message
            : "Impossible de lancer la génération.";
      push("error", "Lancement impossible", message);
      if (cause instanceof ApiError && cause.status === 404) {
        setSelectedProfileId(null);
        refreshProfiles();
      }
    } finally {
      setLaunching(false);
      setUploadProgress(null);
    }
  };

  const handleRetry = () => {
    if (!file) {
      startWorkspace();
      return;
    }
    handleGenerate();
  };

  const resetStudio = () => {
    if (job && job.status === "completed") {
      setSelectedHistoryId(job.id);
    }
    setJobId(null);
    handledJob.current = null;
    setFile(null);
    setThumbnail(null);
    setMetadata(null);
    setInspecting(false);
    startWorkspace();
  };

  const handleCloseResults = () => {
    clearStoredJobs();
    setHistory([]);
    setSelectedHistoryId(null);
    if (!processingJob) {
      setJobId(null);
      handledJob.current = null;
    }
  };

  const missingServices = status
    ? [
        !status.services.ffmpeg ? "FFmpeg" : null,
        !status.services.groq ? "Groq (transcription)" : null,
        !status.services.gemini ? "Gemini (analyse)" : null,
      ].filter((value): value is string => Boolean(value))
    : [];

  return (
    <StudioMotion>
    <div className="relative flex min-h-full flex-col">
      <Header
        status={status}
        loading={statusLoading}
        offline={Boolean(statusError)}
        onRefresh={refreshStatus}
      />

      <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 pb-14 pt-7 sm:px-8 lg:px-10">
        <section className="reveal-intro studio-intro mb-6 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="accent" className="gap-1.5">
                <Sparkles className="h-3 w-3" />
                Studio IA
              </Badge>
              <span className="text-[11px] font-medium text-muted">
                Target Speaker Focus
              </span>
            </div>
            <h1 className="mt-3 max-w-[16ch] font-display text-[36px] font-medium leading-[1.02] tracking-[-0.03em] text-ink sm:text-[48px] lg:text-[56px]">
              Vos longues vidéos,
              <span className="mt-1 block text-accent-text">
                réduites à l&apos;essentiel.
              </span>
            </h1>
            <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted sm:text-sm">
              Détection des moments forts et cadrage vertical centré sur votre
              invité. Du fichier brut au Short prêt à publier, en un seul flux.
            </p>
          </div>

          <nav aria-label="Étapes de création" className="workflow">
            {STEPS.map(({ label, icon: Icon, target }) => (
              <a key={target} href={`#${target}`}
                aria-current={target === currentStep ? "step" : undefined}>
                <Icon className="h-4 w-4" />
                {label}
              </a>
            ))}
          </nav>
        </section>

        {statusError ? (
          <div
            role="alert"
            className="mb-4 flex items-start gap-3 rounded-xl border border-red-400/30 bg-red-500/10 px-4 py-3 text-[12px] text-ink"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-medium">Moteur IA hors ligne</p>
              <p className="mt-0.5 text-muted">{statusError}</p>
            </div>
          </div>
        ) : status && !status.operational && missingServices.length > 0 ? (
          <div
            role="alert"
            className="mb-4 flex items-start gap-3 rounded-xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-[12px] text-ink"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-medium">Configuration incomplète</p>
              <p className="mt-0.5 text-muted">
                Services manquants : {missingServices.join(", ")}. Renseignez
                les clés dans le fichier .env puis redémarrez le backend.
              </p>
            </div>
          </div>
        ) : null}

        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.85fr)_minmax(340px,1fr)] xl:gap-5">
          <div id="workspace" className="reveal-stage min-w-0 scroll-mt-24 space-y-4">
            <div className="flex items-center justify-between px-1">
              <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted">
                <Film className="h-3.5 w-3.5 text-muted" />
                Espace de travail
              </p>
              {file ? (
                <span className="inline-flex items-center gap-1.5 text-xs text-muted">
                  <Zap className="h-3 w-3 text-accent-text" />
                  Prêt pour l&apos;analyse
                </span>
              ) : null}
            </div>

            {!file ? (
              <>
                <UploadZone
                  onFile={handleVideo}
                  onError={(message) => push("error", "Import impossible", message)}
                  disabled={locked}
                  maxFileBytes={maxFileBytes}
                />
                <div className="grid gap-2 sm:grid-cols-3">
                  {[
                    {
                      title: "Import sécurisé",
                      text: "Vos fichiers restent sur votre machine, dans le dossier du projet.",
                      icon: UploadCloud,
                    },
                    {
                      title: "Ciblage précis",
                      text: "Reconnaissance faciale locale avec profils réutilisables.",
                      icon: ScanFace,
                    },
                    {
                      title: "Prêt à publier",
                      text: "1080 × 1920 et téléchargement ZIP.",
                      icon: Scissors,
                    },
                  ].map((item) => {
                    const Icon = item.icon;
                    return (
                      <div
                        key={item.title}
                        className="glass-soft rounded-xl px-4 py-4"
                      >
                        <p className="flex items-center gap-2 text-sm font-medium text-ink">
                          <Icon className="h-3.5 w-3.5 text-accent-text" />
                          {item.title}
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-muted">
                          {item.text}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <>
                {job ? (
                  <ProcessingTracker
                    job={job}
                    live={live}
                    onReset={resetStudio}
                    onRetry={handleRetry}
                  />
                ) : null}
                <VideoPreview
                  file={file}
                  thumbnail={thumbnail}
                  metadata={metadata}
                  onRemove={handleRemove}
                  onReplace={handleVideo}
                  disabled={locked}
                />
                {!job ? (
                  <div className="flex items-start gap-3 rounded-xl border border-line bg-raised px-4 py-3">
                    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-accent/30 bg-accent/15 text-accent-text">
                      <Sparkles className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                      <p className="text-[12px] font-medium text-ink">
                        Tout est prêt dans l&apos;espace de travail
                      </p>
                      <p className="mt-0.5 text-[11px] leading-relaxed text-muted">
                        Configurez le ciblage et les réglages du studio, puis
                        lancez la génération. La progression s&apos;affichera ici,
                        étape par étape.
                      </p>
                    </div>
                  </div>
                ) : null}
                {jobError ? (
                  <p className="rounded-xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-xs text-ink">
                    Suivi temps réel indisponible ({jobError}). La progression
                    continue d&apos;être actualisée automatiquement.
                  </p>
                ) : null}
              </>
            )}
          </div>

          <aside className="min-w-0">
            <div className="reveal-side space-y-4 lg:sticky lg:top-20">
              <FaceFocusPanel
                mode={mode}
                onModeChange={setMode}
                profiles={profiles}
                profilesLoading={profilesLoading}
                selectedProfileId={activeProfileId}
                onSelectProfile={setSelectedProfileId}
                onProfilesChanged={refreshProfiles}
                onDeleteProfile={removeProfile}
                deletingId={deletingId}
                disabled={locked}
                notify={push}
              />

              <SettingsPanel
                mode={mode}
                count={count}
                onCountChange={setCount}
                quality={quality}
                onQualityChange={setQuality}
                profileName={activeProfile?.name ?? null}
                disabled={!canGenerate}
                submitting={launching}
                disabledReason={disabledReason}
                onGenerate={handleGenerate}
              />
            </div>
          </aside>
        </div>

        <div className="mt-9">
          <ShortsGallery
            history={history}
            displayJob={displayJob}
            selectedJobId={selectedArchive?.id ?? null}
            onSelectJob={(id) => setSelectedHistoryId(id)}
            processingJob={processingJob}
            onRetry={handleRetry}
            onStart={startWorkspace}
            onClose={handleCloseResults}
          />
        </div>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-[1440px] flex-col items-start justify-between gap-3 px-4 py-6 sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <p className="text-[11px] text-muted">
            ShortMaker · Studio de création de Shorts
          </p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-muted">
            <span className="inline-flex items-center gap-1.5">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  status?.operational ? "bg-green-400" : "bg-amber-400"
                }`}
              />
              {status?.operational ? "Tous les services sont opérationnels" : "Services partiels"}
            </span>
            <span className="hidden h-3 w-px bg-line sm:block" />
            <span>Vos sources en local · Format 9:16</span>
            <span className="hidden h-3 w-px bg-line sm:block" />
            <a
              href={mediaUrl("/docs")}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 transition hover:text-ink"
            >
              API
              <ArrowRight className="h-3 w-3" />
            </a>
          </div>
        </div>
      </footer>

      <ToastViewport items={toasts} onDismiss={dismiss} />
    </div>
    </StudioMotion>
  );
}
