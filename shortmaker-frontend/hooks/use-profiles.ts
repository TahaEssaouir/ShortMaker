"use client";

import { useCallback, useEffect, useState } from "react";

import { deleteProfile, listProfiles } from "@/lib/api";
import type { FaceProfile } from "@/lib/types";

export function useProfiles() {
  const [profiles, setProfiles] = useState<FaceProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const next = await listProfiles();
      setProfiles(next);
      setError(null);
      return next;
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de charger les profils.",
      );
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const run = async () => {
      await refresh();
    };
    void run();
  }, [refresh]);

  const remove = useCallback(
    async (profileId: string) => {
      setDeletingId(profileId);
      try {
        await deleteProfile(profileId);
        setProfiles((current) => current.filter((item) => item.id !== profileId));
      } finally {
        setDeletingId(null);
      }
    },
    [],
  );

  return {
    profiles,
    loading,
    error,
    refresh,
    remove,
    deletingId,
    setProfiles,
  };
}
