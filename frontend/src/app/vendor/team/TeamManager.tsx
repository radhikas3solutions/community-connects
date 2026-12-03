"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type { Language, Team, TeamMember, VendorPermission } from "@/lib/types";

type T = Dictionary["team"];

function PermissionPicker({
  all,
  value,
  onChange,
  t,
  idPrefix,
}: {
  all: VendorPermission[];
  value: VendorPermission[];
  onChange: (next: VendorPermission[]) => void;
  t: T;
  idPrefix: string;
}) {
  return (
    <fieldset className="grid gap-1 sm:grid-cols-2">
      {all.map((p) => (
        <label key={p} htmlFor={`${idPrefix}-${p}`} className="flex items-center gap-2 text-sm">
          <input
            id={`${idPrefix}-${p}`}
            type="checkbox"
            checked={value.includes(p)}
            onChange={(e) => onChange(e.target.checked ? [...value, p] : value.filter((x) => x !== p))}
          />
          {t.permissions[p]}
        </label>
      ))}
    </fieldset>
  );
}

function MemberRow({
  member,
  vendorId,
  all,
  t,
  onTeam,
  onError,
}: {
  member: TeamMember;
  vendorId: string;
  all: VendorPermission[];
  t: T;
  onTeam: (team: Team) => void;
  onError: (message: string) => void;
}) {
  const router = useRouter();
  const [perms, setPerms] = useState<VendorPermission[]>(member.permissions);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const isOwner = member.role === "owner";

  async function call(method: "PATCH" | "DELETE") {
    setBusy(true);
    setSaved(false);
    try {
      const team = await browserApi<Team>(`/api/v1/vendors/${vendorId}/team/${member.id}`, {
        method,
        ...(method === "PATCH" ? { body: JSON.stringify({ permissions: perms }) } : {}),
      });
      if (method === "DELETE" && member.is_you) {
        router.push("/vendor");
        router.refresh();
        return;
      }
      onTeam(team);
      setSaved(method === "PATCH");
    } catch (err) {
      onError(err instanceof BrowserApiError && err.message ? err.message : t.error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="space-y-3 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p>
          <span className="font-semibold">{member.name ?? member.email ?? "—"}</span>
          {member.is_you && <span className="text-muted"> ({t.you})</span>}
          {member.name && member.email && <span className="block text-sm text-muted">{member.email}</span>}
        </p>
        <span className="rounded-full bg-brand-100 px-2 py-0.5 text-xs font-semibold">
          {isOwner ? t.owner : t.staff}
        </span>
      </div>
      {isOwner ? (
        <p className="text-sm text-muted">{t.everything}</p>
      ) : (
        <>
          <PermissionPicker all={all} value={perms} onChange={setPerms} t={t} idPrefix={member.id} />
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" size="sm" disabled={busy} onClick={() => call("PATCH")}>
              {t.save}
            </Button>
            <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => call("DELETE")}>
              {member.is_you ? t.leave : t.remove}
            </Button>
            {saved && (
              <span role="status" className="text-sm text-muted">
                ✓ {t.saved}
              </span>
            )}
          </div>
        </>
      )}
    </li>
  );
}

export function TeamManager({ vendorId, initial, lang, t }: { vendorId: string; initial: Team; lang: Language; t: T }) {
  const [team, setTeam] = useState(initial);
  const [email, setEmail] = useState("");
  const [perms, setPerms] = useState<VendorPermission[]>(["inquiries"]);
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const date = (iso: string) => new Date(iso).toLocaleDateString(lang === "te" ? "te-IN" : "en-US", { month: "short", day: "numeric" });

  async function invite(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const next = await browserApi<Team>(`/api/v1/vendors/${vendorId}/team/invitations`, {
        method: "POST",
        body: JSON.stringify({ email, permissions: perms }),
      });
      setTeam(next);
      setLink(next.invite_link ?? null);
      setEmail("");
    } catch (err) {
      setError(err instanceof BrowserApiError && err.message ? err.message : t.error);
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string) {
    try {
      setTeam(await browserApi<Team>(`/api/v1/vendors/${vendorId}/team/invitations/${id}`, { method: "DELETE" }));
    } catch (err) {
      setError(err instanceof BrowserApiError && err.message ? err.message : t.error);
    }
  }

  return (
    <div className="space-y-8" lang={lang}>
      {error && (
        <p role="alert" className="rounded-xl border border-accent-400 bg-accent-100 p-3 text-sm">
          {error}
        </p>
      )}

      <ul className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface">
        {team.members.map((m) => (
          <MemberRow
            key={`${m.id}-${m.permissions.join(",")}`}
            member={m}
            vendorId={vendorId}
            all={team.all_permissions}
            t={t}
            onTeam={setTeam}
            onError={setError}
          />
        ))}
      </ul>

      {team.invitations.length > 0 && (
        <section>
          <h2 className="mb-2 text-lg">{t.pending}</h2>
          <ul className="divide-y divide-line rounded-[var(--radius-card)] border border-line bg-surface">
            {team.invitations.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
                <span>
                  {i.email}
                  <span className="block text-muted">
                    {i.permissions.map((p) => t.permissions[p]).join(", ") || "—"} · {t.expires.replace("{date}", date(i.expires_at))}
                  </span>
                </span>
                <Button type="button" size="sm" variant="ghost" onClick={() => revoke(i.id)}>
                  {t.revoke}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="rounded-[var(--radius-card)] border border-line bg-surface p-4">
        <h2 className="mb-3 text-lg">{t.invite}</h2>
        {team.staff_allowed ? (
          <form onSubmit={invite} className="space-y-3">
            <label htmlFor="invite-email" className="block text-sm font-medium">
              {t.email}
            </label>
            <input
              id="invite-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="off"
              className="h-11 w-full rounded-xl border border-line bg-surface px-3"
            />
            <PermissionPicker all={team.all_permissions} value={perms} onChange={setPerms} t={t} idPrefix="invite" />
            <Button type="submit" disabled={busy || !email}>
              {t.sendInvite}
            </Button>
          </form>
        ) : (
          <p className="text-sm text-muted">{t.needPlan}</p>
        )}
        {link && (
          <div role="status" className="mt-4 space-y-1 text-sm">
            <p>{t.linkNote}</p>
            <input readOnly value={link} onFocus={(e) => e.target.select()} className="w-full rounded-lg border border-line bg-brand-50 p-2 text-xs" />
          </div>
        )}
      </section>
    </div>
  );
}
