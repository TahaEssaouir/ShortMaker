"use client";

import { useEffect } from "react";

import { ToastViewport, useToasts, type ToastTone } from "@/components/toast";

type Push = (tone: ToastTone, title: string, message?: string) => number;
type Options = { id?: string; description?: string };

let push: Push | null = null;
const seen = new Set<string>();

function show(tone: ToastTone, title: string, options?: Options) {
  if (options?.id) {
    if (seen.has(options.id)) return;
    seen.add(options.id);
  }
  push?.(tone, title, options?.description);
}

export const toast = Object.assign((title: string, options?: Options) => show("info", title, options), {
  error: (title: string, options?: Options) => show("error", title, options),
  success: (title: string, options?: Options) => show("success", title, options),
});

export function CompressorToasts() {
  const { items, push: pushToast, dismiss } = useToasts();
  useEffect(() => {
    push = pushToast;
    return () => {
      push = null;
    };
  }, [pushToast]);
  return <ToastViewport items={items} onDismiss={dismiss} />;
}
