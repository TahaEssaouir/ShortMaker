"use client";

import { useEffect, useRef, useState } from "react";

import { ApiError, createProfile, mediaUrl } from "@/lib/api";
import { cn } from "@/lib/cn";
import type {
  FaceProfile,
  ProfileImageResult,
  TargetMode,
} from "@/lib/types";
import type { ToastTone } from "./toast";
import {
  AlertTriangle,
  Check,
  ImagePlus,
  Plus,
  ScanFace,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserRound,
  X,
} from "./icons";
import { Badge, Button, Modal, Segmented } from "./ui";

const MAX_PHOTO_BYTES = 15 * 1024 * 1024;
const MIN_PHOTOS = 3;
const MAX_PHOTOS = 5;
const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];

type Notify = (tone: ToastTone, title: string, message?: string) => void;

function validatePhoto(file: File): string | null {
  if (!ALLOWED_TYPES.includes(file.type)) {
    return "Format image non supporté (JPG, PNG ou WebP).";
  }
  if (file.size > MAX_PHOTO_BYTES) {
    return "Image trop lourde (15 Mo maximum).";
  }
  return null;
}

interface PhotoSlot {
  file: File;
  preview: string;
  error: string | null;
}

function ProfileCreator({
  onClose,
  onCreated,
  notify,
}: {
  onClose: () => void;
  onCreated: (profile: FaceProfile) => void;
  notify: Notify;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const photosRef = useRef<PhotoSlot[]>([]);
  const [name, setName] = useState("");
  const [photos, setPhotos] = useState<PhotoSlot[]>([]);
  const [serverResults, setServerResults] = useState<ProfileImageResult[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    photosRef.current = photos;
  }, [photos]);

  useEffect(() => {
    return () => {
      photosRef.current.forEach((photo) => URL.revokeObjectURL(photo.preview));
    };
  }, []);

  const addFiles = (files: FileList | File[]) => {
    const list = Array.from(files);
    if (!list.length) return;
    setFormError(null);
    setServerResults([]);
    const current = photosRef.current;
    const room = MAX_PHOTOS - current.length;
    if (room <= 0) {
      setFormError(`Vous pouvez importer ${MAX_PHOTOS} photos maximum.`);
      return;
    }
    const accepted: PhotoSlot[] = [];
    for (const file of list.slice(0, room)) {
      const error = validatePhoto(file);
      if (error) {
        setFormError(error);
        continue;
      }
      accepted.push({
        file,
        preview: URL.createObjectURL(file),
        error: null,
      });
    }
    if (list.length > room) {
      setFormError(
        `Seules les ${room} premières photos ont été ajoutées (${MAX_PHOTOS} maximum).`,
      );
    }
    const next = [...current, ...accepted];
    photosRef.current = next;
    setPhotos(next);
  };

  const removePhoto = (index: number) => {
    setPhotos((current) => {
      const target = current[index];
      if (target) URL.revokeObjectURL(target.preview);
      return current.filter((_, itemIndex) => itemIndex !== index);
    });
    setServerResults([]);
  };

  const submit = async () => {
    if (submitting) return;
    const trimmed = name.trim();
    if (trimmed.length < 2) {
      setFormError("Donnez un nom à ce profil (2 caractères minimum).");
      return;
    }
    if (photos.length < MIN_PHOTOS) {
      setFormError(
        `Ajoutez au moins ${MIN_PHOTOS} photos de référence (${photos.length}/${MAX_PHOTOS}).`,
      );
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      const { profile, images } = await createProfile(
        trimmed,
        photos.map((photo) => photo.file),
      );
      const failed = images.filter((image) => !image.ok).length;
      notify(
        "success",
        "Profil Target Speaker créé",
        failed > 0
          ? `${images.length - failed} photo(s) validée(s), ${failed} ignorée(s).`
          : `« ${profile.name} » est prêt pour le focus visage.`,
      );
      onCreated(profile);
      onClose();
    } catch (cause) {
      if (cause instanceof ApiError) {
        setFormError(cause.message);
        if (cause.images) setServerResults(cause.images);
      } else {
        setFormError(
          cause instanceof Error
            ? cause.message
            : "Impossible de créer le profil.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  const slots = Array.from({ length: MAX_PHOTOS });

  return (
    <Modal
      open
      onClose={() => {
        if (!submitting) onClose();
      }}
      title="Créer un profil Target Speaker"
      description="Ajoutez 3 à 5 photos nettes du visage, de préférence sous des angles et éclairages légèrement différents."
      size="md"
      footer={
        <>
          <p className="mr-auto hidden text-xs text-muted sm:block">
            {photos.length}/{MAX_PHOTOS} photos · {MIN_PHOTOS} minimum
          </p>
          <Button
            variant="ghost"
            onClick={onClose}
            disabled={submitting}
          >
            Annuler
          </Button>
          <Button
            variant="primary"
            loading={submitting}
            onClick={submit}
            icon={!submitting ? <ScanFace /> : undefined}
          >
            {submitting ? "Analyse des visages…" : "Analyser et enregistrer"}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <div>
          <label
            htmlFor="profile-name"
            className="mb-1.5 block text-[12px] font-medium text-ink"
          >
            Nom du profil
          </label>
          <input
            id="profile-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={48}
            placeholder="Ex. Fawzia — Invitée principale"
            disabled={submitting}
            className="h-11 w-full rounded-xl border border-white/10 bg-black/25 px-3.5 text-sm text-ink placeholder:text-muted transition focus:border-purple-400/50 focus:bg-black/35 focus:outline-none focus:ring-2 focus:ring-purple-500/20 disabled:opacity-60"
          />
        </div>

        <div
          onDragEnter={(event) => {
            event.preventDefault();
            if (!submitting) setDragging(true);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={(event) => {
            event.preventDefault();
            setDragging(false);
          }}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            if (!submitting) addFiles(event.dataTransfer.files);
          }}
          className={cn(
            "rounded-2xl border border-dashed p-4 transition",
            dragging
              ? "border-purple-400/60 bg-purple-500/[0.06]"
              : "border-white/[0.1] bg-white/[0.015]",
          )}
        >
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="flex items-center gap-2 text-[12px] font-medium text-ink">
              <ImagePlus className="h-4 w-4 text-purple-300" />
              Photos de référence
            </p>
            <span className="text-[11px] text-muted">
              Glissez-déposez ou cliquez
            </span>
          </div>

          <div className="grid grid-cols-5 gap-2 sm:gap-3">
            {slots.map((_, index) => {
              const photo = photos[index];
              const result = serverResults[index];
              if (!photo) {
                return (
                  <button
                    key={index}
                    type="button"
                    disabled={submitting}
                    onClick={() => inputRef.current?.click()}
                    className="group relative aspect-square rounded-full border border-dashed border-white/15 bg-white/[0.02] transition hover:border-purple-400/50 hover:bg-purple-500/[0.06] disabled:cursor-not-allowed disabled:opacity-50"
                    aria-label={`Ajouter la photo ${index + 1}`}
                  >
                    <Plus className="mx-auto h-5 w-5 text-muted transition group-hover:text-purple-300" />
                    <span className="mt-1 block text-[9.5px] text-muted">
                      {index < MIN_PHOTOS ? "Requis" : "Option"}
                    </span>
                  </button>
                );
              }
              const ok = result?.ok === true;
              const failed = result ? result.ok === false : Boolean(photo.error);
              return (
                <div key={index} className="relative aspect-square">
                  <div
                    className={cn(
                      "h-full w-full overflow-hidden rounded-full border-2 transition",
                      ok
                        ? "border-green-400/80 shadow-[0_0_0_3px_rgba(16,185,129,0.12)]"
                        : failed
                          ? "border-red-400/80 shadow-[0_0_0_3px_rgba(239,68,68,0.12)]"
                          : "border-purple-400/40",
                    )}
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={photo.preview}
                      alt={`Photo de référence ${index + 1}`}
                      className="h-full w-full object-cover"
                    />
                  </div>
                  {!submitting ? (
                    <button
                      type="button"
                      onClick={() => removePhoto(index)}
                      className="absolute -right-1 -top-1 grid h-5 w-5 place-items-center rounded-full border border-white/15 bg-canvas text-ink shadow-lg transition hover:border-red-400/40 hover:text-red-300"
                      aria-label={`Retirer la photo ${index + 1}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  ) : null}
                  {ok ? (
                    <span className="absolute bottom-0 right-0 grid h-5 w-5 place-items-center rounded-full border border-green-300/40 bg-green-500 text-white shadow-lg">
                      <Check className="h-3 w-3" />
                    </span>
                  ) : failed ? (
                    <span className="absolute bottom-0 right-0 grid h-5 w-5 place-items-center rounded-full border border-red-300/40 bg-red-500 text-white shadow-lg">
                      <AlertTriangle className="h-3 w-3" />
                    </span>
                  ) : null}
                  {index < MIN_PHOTOS ? (
                    <span className="absolute -left-1 -top-1 grid h-4 w-4 place-items-center rounded-full border border-purple-400/30 bg-purple-500 text-[8px] font-bold text-white">
                      {index + 1}
                    </span>
                  ) : null}
                </div>
              );
            })}
          </div>

          <input
            ref={inputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            multiple
            className="sr-only"
            disabled={submitting}
            onChange={(event) => {
              if (event.target.files) addFiles(event.target.files);
              event.target.value = "";
            }}
          />

          <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-muted">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-green-400/70" />
            Un seul visage par photo, de face ou légèrement de profil, avec une
            lumière uniforme. Les images sont analysées localement (YuNet +
            SFace) et stockées dans votre dossier de données.
          </p>
        </div>

        {serverResults.some((result) => !result.ok) ? (
          <ul className="space-y-1 rounded-xl border border-red-400/20 bg-red-500/[0.06] px-4 py-3 text-xs text-red-200">
            {serverResults
              .filter((result) => !result.ok)
              .map((result) => (
                <li key={result.index} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>
                    Photo {result.index + 1} :{" "}
                    {result.error ?? "aucun visage exploitable détecté."}
                  </span>
                </li>
              ))}
          </ul>
        ) : null}

        {formError ? (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-red-400/20 bg-red-500/[0.06] px-4 py-3 text-[12px] leading-relaxed text-red-200"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            {formError}
          </p>
        ) : null}
      </div>
    </Modal>
  );
}

function ProfileCard({
  profile,
  selected,
  onSelect,
  onDelete,
  disabled,
}: {
  profile: FaceProfile;
  selected: boolean;
  onSelect: () => void;
  onDelete: () => void;
  disabled?: boolean;
}) {
  const thumbnail = mediaUrl(profile.thumbnail);
  return (
    <div
      className={cn(
        "group relative rounded-xl border p-3 transition-all duration-200",
        selected
          ? "border-purple-400/40 bg-purple-500/[0.08] shadow-[0_0_0_1px_rgba(168,85,247,0.15),0_16px_40px_-24px_rgba(168,85,247,0.6)]"
          : "border-white/[0.07] bg-white/[0.025] hover:border-white/15 hover:bg-white/[0.045]",
        disabled && "opacity-60",
      )}
    >
      <button
        type="button"
        onClick={onSelect}
        disabled={disabled}
        aria-pressed={selected}
        className="flex w-full items-center gap-3 text-left disabled:cursor-not-allowed"
      >
        <span className="relative shrink-0">
          <span
            className={cn(
              "block h-11 w-11 overflow-hidden rounded-full border-2",
              selected ? "border-purple-400/70" : "border-white/10",
            )}
          >
            {thumbnail ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={thumbnail}
                alt={profile.name}
                className="h-full w-full object-cover"
                loading="lazy"
              />
            ) : (
              <span className="grid h-full w-full place-items-center bg-white/[0.04] text-muted">
                <UserRound className="h-5 w-5" />
              </span>
            )}
          </span>
          {selected ? (
            <span className="absolute -bottom-0.5 -right-0.5 grid h-4.5 w-4.5 place-items-center rounded-full border border-green-300/40 bg-green-500 text-white">
              <Check className="h-2.5 w-2.5" />
            </span>
          ) : null}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[12.5px] font-medium text-ink">
            {profile.name}
          </span>
          <span className="mt-0.5 flex items-center gap-1.5 text-xs text-muted">
            <ShieldCheck className="h-3 w-3 text-green-400/70" />
            {profile.photos_count} visage{profile.photos_count > 1 ? "s" : ""} validé
            {profile.photos_count > 1 ? "s" : ""}
          </span>
        </span>
      </button>
      <button
        type="button"
        onClick={onDelete}
        disabled={disabled}
        className="absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-md bg-black/30 text-muted opacity-100 transition hover:bg-red-500/10 hover:text-red-300 focus-visible:opacity-100 disabled:cursor-not-allowed sm:bg-transparent sm:text-muted sm:opacity-0 sm:group-hover:opacity-100"
        aria-label={`Supprimer le profil ${profile.name}`}
      >
        <Trash2 className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function FaceFocusPanel({
  mode,
  onModeChange,
  profiles,
  profilesLoading,
  selectedProfileId,
  onSelectProfile,
  onProfilesChanged,
  onDeleteProfile,
  deletingId,
  disabled,
  notify,
}: {
  mode: TargetMode;
  onModeChange: (mode: TargetMode) => void;
  profiles: FaceProfile[];
  profilesLoading: boolean;
  selectedProfileId: string | null;
  onSelectProfile: (profileId: string | null) => void;
  onProfilesChanged: () => void | Promise<unknown>;
  onDeleteProfile: (profileId: string) => Promise<void>;
  deletingId: string | null;
  disabled?: boolean;
  notify: Notify;
}) {
  const [creatorOpen, setCreatorOpen] = useState(false);
  const [profileToDelete, setProfileToDelete] = useState<FaceProfile | null>(
    null,
  );

  const selected =
    profiles.find((profile) => profile.id === selectedProfileId) ?? null;

  const confirmDelete = async () => {
    if (!profileToDelete) return;
    const target = profileToDelete;
    try {
      await onDeleteProfile(target.id);
      if (selectedProfileId === target.id) onSelectProfile(null);
      notify("success", "Profil supprimé", `« ${target.name} » a été retiré.`);
      setProfileToDelete(null);
    } catch (cause) {
      notify(
        "error",
        "Suppression impossible",
        cause instanceof Error ? cause.message : undefined,
      );
    }
  };

  return (
    <section id="ciblage" className="scroll-mt-20 glass panel-sheen relative overflow-hidden rounded-2xl">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px hairline" />
      <div className="flex items-start justify-between gap-3 px-5 pt-5">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-xl border border-purple-400/20 bg-purple-500/10 text-purple-300">
            <ScanFace className="h-[18px] w-[18px]" />
          </span>
          <div>
            <h3 className="font-display text-[15px] font-semibold tracking-tight text-ink">
              Target Speaker Focus
            </h3>
            <p className="text-[11px] text-muted">
              Cadrage centré sur la bonne personne
            </p>
          </div>
        </div>
        <Badge tone="accent" className="mt-1 shrink-0">
          Signature
        </Badge>
      </div>

      <div className="px-5 pb-5 pt-4">
        <Segmented
          ariaLabel="Mode de ciblage"
          value={mode}
          onChange={onModeChange}
          disabled={disabled}
          options={[
            {
              value: "auto",
              label: "Automatique",
              icon: <Sparkles />,
            },
            {
              value: "face",
              label: "Focus visage",
              icon: <ScanFace />,
            },
          ]}
        />

        {mode === "auto" ? (
          <div className="mt-4 space-y-3">
            <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5">
              <p className="flex items-center gap-2 text-[12.5px] font-medium text-ink">
                <Sparkles className="h-4 w-4 text-purple-300" />
                Détection intelligente
              </p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">
                ShortMaker analyse chaque plan et choisit automatiquement le
                visage dominant. Idéal pour les interviews à une seule caméra.
              </p>
            </div>
            <ul className="space-y-2 px-1">
              {[
                "Détection multi-visages en temps réel",
                "Cadrage lissé et centré sur le sujet actif",
                "Aucun profil à configurer",
              ].map((item) => (
                <li
                  key={item}
                  className="flex items-center gap-2 text-xs text-muted"
                >
                  <span className="grid h-4 w-4 place-items-center rounded-full border border-green-400/20 bg-green-500/10 text-green-300">
                    <Check className="h-2.5 w-2.5" />
                  </span>
                  {item}
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            {profilesLoading ? (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {[0, 1].map((index) => (
                  <div
                    key={index}
                    className="flex animate-pulse items-center gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3"
                  >
                    <span className="h-11 w-11 rounded-full bg-white/[0.06]" />
                    <span className="flex-1 space-y-2">
                      <span className="block h-2.5 w-24 rounded bg-white/[0.06]" />
                      <span className="block h-2 w-16 rounded bg-white/[0.04]" />
                    </span>
                  </div>
                ))}
              </div>
            ) : profiles.length === 0 ? (
              <div className="rounded-xl border border-dashed border-white/[0.12] bg-white/[0.015] px-4 py-6 text-center">
                <span className="mx-auto grid h-12 w-12 place-items-center rounded-full border border-purple-400/20 bg-purple-500/[0.08] text-purple-300">
                  <UserRound className="h-5 w-5" />
                </span>
                <p className="mt-3 text-[12.5px] font-medium text-ink">
                  Aucun profil enregistré
                </p>
                <p className="mx-auto mt-1 max-w-[260px] text-[11px] leading-relaxed text-muted">
                  Ajoutez 3 à 5 photos de la personne à suivre pour activer le
                  cadrage ciblé.
                </p>
                <Button
                  size="sm"
                  variant="secondary"
                  className="mt-3"
                  icon={<Plus />}
                  onClick={() => setCreatorOpen(true)}
                  disabled={disabled}
                >
                  Créer un profil
                </Button>
              </div>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {profiles.map((profile) => (
                    <ProfileCard
                      key={profile.id}
                      profile={profile}
                      selected={profile.id === selectedProfileId}
                      onSelect={() => onSelectProfile(profile.id)}
                      onDelete={() => setProfileToDelete(profile)}
                      disabled={disabled}
                    />
                  ))}
                  <button
                    type="button"
                    onClick={() => setCreatorOpen(true)}
                    disabled={disabled}
                    className="flex min-h-[68px] items-center justify-center gap-2 rounded-xl border border-dashed border-white/[0.12] bg-white/[0.01] px-3 text-xs font-medium text-muted transition hover:border-purple-400/40 hover:bg-purple-500/[0.05] hover:text-purple-200 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Plus className="h-4 w-4" />
                    Nouveau profil
                  </button>
                </div>

                {selected ? (
                  <div className="rounded-xl border border-purple-400/20 bg-purple-500/[0.055] px-3.5 py-3">
                    <p className="flex items-center gap-2 text-xs font-medium text-purple-200">
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Profil actif : {selected.name}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-purple-200/60">
                      Seuls les passages où ce visage est présent et où la
                      personne parle seront conservés.
                    </p>
                  </div>
                ) : (
                  <div className="rounded-xl border border-amber-400/20 bg-amber-500/[0.06] px-3.5 py-3 text-[11px] text-amber-200">
                    Sélectionnez un profil ci-dessus pour activer le focus
                    visage.
                  </div>
                )}
              </>
            )}

            <p className="flex items-start gap-2 px-1 text-xs leading-relaxed text-muted">
              <Sparkles className="mt-0.5 h-3 w-3 shrink-0 text-purple-400/60" />
              Le studio croise la reconnaissance faciale, la diarisation audio
              et l&apos;analyse sémantique. Seuil de similarité SFace : 0,363.
            </p>
          </div>
        )}
      </div>

      {creatorOpen ? (
        <ProfileCreator
          onClose={() => setCreatorOpen(false)}
          onCreated={async (profile) => {
            await onProfilesChanged();
            onSelectProfile(profile.id);
          }}
          notify={notify}
        />
      ) : null}

      <Modal
        open={Boolean(profileToDelete)}
        onClose={() => {
          if (!deletingId) setProfileToDelete(null);
        }}
        title="Supprimer ce profil ?"
        description="Les embeddings faciaux et les photos associées seront définitivement supprimés. Les Shorts déjà générés ne sont pas affectés."
        size="sm"
        footer={
          <>
            <Button
              variant="ghost"
              onClick={() => setProfileToDelete(null)}
              disabled={Boolean(deletingId)}
            >
              Annuler
            </Button>
            <Button
              variant="danger"
              onClick={confirmDelete}
              loading={Boolean(deletingId)}
              icon={<Trash2 />}
            >
              Supprimer le profil
            </Button>
          </>
        }
      >
        {profileToDelete ? (
          <div className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
            <span className="h-11 w-11 overflow-hidden rounded-full border border-white/10">
              {profileToDelete.thumbnail ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={mediaUrl(profileToDelete.thumbnail)}
                  alt={profileToDelete.name}
                  className="h-full w-full object-cover"
                />
              ) : (
                <span className="grid h-full w-full place-items-center text-muted">
                  <UserRound className="h-5 w-5" />
                </span>
              )}
            </span>
            <div>
              <p className="text-sm font-medium text-ink">
                {profileToDelete.name}
              </p>
              <p className="text-xs text-muted">
                {profileToDelete.photos_count} photo
                {profileToDelete.photos_count > 1 ? "s" : ""} de référence
              </p>
            </div>
          </div>
        ) : null}
      </Modal>
    </section>
  );
}
