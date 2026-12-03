import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Container } from "@/components/ui/Container";
import { getDictionary } from "@/i18n/server";
import { getChat } from "@/lib/api";
import { getSession } from "@/lib/supabase/server";
import { ReplyBox } from "./ReplyBox";

export const metadata: Metadata = { title: "Conversation" };

type Params = Promise<{ id: string }>;

export default async function ChatPage({ params }: { params: Params }) {
  const { id } = await params;
  const session = await getSession();
  if (!session) redirect(`/login?next=${encodeURIComponent(`/messages/${id}`)}`);
  const [{ lang, t }, chat] = await Promise.all([getDictionary(), getChat(session.accessToken, id)]);
  if (!chat) notFound();
  const c = t.chat;
  const subjectHref = chat.listing_id
    ? `/listings/${chat.listing_id}`
    : chat.vendor_slug
      ? `/marketplace/${chat.vendor_slug}`
      : null;
  const closed = chat.subject === "listing" && chat.listing_status !== "active" && chat.listing_status !== "reserved";
  const time = (iso: string) =>
    new Date(iso).toLocaleString(lang === "te" ? "te-IN" : "en-US", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });

  return (
    <Container className="max-w-3xl py-6">
      <Link href="/messages" className="text-sm text-brand-700 hover:underline">
        ← {c.back}
      </Link>
      <header className="mt-3 mb-4 border-b border-line pb-3">
        <h1 className="text-2xl">{chat.with_name}</h1>
        <p className="text-sm text-muted">
          {subjectHref ? (
            <Link href={subjectHref} className="hover:underline">
              {chat.title}
            </Link>
          ) : (
            chat.title
          )}
          {chat.about ? ` · ${chat.about}` : ""}
        </p>
      </header>

      <ol className="space-y-3" aria-label={c.title}>
        {chat.messages.map((m) => (
          <li key={m.id} className={`flex ${m.mine ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[80%] rounded-2xl px-4 py-2 ${
                m.mine ? "rounded-br-sm bg-ink text-white" : "rounded-bl-sm bg-brand-50 text-ink"
              }`}
            >
              {!m.mine && <p className="text-xs font-semibold text-muted">{m.sender_name}</p>}
              <p className="whitespace-pre-line">{m.body}</p>
              <p className={`mt-1 text-right text-[0.7rem] ${m.mine ? "text-white/70" : "text-muted"}`}>
                {time(m.created_at)}
              </p>
            </div>
          </li>
        ))}
      </ol>

      <div className="sticky bottom-0 mt-6 bg-canvas pt-3 pb-4">
        {closed && chat.side === "member" ? (
          <p className="rounded-xl bg-brand-50 p-3 text-sm text-muted" lang={lang}>
            {c.noLonger}
          </p>
        ) : (
          <ReplyBox chatId={chat.id} t={c} />
        )}
      </div>
    </Container>
  );
}
