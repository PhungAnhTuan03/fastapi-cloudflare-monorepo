# Bao cao hoan tat FastAPI / Astro / Cloudflare

Ngay cap nhat: 2026-06-20. Che do: working tree, khong commit, khong push, khong deploy production.

## 1. Kien truc sau khi sua

- `apps/web`: Astro + Emdash CMS, chi phu trach giao dien va CMS noi bo `/_emdash/*`.
- `apps/api`: FastAPI Python Worker, xu ly toan bo auth, lead, profile, course, cart, message, upload, admin va payment.
- Hai Worker dung chung D1 `emdash-db`, KV `SESSION`/`CACHE` va R2 `MEDIA`.
- Da xoa backend nghiep vu TypeScript: `admin.ts`, `auth.ts`, `business-api.ts`, `learning.ts`.
- Dashboard, admin va ho so tai du lieu tu FastAPI o client; khong con doc D1 truc tiep tu trang Astro.

## 2. Cac loi HIGH da sua

1. Upload bat buoc session hop le, gioi han 10 MB, MIME allowlist va rate limit.
2. Instructor chi duoc gui message trong khoa hoc do minh phu trach.
3. CORS chi cho localhost va web Worker production cu the; da bo regex moi `workers.dev`.
4. Cookie cross-origin dung `HttpOnly`, `Secure`, `SameSite=None` tren HTTPS; localhost dung `SameSite=Lax`.
5. Login, register, contact, lead, upload, message va tao payment co rate limit KV/local.
6. Endpoint checkout/purchase cu khong con cap quyen hoc.
7. Form contact tra 400 khi input sai; upload tra 401/413/415 dung ngu nghia.
8. Lead status va query limit da duoc validate.

## 3. Thanh toan MoMo

- Them migration `0009_payments.sql` voi `payment_orders` va `payment_order_items`.
- Tao giao dich tai `POST /api/payments/momo/create`; server tu doc gia khoa hoc va tinh coupon.
- IPN tai `POST /api/payments/momo/ipn` kiem tra HMAC-SHA256, partner, order, amount va result code.
- Sau IPN thanh cong, server query MoMo lai va doi chieu `orderId`, `amount`, `transId`, `resultCode`.
- Chi sau doi soat thanh cong moi ghi `course_purchases`; D1 batch giup cap quyen va cap nhat payment cung mot transaction.
- Xu ly IPN lap lai theo idempotency: payment da `paid` tra success, purchase dung unique/upsert.
- Redirect tu trinh duyet khong co quyen kich hoat khoa hoc.

Chua tich hop chuyen khoan ngan hang truc tiep. MoMo la provider duoc chon cho dot nay; khong mo phong xac nhan ngan hang khi chua co Open Banking/provider webhook.

## 4. Bien moi truong production bat buoc

Dat tren API Worker, khong ghi secret vao Git:

```powershell
cd apps/api
npx wrangler secret put MOMO_PARTNER_CODE
npx wrangler secret put MOMO_ACCESS_KEY
npx wrangler secret put MOMO_SECRET_KEY
npx wrangler secret put MOMO_IPN_URL
npx wrangler secret put MOMO_REDIRECT_URL
```

Gia tri `MOMO_IPN_URL` phai la URL public cua API Worker ket thuc bang `/api/payments/momo/ipn`. Sandbox URL dang duoc cau hinh trong `wrangler.jsonc`; doi sang production endpoint chi sau khi MoMo cap production credentials.

## 5. Thu tu deploy sau khi duoc phep

```powershell
npm run check
npm run build:web
npm run migrate:api:remote
npm run deploy:api
npm run deploy:web:built
```

Can backup D1 va dat du nam bien MoMo truoc khi deploy API. Khong deploy production trong dot sua nay.

## 6. Ket qua kiem thu

- `npm run check`: pass.
- Astro check: 0 error, 0 warning, 0 hint.
- FastAPI smoke: pass 45 OpenAPI operations.
- MoMo signature unit tests: 2/2 pass, bao gom tamper amount.
- `npm run build:web`: pass.
- API Cloudflare dry-run: pass, 467 modules, gzip khoang 2.30 MB.
- Web Cloudflare dry-run: pass, 299 modules, gzip khoang 1.63 MB.
- Browser local: form dang ky tu van thanh cong; CORS FastAPI hoat dong; admin/dashboard unauth redirect dung; khong co console error.
- `npm audit`: 0 critical, 0 high; advisory con lai nam o dev tooling.

## 7. Performance

- Benchmark local truoc sua: `/health` avg 31.91 ms, marketplace avg 22.22 ms, 0 request fail.
- Da them `tests/performance/api-load-test.js` va lenh `npm run perf:api`.
- Script mac dinh chi chay localhost; tu choi production neu khong dat `ALLOW_PRODUCTION_LOAD=true`.
- May hien tai chua cai k6, vi vay script chua duoc chay.

## 8. Rui ro con lai

- KV rate limiter la fixed-window co ban, khong atomic tuyet doi; production traffic lon nen dung Cloudflare Rate Limiting/DO.
- PBKDF2 cu dang 100.000 vong; nang cap hash can migration tuong thich cho tai khoan hien co.
- Chua co CSP day du cho web.
- Payment production can test MoMo sandbox end-to-end bang merchant credentials that; source khong the tu tao credentials.
- Emdash van co API TypeScript noi bo `/_emdash/api/*`; day la runtime CMS bat buoc, khong phai API nghiep vu cu.

## 9. Tai khoan seed theo role

- Migration `0010_seed_role_accounts.sql` tao idempotent ba tai khoan `admin`, `instructor`, `student`.
- Migration da duoc ap dung vao SQLite local, Wrangler D1 local va D1 Cloudflare remote.
- Plaintext password khong duoc ghi vao source; migration chi luu PBKDF2 hash.
- Neu email da ton tai, migration cap nhat lai hash, role va chuyen status ve `active` thay vi tao ban ghi trung.
