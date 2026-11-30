"use client";

import { useEffect, useRef, useState } from "react";
import { buttonClass } from "@/components/ui/Button";
import { whatsappSendHref } from "@/lib/directory";

export interface ShareLabels {
  title: string;
  whatsapp: string;
  copy: string;
  copied: string;
  sharePhoto: string;
  downloadPhoto: string;
  copyCaption: string;
  captionCopied: string;
  photoHint: string;
  photoFailed: string;
}

function loadPhoto(imageUrl: string, fileName: string): Promise<File | null> {
  return fetch(imageUrl)
    .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
    .then((b) => {
      const type = b.type || "image/jpeg";
      return new File([b], `${fileName}.${type === "image/png" ? "png" : type === "image/webp" ? "webp" : "jpg"}`, { type });
    })
    .catch(() => null);
}

async function writeClipboard(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    return false;
  }
}

/**
 * Share a listing or product: WhatsApp (pick any chats or groups), the phone's share sheet with
 * the photo attached (Instagram Feed/Story, WhatsApp, …), or download the photo and copy the
 * caption to post by hand. The person always presses Post/Send themselves.
 */
export function ShareListing({
  text,
  url,
  imageUrl,
  fileName = "askmitra",
  labels,
}: {
  /** Full message including the link; also used as the photo caption. */
  text: string;
  url: string;
  /** Cover photo, when there is one. Enables the photo buttons. */
  imageUrl?: string | null;
  fileName?: string;
  labels: ShareLabels;
}) {
  const [notice, setNotice] = useState<string | null>(null);
  const photo = useRef<Promise<File | null> | null>(null);

  // Fetch the photo ahead of time: phones only open the share sheet right after a tap.
  useEffect(() => {
    photo.current = imageUrl ? loadPhoto(imageUrl, fileName) : null;
  }, [imageUrl, fileName]);

  function flash(message: string) {
    setNotice(message);
    setTimeout(() => setNotice((m) => (m === message ? null : m)), 8000);
  }

  async function getPhoto() {
    if (!imageUrl) return null;
    photo.current ??= loadPhoto(imageUrl, fileName);
    return photo.current;
  }

  async function copyLink() {
    if (await writeClipboard(url)) flash(labels.copied);
    else window.prompt(labels.copy, url);
  }

  async function copyCaption() {
    if (await writeClipboard(text)) flash(labels.captionCopied);
    else window.prompt(labels.copyCaption, text);
  }

  async function download() {
    const file = await getPhoto();
    if (!file) {
      flash(labels.photoFailed);
      return false;
    }
    const href = URL.createObjectURL(file);
    const a = document.createElement("a");
    a.href = href;
    a.download = file.name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 10_000);
    return true;
  }

  async function sharePhoto() {
    // Instagram ignores shared text, so the caption goes on the clipboard to paste.
    const copied = await writeClipboard(text);
    const file = await getPhoto();
    if (file && navigator.canShare?.({ files: [file] })) {
      try {
        await navigator.share({ files: [file], text });
        if (copied) flash(labels.photoHint);
        return;
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
      }
    }
    // No share sheet (most computers): save the photo; the caption is already copied.
    if ((await download()) && copied) flash(labels.photoHint);
  }

  return (
    <div className="space-y-2">
      <p className="text-sm font-semibold">{labels.title}</p>
      <div className="flex flex-wrap gap-2">
        <a
          href={whatsappSendHref({ text })}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonClass("primary", "md", "bg-[#25D366] text-[#073b1d] hover:bg-[#1ebe5a]")}
        >
          <svg aria-hidden viewBox="0 0 24 24" className="size-5" fill="currentColor">
            <path d="M12.04 2a9.9 9.9 0 0 0-8.5 15l-1.4 5.1 5.2-1.4A9.9 9.9 0 1 0 12.04 2Zm0 18.1a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3.1.8.8-3-.2-.3a8.2 8.2 0 1 1 7 3.9Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.8-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.1-1.2l-.4-.3Z" />
          </svg>
          {labels.whatsapp}
        </a>
        {imageUrl && (
          <button type="button" onClick={sharePhoto} className={buttonClass("secondary", "md")}>
            📸 {labels.sharePhoto}
          </button>
        )}
        <button type="button" onClick={copyLink} className={buttonClass("secondary", "md")}>
          🔗 {labels.copy}
        </button>
      </div>
      {imageUrl && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <button type="button" onClick={download} className="text-brand-700 underline-offset-2 hover:underline">
            ⬇️ {labels.downloadPhoto}
          </button>
          <button type="button" onClick={copyCaption} className="text-brand-700 underline-offset-2 hover:underline">
            📝 {labels.copyCaption}
          </button>
        </div>
      )}
      <p role="status" aria-live="polite" className="min-h-5 text-sm text-muted">
        {notice}
      </p>
    </div>
  );
}
