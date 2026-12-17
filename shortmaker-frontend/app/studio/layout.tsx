import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Studio — ShortMaker",
  description:
    "Importez une vidéo longue, choisissez le cadrage et générez vos Shorts verticaux.",
};

export default function StudioLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
