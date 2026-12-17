"use client";

import { useRef, type ReactNode } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP, ScrollTrigger);

export function HeroMotion({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();

      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const intro = gsap.timeline({
          defaults: { ease: "power3.out" },
        });

        intro
          .from(".reveal-header", { y: -8, opacity: 0, duration: 0.36 })
          .from(".hero-kicker", { y: 10, opacity: 0, duration: 0.32 }, "-=0.12")
          .from(
            ".hero-line-inner",
            { yPercent: 110, duration: 0.62, stagger: 0.08 },
            "-=0.08",
          )
          .from(".hero-copy", { y: 12, opacity: 0, duration: 0.4 }, "-=0.28")
          .from(".hero-actions", { y: 10, opacity: 0, duration: 0.36 }, "-=0.22");

        const steps = gsap.timeline({
          defaults: { ease: "power2.out" },
          scrollTrigger: {
            trigger: "#etapes",
            start: "top 78%",
            once: true,
          },
        });

        steps
          .from(".reveal-steps-title", { y: 16, opacity: 0, duration: 0.42 })
          .from(".reveal-steps-copy", { y: 12, opacity: 0, duration: 0.36 }, "-=0.22")
          .from(
            ".reveal-step",
            { y: 14, opacity: 0, duration: 0.4, stagger: 0.05 },
            "-=0.16",
          );
      });

      return () => mm.revert();
    },
    { scope: root },
  );

  return <div ref={root}>{children}</div>;
}
