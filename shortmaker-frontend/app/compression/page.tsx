"use client";

import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { useRef } from "react";

import { Compress } from "@/components/compressor/icons";
import { CompressorToasts } from "@/components/compressor/toast";
import { Workspace } from "@/components/compressor/workspace";
import { Header } from "@/components/header";
import { Badge } from "@/components/ui";
import { useSystemStatus } from "@/hooks/use-system-status";

gsap.registerPlugin(useGSAP);

export default function CompressionPage() {
  const root = useRef<HTMLDivElement>(null);
  const {
    status,
    error: statusError,
    loading: statusLoading,
    refresh: refreshStatus,
  } = useSystemStatus();

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap
          .timeline({ defaults: { ease: "power3.out" } })
          .from(".reveal-header", { y: -8, opacity: 0, duration: 0.32 })
          .from(".reveal-intro", { y: 14, opacity: 0, duration: 0.42 }, "-=0.1")
          .from(".reveal-stage", { y: 16, opacity: 0, duration: 0.46 }, "-=0.16");
      });
      return () => mm.revert();
    },
    { scope: root },
  );

  return (
    <div ref={root} className="relative flex min-h-full flex-col">
      <Header
        status={status}
        loading={statusLoading}
        offline={Boolean(statusError)}
        onRefresh={refreshStatus}
        page="compression"
      />

      <main className="mx-auto w-full max-w-[1200px] flex-1 px-4 pb-14 pt-7 sm:px-8 lg:px-10">
        <section className="reveal-intro studio-intro mb-6">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="accent" className="gap-1.5">
              <Compress className="h-3 w-3" />
              Compression vidéo
            </Badge>
            <span className="text-[11px] font-medium text-muted">HEVC · AV1 · H.264</span>
          </div>
          <h1 className="mt-3 font-display text-[36px] font-medium leading-[1.02] tracking-[-0.03em] text-ink sm:text-[48px] lg:text-[56px]">
            Des vidéos plus légères,
            <span className="mt-1 block text-accent-text">une image fidèle.</span>
          </h1>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted">
            Importez plusieurs vidéos, choisissez un profil et vérifiez la qualité du résultat avant de le télécharger.
          </p>
        </section>

        <div className="reveal-stage">
          <Workspace />
        </div>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-[1200px] px-4 py-6 text-[11px] text-muted sm:px-8 lg:px-10">
          ShortMaker · Compression vidéo · fichiers temporaires supprimés automatiquement
        </div>
      </footer>

      <CompressorToasts />
    </div>
  );
}
