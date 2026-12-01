from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://cc:cc_dev_password@localhost:5432/community_connect"

    # Comma-separated list, e.g. "http://localhost:3000,https://askmitra.ai"
    cors_origins: str = "http://localhost:3000"

    # Supabase Auth. Tokens signed with asymmetric keys are verified via JWKS
    # ({supabase_url}/auth/v1/.well-known/jwks.json); legacy HS256 tokens need the secret.
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwt_audience: str = "authenticated"

    # Default map centre: Fairfax, VA (Northern Virginia)
    default_lat: float = 38.8462
    default_lng: float = -77.3064
    default_radius_km: float = 40.0

    # Address check for shops (OpenStreetMap Nominatim). Its usage policy asks for a
    # User-Agent that identifies the app; point GEOCODER_URL at a self-hosted Nominatim or a
    # paid provider with the same API when traffic grows.
    geocoder_url: str = "https://nominatim.openstreetmap.org"
    geocoder_user_agent: str = "AskMitra/1.0 (+https://askmitra.ai)"

    # Supabase Storage (listing photos). The service-role key is server-only: it bypasses RLS,
    # so it must never reach the browser. Photos are stored in a private bucket and served
    # through short-lived signed URLs.
    supabase_service_role_key: str = ""
    storage_bucket: str = "listing-photos"
    signed_url_ttl_seconds: int = 3600

    # Photo uploads
    max_photos_per_listing: int = 5
    max_upload_mb: int = 12
    image_max_dimension: int = 2048

    # Claude (AI listing drafts)
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    claude_timeout_seconds: float = 90.0
    # Per-user limits on AI draft requests (successful or not), to cap cost and abuse.
    ai_drafts_per_hour: int = 10
    ai_drafts_per_day: int = 30
    # Chat turns with the "add your business" assistant (each message is one AI call).
    ai_chat_turns_per_hour: int = 60
    ai_chat_turns_per_day: int = 200

    # The website, for links back from Stripe Checkout and the billing portal.
    site_url: str = "http://localhost:3000"

    # Encryption at rest for third-party tokens: Fernet keys, comma-separated, newest first.
    encryption_keys: str = ""

    # Meta (WhatsApp Business Cloud API, Instagram). META_MODE=mock never calls Meta.
    meta_mode: str = "mock"
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_webhook_verify_token: str = ""
    meta_graph_version: str = "v23.0"
    # Embedded Signup (website popup); the configuration id comes from Facebook Login for Business.
    meta_embedded_signup_config_id: str = ""
    # Feature flag for the shop inbox. Comma-separated shop slugs, or "*" for every shop.
    inbox_enabled_shops: str = ""

    # Retention (days)
    retention_webhook_days: int = 30
    retention_dead_job_days: int = 30

    # Email to shops about new messages, sent with Resend (resend.com). Off until the key is set.
    # The from address must be on a domain verified in Resend.
    resend_api_key: str = ""
    email_from: str = "AskMitra <messages@askmitra.ai>"

    # Stripe Billing (vendor subscriptions and boosts). Billing is off until the secret key
    # and webhook secret are set. Price ids come from the Stripe dashboard (Products).
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_starter_month: str = ""
    stripe_price_starter_year: str = ""
    stripe_price_pro_month: str = ""
    stripe_price_pro_year: str = ""
    stripe_price_boost: str = ""
    # Shown on the plans page; keep them in line with the Stripe prices above.
    price_starter_month_cents: int = 1900
    price_starter_year_cents: int = 19000  # 2 months free
    price_pro_month_cents: int = 4900
    price_pro_year_cents: int = 49000
    price_boost_cents: int = 1000
    boost_days: int = 7
    # After a failed payment the vendor keeps their plan this long, then drops to Free.
    billing_grace_days: int = 7

    @property
    def billing_configured(self) -> bool:
        return bool(self.stripe_secret_key and self.stripe_webhook_secret)

    def inbox_enabled_for(self, slug: str) -> bool:
        allowed = {s.strip() for s in self.inbox_enabled_shops.split(",") if s.strip()}
        return "*" in allowed or slug in allowed

    @property
    def meta_live(self) -> bool:
        return self.meta_mode == "live"

    @property
    def email_configured(self) -> bool:
        return bool(self.resend_api_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def supabase_issuer(self) -> str | None:
        return f"{self.supabase_url.rstrip('/')}/auth/v1" if self.supabase_url else None

    @property
    def storage_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
