"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { dictionaries } from "@/i18n/dictionaries";
import { BrowserApiError, browserApi } from "@/lib/browser-api";
import type { InboxStatus, Language } from "@/lib/types";

// Meta's JavaScript SDK, loaded only on this screen and only in live mode.
type FBLoginResponse = { authResponse?: { code?: string } | null };
type FBSdk = {
  init: (o: Record<string, unknown>) => void;
  login: (cb: (r: FBLoginResponse) => void, o: Record<string, unknown>) => void;
};
declare global {
  interface Window {
    FB?: FBSdk;
    fbAsyncInit?: () => void;
  }
}

const GRAPH_VERSION = "v23.0";
const SDK_URL = "https://connect.facebook.net/en_US/sdk.js";

function loadSdk(appId: string): Promise<FBSdk> {
  return new Promise((resolve, reject) => {
    if (window.FB) return resolve(window.FB);
    window.fbAsyncInit = () => {
      window.FB!.init({ appId, autoLogAppEvents: true, xfbml: false, version: GRAPH_VERSION });
      resolve(window.FB!);
    };
    const s = document.createElement("script");
    s.src = SDK_URL;
    s.async = true;
    s.crossOrigin = "anonymous";
    s.onerror = () => reject(new Error("sdk"));
    document.body.appendChild(s);
  });
}

type SignupIds = { waba_id: string; phone_number_id: string };

export function ConnectWhatsApp({
  vendorId,
  status,
  lang,
  onConnected,
}: {
  vendorId: string;
  status: InboxStatus;
  lang: Language;
  onConnected: () => Promise<void>;
}) {
  const t = dictionaries[lang].vendor.social;
  const [consent, setConsent] = useState(false);
  const [coexistence, setCoexistence] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ids = useRef<SignupIds | null>(null);
  const live = status.mode === "live";
  const ready = !live || Boolean(status.meta_app_id && status.embedded_signup_config_id);

  // Embedded Signup reports the chosen WhatsApp Business account and number by postMessage.
  useEffect(() => {
    if (!live) return;
    function onMessage(event: MessageEvent) {
      if (!/(^|\.)facebook\.com$/.test(new URL(event.origin).hostname)) return;
      try {
        const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
        if (data?.type === "WA_EMBEDDED_SIGNUP" && String(data.event).startsWith("FINISH")) {
          ids.current = { waba_id: data.data.waba_id, phone_number_id: data.data.phone_number_id };
        }
      } catch {
        /* not ours */
      }
    }
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [live]);

  async function finish(body: Record<string, unknown>) {
    await browserApi(`/api/v1/vendors/${vendorId}/inbox/whatsapp/connect`, {
      method: "POST",
      body: JSON.stringify({ consent, coexistence, ...body }),
    });
    await onConnected();
  }

  async function connect() {
    setBusy(true);
    setError(null);
    try {
      if (!live) {
        await finish({});
        return;
      }
      const FB = await loadSdk(status.meta_app_id!);
      const code = await new Promise<string>((resolve, reject) =>
        FB.login(
          (r) => (r.authResponse?.code ? resolve(r.authResponse.code) : reject(new Error("cancelled"))),
          {
            config_id: status.embedded_signup_config_id,
            response_type: "code",
            override_default_response_type: true,
            extras: {
              setup: {},
              sessionInfoVersion: "3",
              ...(coexistence ? { featureType: "whatsapp_business_app_onboarding" } : {}),
            },
          },
        ),
      );
      // The session-info message can land just after the login callback.
      for (let i = 0; i < 20 && !ids.current; i++) await new Promise((r) => setTimeout(r, 250));
      if (!ids.current) throw new Error("no-ids");
      await finish({ code, ...ids.current });
    } catch (err) {
      setError(err instanceof BrowserApiError && err.message ? err.message : t.error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="max-w-2xl space-y-4 rounded-[var(--radius-card)] border border-line bg-surface p-5">
      <h2 className="text-xl font-bold">{t.connectTitle}</h2>
      <p className="text-sm text-muted">{t.connectBody}</p>
      {!status.is_owner ? (
        <p className="text-sm font-semibold">{t.ownerOnly}</p>
      ) : (
        <>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={coexistence} onChange={(e) => setCoexistence(e.target.checked)} className="mt-1" />
            <span>
              {t.coexistence}
              <span className="block text-xs text-muted">{t.coexistenceHelp}</span>
            </span>
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1" />
            <span>{t.consent}</span>
          </label>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <Button onClick={connect} disabled={!consent || busy || !ready}>
            {busy ? "…" : live ? `🟢 ${t.connect}` : `🧪 ${t.connectTest}`}
          </Button>
        </>
      )}
    </section>
  );
}
