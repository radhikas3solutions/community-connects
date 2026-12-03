# Vercel deployment (frontend)

## Today

| Item | Value |
|---|---|
| Framework | Next.js 16.4.6 App Router (`frontend/`), output built by `next build` |
| Config | No `vercel.json` in the repository; project settings live in Vercel (**unverified** beyond `docs/DEPLOY.md`) |
| Root directory | `frontend` (per `docs/DEPLOY.md`) |
| Env vars | `NEXT_PUBLIC_API_URL`, `API_INTERNAL_URL` (both `https://api.askmitra.ai`), `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (publishable), `NEXT_PUBLIC_SITE_URL` |
| Deploys | Git integration: pushes to `main` deploy production (**unverified**; consistent with observed behaviour) |
| Geo | Visitors' rough area comes from Vercel IP headers (`x-vercel-ip-latitude/longitude/city`) |
| Caching | Server fetches use `revalidate` (categories 300 s, listings 30 s) |

## Rules

- Only `NEXT_PUBLIC_*` values reach the browser; never put service-role, Anthropic, Stripe secret
  or Meta secrets in Vercel env vars for this project. `API_INTERNAL_URL` is server-only.
- Preview deployments should use **Preview** env vars that point at the staging API and staging
  Supabase project, never production.

## Proposed changes

1. Set Preview env vars to staging (API + Supabase) once staging exists.
2. Optionally require manual promotion for production (Vercel "Production branch" protection or
   deploy hooks) to match the API approval gate.
3. Keep the PWA files (`manifest.webmanifest`, service worker, `offline.html`) under test, since the
   service worker can cache old pages after a release.
