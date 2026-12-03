import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getNotifications } from "@/lib/api";
import { getSession } from "@/lib/supabase/server";
import { MarkAllRead } from "./MarkAllRead";

export const metadata: Metadata = { title: "Notifications" };

export default async function NotificationsPage() {
  const session = await getSession();
  if (!session) redirect("/login?next=/notifications");
  const [{ lang, t }, list] = await Promise.all([getDictionary(), getNotifications(session.accessToken)]);
  const n = t.notifications;
  const when = (iso: string) =>
    new Date(iso).toLocaleString(lang === "te" ? "te-IN" : "en-US", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });

  return (
    <Container className="max-w-3xl py-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl" lang={lang}>
          🔔 {n.title}
        </h1>
        {list.unread > 0 && <MarkAllRead label={n.markAll} />}
      </div>
      {list.items.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
          {n.empty}
        </p>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface">
          {list.items.map((item) => {
            const inner = (
              <>
                <span className="flex items-baseline justify-between gap-2">
                  <span className={item.read ? "" : "font-semibold"}>{item.title}</span>
                  <span className="shrink-0 text-xs text-muted">{when(item.updated_at)}</span>
                </span>
                {item.body && <span className="block truncate text-sm text-muted">{item.body}</span>}
                {item.count > 1 && item.kind === "chat_message" && (
                  <span className="text-xs text-muted">{n.times(item.count)}</span>
                )}
                {item.count > 1 && item.kind === "shop_new_item" && (
                  <span className="text-xs text-muted">{n.newItems(item.count)}</span>
                )}
              </>
            );
            return (
              <li key={item.id} className={item.read ? "" : "bg-brand-50"}>
                {item.link ? (
                  <Link href={item.link} className="block p-4 hover:bg-brand-100">
                    {inner}
                  </Link>
                ) : (
                  <div className="p-4">{inner}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Container>
  );
}
