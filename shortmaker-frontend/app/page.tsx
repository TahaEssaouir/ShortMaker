"use client";

import Link from "next/link";

import { Compress } from "@/components/compressor/icons";
import { Header } from "@/components/header";
import { HeroMotion } from "@/components/hero-motion";
import { ArrowRight } from "@/components/icons";
import { useSystemStatus } from "@/hooks/use-system-status";

const STEPS = [
  {
    title: "Importez la vidéo",
    text: "Déposez un fichier MP4, MOV, MKV ou WebM, jusqu’à 10 Go. ShortMaker lit la durée, l’image et le son avant de lancer le travail.",
  },
  {
    title: "Choisissez qui suivre",
    text: "Laissez le cadrage automatique trouver le visage dominant, ou créez un profil Focus visage avec quelques photos de la personne à garder au centre.",
  },
  {
    title: "Réglez le rendu",
    text: "Indiquez le nombre de Shorts, de 3 à 20, puis la qualité : brouillon, standard ou haute qualité, au format vertical 9:16.",
  },
  {
    title: "Générez",
    text: "Lancez la génération. La transcription, le choix des moments forts et le recadrage avancent étape par étape dans le studio.",
  },
  {
    title: "Récupérez les Shorts",
    text: "Ouvrez chaque clip, vérifiez le cadrage, puis téléchargez les fichiers ou l’archive ZIP.",
  },
];

export default function HomePage() {
  const {
    status,
    error: statusError,
    loading: statusLoading,
    refresh: refreshStatus,
  } = useSystemStatus();

  return (
    <HeroMotion>
      <div className="relative flex min-h-full flex-col">
        <Header
          status={status}
          loading={statusLoading}
          offline={Boolean(statusError)}
          onRefresh={refreshStatus}
          page="home"
        />

        <main className="mx-auto flex w-full max-w-[1120px] flex-1 flex-col px-4 pb-16 pt-10 sm:px-8 sm:pt-16">
          <section className="reveal-hero max-w-3xl">
            <p className="hero-kicker text-sm font-medium text-accent-text">
              De la vidéo longue au Short vertical
            </p>
            <h1 className="mt-4 font-display text-[42px] font-medium leading-[0.98] tracking-[-0.035em] text-ink sm:text-[64px] lg:text-[76px]">
              <span className="hero-line block overflow-hidden">
                <span className="hero-line-inner block">Vos longues vidéos,</span>
              </span>
              <span className="hero-line mt-2 block overflow-hidden text-accent-text">
                <span className="hero-line-inner block">réduites à l&apos;essentiel.</span>
              </span>
            </h1>
            <p className="hero-copy mt-6 max-w-xl text-base leading-relaxed text-muted sm:text-lg">
              ShortMaker repère les moments forts, cadre l&apos;intervenant au
              centre et produit des Shorts 9:16 prêts à publier. Le studio suit
              cinq étapes, du fichier brut au téléchargement.
            </p>
            <div className="hero-actions mt-8 flex flex-wrap items-center gap-3">
              <Link
                href="/studio"
                className="btn-primary inline-flex h-12 items-center gap-2.5 rounded-xl px-5 text-sm font-semibold text-accent-ink"
              >
                Générer mes Shorts
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/compression"
                className="inline-flex h-12 items-center gap-2.5 rounded-xl border border-line bg-raised px-5 text-sm font-medium text-ink transition hover:bg-raised-strong"
              >
                <Compress className="h-4 w-4 text-accent-text" />
                Compresser une vidéo
              </Link>
              <a
                href="#etapes"
                className="inline-flex h-12 items-center rounded-xl border border-line bg-raised px-5 text-sm font-medium text-ink transition hover:bg-raised-strong"
              >
                Voir les étapes
              </a>
            </div>
          </section>

          <section id="etapes" className="mt-16 scroll-mt-24 sm:mt-24">
            <h2 className="reveal-steps-title font-display text-[28px] font-medium tracking-[-0.03em] text-ink sm:text-[36px]">
              Comment générer les Shorts
            </h2>
            <p className="reveal-steps-copy mt-3 max-w-2xl text-sm leading-relaxed text-muted sm:text-base">
              Le parcours reste le même à chaque vidéo. Vous importez, vous
              ciblez la personne, vous réglez le rendu, puis vous récupérez les
              clips.
            </p>

            <ol className="mt-8 divide-y divide-line border-y border-line">
              {STEPS.map((step, index) => (
                <li
                  key={step.title}
                  className="reveal-step grid gap-3 py-6 sm:grid-cols-[72px_minmax(0,1fr)] sm:items-start sm:gap-6"
                >
                  <span className="font-display text-2xl text-accent-text">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <div>
                    <h3 className="text-lg font-semibold tracking-[-0.02em] text-ink">
                      {step.title}
                    </h3>
                    <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-muted">
                      {step.text}
                    </p>
                  </div>
                </li>
              ))}
            </ol>

            <Link
              href="/studio"
              className="btn-primary mt-8 inline-flex h-12 items-center gap-2.5 rounded-xl px-5 text-sm font-semibold text-accent-ink"
            >
              Ouvrir le studio
              <ArrowRight className="h-4 w-4" />
            </Link>
          </section>

          <section className="glass mt-16 flex flex-col gap-5 rounded-2xl p-6 sm:mt-24 sm:flex-row sm:items-center sm:justify-between sm:p-8">
            <div className="max-w-xl">
              <h2 className="font-display text-[26px] font-medium tracking-[-0.03em] text-ink sm:text-[30px]">
                Allégez aussi vos vidéos sources
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-muted sm:text-base">
                Le compresseur analyse chaque vidéo, propose un profil adapté et mesure la qualité obtenue. Plusieurs fichiers peuvent être traités à la suite.
              </p>
            </div>
            <Link
              href="/compression"
              className="inline-flex h-12 shrink-0 items-center justify-center gap-2.5 rounded-xl border border-accent/40 bg-accent/15 px-5 text-sm font-semibold text-ink transition hover:bg-accent/25"
            >
              Ouvrir le compresseur
              <ArrowRight className="h-4 w-4" />
            </Link>
          </section>
        </main>

        <footer className="border-t border-line">
          <div className="mx-auto flex max-w-[1120px] px-4 py-6 text-[12px] text-muted sm:px-8">
            ShortMaker · Studio de création de Shorts
          </div>
        </footer>
      </div>
    </HeroMotion>
  );
}
