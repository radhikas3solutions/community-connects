"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { buttonClass } from "@/components/ui/Button";
import type { Dictionary } from "@/i18n/dictionaries";

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const standaloneQuery = "(display-mode: standalone)";
const subscribe = (cb: () => void) => {
  const mq = window.matchMedia(standaloneQuery);
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
};
const isStandalone = () =>
  window.matchMedia(standaloneQuery).matches || (navigator as { standalone?: boolean }).standalone === true;

/** "Already installed" note, or a one-tap Install button where the browser offers one (Chrome, Edge, Android). */
export function InstallButton({ t }: { t: Dictionary["install"] }) {
  const installed = useSyncExternalStore(subscribe, isStandalone, () => false);
  const [prompt, setPrompt] = useState<InstallPromptEvent | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const onPrompt = (e: Event) => {
      e.preventDefault();
      setPrompt(e as InstallPromptEvent);
    };
    const onInstalled = () => setDone(true);
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  if (installed || done) {
    return <p className="mt-6 rounded-xl bg-brand-50 p-4 font-semibold text-brand-700">✅ {t.installed}</p>;
  }
  if (!prompt) return null;
  return (
    <button
      type="button"
      className={buttonClass("primary", "lg", "mt-6")}
      onClick={async () => {
        await prompt.prompt();
        const { outcome } = await prompt.userChoice;
        if (outcome === "accepted") setDone(true);
        setPrompt(null);
      }}
    >
      📲 {t.installNow}
    </button>
  );
}
