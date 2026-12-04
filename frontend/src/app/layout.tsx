import type { Metadata, Viewport } from "next";
import { Inter, Noto_Sans_Telugu, Playfair_Display } from "next/font/google";
import type { ReactNode } from "react";
import { AskWidget } from "@/components/AskWidget";
import { Footer } from "@/components/Footer";
import { Header } from "@/components/Header";
import { MobileTabBar } from "@/components/MobileTabBar";
import { RegisterServiceWorker } from "@/components/RegisterServiceWorker";
import { getDictionary } from "@/i18n/server";
import { getMyVendors, getUnreadCounts } from "@/lib/api";
import { vendorName } from "@/lib/shop";
import { SITE_URL } from "@/lib/env";
import { getSession } from "@/lib/supabase/server";
import { cookies } from "next/headers";
import { SHOP_COOKIE } from "./vendor/shop-cookie";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const serif = Playfair_Display({ subsets: ["latin"], variable: "--font-serif-display", display: "swap" });
const telugu = Noto_Sans_Telugu({
  subsets: ["telugu"],
  weight: ["400", "600", "700"],
  variable: "--font-telugu",
  display: "swap",
});

/** iPhone launch screens (portrait), generated from the app icon into /public/splash. */
const SPLASH = [
  { w: 440, h: 956, dpr: 3 },
  { w: 430, h: 932, dpr: 3 },
  { w: 402, h: 874, dpr: 3 },
  { w: 393, h: 852, dpr: 3 },
  { w: 428, h: 926, dpr: 3 },
  { w: 390, h: 844, dpr: 3 },
  { w: 375, h: 812, dpr: 3 },
  { w: 414, h: 896, dpr: 3 },
  { w: 414, h: 896, dpr: 2 },
  { w: 375, h: 667, dpr: 2 },
];

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "AskMitra · Community Connect", template: "%s · AskMitra" },
  description:
    "Buy, sell, rent and give away items, and find local businesses, deals, jobs and events in your community.",
  appleWebApp: {
    capable: true,
    title: "AskMitra",
    statusBarStyle: "default",
    startupImage: SPLASH.map(({ w, h, dpr }) => ({
      url: `/splash/iphone-${w * dpr}x${h * dpr}.png`,
      media: `(device-width: ${w}px) and (device-height: ${h}px) and (-webkit-device-pixel-ratio: ${dpr}) and (orientation: portrait)`,
    })),
  },
  openGraph: { type: "website", siteName: "AskMitra", locale: "en_US", alternateLocale: ["te_IN"] },
};

export const viewport: Viewport = { themeColor: "#ffffff", width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  const [{ lang, t }, session] = await Promise.all([getDictionary(), getSession()]);
  const [counts, vendors, jar] = session
    ? await Promise.all([
        getUnreadCounts(session.accessToken),
        getMyVendors(session.accessToken).catch(() => []),
        cookies(),
      ])
    : [undefined, [], null];
  // The shop picked in the Business Hub's switcher, else the first one the member runs.
  const chosen = jar?.get(SHOP_COOKIE)?.value;
  const v = vendors.find((x) => x.id === chosen) ?? vendors[0];
  const shop = v ? { name: vendorName(v, lang), logo: v.logo_url, icon: v.category?.icon ?? null } : null;
  return (
    <html lang={lang} className={`${inter.variable} ${serif.variable} ${telugu.variable}`}>
      {/* Phones: room at the bottom for the tab bar. */}
      <body className="flex min-h-dvh flex-col pb-[calc(4rem+env(safe-area-inset-bottom))] font-sans md:pb-0">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-surface focus:p-2"
        >
          Skip to content
        </a>
        <Header t={t} lang={lang} signedIn={Boolean(session)} counts={counts} shop={shop} />
        <main id="main" className="flex-1">
          {children}
        </main>
        <Footer t={t} />
        <AskWidget lang={lang} t={t.ask} signedIn={Boolean(session)} />
        <MobileTabBar t={t.nav} signedIn={Boolean(session)} unreadChats={counts?.chats ?? 0} />
        <RegisterServiceWorker />
      </body>
    </html>
  );
}
