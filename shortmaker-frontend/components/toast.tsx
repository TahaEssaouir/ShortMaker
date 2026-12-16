"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Check, Info, X } from "./icons";

export type ToastTone = "success" | "error" | "info";

export interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  message?: string;
}

export function useToasts() {
  const [items, setItems] = useState<ToastItem[]>([]);
  const timers = useRef<Map<number, number>>(new Map());
  const counter = useRef(0);

  const dismiss = useCallback((id: number) => {
    setItems((current) => current.filter((item) => item.id !== id));
    const timer = timers.current.get(id);
    if (timer) {
      window.clearTimeout(timer);
      timers.current.delete(id);
    }
  }, []);

  const push = useCallback(
    (tone: ToastTone, title: string, message?: string) => {
      counter.current += 1;
      const id = counter.current;
      setItems((current) => [...current.slice(-2), { id, tone, title, message }]);
      const timer = window.setTimeout(() => {
        setItems((current) => current.filter((item) => item.id !== id));
        timers.current.delete(id);
      }, tone === "error" ? 10000 : 6000);
      timers.current.set(id, timer);
      return id;
    },
    [],
  );

  useEffect(() => {
    const current = timers.current;
    return () => {
      current.forEach((timer) => window.clearTimeout(timer));
      current.clear();
    };
  }, []);

  return { items, push, dismiss };
}

const TONE_STYLES: Record<
  ToastTone,
  { icon: typeof Check; ring: string; iconClass: string }
> = {
  success: {
    icon: Check,
    ring: "border-green-400/25 bg-green-500/[0.09] text-green-300",
    iconClass: "text-green-300",
  },
  error: {
    icon: X,
    ring: "border-red-400/25 bg-red-500/[0.09] text-red-300",
    iconClass: "text-red-300",
  },
  info: {
    icon: Info,
    ring: "border-purple-400/25 bg-purple-500/[0.09] text-purple-300",
    iconClass: "text-purple-300",
  },
};

export function ToastViewport({
  items,
  onDismiss,
}: {
  items: ToastItem[];
  onDismiss: (id: number) => void;
}) {
  return (
    <div
      aria-live="polite"
      aria-atomic="false"
      className="pointer-events-none fixed inset-x-0 bottom-0 z-[60] flex flex-col items-center gap-2 p-4 sm:inset-x-auto sm:right-5 sm:bottom-5 sm:items-end"
    >
      {items.map((item) => {
        const tone = TONE_STYLES[item.tone];
        const Icon = tone.icon;
        return (
          <div
            key={item.id}
            className="glass animate-fade-up pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-xl p-3.5 shadow-[0_24px_80px_-24px_rgba(0,0,0,0.9)]"
          >
            <span
              className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg border ${tone.ring}`}
            >
              <Icon className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-semibold text-ink">{item.title}</p>
              {item.message ? (
                <p className="mt-0.5 text-[12px] leading-relaxed text-muted">
                  {item.message}
                </p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => onDismiss(item.id)}
              className="rounded-md p-1 text-muted transition hover:bg-white/[0.06] hover:text-ink"
              aria-label="Fermer la notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
