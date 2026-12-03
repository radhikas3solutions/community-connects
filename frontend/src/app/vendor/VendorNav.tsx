import Link from "next/link";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Vendor } from "@/lib/types";

type Section = "overview" | "products" | "inquiries" | "social" | "storefront" | "team" | "plan";

export function VendorNav({
  vendor,
  t,
  current,
  planLabel,
  teamLabel,
}: {
  vendor: Vendor;
  t: Dictionary["vendor"];
  current: Section;
  /** "💳 Plan · Pro"; pass the plans dictionary's label. */
  planLabel?: string;
  /** The team dictionary's nav label; the Team tab shows when it's given. */
  teamLabel?: string;
}) {
  const links: [Section, string, string][] = [
    ["overview", "/vendor", `🏪 ${t.title}`],
    ["products", "/vendor/products", `🛍️ ${t.items}`],
    [
      "inquiries",
      "/vendor/inquiries",
      `💬 ${t.inquiries}${vendor.new_inquiries ? ` (${t.newCount(vendor.new_inquiries)})` : ""}`,
    ],
    ...(vendor.inbox_enabled
      ? ([
          [
            "social",
            "/vendor/social",
            `📥 ${t.social.nav}${vendor.inbox_unread ? ` (${t.newCount(vendor.inbox_unread)})` : ""}`,
          ],
        ] as [Section, string, string][])
      : []),
    ["storefront", "/vendor/storefront", `⚙️ ${t.details}`],
    ...(teamLabel ? ([["team", "/vendor/team", `👥 ${teamLabel}`]] as [Section, string, string][]) : []),
    ...(planLabel ? ([["plan", "/vendor/plan", `💳 ${planLabel}`]] as [Section, string, string][]) : []),
  ];
  return (
    <nav aria-label={t.title} className="mb-6 flex gap-1 overflow-x-auto border-b border-line text-sm font-medium">
      {links.map(([key, href, label]) => (
        <Link
          key={key}
          href={href}
          aria-current={current === key ? "page" : undefined}
          className={`shrink-0 border-b-2 px-3 py-2 ${
            current === key ? "border-accent-500 text-ink" : "border-transparent text-muted hover:text-ink"
          }`}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}

const STATUS_STYLE: Record<Vendor["status"], string> = {
  pending_review: "bg-accent-100 text-accent-600",
  active: "bg-brand-100 text-brand-700",
  rejected: "bg-red-100 text-red-700",
  suspended: "bg-red-100 text-red-700",
};

export function VendorStatusPill({ vendor, t }: { vendor: Vendor; t: Dictionary["vendor"] }) {
  return (
    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${STATUS_STYLE[vendor.status]}`}>
      {t.status[vendor.status]}
    </span>
  );
}
