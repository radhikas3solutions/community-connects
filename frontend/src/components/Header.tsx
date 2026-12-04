import Link from "next/link";
import type { ReactNode } from "react";
import { LanguageSelect } from "@/components/LanguageSelect";
import { SectionNav } from "@/components/SectionNav";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Language } from "@/lib/types";

/** Search everything (classifieds, with matching shop items) from the top of every page. */
function SearchBar({ t, id, className = "" }: { t: Dictionary["search"]; id: string; className?: string }) {
  return (
    <form action="/listings" role="search" className={`relative ${className}`}>
      <label htmlFor={id} className="sr-only">
        {t.label}
      </label>
      <input
        id={id}
        name="q"
        type="search"
        required
        maxLength={200}
        className="h-11 w-full min-w-0 rounded-full border-2 border-ink/80 bg-surface pr-14 pl-5 text-[0.95rem] focus:border-ink focus:outline-none"
      />
      <button
        type="submit"
        aria-label={t.button}
        className="absolute top-1 right-1 grid size-9 place-items-center rounded-full bg-accent-500 text-white hover:bg-accent-600"
      >
        <svg aria-hidden viewBox="0 0 24 24" className="size-[1.1rem]" fill="none" stroke="currentColor" strokeWidth="2.5">
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" strokeLinecap="round" />
        </svg>
      </button>
    </form>
  );
}

function IconLink({ href, label, count, children }: { href: string; label: string; count: number; children: ReactNode }) {
  return (
    <Link
      href={href}
      aria-label={count ? `${label} (${count})` : label}
      title={label}
      className="relative grid size-9 place-items-center rounded-full text-ink/80 hover:bg-brand-50 hover:text-ink"
    >
      {children}
      {count > 0 && (
        <span
          aria-hidden
          className="absolute -top-0.5 -right-0.5 grid min-w-[1.1rem] place-items-center rounded-full bg-accent-500 px-1 text-[0.65rem] leading-[1.1rem] font-bold text-white"
        >
          {count > 9 ? "9+" : count}
        </span>
      )}
    </Link>
  );
}

const ICON = {
  className: "size-5",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
  viewBox: "0 0 24 24",
};

export function Header({
  t,
  lang,
  signedIn,
  counts = { chats: 0, notifications: 0 },
  shop = null,
}: {
  t: Dictionary;
  lang: Language;
  signedIn: boolean;
  counts?: { chats: number; notifications: number };
  /** The member's shop, shown on the right and linking to the Business Hub. */
  shop?: { name: string; logo: string | null; icon: string | null } | null;
}) {
  const n = t.nav;
  // The marketplace sections, in the order the homepage shows them.
  const sections: [string, string][] = [
    ["/", n.home],
    ["/give", n.giveBack],
    ["/share", n.share],
    ["/rentvogue", n.rentVogue],
    ["/rentals", n.rentals],
    ["/sell-new", n.sellNew],
    ["/buy", n.buy],
    ["/directory", n.localServices],
  ];
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur">
      <Container className="flex h-16 items-center gap-4 md:h-[4.5rem] md:gap-6">
        <Link href="/" className="flex shrink-0 items-center gap-2 font-serif text-xl font-semibold text-ink">
          {/* eslint-disable-next-line @next/next/no-img-element -- tiny static logo */}
          <img src="/icons/logo-64.png" alt="" width={32} height={32} className="size-8 rounded-xl" />
          <span className="hidden sm:inline">{t.brand}</span>
        </Link>

        <SearchBar t={t.search} id="site-search" className="hidden flex-1 md:block" />

        <div className="ml-auto flex shrink-0 items-center gap-1 whitespace-nowrap sm:gap-2 md:ml-0">
          {/* Phones get Create, Messages and Profile in the bottom bar instead. */}
          <span className="hidden md:block">
            <ButtonLink href="/sell" variant="accent" size="sm">
              {n.createListing}
            </ButtonLink>
          </span>
          {signedIn && (
            <>
              <span className="hidden md:block">
                <IconLink href="/messages" label={t.nav.messages} count={counts.chats}>
                  <svg {...ICON}>
                    <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12Z" />
                  </svg>
                </IconLink>
              </span>
              <IconLink href="/notifications" label={t.nav.notifications} count={counts.notifications}>
                <svg {...ICON}>
                  <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
                  <path d="M10.3 21a1.9 1.9 0 0 0 3.4 0" />
                </svg>
              </IconLink>
            </>
          )}
          <LanguageSelect lang={lang} label={n.language} />
          {signedIn && shop && (
            <Link
              href="/vendor"
              title={`${t.nav.myShop}: ${shop.name}`}
              aria-label={`${t.nav.myShop}: ${shop.name}`}
              className="flex max-w-[11rem] items-center gap-2 rounded-full border border-line py-1 pr-1 pl-1 text-sm font-semibold text-ink hover:bg-brand-50 lg:pr-3 lg:max-w-[14rem]"
            >
              {shop.logo ? (
                // eslint-disable-next-line @next/next/no-img-element -- signed storage URL
                <img src={shop.logo} alt="" className="size-7 shrink-0 rounded-full object-cover" />
              ) : (
                <span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-full bg-brand-50">
                  {shop.icon ?? "🏪"}
                </span>
              )}
              <span className="hidden truncate lg:inline" lang={lang}>
                {shop.name}
              </span>
            </Link>
          )}
          {signedIn ? (
            <>
              {/* Tablets: an icon, so everything fits; phones use the bottom bar's Profile. */}
              <span className="hidden md:block lg:hidden">
                <IconLink href="/account" label={t.nav.account} count={0}>
                  <svg {...ICON}>
                    <circle cx="12" cy="8" r="4" />
                    <path d="M4 21a8 8 0 0 1 16 0" />
                  </svg>
                </IconLink>
              </span>
              <span className="hidden lg:block">
                <ButtonLink href="/account" variant="secondary" size="sm">
                  {t.nav.account}
                </ButtonLink>
              </span>
            </>
          ) : (
            <ButtonLink href="/login" variant="primary" size="sm">
              {t.nav.signIn}
            </ButtonLink>
          )}
        </div>
      </Container>

      <Container className="pb-3 md:hidden">
        <SearchBar t={t.search} id="site-search-mobile" />
      </Container>

      <nav aria-label={n.sections} className="border-t border-line">
        <Container>
          <SectionNav items={sections} lang={lang} />
        </Container>
      </nav>
    </header>
  );
}
