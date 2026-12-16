import type { Metadata, Viewport } from "next";
import { Inter, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  display: "swap",
});

const jakarta = Plus_Jakarta_Sans({
  variable: "--font-jakarta",
  subsets: ["latin"],
  display: "swap",
  weight: ["500", "600", "700", "800"],
});

export const metadata: Metadata = {
  title: "ShortMaker IA — Studio de création de Shorts",
  description:
    "Transformez vos vidéos longues en Shorts verticaux viraux avec un cadrage intelligent centré sur l'intervenant de votre choix.",
  applicationName: "ShortMaker IA",
  authors: [{ name: "ShortMaker IA" }],
};

export const viewport: Viewport = {
  themeColor: "#11111B",
  colorScheme: "dark",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="fr"
      className={`${inter.variable} ${jakarta.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-canvas text-ink">{children}</body>
    </html>
  );
}
