# My Business - FastAPI / Astro Cloudflare monorepo

Cloudflare Git deployment guide: [CLOUDFLARE_DEPLOY.md](./CLOUDFLARE_DEPLOY.md).

This project contains the complete `my-business` Astro/Emdash user interface and a
FastAPI backend that is being migrated by business module.

## Structure

- `apps/web`: the cloned My Business Astro + Emdash application.
- `apps/api`: FastAPI routers for auth, leads, marketplace, profiles, learning,
  cart, purchases, and messages.
- `apps/web/migrations`: the shared D1/SQLite schema and reference data.

## Run both applications

```powershell
npm install
npm run sync:api
npm run dev
```

- Web: http://127.0.0.1:4322
- FastAPI: http://127.0.0.1:8791
- OpenAPI: http://127.0.0.1:8791/docs

Run the isolated end-to-end API regression suite:

```powershell
npm run test:api
```

`PUBLIC_API_BASE_URL` controls which FastAPI Worker receives browser requests.
When it is empty, the original Astro API routes remain available as a compatibility
fallback. This lets modules move to Python without changing the UX/UI.

To test the API in Cloudflare's local `workerd` runtime with D1 and KV bindings:

```powershell
npm run migrate:api:local
npm run dev:api:cf
```

## Cloudflare

The web and API deploy as two Workers in the same Cloudflare account:

```powershell
npm run migrate:api:remote
npm run deploy:api
$env:PUBLIC_API_BASE_URL="https://my-business-fastapi.<subdomain>.workers.dev"
npm run deploy:web
```

Cloudflare Python Workers are still beta. Uvicorn development uses the cloned SQLite
database, while `pywrangler` and deployed Workers use the configured `DB` D1 binding
and `SESSION` KV binding. The original Astro API routes remain as a compatibility
fallback while the remaining admin and upload routes are migrated.
