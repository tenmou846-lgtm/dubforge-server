import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DubForge AI — Video Translation, Dubbing & Voice Cloning Studio",
  description:
    "Professional AI video translation, multi-speaker dubbing, subtitle editing, and voice cloning platform.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-studio-bg text-slate-100 antialiased">{children}</body>
    </html>
  );
}
