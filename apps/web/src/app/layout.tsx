import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";
import { CompareTray } from "@/components/CompareTray";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Tradinglab — Main Chart",
  description: "Explorable market narratives from news and social discussion. An analysis aid, not advice.",
};

const NAV = [
  { href: "/", label: "Main Chart" },
  { href: "/signals", label: "Signal Board" },
  { href: "/compare", label: "Compare" },
  { href: "/notebook", label: "Notebook" },
  { href: "/health", label: "Data Health" },
];

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-signal focus:px-3 focus:py-2 focus:text-ink-950">
          Skip to content
        </a>
        <Providers>
          <header className="sticky top-0 z-40 border-b border-ink-700 bg-ink-950/90 backdrop-blur">
            <div className="mx-auto flex max-w-[1440px] items-center gap-6 px-4 py-3 md:px-8">
              <Link href="/" className="flex items-center gap-2 font-mono text-sm tracking-[0.2em] uppercase">
                <span aria-hidden className="inline-block h-2 w-2 rounded-full bg-signal animate-pulse-dot" />
                Tradinglab
              </Link>
              <nav aria-label="Primary" className="flex gap-1 overflow-x-auto text-sm">
                {NAV.map((item) => (
                  <Link key={item.href} href={item.href} className="px-3 py-1.5 text-paper-dim hover:text-paper">
                    {item.label}
                  </Link>
                ))}
              </nav>
              <p className="ml-auto hidden font-mono text-[11px] uppercase tracking-wider text-paper-faint md:block">
                Research aid · not financial advice
              </p>
            </div>
          </header>
          <CompareTray />
          <main id="main" className="mx-auto max-w-[1440px] px-4 pb-16 pt-6 md:px-8">
            {children}
          </main>
        </Providers>
      </body>
    </html>
  );
}
