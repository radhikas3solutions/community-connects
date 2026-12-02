import Link from "next/link";
import { LanguageToggle } from "@/components/LanguageToggle";
import { ScrollRow } from "@/components/ScrollRow";
import { ButtonLink } from "@/components/ui/Button";
import { Container } from "@/components/ui/Container";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Language } from "@/lib/types";

export function Header({ t, lang, signedIn }: { t: Dictionary; lang: Language; signedIn: boolean }) {
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur">
      <Container className="flex h-16 items-center gap-4">
        <Link href="/" className="flex items-center gap-2 font-serif text-xl font-semibold text-ink">
          {/* eslint-disable-next-line @next/next/no-img-element -- tiny static logo */}
          <img src="/icons/logo-64.png" alt="" width={32} height={32} className="size-8 rounded-xl" />
          <span className="hidden sm:inline">{t.brand}</span>
        </Link>

        <nav aria-label="Main" className="ml-4 hidden items-center gap-1 text-sm font-medium whitespace-nowrap lg:flex">
          <Link href="/listings" className="rounded-full px-3 py-2 text-ink/80 hover:bg-brand-50 hover:text-ink">
            {t.nav.browse}
          </Link>
          <Link href="/marketplace" className="rounded-full px-3 py-2 text-ink/80 hover:bg-brand-50 hover:text-ink">
            {t.nav.shop}
          </Link>
          <Link href="/directory" className="rounded-full px-3 py-2 text-ink/80 hover:bg-brand-50 hover:text-ink">
            {t.nav.directory}
          </Link>
          <Link href="/ask" className="rounded-full px-3 py-2 text-ink/80 hover:bg-brand-50 hover:text-ink">
            ✨ {t.nav.ask}
          </Link>
          <span className="cursor-default rounded-full px-3 py-2 text-muted" title={t.home.comingSoon}>
            {t.nav.events}
          </span>
        </nav>

        <div className="ml-auto flex items-center gap-2 whitespace-nowrap">
          <LanguageToggle lang={lang} />
          {signedIn ? (
            <ButtonLink href="/account" variant="secondary" size="sm">
              {t.nav.account}
            </ButtonLink>
          ) : (
            <ButtonLink href="/login" variant="primary" size="sm">
              {t.nav.signIn}
            </ButtonLink>
          )}
        </div>
      </Container>

      <nav
        aria-label="Main (mobile)"
        className="border-t border-line lg:hidden"
      >
        <Container>
          <ScrollRow className="flex justify-between gap-1 py-1.5 text-sm font-medium whitespace-nowrap">
            <Link href="/listings" className="shrink-0 rounded-full px-2.5 py-1.5 hover:bg-brand-50">
              {t.nav.browse}
            </Link>
            <Link href="/marketplace" className="shrink-0 rounded-full px-2.5 py-1.5 hover:bg-brand-50">
              {t.nav.shop}
            </Link>
            <Link href="/directory" className="shrink-0 rounded-full px-2.5 py-1.5 hover:bg-brand-50">
              {t.nav.directory}
            </Link>
            <Link href="/ask" className="shrink-0 rounded-full px-2.5 py-1.5 hover:bg-brand-50">
              ✨ {t.nav.ask}
            </Link>
          </ScrollRow>
        </Container>
      </nav>
    </header>
  );
}
