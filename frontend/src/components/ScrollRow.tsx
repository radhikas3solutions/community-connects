"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

const FADE = "2.5rem";

/**
 * A row that scrolls sideways on small screens (category chips, nav links). It fades the edge
 * where more items are hidden, so people can tell there's more, and brings the selected item
 * (aria-current) into view when the page opens.
 */
export function ScrollRow({
  as: Tag = "div",
  className = "",
  children,
  ...rest
}: {
  as?: "div" | "nav" | "ul";
  className?: string;
  children: ReactNode;
  "aria-label"?: string;
}) {
  const ref = useRef<HTMLElement>(null);
  const [edges, setEdges] = useState({ left: false, right: false });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const current = el.querySelector<HTMLElement>('[aria-current="page"]');
    if (current) {
      const c = current.getBoundingClientRect();
      const r = el.getBoundingClientRect();
      el.scrollLeft += c.left + c.width / 2 - (r.left + r.width / 2);
    }
    const update = () => {
      const max = el.scrollWidth - el.clientWidth;
      setEdges({ left: el.scrollLeft > 4, right: el.scrollLeft < max - 4 });
    };
    const ro = new ResizeObserver(update);
    ro.observe(el);
    el.addEventListener("scroll", update, { passive: true });
    return () => {
      ro.disconnect();
      el.removeEventListener("scroll", update);
    };
  }, []);

  const mask =
    edges.left || edges.right
      ? `linear-gradient(to right, ${edges.left ? "transparent" : "black"}, black ${edges.left ? FADE : "0"}, black calc(100% - ${edges.right ? FADE : "0px"}), ${edges.right ? "transparent" : "black"})`
      : undefined;

  return (
    <Tag
      ref={ref as never}
      className={`overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden ${className}`}
      style={mask ? { maskImage: mask, WebkitMaskImage: mask } : undefined}
      {...rest}
    >
      {children}
    </Tag>
  );
}
