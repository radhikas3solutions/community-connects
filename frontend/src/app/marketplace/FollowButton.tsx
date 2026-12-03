"use client";

import { useState } from "react";
import { Button, ButtonLink } from "@/components/ui/Button";
import { browserApi } from "@/lib/browser-api";

type T = { follow: string; followingNow: string; followers: string; followHint: string };

/** Follow a shop to hear about its new items. Signed-out visitors are sent to sign in. */
export function FollowButton({
  vendorId,
  following: initial,
  count: initialCount,
  signedIn,
  loginNext,
  t,
}: {
  vendorId: string;
  following: boolean;
  count: number;
  signedIn: boolean;
  loginNext: string;
  t: T;
}) {
  const [following, setFollowing] = useState(initial);
  const [count, setCount] = useState(initialCount);
  const [busy, setBusy] = useState(false);

  async function toggle() {
    setBusy(true);
    try {
      const out = await browserApi<{ following: boolean; follower_count: number }>(`/api/v1/vendors/${vendorId}/follow`, {
        method: following ? "DELETE" : "PUT",
      });
      setFollowing(out.following);
      setCount(out.follower_count);
    } catch {
      // Leave the button as it was; the visitor can try again.
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex items-center gap-2" title={t.followHint}>
      {signedIn ? (
        <Button type="button" size="sm" variant={following ? "secondary" : "primary"} disabled={busy} aria-pressed={following} onClick={toggle}>
          {following ? `✓ ${t.followingNow}` : `＋ ${t.follow}`}
        </Button>
      ) : (
        <ButtonLink href={`/login?next=${encodeURIComponent(loginNext)}`} size="sm">
          ＋ {t.follow}
        </ButtonLink>
      )}
      {count > 0 && <span className="text-sm text-muted">{t.followers.replace("{n}", String(count))}</span>}
    </div>
  );
}
