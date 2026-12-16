"use client";

import { useEffect, useRef, useState } from "react";

import { getJob, socketUrl } from "@/lib/api";
import type { Job } from "@/lib/types";

function isTerminal(job: Job): boolean {
  return job.status === "completed" || job.status === "failed";
}

interface ProgressState {
  jobId: string | null;
  job: Job | null;
  error: string | null;
}

export function useJobProgress(jobId: string | null) {
  const [state, setState] = useState<ProgressState>({
    jobId: null,
    job: null,
    error: null,
  });
  const [liveJobId, setLiveJobId] = useState<string | null>(null);
  const finishedRef = useRef(false);
  const pollTimerRef = useRef<number | null>(null);

  useEffect(() => {
    finishedRef.current = false;
    if (!jobId) return;

    let cancelled = false;
    let socket: WebSocket | null = null;

    const stopPolling = () => {
      if (pollTimerRef.current !== null) {
        window.clearInterval(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };

    const apply = (next: Job) => {
      if (cancelled) return;
      setState({ jobId, job: next, error: null });
      if (isTerminal(next)) {
        finishedRef.current = true;
        stopPolling();
        if (socket && socket.readyState <= WebSocket.OPEN) {
          socket.close();
        }
      }
    };

    const poll = async () => {
      if (cancelled || finishedRef.current) return;
      try {
        const next = await getJob(jobId);
        apply(next);
      } catch (cause) {
        if (!cancelled) {
          setState((current) => ({
            jobId,
            job: current.jobId === jobId ? current.job : null,
            error:
              cause instanceof Error
                ? cause.message
                : "Impossible de récupérer la progression.",
          }));
        }
      }
    };

    void poll();
    pollTimerRef.current = window.setInterval(poll, 2000);

    try {
      socket = new WebSocket(socketUrl(jobId));
      socket.onopen = () => {
        if (!cancelled) setLiveJobId(jobId);
      };
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { job?: Job };
          if (payload.job) apply(payload.job);
        } catch {
          /* malformed frame: polling remains active */
        }
      };
      socket.onerror = () => {
        if (!cancelled) setLiveJobId(null);
      };
      socket.onclose = () => {
        if (!cancelled) setLiveJobId(null);
      };
    } catch {
      setLiveJobId(null);
    }

    return () => {
      cancelled = true;
      stopPolling();
      if (socket && socket.readyState <= WebSocket.OPEN) {
        socket.close();
      }
    };
  }, [jobId]);

  const relevant = state.jobId === jobId;
  return {
    job: relevant ? state.job : null,
    error: relevant ? state.error : null,
    live: Boolean(jobId) && liveJobId === jobId,
  };
}
