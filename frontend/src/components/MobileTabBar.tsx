"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import type { Dictionary } from "@/i18n/dictionaries";

const ICON = {
  className: "size-6",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
  viewBox: "0 0 24 24",
};

type Tab = { href: string; label: string; icon: ReactNode; match: (path: string) => boolean; badge?: number };

/** Phone navigation, fixed to the bottom of the screen. Hidden from tablet width up. */
export function MobileTabBar({
  t,
  signedIn,
  unreadChats = 0,
}: {
  t: Pick<Dictionary["nav"], "home" | "explore" | "create" | "messages" | "profile" | "quickLinks">;
  signedIn: boolean;
  unreadChats?: number;
}) {
  const path = usePathname() ?? "/";
  const login = (next: string) => `/login?next=${encodeURIComponent(next)}`;
  const tabs: Tab[] = [
    {
      href: "/",
      label: t.home,
      match: (p) => p === "/",
      icon: (
        <svg {...ICON}>
          <path d="M3 11.5 12 4l9 7.5" />
          <path d="M5.5 10v9.5h13V10" />
        </svg>
      ),
    },
    {
      href: "/buy",
      label: t.explore,
      match: (p) =>
        ["/buy", "/listings", "/marketplace", "/give", "/share", "/rentvogue", "/rentals", "/sell-new", "/directory"].some(
          (x) => p === x || p.startsWith(`${x}/`),
        ),
      icon: (
        <svg {...ICON}>
          <circle cx="12" cy="12" r="9" />
          <path d="m15.5 8.5-2 5-5 2 2-5 5-2Z" />
        </svg>
      ),
    },
    {
      href: "/sell",
      label: t.create,
      match: (p) => p.startsWith("/sell"),
      icon: (
        <svg {...ICON}>
          <rect x="3.5" y="3.5" width="17" height="17" rx="5" />
          <path d="M12 8v8M8 12h8" />
        </svg>
      ),
    },
    {
      href: signedIn ? "/messages" : login("/messages"),
      label: t.messages,
      match: (p) => p.startsWith("/messages"),
      badge: unreadChats,
      icon: (
        <svg {...ICON}>
          <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12Z" />
        </svg>
      ),
    },
    {
      href: signedIn ? "/account" : login("/account"),
      label: t.profile,
      match: (p) => p.startsWith("/account") || p.startsWith("/login"),
      icon: (
        <svg {...ICON}>
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21a8 8 0 0 1 16 0" />
        </svg>
      ),
    },
  ];

  return (
    <nav
      aria-label={t.quickLinks}
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
    >
      <ul className="grid grid-cols-5">
        {tabs.map((tab) => {
          const active = tab.match(path);
          return (
            <li key={tab.label}>
              <Link
                href={tab.href}
                aria-current={active ? "page" : undefined}
                className={`relative flex h-16 flex-col items-center justify-center gap-0.5 text-[0.7rem] font-medium ${
                  active ? "text-accent-600" : "text-ink/70"
                }`}
              >
                {tab.icon}
                <span className="max-w-full truncate px-1">{tab.label}</span>
                {tab.badge ? (
                  <span
                    aria-hidden
                    className="absolute top-2 left-1/2 ml-2 grid min-w-[1.1rem] place-items-center rounded-full bg-accent-500 px-1 text-[0.65rem] leading-[1.1rem] font-bold text-white"
                  >
                    {tab.badge > 9 ? "9+" : tab.badge}
                  </span>
                ) : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
