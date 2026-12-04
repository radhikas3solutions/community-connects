import Link from "next/link";
import type { ReactNode } from "react";
import { ButtonLink } from "@/components/ui/Button";
import type { Language } from "@/lib/types";

/**
 * One marketplace section on the homepage or a section landing page: heading, one-line
 * description, a call to action, a "See all" link, then real items (or an empty state).
 */
export function HomeSection({
  id,
  title,
  body,
  lang,
  cta,
  seeAll,
  as: Heading = "h2",
  children,
}: {
  id: string;
  title: string;
  body?: string;
  lang: Language;
  cta?: { href: string; label: string };
  seeAll?: { href: string; label: string };
  as?: "h1" | "h2";
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={`${id}-heading`} className="scroll-mt-28">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="max-w-2xl" lang={lang}>
          <Heading id={`${id}-heading`} className={Heading === "h1" ? "text-3xl md:text-4xl" : "text-2xl md:text-3xl"}>
            {title}
          </Heading>
          {body && <p className="mt-1.5 text-muted">{body}</p>}
        </div>
        <div className="flex items-center gap-4" lang={lang}>
          {seeAll && (
            <Link href={seeAll.href} className="text-sm font-semibold text-ink underline-offset-4 hover:underline">
              {seeAll.label} →
            </Link>
          )}
          {cta && (
            <ButtonLink href={cta.href} variant="secondary" size="sm">
              {cta.label}
            </ButtonLink>
          )}
        </div>
      </div>
      {children}
    </section>
  );
}

/** Cards in a grid: 2 across on phones, 3 on tablets, 4 on desktops. */
export function CardGrid({ children }: { children: ReactNode }) {
  return <ul className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-4">{children}</ul>;
}

/** Shown when a section has nothing yet: says so plainly and offers the first step. */
export function EmptyState({ text, cta, lang }: { text: string; cta?: { href: string; label: string }; lang: Language }) {
  return (
    <div
      className="flex flex-col items-center gap-3 rounded-[var(--radius-card)] border border-dashed border-brand-200 bg-surface px-6 py-10 text-center"
      lang={lang}
    >
      <p className="max-w-md text-muted">{text}</p>
      {cta && (
        <ButtonLink href={cta.href} variant="accent" size="sm">
          {cta.label}
        </ButtonLink>
      )}
    </div>
  );
}
