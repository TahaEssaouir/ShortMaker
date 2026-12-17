import type { Metadata, Viewport } from "next";
import { Manrope, Newsreader } from "next/font/google";
import "./globals.css";

const manrope = Manrope({
  variable: "--font-manrope",
  subsets: ["latin", "latin-ext"],
  display: "swap",
});

const newsreader = Newsreader({
  variable: "--font-newsreader",
  subsets: ["latin", "latin-ext"],
  display: "swap",
  style: ["normal"],
});

export const metadata: Metadata = {
  title: "ShortMaker — Studio de création de Shorts",
  description:
    "Transformez vos vidéos longues en Shorts verticaux viraux avec un cadrage intelligent centré sur l'intervenant de votre choix.",
  applicationName: "ShortMaker",
  authors: [{ name: "ShortMaker" }],
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#12234A" },
    { media: "(prefers-color-scheme: light)", color: "#D6E8F7" },
  ],
  colorScheme: "dark light",
};

const themeBoot = `(function(){try{var t=localStorage.getItem("shortmaker.theme");if(t!=="light"&&t!=="dark")t="dark";document.documentElement.dataset.theme=t;document.documentElement.style.colorScheme=t;}catch(e){document.documentElement.dataset.theme="dark";}})();`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="fr"
      data-theme="dark"
      suppressHydrationWarning
      className={`${manrope.variable} ${newsreader.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeBoot }} />
      </head>
      <body className="min-h-full bg-canvas text-ink">{children}</body>
    </html>
  );
}
