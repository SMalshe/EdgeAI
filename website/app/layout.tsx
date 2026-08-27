import type { Metadata } from "next";
import { Schibsted_Grotesk, IBM_Plex_Mono } from "next/font/google";
import { Footer, Nav } from "@/components/Chrome";
import { company } from "@/content/site";
import "./globals.css";

/**
 * One sans across display and body, with a mono for figures and labels. That
 * is how the sites this is modelled on do it — at these sizes the weight and
 * scale range is the hierarchy, and a second family would only compete.
 *
 * Self-hosted by next/font at build time rather than fetched from Google on
 * page load: one less third party on a site about not handing your data to
 * third parties.
 */
const sans = Schibsted_Grotesk({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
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
    "An AI assistant that works your email, calendar and documents, running on hardware you already own with your work staying on your machines.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body>
        <Nav />
        <main>{children}</main>
        <Footer />
      </body>
    </html>
  );
}
