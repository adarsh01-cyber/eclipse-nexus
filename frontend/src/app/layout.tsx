import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Eclipse Nexus — Command Center",
  description:
    "National Land Acquisition Intelligence & Decision System — Command Center",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 antialiased">{children}</body>
    </html>
  );
}