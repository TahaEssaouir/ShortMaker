"use client";

import { useRef, type ReactNode } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP);

export function StudioMotion({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();

      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const timeline = gsap.timeline({
          defaults: { ease: "power3.out" },
        });

        timeline
          .from(".reveal-header", { y: -8, opacity: 0, duration: 0.32 })
          .from(".reveal-intro", { y: 14, opacity: 0, duration: 0.42 }, "-=0.1")
          .from(
            ".workflow a",
            { y: 6, opacity: 0, duration: 0.28, stagger: 0.04 },
            "-=0.22",
          )
          .from(".reveal-stage", { y: 16, opacity: 0, duration: 0.46 }, "-=0.16")
          .from(
            ".reveal-side",
            { y: 12, opacity: 0, duration: 0.4, stagger: 0.06 },
            "-=0.28",
          )
          .from(
            ".clip-frame",
            { y: 10, opacity: 0, duration: 0.32, stagger: 0.05 },
            "-=0.24",
          );
      });

      return () => mm.revert();
    },
    { scope: root },
  );

  return <div ref={root}>{children}</div>;
}
