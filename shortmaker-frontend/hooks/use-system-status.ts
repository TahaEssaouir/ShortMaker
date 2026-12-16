"use client";

import { useCallback, useEffect, useState } from "react";

import { getSystemStatus } from "@/lib/api";
import type { SystemStatus } from "@/lib/types";

export function useSystemStatus(intervalMs = 30000) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const next = await getSystemStatus();
      setStatus(next);
      setError(null);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Statut du moteur indisponible.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      if (cancelled) return;
      await refresh();
    };
    run();
    const timer = window.setInterval(run, intervalMs);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [intervalMs, refresh]);

  return { status, error, loading, refresh };
}
