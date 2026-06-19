# Deploy monorepo len Cloudflare

Mot Git repository duoc ket noi voi hai Cloudflare Worker project. Khong can tach folder, tao repository thu hai, hoac push hai lan.

## Cau truc

- `apps/api`: FastAPI Python Worker
- `apps/web`: Astro + Emdash Worker
- `apps/web/migrations`: migration dung chung cho D1

## 1. Push mot repository

```bash
git add .
git commit -m "Deploy FastAPI Astro monorepo"
git push origin main
```

## 2. Tao API Worker project

Trong Cloudflare Dashboard, vao **Workers & Pages**, chon tao Worker tu Git repository, roi chon repository nay.

| Truong | Gia tri |
| --- | --- |
| Project name | `my-business-fastapi` |
| Production branch | `main` |
| Root directory | de trong, dung repository root |
| Build command | `python -m pip install uv && npm ci && npm run sync:api` |
| Deploy command | `npm run deploy:api` |

Bindings duoc khai bao trong `apps/api/wrangler.jsonc`: `DB`, `SESSION`, va `MEDIA`.

## 3. Tao Web Worker project

Quay lai **Workers & Pages**, tao them mot Worker tu Git va chon lai cung repository.

| Truong | Gia tri |
| --- | --- |
| Project name | `my-business` |
| Production branch | `main` |
| Root directory | de trong, dung repository root |
| Build command | `npm ci && npm run build:web` |
| Deploy command | `npm run deploy:web:built` |

Bindings duoc khai bao trong `apps/web/wrangler.jsonc`: `DB`, `CACHE`, `SESSION`, `MEDIA`, `IMAGES`, va assets.

## 4. Chay D1 migration

Migration khong tu dong chay khi deploy. Tren may da dang nhap Wrangler, chay:

```bash
npm install
python -m pip install uv
npm run sync:api
npm run migrate:api:remote
```

Chay lai lenh migration moi khi repository co migration D1 moi.

## 5. Cau hinh domain

### Khuyen nghi: cung hostname

Neu domain da duoc quan ly boi Cloudflare, tao Worker Routes:

- API Worker: `app.example.com/api/*`
- API Worker: `app.example.com/media/*`
- Web Worker: `app.example.com/*`

Khong dat `PUBLIC_API_BASE_URL` cho Web build. Frontend se goi `/api/*` cung origin, cookie dang nhap va SSR hoat dong dung.

### Chi dung URL mien phi workers.dev

Dat environment variable sau trong Web project:

```text
PUBLIC_API_BASE_URL=https://my-business-fastapi.<workers-subdomain>.workers.dev
```

Sau khi doi bien build-time nay, deploy lai Web project. Hai hostname `workers.dev` khac nhau khong chia se cookie host-only, vi vay cac trang SSR can dang nhap khong nen dung cau hinh nay cho production.

## 6. Kiem tra sau deploy

- `https://<api-worker>/health`
- `https://<api-worker>/docs`
- Form dang ky tu van
- Dang ky, dang nhap, dang xuat
- Marketplace, gio hang, mua khoa hoc
- Upload avatar va mo URL `/media/*`
- Dashboard hoc vien, giang vien va admin

## Watch paths tuy chon

De tranh build ca hai Worker khi chi mot phan thay doi:

- API project: `apps/api/**`, `apps/web/migrations/**`, `package.json`
- Web project: `apps/web/**`, `package.json`, `package-lock.json`
