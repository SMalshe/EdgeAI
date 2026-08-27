import type { Metadata } from "next";
import { Archivo, Source_Sans_3, IBM_Plex_Mono } from "next/font/google";
import { Footer, Nav } from "@/components/Chrome";
import { company } from "@/content/site";
import "./globals.css";

/**
 * Fonts are self-hosted by next/font at build time rather than fetched from
 * Google on page load: one less third party on a site about not handing your
 * data to third parties.
 */
const display = Archivo({
  subsets: ["latin"],
  weight: ["600", "700"],
  variable: "--font-display",
  display: "swap",
});

const body = Source_Sans_3({
  subsets: ["latin"],
  weight: ["400", "600"],
  variable: "--font-body",
  display: "swap",
});

const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: `${company.name} — ${company.what}`,
    template: `%s — ${company.name}`,
  },
  description:
    "OnPrem AI builds private AI assistants that run on your own hardware. They work your email, calendar and documents without sending anything to an AI provider.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${body.variable} ${mono.variable}`}>
      <body>
        <Nav />
        <main>{children}</main>
        <Footer />
      </body>
    </html>
  );
}
