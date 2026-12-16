"use client";

import { cn } from "@/lib/cn";
import type { Quality, TargetMode } from "@/lib/types";
import {
  ArrowRight,
  Check,
  Film,
  Layers,
  ShieldCheck,
  Sparkles,
  Wand,
  Zap,
} from "./icons";
import { Badge, Button, Segmented } from "./ui";

const QUALITY_LABELS: Record<
  Quality,
  { label: string; hint: string; dimensions: string }
> = {
  draft: {
    label: "Brouillon",
    hint: "Rendu rapide",
    dimensions: "720 × 1280",
  },
  standard: {
    label: "Standard",
    hint: "Recommandé",
    dimensions: "1080 × 1920",
  },
  high: {
    label: "Haute qualité",
    hint: "Rendu maximal",
    dimensions: "1080 × 1920",
  },
};

const COUNT_HINTS: Record<number, string> = {
  3: "Essentiel",
  5: "Recommandé",
  10: "Dense",
  20: "Maximum",
};

export function SettingsPanel({
  mode,
  count,
  onCountChange,
  quality,
  onQualityChange,
  profileName,
  disabled,
  submitting,
  disabledReason,
  onGenerate,
}: {
  mode: TargetMode;
  count: number;
  onCountChange: (count: number) => void;
  quality: Quality;
  onQualityChange: (quality: Quality) => void;
  profileName: string | null;
  disabled: boolean;
  submitting: boolean;
  disabledReason: string | null;
  onGenerate: () => void;
}) {
  return (
    <section id="generation" className="scroll-mt-20 glass panel-sheen relative overflow-hidden rounded-2xl">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px hairline" />
      <div className="flex items-center justify-between gap-3 px-5 pt-5">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-xl border border-violet-400/20 bg-violet-500/10 text-violet-300">
            <Wand className="h-[18px] w-[18px]" />
          </span>
          <div>
            <h3 className="font-display text-[15px] font-semibold tracking-tight text-ink">
              Réglages du studio
            </h3>
            <p className="text-[11px] text-muted">
              Format et qualité de rendu
            </p>
          </div>
        </div>
        <Badge tone="neutral">
          <Film className="h-3 w-3" />
          9:16
        </Badge>
      </div>

      <div className="space-y-5 px-5 pb-5 pt-4">
        <div>
          <div className="mb-2 flex items-center justify-between">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">
              Nombre de Shorts
            </p>
            <span className="text-xs text-muted">
              {COUNT_HINTS[count] ?? ""}
            </span>
          </div>
          <Segmented
            ariaLabel="Nombre de Shorts à générer"
            value={String(count)}
            onChange={(value) => onCountChange(Number(value))}
            disabled={disabled}
            options={[3, 5, 10, 20].map((value) => ({
              value: String(value),
              label: String(value),
            }))}
          />
        </div>

        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">
            Qualité
          </p>
          <div className="space-y-1.5" role="radiogroup" aria-label="Qualité">
            {(Object.keys(QUALITY_LABELS) as Quality[]).map((value, index, all) => {
              const meta = QUALITY_LABELS[value];
              const active = quality === value;
              return (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  tabIndex={active ? 0 : -1}
                  onKeyDown={(event) => {
                    if (disabled) return;
                    const keys = [
                      "ArrowRight",
                      "ArrowDown",
                      "ArrowLeft",
                      "ArrowUp",
                      "Home",
                      "End",
                    ];
                    if (!keys.includes(event.key)) return;
                    event.preventDefault();
                    let nextIndex = index;
                    if (event.key === "Home") nextIndex = 0;
                    else if (event.key === "End") nextIndex = all.length - 1;
                    else {
                      const step =
                        event.key === "ArrowRight" ||
                        event.key === "ArrowDown"
                          ? 1
                          : -1;
                      nextIndex =
                        (index + step + all.length) % all.length;
                    }
                    onQualityChange(all[nextIndex]);
                    const radios = Array.from(
                      event.currentTarget.parentElement?.querySelectorAll<HTMLElement>(
                        '[role="radio"]',
                      ) ?? [],
                    );
                    radios[nextIndex]?.focus();
                  }}
                  onClick={() => onQualityChange(value)}
                  disabled={disabled}
                  className={cn(
                    "flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-50",
                    active
                      ? "border-purple-400/35 bg-purple-500/[0.07]"
                      : "border-white/[0.06] bg-white/[0.015] hover:border-white/12 hover:bg-white/[0.035]",
                  )}
                >
                  <span
                    className={cn(
                      "grid h-4 w-4 shrink-0 place-items-center rounded-full border",
                      active
                        ? "border-purple-400 bg-purple-500 text-white"
                        : "border-white/20 bg-transparent",
                    )}
                  >
                    {active ? <Check className="h-2.5 w-2.5" /> : null}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <span className="text-[12px] font-medium text-ink">
                        {meta.label}
                      </span>
                      {value === "standard" ? (
                        <span className="rounded-full border border-green-400/20 bg-green-500/10 px-1.5 py-0.5 text-[9px] font-medium text-green-300">
                          Recommandé
                        </span>
                      ) : null}
                    </span>
                    <span className="mt-0.5 block text-[10px] text-muted">
                      {meta.hint}
                    </span>
                  </span>
                  <span className="shrink-0 font-mono text-[10px] text-muted">
                    {meta.dimensions}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3">
          <p className="flex items-center gap-2 text-[11px] font-medium text-muted">
            <Layers className="h-3.5 w-3.5 text-purple-300" />
            {mode === "face"
              ? profileName
                ? `Ciblage : ${profileName}`
                : "Ciblage : profil à sélectionner"
              : "Ciblage : visage dominant automatique"}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            {count} Short{count > 1 ? "s" : ""} ·{" "}
            {QUALITY_LABELS[quality].dimensions}
          </p>
        </div>

        <div>
          <Button
            variant="primary"
            size="lg"
            className="w-full"
            onClick={onGenerate}
            disabled={disabled}
            loading={submitting}
            icon={!submitting ? <Sparkles /> : undefined}
            iconRight={!submitting ? <ArrowRight /> : undefined}
          >
            {submitting
              ? "Préparation de la génération…"
              : "Générer mes Shorts"}
          </Button>
          <p className="mt-2.5 flex items-center justify-center gap-1.5 text-center text-xs text-muted">
            {disabledReason ? (
              <>
                <Zap className="h-3 w-3 text-amber-400" />
                {disabledReason}
              </>
            ) : (
              <>
                <ShieldCheck className="h-3 w-3 text-green-400/70" />
                Pipeline sécurisé · environ 2 à 10 min
              </>
            )}
          </p>
        </div>
      </div>
    </section>
  );
}
