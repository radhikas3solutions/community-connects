import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getMe, getVendorReviewQueue } from "@/lib/api";
import { vendorName } from "@/lib/shop";
import { getSession } from "@/lib/supabase/server";
import { PlanOverrideForm } from "./PlanOverrideForm";
import { VendorReviewActions } from "./VendorReviewActions";

export const metadata: Metadata = { title: "Shop review queue" };

export default async function VendorReviewPage() {
  const session = await getSession();
  if (!session) redirect("/login?next=/admin/vendors");
  const [{ lang, t }, me] = await Promise.all([getDictionary(), getMe(session.accessToken).catch(() => null)]);
  if (me?.role !== "moderator" && me?.role !== "admin") notFound();

  const queue = await getVendorReviewQueue(session.accessToken);
  const r = t.vendorReview;
  const s = t.shop;

  return (
    <Container className="max-w-3xl py-10">
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-3xl font-bold" lang={lang}>
          {r.title}
        </h1>
        <Link href="/admin/directory" className="text-sm font-semibold text-brand-700 hover:underline">
          {t.review.title}
        </Link>
      </div>
      {queue.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted">{r.empty}</p>
      ) : (
        <ul className="space-y-4">
          {queue.map((v) => (
            <li key={v.id} className="space-y-3 rounded-[var(--radius-card)] border border-line bg-surface p-4">
              <div>
                <Link href={`/marketplace/${v.slug}`} className="text-lg font-semibold hover:underline">
                  {v.category?.icon} {vendorName(v, lang)}
                </Link>
                <p className="text-sm text-muted">
                  {[
                    v.category ? (lang === "te" ? v.category.name_te : v.category.name_en) : null,
                    v.city,
                    `/marketplace/${v.slug}`,
                    `${t.review.added} ${new Date(v.created_at).toLocaleDateString(lang === "te" ? "te-IN" : "en-US")}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              {v.tagline && <p className="text-sm font-semibold">{v.tagline}</p>}
              {v.about_en && <p className="line-clamp-4 text-sm">{v.about_en}</p>}
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                {(
                  [
                    [s.whatsapp, v.whatsapp],
                    [s.call, v.phone],
                    [s.email, v.email],
                    [s.website, v.website],
                    [s.instagram, v.instagram && `@${v.instagram}`],
                    [s.facebook, v.facebook],
                  ] as const
                )
                  .filter(([, value]) => value)
                  .map(([label, value]) => (
                    <div key={label} className="contents">
                      <dt className="text-muted">{label}</dt>
                      <dd className="break-all">{value}</dd>
                    </div>
                  ))}
              </dl>
              <p className="text-sm text-muted">{t.vendor.itemCount(v.product_count)}</p>
              <VendorReviewActions id={v.id} t={r} />
            </li>
          ))}
        </ul>
      )}
      {me.role === "admin" && (
        <div className="mt-10" lang={lang}>
          <PlanOverrideForm
            t={{
              names: t.plans.names,
              adminTitle: t.plans.adminTitle,
              adminHint: t.plans.adminHint,
              adminShop: t.plans.adminShop,
              adminPlan: t.plans.adminPlan,
              adminNone: t.plans.adminNone,
              adminUntil: t.plans.adminUntil,
              adminNote: t.plans.adminNote,
              adminSave: t.plans.adminSave,
              adminNotFound: t.plans.adminNotFound,
              error: t.plans.error,
              adminSaved: t.plans.adminSaved("{plan}"),
            }}
          />
        </div>
      )}
    </Container>
  );
}
