// Mirrors backend/app/schemas. Keep in sync (or generate from /openapi.json later).

export type Language = "en" | "te";
export type UserRole = "user" | "business" | "moderator" | "admin";
export type CategoryKind = "marketplace" | "business" | "community" | "shop";
export type ListingType = "sell" | "buy" | "free" | "rent";
export type ListingStatus = "draft" | "pending_review" | "active" | "reserved" | "sold" | "removed";
export type ItemCondition = "new" | "like_new" | "good" | "fair" | "for_parts";

export interface ListingImage {
  id: string;
  /** Signed, expiring URL: don't persist it. */
  url: string;
  width: number;
  height: number;
}

export type AttributeValue = string | number | boolean;

export interface CategoryAttribute {
  key: string;
  kind: "text" | "number" | "select" | "boolean";
  label_en: string;
  label_te: string;
  options: { value: string; label_en: string; label_te: string }[];
  unit: string | null;
  required: boolean;
}

export interface Category {
  id: number;
  slug: string;
  kind: CategoryKind;
  name_en: string;
  name_te: string;
  icon: string | null;
  parent_id: number | null;
  is_community_specific: boolean;
  /** The category's own detail fields (only from GET /categories); see fieldsFor(). */
  attributes?: CategoryAttribute[];
}

export interface Profile {
  id: string;
  email: string | null;
  first_name: string | null;
  last_name: string | null;
  display_name: string | null;
  phone: string | null;
  whatsapp: string | null;
  avatar_url: string | null;
  preferred_language: Language;
  role: UserRole;
  city: string | null;
  zip_code: string | null;
  country: string | null;
  /** Roughly where the member is (from their ZIP / postcode), rounded to about 1 km. */
  location: { lat: number; lng: number } | null;
  whatsapp_opt_in: boolean;
  created_at: string;
}

export interface AdminProfile extends Profile {
  is_banned: boolean;
}

export interface Listing {
  id: string;
  listing_type: ListingType;
  status: ListingStatus;
  condition: ItemCondition | null;
  source_language: Language;
  title_en: string | null;
  title_te: string | null;
  description_en: string | null;
  description_te: string | null;
  price_cents: number | null;
  currency: string;
  is_negotiable: boolean;
  attributes: Record<string, AttributeValue>;
  city: string | null;
  zip_code: string | null;
  country: string | null;
  location: { lat: number; lng: number } | null;
  distance_km: number | null;
  images: ListingImage[];
  ai_confidence: number | null;
  ai_price_low_cents: number | null;
  ai_price_high_cents: number | null;
  category: Category | null;
  owner: { id: string; display_name: string | null; avatar_url: string | null; city: string | null };
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

/** Error body from the API: `detail` is a string, or `{code, message}` on photo/AI routes. */
export type ApiErrorDetail = string | { code: string; message: string } | { msg?: string }[];

export type EntryKind = "business" | "individual";
export type DirectoryStatus = "pending_review" | "active" | "rejected" | "removed";

export interface MenuItem {
  id: string | null;
  section: string | null;
  name: string;
  name_te: string | null;
  description: string | null;
  price_cents: number | null;
  is_vegetarian: boolean | null;
}

export interface Business {
  id: string;
  kind: EntryKind;
  status: DirectoryStatus;
  name: string;
  name_te: string | null;
  description_en: string | null;
  description_te: string | null;
  phone: string | null;
  whatsapp: string | null;
  email: string | null;
  website: string | null;
  address: string | null;
  city: string | null;
  zip_code: string | null;
  service_area: string | null;
  hours: string | null;
  languages: string[];
  is_verified: boolean;
  source: string | null; // imported from public data: "npi" = NPI Registry, "osm" = OpenStreetMap
  source_url?: string | null; // the OpenStreetMap record (attribution, and where to fix it)
  specialty?: string | null; // imported entries: "Endocrinologist", "Indian · Restaurant" (English)
  category: Category | null;
  menu: MenuItem[];
  /** An individual's phone/email withheld from a signed-out visitor. */
  contact_hidden: boolean;
  can_edit: boolean;
  review_note: string | null;
  /** With a near-me search: how far away it is, when it's on the map. */
  distance_km?: number | null;
  created_at: string;
  updated_at: string;
}

// ---------------------------------------------------------------- vendor marketplace

export type VendorStatus = "pending_review" | "active" | "rejected" | "suspended";
export type VendorRole = "owner" | "staff";
export type ProductKind = "product" | "ad" | "menu_item" | "catering_package" | "service";
export type ProductStatus = "draft" | "active" | "hidden" | "sold_out" | "taken_down" | "removed";
export type SaleMode = "contact" | "checkout" | "both";
export type InquiryKind = "question" | "order" | "catering";
export type InquiryStatus = "new" | "replied" | "closed";

export interface VendorSummary {
  id: string;
  slug: string;
  name: string;
  name_te: string | null;
  city: string | null;
  country: string | null;
  is_verified: boolean;
  /** Signed, expiring URL. */
  logo_url: string | null;
  /** Exact, or rounded to about 1 km when the shop shows its area only. */
  location: { lat: number; lng: number } | null;
}

export interface Vendor extends VendorSummary {
  status: VendorStatus;
  category: Category | null;
  tagline: string | null;
  about_en: string | null;
  about_te: string | null;
  phone: string | null;
  whatsapp: string | null;
  email: string | null;
  website: string | null;
  instagram: string | null;
  facebook: string | null;
  zip_code: string | null;
  /** Hidden from shoppers when the shop shows its area only. */
  address_line1: string | null;
  address_line2: string | null;
  region: string | null;
  formatted_address: string | null;
  show_exact_address: boolean;
  /** The address was found on the map. Shops without one must add it before saving other changes. */
  address_verified: boolean;
  service_area: string | null;
  offers_pickup: boolean;
  offers_delivery: boolean;
  offers_shipping: boolean;
  policies: string | null;
  /** {"mon": [["09:00", "18:00"]], ...}; days left out are closed; null = hours not set. */
  hours: Partial<Record<Weekday, [string, string][]>> | null;
  hours_note: string | null;
  follower_count: number;
  /** Signed-in viewers only. */
  following: boolean | null;
  business_id: string | null;
  banner_url: string | null;
  product_count: number;
  /** The plan whose limits apply now. */
  plan: Plan;
  /** Members and staff only. */
  my_role: VendorRole | null;
  can_edit: boolean;
  review_note: string | null;
  new_inquiries: number | null;
  /** Members only: the social inbox is on for this shop. */
  inbox_enabled: boolean;
  inbox_unread: number | null;
  created_at: string;
}

export interface ProductVariant {
  id: string;
  options: Record<string, AttributeValue>;
  label: string;
  sku: string | null;
  price_cents: number | null;
  compare_at_cents: number | null;
  stock_qty: number | null;
  is_active: boolean;
  barcode?: string | null;
  cost_cents?: number | null;
}

export interface Product {
  id: string;
  kind: ProductKind;
  status: ProductStatus;
  sale_mode: SaleMode;
  title_en: string | null;
  title_te: string | null;
  description_en: string | null;
  description_te: string | null;
  price_cents: number | null;
  compare_at_cents: number | null;
  currency: string;
  price_unit: string | null;
  min_order_qty: number | null;
  stock_qty: number | null;
  is_vegetarian: boolean | null;
  position: number;
  category: Category | null;
  vendor: VendorSummary;
  images: ListingImage[];
  review_note: string | null;
  /** Boosted right now: shown first and in Featured. */
  is_featured: boolean;
  /** Members only: hidden because the shop is over its plan's item limit. */
  plan_hidden: boolean;
  created_at: string;
  updated_at: string;
  attributes: Record<string, AttributeValue>;
  variants: ProductVariant[];
}

export interface Inquiry {
  id: string;
  kind: InquiryKind;
  status: InquiryStatus;
  message: string;
  quantity: number | null;
  event_date: string | null;
  guest_count: number | null;
  budget_cents: number | null;
  contact_name: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  vendor_note: string | null;
  product: { id: string; title_en: string | null; title_te: string | null } | null;
  vendor: VendorSummary;
  created_at: string;
}

// ---------------------------------------------------------------- vendor plans (phase 2)

export type Plan = "free" | "starter" | "pro";
export type BillingInterval = "month" | "year";
export type StatsLevel = "none" | "basic" | "full";
export type SubscriptionStatus =
  | "incomplete"
  | "incomplete_expired"
  | "trialing"
  | "active"
  | "past_due"
  | "unpaid"
  | "canceled"
  | "paused";

export interface PlanInfo {
  plan: Plan;
  max_items: number | null;
  stats: StatsLevel;
  featured_per_month: number;
  staff_accounts: boolean;
  social_posts_per_month: number;
  auto_post: boolean;
  checkout: boolean;
  price_month_cents: number;
  price_year_cents: number;
}

export interface PlanCatalog {
  plans: PlanInfo[];
  boost_price_cents: number;
  boost_days: number;
  billing_enabled: boolean;
}

export interface Subscription {
  plan: Plan;
  paid_plan: Plan | null;
  interval: BillingInterval | null;
  status: SubscriptionStatus | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  grace_until: string | null;
  override_until: string | null;
  has_billing_account: boolean;
  live_items: number;
  max_items: number | null;
  hidden_by_plan: number;
  featured_left: number;
  billing_enabled: boolean;
}

export interface Boost {
  id: string;
  product_id: string;
  product_title: string | null;
  source: "paid" | "plan" | "staff";
  starts_at: string;
  ends_at: string;
  active: boolean;
}

export interface VendorStats {
  days: number;
  level: StatsLevel;
  storefront_views: number;
  item_views: number;
  inquiries: number;
  daily: { day: string; storefront_views: number; item_views: number; inquiries: number }[] | null;
  top_items: { product_id: string; title_en: string | null; title_te: string | null; views: number; inquiries: number }[] | null;
}

// ---------------------------------------------------------------- social inbox

export type InboxChannel = "whatsapp" | "instagram";
export type InboxWindow = "free_form" | "template_only" | "human_agent" | "closed";

export interface InboxAccount {
  id: string;
  channel: InboxChannel;
  display_name: string | null;
  display_phone: string | null;
  status: "connected" | "disconnected";
  coexistence: boolean;
  mock: boolean;
  created_at: string;
}

export interface InboxStatus {
  enabled: boolean;
  mode: "mock" | "live";
  meta_app_id: string | null;
  embedded_signup_config_id: string | null;
  is_owner: boolean;
  accounts: InboxAccount[];
  unread: number;
  open: number;
}

export interface InboxConversation {
  id: string;
  channel: InboxChannel;
  status: "open" | "closed";
  contact: { id: string; name: string | null; wa_id: string | null; ig_username: string | null };
  assigned_to: string | null;
  last_message_at: string | null;
  last_message_preview: string | null;
  unread_count: number;
  window: InboxWindow;
  window_closes_at: string | null;
}

export interface InboxMessage {
  id: string;
  direction: "in" | "out";
  source: "customer" | "agent" | "business_app" | "history";
  type: string;
  text: string | null;
  media_url: string | null;
  media_type: string | null;
  template_name: string | null;
  status: "received" | "sent" | "delivered" | "read" | "failed";
  error: string | null;
  sent_at: string;
}

export interface InboxTemplate {
  id: string;
  name: string;
  language: string;
  category: string | null;
  status: string;
  body: string | null;
  param_count: number;
}

// ---------------------------------------------------------------- map

export interface ListingPin {
  id: string;
  title_en: string | null;
  title_te: string | null;
  price_cents: number | null;
  currency: string;
  listing_type: ListingType;
  city: string | null;
  lat: number;
  lng: number;
  image_url: string | null;
}

export interface VendorPin {
  slug: string;
  name: string;
  name_te: string | null;
  city: string | null;
  country: string | null;
  category_slug: string | null;
  is_verified: boolean;
  lat: number;
  lng: number;
  logo_url: string | null;
}

export interface MapPins {
  listings: ListingPin[];
  vendors: VendorPin[];
  truncated: boolean;
}

// ---------------------------------------------------------------- chats & notifications

export type ChatSide = "member" | "owner" | "shop";

export interface ChatSummary {
  id: string;
  subject: "listing" | "shop";
  side: ChatSide;
  title: string;
  about: string | null;
  with_name: string;
  listing_id: string | null;
  listing_status: ListingStatus | null;
  vendor_id: string | null;
  vendor_slug: string | null;
  last_message_at: string | null;
  last_message_preview: string | null;
  unread: boolean;
}

export interface ChatMessage {
  id: string;
  body: string;
  mine: boolean;
  sender_name: string | null;
  created_at: string;
}

export interface ChatDetail extends ChatSummary {
  messages: ChatMessage[];
}

export interface AppNotification {
  id: string;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  count: number;
  read: boolean;
  updated_at: string;
}

export interface NotificationList {
  unread: number;
  items: AppNotification[];
}

// ---------------------------------------------------------------- shop team

export type VendorPermission =
  | "products"
  | "inventory"
  | "orders"
  | "rentals"
  | "inquiries"
  | "marketing"
  | "finance"
  | "admin";

export interface TeamMember {
  id: string;
  profile_id: string;
  name: string | null;
  email: string | null;
  role: "owner" | "staff";
  permissions: VendorPermission[];
  is_you: boolean;
}

export interface TeamInvitation {
  id: string;
  email: string;
  permissions: VendorPermission[];
  expires_at: string;
}

export interface Team {
  members: TeamMember[];
  invitations: TeamInvitation[];
  staff_allowed: boolean;
  all_permissions: VendorPermission[];
  invite_link?: string;
}

// ---------------------------------------------------------------- listing quality

export interface QualityPart {
  key: "title" | "description" | "photos" | "details" | "price" | "findability" | "pickup" | "policy";
  points: number;
  max: number;
  tips: string[];
  missing: string[];
}

export interface ListingQuality {
  score: number;
  parts: QualityPart[];
}

/** Business Hub overview. A section is null when the viewer's permissions don't cover it. */
export interface HubOverview {
  catalogue: {
    live: number;
    drafts: number;
    hidden: number;
    plan_hidden: number;
    out_of_stock: number;
    low_stock: number;
    no_photo: number;
    no_telugu: number;
    no_price: number;
  } | null;
  messages: { new_inquiries: number; waiting_over_a_day: number; unread_chats: number } | null;
  storefront_missing: string[] | null;
  not_tracked: ("sales" | "rental_income" | "profit")[];
  tips: { code: HubTipCode; count: number; product_id: string | null }[];
}

export type HubTipCode =
  | "slow_replies"
  | "new_inquiries"
  | "unread_chats"
  | "first_item"
  | "out_of_stock"
  | "no_photo"
  | "drafts"
  | "low_stock"
  | "no_price"
  | "no_telugu"
  | "plan_hidden"
  | "storefront";

export const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export type Weekday = (typeof WEEKDAYS)[number];
