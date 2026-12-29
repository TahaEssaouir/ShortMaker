import type { ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

type Variant = "default" | "outline" | "ghost";
type Size = "default" | "sm" | "lg" | "icon" | "icon-sm";

const VARIANTS: Record<Variant, string> = {
  default: "btn-primary border border-line text-accent-ink hover:brightness-110",
  outline: "border border-line bg-raised text-ink hover:bg-raised-strong",
  ghost: "border border-transparent text-muted hover:bg-raised hover:text-ink",
};

const SIZES: Record<Size, string> = {
  default: "h-11 rounded-xl px-5 text-sm",
  sm: "h-9 rounded-lg px-3.5 text-[13px]",
  lg: "h-12 rounded-xl px-6 text-[15px]",
  icon: "size-9 rounded-lg",
  "icon-sm": "size-8 rounded-lg",
};

export function buttonVariants({
  variant = "default",
  size = "default",
  className,
}: { variant?: Variant; size?: Size; className?: string } = {}) {
  return cn(
    "inline-flex shrink-0 cursor-pointer select-none items-center justify-center gap-2 font-medium tracking-[-0.01em] transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-60 [&>svg]:size-4 [&>svg]:shrink-0",
    VARIANTS[variant],
    SIZES[size],
    className,
  );
}

export function Button({
  variant,
  size,
  className,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return <button type={type} className={buttonVariants({ variant, size, className })} {...props} />;
}
