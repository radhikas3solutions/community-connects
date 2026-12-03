# Staging and deploy approval: one-time setup

Sprint 0 adds the code; these steps need the owner's accounts (about 30 minutes in total).
Never paste keys into Git, chat or docs; set them only in the dashboards and `fly secrets`.

## 1. Staging database (Supabase)

1. Supabase dashboard → **New project** `askmitra-staging`, region **East US (N. Virginia)**.
2. Database → Extensions → enable **postgis**.
3. Storage → new bucket `listing-photos`, **Public off**.
4. Authentication → URL configuration: Site URL = your Vercel preview URL; add
   `https://*-askmitra.vercel.app/**` (or the preview pattern Vercel shows) and
   `http://localhost:3000/**` to Redirect URLs. Enable the same sign-in methods as production.
5. Note (privately): project URL, publishable key, service-role key, and the database connection
   string (Project Settings → Database, direct connection, `sslmode=require`).

## 2. Staging API (Fly.io)

```bash
cd backend
fly apps create askmitra-api-staging
fly secrets set -a askmitra-api-staging DATABASE_URL='postgresql+psycopg://…?sslmode=require' SUPABASE_URL='https://<staging-ref>.supabase.co' SUPABASE_SERVICE_ROLE_KEY='…' ANTHROPIC_API_KEY='…' CORS_ORIGINS='https://<your-preview-domain>,http://localhost:3000' ENCRYPTION_KEYS='…'
fly deploy -c fly.staging.toml
```

Stripe stays unset (billing off) or uses **test** keys only. Meta stays in mock mode.

## 3. Vercel preview → staging

Vercel → Project → Settings → Environment Variables, scope **Preview** only:
`NEXT_PUBLIC_API_URL` and `API_INTERNAL_URL` = `https://askmitra-api-staging.fly.dev`,
`NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` = the staging project's values.
Production-scoped variables stay as they are.

## 4. Approval before production

GitHub → repository → Settings → **Environments** → `production` (created by the first deploy
run, or create it) → **Required reviewers**: add yourself → Save. From then on, every production
API deploy waits for your approval in the Actions tab. Optionally restrict `production` to the
`main` branch.

## 5. Local development

Point the local `.env` at the **staging** project (the project in the current `.env` no longer
exists), so sign-in and photo uploads work locally without touching production.

## How a change flows after setup

feature branch → CI → "Deploy API (staging)" + Vercel preview → test → merge to `main` → CI →
approve the `production` environment → live.
