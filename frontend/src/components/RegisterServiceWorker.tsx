"use client";

import { useEffect } from "react";

/** Registers /sw.js, which shows an offline page instead of the browser's error when there's no connection. */
export function RegisterServiceWorker() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }, []);
  return null;
}
