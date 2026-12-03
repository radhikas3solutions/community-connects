import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getMyChats } from "@/lib/api";
import { getSession } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Messages" };

export default async function MessagesPage() {
  const session = await getSession();
  if (!session) redirect("/login?next=/messages");
  const [{ lang, t }, chats] = await Promise.all([getDictionary(), getMyChats(session.accessToken)]);
  const c = t.chat;
  const when = (iso: string | null) =>
    iso
      ? new Date(iso).toLocaleString(lang === "te" ? "te-IN" : "en-US", {
          month: "short",
          day: "numeric",
          hour: "numeric",
          minute: "2-digit",
        })
      : "";

  return (
    <Container className="max-w-3xl py-8">
      <h1 className="mb-6 text-3xl" lang={lang}>
        💬 {c.title}
      </h1>
      {chats.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-8 text-center text-muted" lang={lang}>
          {c.empty}
        </p>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface">
          {chats.map((chat) => (
            <li key={chat.id}>
              <Link href={`/messages/${chat.id}`} className="flex items-start gap-3 p-4 hover:bg-brand-50">
                <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-100 text-lg">
                  {chat.subject === "shop" ? "🏪" : "📦"}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className={`truncate ${chat.unread ? "font-semibold" : ""}`}>{chat.with_name}</span>
                    <span className="shrink-0 text-xs text-muted">{when(chat.last_message_at)}</span>
                  </span>
                  <span className="block truncate text-sm text-muted">
                    {chat.side === "owner" ? `${c.yourListing}: ` : chat.side === "shop" ? `${c.yourShop}: ` : ""}
                    {chat.title}
                    {chat.about ? ` · ${chat.about}` : ""}
                  </span>
                  <span className={`block truncate text-sm ${chat.unread ? "text-ink" : "text-muted"}`}>
                    {chat.last_message_preview}
                  </span>
                </span>
                {chat.unread && (
                  <span className="shrink-0 self-center rounded-full bg-accent-500 px-2 py-0.5 text-xs font-semibold text-white">
                    {c.unread}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Container>
  );
}
