import "server-only";

import { SERVER_API_URL } from "@/lib/env";
import type {
  AdminProfile,
  HubOverview,
  ChatDetail,
  ChatSummary,
  ListingQuality,
  NotificationList,
  Team,
  Boost,
  Business,
  Category,
  CategoryKind,
  Inquiry,
  Listing,
  Page,
  PlanCatalog,
  Product,
  Profile,
  Subscription,
  Vendor,
  VendorStats,
  VendorSummary,
} from "@/lib/types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type FetchOpts = RequestInit & { token?: string; revalidate?: number };

export async function apiFetch<T>(path: string, opts: FetchOpts = {}): Promise<T> {
  const { token, revalidate, headers, ...init } = opts;
  const res = await fetch(`${SERVER_API_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    // Authenticated responses are per-user: never cache them. An explicit `cache` wins.
    ...(token || init.cache
      ? { cache: init.cache ?? ("no-store" as const) }
      : { next: { revalidate: revalidate ?? 60 } }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new ApiError(res.status, detail?.detail ?? res.statusText);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

/** Never let a public page crash because the API is down; render an empty state instead. */
async function safe<T>(p: Promise<T>, fallback: T): Promise<{ data: T; ok: boolean }> {
  try {
    return { data: await p, ok: true };
  } catch (err) {
    console.error("[api]", err);
    return { data: fallback, ok: false };
  }
}

export const getCategories = (kind?: CategoryKind) =>
  safe(apiFetch<Category[]>(`/api/v1/categories${kind ? `?kind=${kind}` : ""}`, { revalidate: 300 }), [] as Category[]);

export const searchListings = (params: Record<string, string | undefined>) => {
  const qs = new URLSearchParams(Object.entries(params).filter((e): e is [string, string] => Boolean(e[1])));
  return safe(apiFetch<Page<Listing>>(`/api/v1/listings?${qs}`, { revalidate: 30 }), {
    items: [],
    total: 0,
    limit: 24,
    offset: 0,
  } as Page<Listing>);
};

export const getMe = (token: string) => apiFetch<Profile>("/api/v1/me", { token });

/**
 * A single listing. Pass the viewer's token to see their own drafts.
 * Returns `null` when it doesn't exist (or isn't visible); throws when the API is down.
 */
export async function getListing(id: string, token?: string): Promise<Listing | null> {
  if (!/^[0-9a-f-]{36}$/i.test(id)) return null;
  try {
    return await apiFetch<Listing>(`/api/v1/listings/${id}`, { token, revalidate: 30 });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return null;
    throw err;
  }
}

export const getMyListings = (token: string) => apiFetch<Listing[]>("/api/v1/listings/mine", { token });

// ---------------------------------------------------------------- directory

/** Directory search. With a token, individuals' contact details are included. */
export const searchDirectory = (params: Record<string, string | undefined>, token?: string) => {
  const qs = new URLSearchParams(Object.entries(params).filter((e): e is [string, string] => Boolean(e[1])));
  return safe(apiFetch<Page<Business>>(`/api/v1/businesses?${qs}`, { token, revalidate: 60 }), {
    items: [],
    total: 0,
    limit: 24,
    offset: 0,
  } as Page<Business>);
};

/** One entry; `null` when it doesn't exist or isn't visible to this viewer. Throws when the API is down. */
export async function getBusiness(id: string, token?: string): Promise<Business | null> {
  if (!/^[0-9a-f-]{36}$/i.test(id)) return null;
  try {
    // Not cached: a cached copy would outlive a removed entry (failed revalidation keeps it).
    return await apiFetch<Business>(`/api/v1/businesses/${id}`, { token, cache: "no-store" });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return null;
    throw err;
  }
}

export const getMyEntries = (token: string) => apiFetch<Business[]>("/api/v1/businesses/mine", { token });
export const getAdminUsers = (token: string, q?: string) =>
  apiFetch<AdminProfile[]>(`/api/v1/admin/users?limit=200${q ? `&q=${encodeURIComponent(q)}` : ""}`, {
    token,
    cache: "no-store",
  });
export const getReviewQueue = (token: string) => apiFetch<Business[]>("/api/v1/businesses/review-queue", { token });

// ---------------------------------------------------------------- vendor marketplace

const query = (params: Record<string, string | undefined>) =>
  new URLSearchParams(Object.entries(params).filter((e): e is [string, string] => Boolean(e[1])));

const emptyPage = <T,>() => ({ items: [] as T[], total: 0, limit: 24, offset: 0 }) as Page<T>;

export const searchProducts = (params: Record<string, string | undefined>) =>
  safe(apiFetch<Page<Product>>(`/api/v1/products?${query(params)}`, { revalidate: 30 }), emptyPage<Product>());

export const searchVendors = (params: Record<string, string | undefined>) =>
  safe(apiFetch<Page<VendorSummary>>(`/api/v1/vendors?${query(params)}`, { revalidate: 60 }), emptyPage<VendorSummary>());

const SLUG = /^[a-z0-9-]{3,64}$/;
const UUID = /^[0-9a-f-]{36}$/i;

/** A storefront by its address; `null` when missing or not visible. Throws when the API is down. */
export async function getVendor(slug: string, token?: string, opts: { track?: boolean } = {}): Promise<Vendor | null> {
  if (!SLUG.test(slug)) return null;
  try {
    // `track` counts a shopper's page view for the vendor's stats (the page itself, not metadata).
    const qs = opts.track ? "?track=true" : "";
    return await apiFetch<Vendor>(`/api/v1/vendors/${slug}${qs}`, { token, cache: "no-store" });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return null;
    throw err;
  }
}

export async function getProduct(id: string, token?: string, opts: { track?: boolean } = {}): Promise<Product | null> {
  if (!UUID.test(id)) return null;
  try {
    const qs = opts.track ? "?track=true" : "";
    return await apiFetch<Product>(`/api/v1/products/${id}${qs}`, { token, cache: "no-store" });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return null;
    throw err;
  }
}

export const getMyVendors = (token: string) => apiFetch<Vendor[]>("/api/v1/vendors/mine", { token });
export const getVendorProducts = (token: string, vendorId: string) =>
  apiFetch<Product[]>(`/api/v1/vendors/${vendorId}/products`, { token });
export const getVendorInquiries = (token: string, vendorId: string) =>
  apiFetch<Inquiry[]>(`/api/v1/vendors/${vendorId}/inquiries`, { token });
export const getVendorHub = (token: string, vendorId: string) =>
  apiFetch<HubOverview>(`/api/v1/vendors/${vendorId}/hub`, { token });
export const getMyInquiries = (token: string) => apiFetch<Inquiry[]>("/api/v1/inquiries/mine", { token });
export const getVendorReviewQueue = (token: string) =>
  apiFetch<Vendor[]>("/api/v1/vendors/review-queue", { token });

export const getPlans = () =>
  safe(apiFetch<PlanCatalog>("/api/v1/billing/plans", { revalidate: 300 }), {
    plans: [],
    boost_price_cents: 0,
    boost_days: 7,
    billing_enabled: false,
  } as PlanCatalog);
export const getSubscription = (token: string, vendorId: string) =>
  apiFetch<Subscription>(`/api/v1/vendors/${vendorId}/subscription`, { token });
export const getVendorBoosts = (token: string, vendorId: string) =>
  apiFetch<Boost[]>(`/api/v1/vendors/${vendorId}/boosts`, { token });

/** The shop's stats, or `null` when the plan doesn't include them (402). */
export async function getVendorStats(token: string, vendorId: string, days = 30): Promise<VendorStats | null> {
  try {
    return await apiFetch<VendorStats>(`/api/v1/vendors/${vendorId}/stats?days=${days}`, { token });
  } catch (err) {
    if (err instanceof ApiError && err.status === 402) return null;
    throw err;
  }
}

// ---------------------------------------------------------------- chats & notifications

export const getMyChats = (token: string) => apiFetch<ChatSummary[]>("/api/v1/chats", { token });

export async function getChat(token: string, id: string): Promise<ChatDetail | null> {
  try {
    return await apiFetch<ChatDetail>(`/api/v1/chats/${id}`, { token });
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return null;
    throw err;
  }
}

export const getNotifications = (token: string) => apiFetch<NotificationList>("/api/v1/notifications", { token });

/** Unread counts for the header; zeros if the API can't be reached (never breaks a page). */
export async function getUnreadCounts(token: string): Promise<{ chats: number; notifications: number }> {
  const [chats, notes] = await Promise.all([
    safe(apiFetch<{ chats: number }>("/api/v1/chats/unread", { token }), { chats: 0 }),
    safe(getNotifications(token), { unread: 0, items: [] }),
  ]);
  return { chats: chats.data.chats, notifications: notes.data.unread };
}

export const getTeam = (token: string, vendorId: string) => apiFetch<Team>(`/api/v1/vendors/${vendorId}/team`, { token });

/** How complete a listing is, for its owner; null if it can't be read (never breaks the page). */
export async function getListingQuality(token: string, id: string): Promise<ListingQuality | null> {
  try {
    return await apiFetch<ListingQuality>(`/api/v1/listings/${id}/quality`, { token });
  } catch {
    return null;
  }
}
