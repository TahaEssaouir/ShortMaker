import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Compression vidéo — ShortMaker",
  description:
    "Réduisez la taille de vos vidéos en préservant leur qualité visuelle, avec une vérification automatique du résultat.",
};

export default function CompressionLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
