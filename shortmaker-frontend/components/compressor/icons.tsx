import type { ReactNode, SVGProps } from "react";

export {
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronDown,
  Clock,
  Download,
  Film as FileVideo,
  Layers,
  Loader as Loader2,
  Maximize as Maximize2,
  Play,
  Plus,
  RefreshCw as RotateCcw,
  Sparkles,
  UploadCloud as Upload,
  X,
  Zap as Gauge,
} from "@/components/icons";

function icon(children: ReactNode) {
  return function Icon(props: SVGProps<SVGSVGElement>) {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        {...props}
      >
        {children}
      </svg>
    );
  };
}

export const Copy = icon(
  <>
    <rect x="8" y="8" width="13" height="13" rx="2" />
    <path d="M4 16V5a2 2 0 0 1 2-2h10" />
  </>,
);
export const CheckCircle2 = icon(
  <>
    <circle cx="12" cy="12" r="9" />
    <path d="m8.5 12 2.5 2.5 4.5-5" />
  </>,
);
export const Pause = icon(<path d="M9 5v14M15 5v14" />);
export const Minus = icon(<path d="M5 12h14" />);
export const Scale = icon(<path d="M12 3v18M7 21h10M4 7h16M6 7l-3 7a3 3 0 0 0 6 0L6 7Zm12 0-3 7a3 3 0 0 0 6 0l-3-7Z" />);
export const Terminal = icon(<path d="m4 17 6-6-6-6M12 19h8" />);
export const Camera = icon(
  <>
    <path d="M3 8a2 2 0 0 1 2-2h2l1.5-2h7L17 6h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
    <circle cx="12" cy="13" r="3.5" />
  </>,
);
export const Square = icon(<rect x="6" y="6" width="12" height="12" rx="2" />);
export const Minimize2 = icon(<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7" />);
export const Compress = icon(<path d="M12 3v6m-3-3 3 3 3-3M12 21v-6m-3 3 3-3 3 3M4 12h16" />);
